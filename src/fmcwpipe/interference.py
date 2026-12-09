"""Interference from other FMCW radars, added to recorded frames.

When another radar's chirp crosses ours with a different slope, the beat between the
two, f_b(t) = f_ours(t) - f_other(t), sweeps through our receive band and leaves a short
burst in the samples. Each burst is made at 32 times our sample rate, passed through a
band-pass filter for the receive band (175 kHz to 3.6 MHz, positive frequencies only)
and decimated, as a receiver filters before it samples (docs/DECISIONS.md D13, D14).

Bursts are made at unit strength, once per frame, and scaled for each interference
level: INR = A^2 / sigma^2, with sigma^2 the noise power per sample of the recording
(D15). Interferers are drawn per frame from a fixed seed (D16).

Time convention: our chirp slot j (loop l, transmitter t, j = l * n_tx + t) starts at
T_j = j * T_chirp after the frame start, and its sample n is taken at T_j + n / f_s
with our frequency f0 + S n / f_s (sampling taken to start at the ramp start, as in
RadarConfig.center_frequency_hz). u is the time from the slot's first sample.
"""

from __future__ import annotations

import dataclasses
import math
import zlib
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import numpy as np
import yaml
from scipy.signal import firwin, oaconvolve

from .config import REPO_ROOT, RadarConfig

DEFAULT_INTERFERENCE_CONFIG = REPO_ROOT / "configs" / "interference.yaml"


def load_interference_config(path: str | Path | None = None) -> dict:
    """Read configs/interference.yaml (or another file with the same keys)."""
    with open(path or DEFAULT_INTERFERENCE_CONFIG, encoding="utf-8") as f:
        return yaml.safe_load(f)


# Receiver ------------------------------------------------------------------


@dataclass(frozen=True)
class Receiver:
    """Receive band and the simulation settings used to make bursts."""

    fs: float
    oversample: int
    f_lo: float
    f_hi: float
    taps: int
    beta: float
    aa_start: float
    aa_stop: float
    pad_s: float

    @classmethod
    def from_config(cls, cfg: RadarConfig, icfg: dict) -> Receiver:
        r = icfg["receiver"]
        fs = cfg.sample_rate_hz
        return cls(
            fs=fs,
            oversample=int(r["oversample"]),
            f_lo=float(r["high_pass_hz"]),
            f_hi=float(r["band_fraction"]) * fs,
            taps=int(r["filter_taps"]),
            beta=float(r["filter_kaiser_beta"]),
            aa_start=float(r["anti_alias_start_hz"]),
            aa_stop=float(r["anti_alias_stop_hz"]),
            pad_s=float(r["pad_s"]),
        )

    def with_taps(self, taps: int) -> Receiver:
        """The same receiver with another filter length (odd); shorter means gentler edges."""
        if taps % 2 == 0:
            raise ValueError("the filter length must be odd")
        return dataclasses.replace(self, taps=int(taps))

    @property
    def fs_high(self) -> float:
        return self.fs * self.oversample

    def band_filter(self) -> np.ndarray:
        return band_filter(self.fs_high, self.f_lo, self.f_hi, self.taps, self.beta)

    def band_bins(self, n_fft: int) -> np.ndarray:
        """Indices of the range bins whose frequency lies inside the band."""
        df = self.fs / n_fft
        return np.arange(math.ceil(self.f_lo / df), math.floor(self.f_hi / df) + 1)


@lru_cache(maxsize=8)
def band_filter(fs_high: float, f_lo: float, f_hi: float, taps: int, beta: float) -> np.ndarray:
    """Complex linear-phase FIR passing f_lo..f_hi (positive frequencies only).

    A Kaiser-window low-pass of half the band's width, shifted up to the band's centre.
    Odd length, so its delay is a whole number of samples, (taps - 1) / 2.
    """
    if taps % 2 == 0:
        raise ValueError("filter_taps must be odd")
    half = 0.5 * (f_hi - f_lo)
    centre = 0.5 * (f_hi + f_lo)
    proto = firwin(taps, half, fs=fs_high, window=("kaiser", beta))
    n = np.arange(taps) - (taps - 1) / 2
    h = proto * np.exp(2j * np.pi * centre * n / fs_high)
    h.setflags(write=False)
    return h


def anti_alias_gain(f: np.ndarray, start: float, stop: float) -> np.ndarray:
    """Raised-cosine amplitude edge: 1 below `start`, 0 above `stop` (|f| in Hz)."""
    af = np.abs(f)
    edge = 0.5 + 0.5 * np.cos(np.pi * np.clip((af - start) / (stop - start), 0.0, 1.0))
    return np.where(af < start, 1.0, np.where(af > stop, 0.0, edge))


def burst(
    rx: Receiver,
    u_start: float,
    u_end: float,
    slope_diff: float,
    u_cross: float,
    phase0: float,
    n_samples: int,
) -> tuple[int, np.ndarray] | None:
    """Samples left by one crossing, at unit amplitude.

    The beat is f_b(u) = slope_diff * (u - u_cross): it passes 0 Hz at u_cross. It exists
    for u_start <= u <= u_end (the other radar's ramp, cut to where |f_b| is below the
    anti-alias filter's stop edge). Returns (first sample index, complex samples) for
    the samples the filtered burst reaches, or None if it reaches none.
    """
    fsh = rx.fs_high
    k_a = math.ceil(u_start * fsh)
    k_b = math.floor(u_end * fsh) + 1
    if k_b <= k_a:
        return None
    u = np.arange(k_a, k_b) / fsh
    du = u - u_cross
    f = slope_diff * du
    x = anti_alias_gain(f, rx.aa_start, rx.aa_stop) * np.exp(
        1j * (phase0 + np.pi * slope_diff * du * du)
    )
    h = rx.band_filter()
    y = oaconvolve(x, h)  # y[i] is the output at grid index k_a + i - half
    half = (rx.taps - 1) // 2
    ov = rx.oversample
    n_first = max(0, math.ceil((k_a - half) / ov))
    n_last = min(n_samples - 1, (k_b - 1 + half) // ov)
    if n_last < n_first:
        return None
    n = np.arange(n_first, n_last + 1)
    return n_first, y[n * ov - k_a + half]


# Interferers ---------------------------------------------------------------


@dataclass(frozen=True)
class Interferer:
    """Another FMCW radar's chirp train, as seen at our receivers."""

    slope_hz_per_s: float
    ramp_s: float
    period_s: float
    start_time_s: float  # start of one of its ramps, from our frame start
    start_offset_hz: float  # its ramp start frequency minus our start frequency
    azimuth_deg: float


def frame_rng(seed: int, sequence: str, frame: int, variant: int = 0) -> np.random.Generator:
    """Random generator for one frame: the same frame always gets the same interference."""
    return np.random.default_rng([int(seed), zlib.crc32(sequence.encode()), int(frame), variant])


def draw_interferers(
    rng: np.random.Generator, cfg: RadarConfig, icfg: dict, count: int
) -> list[Interferer]:
    """`count` interferers with parameters drawn from the ranges in icfg["interferers"]."""
    p = icfg["interferers"]
    out = []
    for _ in range(count):
        while True:
            slope = rng.uniform(*p["slope_hz_per_s"])
            if abs(slope - cfg.slope_hz_per_s) >= p["min_slope_difference_hz_per_s"]:
                break
        ramp = rng.uniform(*p["ramp_s"])
        period = ramp + rng.uniform(*p["idle_s"])
        start = rng.uniform(0.0, period)
        # its sweep [offset, offset + slope * ramp] overlaps our sampled sweep [0, B_s]
        offset = rng.uniform(-slope * ramp, cfg.sampled_bandwidth_hz)
        az = rng.uniform(*p["azimuth_deg"])
        out.append(Interferer(slope, ramp, period, start, offset, az))
    return out


@dataclass(frozen=True)
class Crossing:
    slot: int  # our chirp slot, j = loop * n_tx + tx
    interferer: int
    u_start: float
    u_end: float
    slope_diff: float
    u_cross: float


def crossings(cfg: RadarConfig, rx: Receiver, interferers: list[Interferer]) -> list[Crossing]:
    """Every (our chirp, their ramp) pair whose beat is within the anti-alias band.

    Only the time from pad_s before our first sample to pad_s after our last one is
    kept: a burst further away cannot reach the samples through the filter.
    """
    n_slots = cfg.loops * cfg.n_tx
    t_slot = np.arange(n_slots) * cfg.chirp_duration_s
    window = cfg.adc_samples / cfg.sample_rate_hz
    lo_w, hi_w = -rx.pad_s, window + rx.pad_s
    s = cfg.slope_hz_per_s
    out = []
    for i, it in enumerate(interferers):
        ds = s - it.slope_hz_per_s
        m_lo = np.ceil((t_slot + lo_w - it.ramp_s - it.start_time_s) / it.period_s).astype(int)
        m_hi = np.floor((t_slot + hi_w - it.start_time_s) / it.period_s).astype(int)
        for q in range(int((m_hi - m_lo).max()) + 1):
            m = m_lo + q
            ok = m <= m_hi
            tau = it.start_time_s + m * it.period_s - t_slot  # their ramp start, in u
            # f_b(u) = (f0 + S u) - (f0 + offset + S_i (u - tau)) = ds * (u - u_cross)
            u_cross = (it.start_offset_hz - it.slope_hz_per_s * tau) / ds
            half_span = rx.aa_stop / abs(ds)
            u0 = np.maximum.reduce([np.full_like(tau, lo_w), tau, u_cross - half_span])
            u1 = np.minimum.reduce([np.full_like(tau, hi_w), tau + it.ramp_s, u_cross + half_span])
            for j in np.nonzero(ok & (u1 > u0))[0]:
                out.append(Crossing(int(j), i, float(u0[j]), float(u1[j]), ds, float(u_cross[j])))
    return out


def unit_interference(
    cfg: RadarConfig,
    rx: Receiver,
    interferers: list[Interferer],
    rng: np.random.Generator | None = None,
    phases: np.ndarray | None = None,
) -> tuple[np.ndarray, int]:
    """Sum of all bursts at unit amplitude, shape (samples, loops, RX, TX), complex128.

    Each crossing gets its own random phase (the radars' oscillators are unrelated),
    drawn from rng in the order of crossings(), or taken from `phases`. A burst reaches
    the receivers with a plane wave's phase steps from the interferer's direction.
    Returns the cube and the number of crossings.
    """
    ns = cfg.adc_samples
    u_cube = np.zeros(cfg.frame_shape, dtype=np.complex128)
    rx_idx = np.arange(cfg.n_rx)
    steer = [
        np.exp(
            2j * np.pi * cfg.rx_spacing_wavelengths * rx_idx * np.sin(np.radians(it.azimuth_deg))
        )
        for it in interferers
    ]
    cr = crossings(cfg, rx, interferers)
    if phases is None:
        phases = rng.uniform(0.0, 2 * np.pi, size=len(cr))
    for c, ph in zip(cr, phases, strict=True):
        b = burst(rx, c.u_start, c.u_end, c.slope_diff, c.u_cross, ph, ns)
        if b is None:
            continue
        n0, samples = b
        loop, tx = divmod(c.slot, cfg.n_tx)
        u_cube[n0 : n0 + len(samples), loop, :, tx] += samples[:, None] * steer[c.interferer]
    return u_cube, len(cr)


def frame_interference(
    cfg: RadarConfig,
    rx: Receiver,
    icfg: dict,
    sequence: str,
    frame: int,
    count: int | None = None,
) -> tuple[np.ndarray, dict]:
    """Unit-strength interference for one recorded frame.

    count=None draws the number of interferers from icfg["interferers"]["count"]; a
    fixed count uses another random stream, so the two grids do not share draws.
    """
    variant = 0 if count is None else int(count)
    rng = frame_rng(icfg["seed"], sequence, frame, variant)
    if count is None:
        lo, hi = icfg["interferers"]["count"]
        count = int(rng.integers(lo, hi + 1))
    its = draw_interferers(rng, cfg, icfg, count)
    u_cube, n_cross = unit_interference(cfg, rx, its, rng)
    info = {
        "count": count,
        "crossings": n_cross,
        "slopes_mhz_per_us": [it.slope_hz_per_s / 1e12 for it in its],
    }
    return u_cube, info


# Injection -----------------------------------------------------------------


def inject(
    clean: np.ndarray, u_cube: np.ndarray, inr_db: float, noise_power: float
) -> tuple[np.ndarray, np.ndarray]:
    """Interfered frame and true mask at one interference level.

    The interference is A * u_cube with A^2 = INR * sigma^2. A sample is hit (true mask)
    when the interference power in it, averaged over the receivers, exceeds the noise
    power sigma^2; the mask is the same on every receiver of a chirp.
    """
    amp = math.sqrt(10 ** (inr_db / 10) * noise_power)
    interference = amp * u_cube
    mask = hit_mask(u_cube, inr_db, noise_power)
    return (clean + interference).astype(np.complex64), mask


def hit_mask(
    u_cube: np.ndarray, inr_db: float, noise_power: float, margin_db: float = 0.0
) -> np.ndarray:
    """Samples whose interference power (mean over receivers) exceeds the noise power
    by margin_db; margin 0 gives the true mask. Frame-shaped, the same on every receiver."""
    p = 10 ** (inr_db / 10) * noise_power * (np.abs(u_cube) ** 2).mean(axis=2, keepdims=True)
    return np.broadcast_to(p > noise_power * 10 ** (margin_db / 10), u_cube.shape).copy()


def hit_share(mask: np.ndarray) -> float:
    """Share of chirps with at least one hit sample."""
    return float(mask[:, :, 0, :].any(axis=0).mean())


# Noise level ---------------------------------------------------------------


def noise_power(frames, rx: Receiver) -> float:
    """Noise power per complex sample from frames processed without windows (D15).

    For white noise of power sigma^2 each range-Doppler cell has mean power
    N_s N_l sigma^2 and an exponential spread (median = mean x ln 2), so
    sigma^2 = median |X|^2 / (N_s N_l ln 2), the median over all channels and the range
    bins inside the band. Returns the median over the frames given.
    """
    values = []
    for frame in frames:
        ns, nl = frame.shape[:2]
        spec = np.fft.fft(np.fft.fft(frame, axis=0), axis=1)
        band = spec[rx.band_bins(ns)]
        values.append(float(np.median(np.abs(band) ** 2)) / (ns * nl * math.log(2)))
    return float(np.median(values))
