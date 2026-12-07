"""Turn CFAR detections into points with range, speed, azimuth and position.

For each detected (range, Doppler) cell: refine range and speed with a parabola
through the neighbouring cells (in dB), take the 8 virtual-antenna values, optionally
undo the TDM motion phase, and find the azimuth peak of the zero-padded angle FFT.
Theory: docs/LEARNING.md, section 6.
"""

from __future__ import annotations

import numpy as np

from .config import RadarConfig
from .mimo import angle_fft, bin_to_azimuth_deg, tdm_phasor

POINT_DTYPE = np.dtype(
    [
        ("frame", "i4"),
        ("range_m", "f4"),
        ("azimuth_deg", "f4"),
        ("speed_mps", "f4"),
        ("x_m", "f4"),
        ("y_m", "f4"),
        ("snr_db", "f4"),
        ("range_bin", "i2"),
        ("doppler_bin", "i2"),
    ]
)


def parabolic_offset(left: np.ndarray, centre: np.ndarray, right: np.ndarray) -> np.ndarray:
    """Peak offset in bins (-0.5 to 0.5) of a parabola through three values."""
    denom = left - 2.0 * centre + right
    with np.errstate(divide="ignore", invalid="ignore"):
        off = np.where(denom < 0, 0.5 * (left - right) / denom, 0.0)
    return np.clip(np.nan_to_num(off), -0.5, 0.5)


def detections_to_points(
    rd_virtual: np.ndarray,
    power: np.ndarray,
    noise: np.ndarray,
    mask: np.ndarray,
    cfg: RadarConfig,
    angle_nfft: int = 64,
    angle_window: str = "rect",
    tdm_correction: bool = False,
    interpolate: bool = True,
    frame: int = 0,
    coupling_correction: bool = False,
    tx2_phase_offset_rad: float = 0.0,
) -> np.ndarray:
    """Points of one frame (structured array, POINT_DTYPE).

    rd_virtual: (range bins, Doppler bins, virtual antennas), Doppler axis fft-shifted.
    power, noise, mask: (range bins, Doppler bins).
    coupling_correction: remove the range shift caused by the target's own Doppler
    frequency, v f_c / S (about 3.7 mm per m/s here).
    tx2_phase_offset_rad: fixed phase of the TX2 half of the virtual array relative to
    the TX1 half (channel calibration), removed before the angle FFT.
    """
    n_r, n_d, _ = rd_virtual.shape
    ri, di = np.nonzero(mask)
    pts = np.zeros(len(ri), dtype=POINT_DTYPE)
    if len(ri) == 0:
        return pts

    logp = 10.0 * np.log10(power.astype(np.float64) + 1e-12)
    if interpolate:
        at_edge = (ri == 0) | (ri == n_r - 1)
        dr = parabolic_offset(
            logp[np.clip(ri - 1, 0, n_r - 1), di],
            logp[ri, di],
            logp[np.clip(ri + 1, 0, n_r - 1), di],
        )
        dr = np.where(at_edge, 0.0, dr)
        dd = parabolic_offset(logp[ri, (di - 1) % n_d], logp[ri, di], logp[ri, (di + 1) % n_d])
    else:
        dr = np.zeros(len(ri))
        dd = np.zeros(len(ri))

    range_bin_m = cfg.c * cfg.sample_rate_hz / (2.0 * cfg.slope_hz_per_s * n_r)
    rng = (ri + dr) * range_bin_m
    cycles = (di + dd - n_d // 2) / n_d
    speed = cycles * cfg.wavelength_m / (2.0 * cfg.chirp_repetition_s)
    if coupling_correction:
        rng = rng - speed * cfg.center_frequency_hz / cfg.slope_hz_per_s

    vec = rd_virtual[ri, di, :]
    if tdm_correction:
        vec = vec * tdm_phasor(cycles, cfg.n_tx, cfg.n_rx)
    if tx2_phase_offset_rad:
        vec = vec.copy()
        vec[:, cfg.n_rx :] *= np.complex64(np.exp(-1j * tx2_phase_offset_rad))
    spec = 10.0 * np.log10(np.abs(angle_fft(vec, angle_nfft, angle_window)) ** 2 + 1e-12)
    ai = np.argmax(spec, axis=1)
    if interpolate:
        rows = np.arange(len(ai))
        da = parabolic_offset(
            spec[rows, (ai - 1) % angle_nfft], spec[rows, ai], spec[rows, (ai + 1) % angle_nfft]
        )
    else:
        da = np.zeros(len(ai))
    az = bin_to_azimuth_deg(ai + da, angle_nfft, cfg.rx_spacing_wavelengths)

    pts["frame"] = frame
    pts["range_m"] = rng
    pts["azimuth_deg"] = az
    pts["speed_mps"] = speed
    pts["x_m"] = rng * np.sin(np.radians(az))
    pts["y_m"] = rng * np.cos(np.radians(az))
    pts["snr_db"] = 10.0 * np.log10(power[ri, di] / np.maximum(noise[ri, di], 1e-12))
    pts["range_bin"] = ri
    pts["doppler_bin"] = di
    return pts
