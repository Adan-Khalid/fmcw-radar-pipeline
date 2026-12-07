"""Range FFT, static clutter removal and Doppler FFT.

Input frames have shape (samples, loops, RX, TX). The range FFT runs along axis 0
(fast time), the Doppler FFT along axis 1 (slow time). Theory: docs/LEARNING.md,
sections 2 and 3.
"""

from __future__ import annotations

import numpy as np
from scipy.signal import windows as sw

from .config import RadarConfig

WINDOW_NAMES = ("rect", "hann", "hamming", "blackman", "chebyshev60", "taylor35")


def get_window(name: str, n: int) -> np.ndarray:
    """Periodic (DFT-even) window of length n."""
    name = name.lower()
    if name in ("rect", "none", "boxcar"):
        return np.ones(n)
    if name == "hann":
        return sw.hann(n, sym=False)
    if name == "hamming":
        return sw.hamming(n, sym=False)
    if name == "blackman":
        return sw.blackman(n, sym=False)
    if name == "chebyshev60":
        return sw.chebwin(n, at=60, sym=False)
    if name == "taylor35":
        return sw.taylor(n, nbar=4, sll=35, sym=False)
    raise ValueError(f"unknown window '{name}', choose from {WINDOW_NAMES}")


def _apply_window(x: np.ndarray, w: np.ndarray, axis: int) -> np.ndarray:
    shape = [1] * x.ndim
    shape[axis] = -1
    return x * w.reshape(shape).astype(np.float32)


def range_fft(frame: np.ndarray, window: str = "hann", n_fft: int | None = None) -> np.ndarray:
    """FFT over the samples of each chirp (axis 0), scaled so a tone keeps its amplitude.

    With complex samples every bin is a positive range: bin b is b * c f_s / (2 S n_fft).
    """
    w = get_window(window, frame.shape[0])
    x = np.fft.fft(_apply_window(frame, w, 0), n=n_fft, axis=0)
    return (x / np.float32(w.sum())).astype(np.complex64, copy=False)


def remove_static(x: np.ndarray, axis: int = 1) -> np.ndarray:
    """Subtract the mean over chirps: removes everything with zero Doppler (static clutter)."""
    return x - x.mean(axis=axis, keepdims=True)


def doppler_fft(
    range_cube: np.ndarray, window: str = "hann", n_fft: int | None = None
) -> np.ndarray:
    """FFT over chirp loops (axis 1), zero speed moved to the centre bin."""
    w = get_window(window, range_cube.shape[1])
    x = np.fft.fft(_apply_window(range_cube, w, 1), n=n_fft, axis=1)
    return (np.fft.fftshift(x, axes=1) / np.float32(w.sum())).astype(np.complex64, copy=False)


def range_axis(cfg: RadarConfig, n_fft: int | None = None) -> np.ndarray:
    """Range in metres of each range bin."""
    n_fft = n_fft or cfg.adc_samples
    beat = np.arange(n_fft) * cfg.sample_rate_hz / n_fft
    return beat * cfg.c / (2 * cfg.slope_hz_per_s)


def doppler_cycles(n_fft: int) -> np.ndarray:
    """Phase step per chirp loop, in cycles, of each (shifted) Doppler bin: -0.5 to 0.5."""
    return np.fft.fftshift(np.fft.fftfreq(n_fft))


def speed_axis(cfg: RadarConfig, n_fft: int | None = None) -> np.ndarray:
    """Radial speed in m/s of each (shifted) Doppler bin. Positive means moving away."""
    n_fft = n_fft or cfg.loops
    return doppler_cycles(n_fft) * cfg.wavelength_m / (2 * cfg.chirp_repetition_s)


def power_map(rd_cube: np.ndarray) -> np.ndarray:
    """Non-coherent sum of |x|^2 over all channels: (range, Doppler) power map."""
    p = np.abs(rd_cube.reshape(rd_cube.shape[0], rd_cube.shape[1], -1)) ** 2
    return p.sum(axis=-1).astype(np.float32)
