"""TDM-MIMO virtual array, Doppler correction and angle FFT.

Two transmitters four RX spacings apart and four receivers one spacing apart make
one line of eight virtual antennas: k = tx * N_rx + rx. Theory: docs/LEARNING.md,
section 4.
"""

from __future__ import annotations

import numpy as np

from .rangedoppler import get_window


def virtual_array(x: np.ndarray) -> np.ndarray:
    """(..., RX, TX) -> (..., N_tx * N_rx), virtual index k = tx * N_rx + rx."""
    return np.swapaxes(x, -1, -2).reshape(*x.shape[:-2], -1)


def tdm_phasor(doppler_cycles: np.ndarray, n_tx: int, n_rx: int) -> np.ndarray:
    """Correction factors that undo the motion phase between transmitters.

    Transmitter t fires t / N_tx of a loop later than TX1, so a target whose phase
    advances by `doppler_cycles` per loop has gained 2 pi f t / N_tx extra on TX t.
    Returns shape (..., N_tx * N_rx) to multiply onto virtual-array vectors.
    """
    tx_of_k = np.repeat(np.arange(n_tx), n_rx)
    f = np.asarray(doppler_cycles, dtype=np.float64)[..., None]
    return np.exp(-2j * np.pi * f * tx_of_k / n_tx).astype(np.complex64)


def angle_fft(x_virtual: np.ndarray, n_fft: int = 64, window: str = "rect") -> np.ndarray:
    """Zero-padded FFT across the virtual array (last axis), zero angle at the centre bin."""
    w = get_window(window, x_virtual.shape[-1]).astype(np.float32)
    spec = np.fft.fft(x_virtual * w, n=n_fft, axis=-1)
    return np.fft.fftshift(spec, axes=-1) / np.float32(w.sum())


def angle_axis_deg(n_fft: int, spacing_wavelengths: float = 0.5) -> np.ndarray:
    """Azimuth in degrees of each (shifted) angle bin; positive is towards +x."""
    u = np.fft.fftshift(np.fft.fftfreq(n_fft)) / spacing_wavelengths
    return np.degrees(np.arcsin(np.clip(u, -1.0, 1.0)))


def bin_to_azimuth_deg(bin_index: np.ndarray, n_fft: int, spacing_wavelengths: float = 0.5):
    """Fractional shifted angle bin -> azimuth in degrees."""
    u = (np.asarray(bin_index) - n_fft // 2) / n_fft / spacing_wavelengths
    return np.degrees(np.arcsin(np.clip(u, -1.0, 1.0)))
