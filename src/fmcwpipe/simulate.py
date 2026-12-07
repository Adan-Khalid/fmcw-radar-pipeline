"""Simulated raw ADC frames with known point targets (the truth for every check).

Signal model for one point target (derivation in docs/LEARNING.md, section 2):

    s[n, l, r, t] = a * exp(j * (2 pi f_b n / f_s + 4 pi R f0 / c + 2 pi d k sin(theta)))

with R = R0 + v * (t_chirp + n / f_s), f_b = 2 S R / c, t_chirp = (l * N_tx + t) * T_chirp,
and k = t * N_rx + r the virtual antenna index. f0 is the frequency at the first ADC
sample (taken as the start frequency), so the phase seen at the centre of the sampling
window belongs to the centre frequency, as on real hardware. The target keeps moving
during the frame, so its estimated range is the range at mid-frame; its speed also
shifts the beat frequency, a range-Doppler coupling of v f0 / S (1.5 cm at 4 m/s)
that the point-cloud step removes. Positive speed means moving away,
positive angle means towards +x (the label convention, checked on real data).
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .config import RadarConfig


@dataclass(frozen=True)
class Target:
    """A point target. snr_db is the per-sample, per-channel SNR before any FFT."""

    range_m: float
    speed_mps: float = 0.0
    azimuth_deg: float = 0.0
    snr_db: float = -10.0


def simulate_frame(
    cfg: RadarConfig,
    targets: list[Target],
    noise_std: float = 1.0,
    rng: np.random.Generator | None = None,
    tdm_motion: bool = True,
) -> np.ndarray:
    """Complex frame of shape (samples, loops, RX, TX), noise power noise_std**2 per sample.

    Target amplitude is noise_std * 10**(snr_db / 20) (unit amplitude scale when
    noise_std is 0, for noise-free checks).

    tdm_motion=True includes the extra phase a moving target gains between the TX1
    and TX2 chirps of one loop, as real TDM-MIMO hardware does.
    """
    rng = rng if rng is not None else np.random.default_rng(0)
    ns, nl, nrx, ntx = cfg.frame_shape
    n = np.arange(ns, dtype=np.float64)[:, None, None, None]
    t_fast = n / cfg.sample_rate_hz
    loop = np.arange(nl, dtype=np.float64)[None, :, None, None]
    rx = np.arange(nrx)[None, None, :, None]
    tx = np.arange(ntx)[None, None, None, :]
    slot = loop * ntx + (tx if tdm_motion else 0)
    t_chirp = slot * cfg.chirp_duration_s
    k = tx * nrx + rx

    k0 = 4 * np.pi * cfg.start_frequency_hz / cfg.c  # carrier phase per metre of range
    frame = np.zeros(cfg.frame_shape, dtype=np.complex128)
    ref = noise_std if noise_std > 0 else 1.0  # noise-free frames: SNR is relative to unit noise
    for tgt in targets:
        amp = ref * 10 ** (tgt.snr_db / 20)
        r = tgt.range_m + tgt.speed_mps * (t_chirp + t_fast)  # moves during and between chirps
        fb = 2 * cfg.slope_hz_per_s * r / cfg.c
        phase = (
            2 * np.pi * fb * t_fast
            + k0 * r
            + 2 * np.pi * cfg.rx_spacing_wavelengths * k * np.sin(np.radians(tgt.azimuth_deg))
        )
        frame += amp * np.exp(1j * phase)

    if noise_std > 0:
        noise = rng.standard_normal(cfg.frame_shape) + 1j * rng.standard_normal(cfg.frame_shape)
        frame += noise * (noise_std / np.sqrt(2))
    return frame.astype(np.complex64)
