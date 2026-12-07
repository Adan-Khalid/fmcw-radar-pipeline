"""2-D CFAR detectors on a (range, Doppler) power map.

The power map is a non-coherent sum over K channels, so noise-only cells follow a
Gamma(K) distribution, not the single-channel exponential. Both threshold factors
below are computed for that case. Theory: docs/LEARNING.md, section 5.

Edges: the Doppler axis wraps around (it is periodic); the range axis is mirrored.
"""

from __future__ import annotations

from functools import lru_cache

import numpy as np
from numpy.lib.stride_tricks import sliding_window_view
from scipy import ndimage
from scipy.integrate import quad
from scipy.optimize import brentq
from scipy.special import gammainc, gammaincc, gammaln
from scipy.stats import beta as beta_dist
from scipy.stats import gamma as gamma_dist


def n_training_cells(guard: tuple[int, int], train: tuple[int, int]) -> int:
    outer = (2 * (guard[0] + train[0]) + 1) * (2 * (guard[1] + train[1]) + 1)
    inner = (2 * guard[0] + 1) * (2 * guard[1] + 1)
    return outer - inner


def ca_pfa(alpha: float, n_train: int, n_channels: int = 1) -> float:
    """False-alarm probability of CA-CFAR with threshold alpha * mean(training cells).

    With t = alpha / N:  Pfa = sum_{i<K} Gamma(NK+i) / (Gamma(NK) i!) * t^i / (1+t)^(NK+i).
    For K = 1 this is (1 + alpha/N)^(-N).
    """
    nk = n_train * n_channels
    t = alpha / n_train
    i = np.arange(n_channels)
    log_terms = (
        gammaln(nk + i) - gammaln(nk) - gammaln(i + 1) + i * np.log(t) - (nk + i) * np.log1p(t)
    )
    return float(np.exp(log_terms).sum())


@lru_cache(maxsize=64)
def ca_alpha(n_train: int, pfa: float, n_channels: int = 1) -> float:
    """Threshold factor of CA-CFAR for a design false-alarm probability."""
    return brentq(
        lambda a: np.log(max(ca_pfa(a, n_train, n_channels), 1e-300)) - np.log(pfa),
        1e-6,
        1e6,
        xtol=1e-10,
    )


def os_pfa(alpha: float, n_train: int, rank: int, n_channels: int = 1) -> float:
    """False-alarm probability of OS-CFAR with threshold alpha * (rank-th smallest cell).

    The rank-th order statistic of N uniform values U is Beta(rank, N - rank + 1); the
    training value is y = F^-1(U) with F the Gamma(K) distribution, and the cell under
    test exceeds alpha * y with probability Q(K, alpha * y). Pfa is the integral of
    Q(K, alpha * F^-1(u)) times the Beta density over u in (0, 1).
    """
    a, b = rank, n_train - rank + 1

    def integrand(u: float) -> float:
        return beta_dist.pdf(u, a, b) * gammaincc(n_channels, alpha * gamma_dist.ppf(u, n_channels))

    mode = (a - 1) / (a + b - 2) if a + b > 2 else 0.5
    val, _ = quad(integrand, 0.0, 1.0, points=[mode], limit=400, epsabs=0.0, epsrel=1e-7)
    return float(val)


@lru_cache(maxsize=64)
def os_alpha(n_train: int, rank: int, pfa: float, n_channels: int = 1) -> float:
    """Threshold factor of OS-CFAR for a design false-alarm probability."""
    return brentq(
        lambda a: np.log(max(os_pfa(a, n_train, rank, n_channels), 1e-300)) - np.log(pfa),
        1e-4,
        1e4,
        xtol=1e-8,
    )


def os_pfa_exponential(alpha: float, n_train: int, rank: int) -> float:
    """Closed form for K = 1 (exponential noise): prod_{i<rank} (N-i) / (N-i+alpha)."""
    i = np.arange(rank)
    return float(np.exp(np.sum(np.log(n_train - i) - np.log(n_train - i + alpha))))


def _box_sum(x: np.ndarray, size: tuple[int, int]) -> np.ndarray:
    s = ndimage.uniform_filter1d(x, size[0], axis=0, mode="mirror") * size[0]
    return ndimage.uniform_filter1d(s, size[1], axis=1, mode="wrap") * size[1]


def ca_cfar_2d(
    power: np.ndarray, guard=(2, 2), train=(8, 4), pfa: float = 1e-4, n_channels: int = 1
):
    """Cell-averaging CFAR. Returns (detection mask, threshold map, noise estimate map)."""
    p = power.astype(np.float64)
    outer = (2 * (guard[0] + train[0]) + 1, 2 * (guard[1] + train[1]) + 1)
    inner = (2 * guard[0] + 1, 2 * guard[1] + 1)
    n = n_training_cells(guard, train)
    noise = (_box_sum(p, outer) - _box_sum(p, inner)) / n
    threshold = ca_alpha(n, pfa, n_channels) * noise
    return power > threshold, threshold.astype(np.float32), noise.astype(np.float32)


def _ring_mask(guard, train) -> np.ndarray:
    a, b = guard[0] + train[0], guard[1] + train[1]
    ring = np.ones((2 * a + 1, 2 * b + 1), dtype=bool)
    ring[a - guard[0] : a + guard[0] + 1, b - guard[1] : b + guard[1] + 1] = False
    return ring


def os_cfar_2d(
    power: np.ndarray,
    guard=(2, 2),
    train=(8, 4),
    pfa: float = 1e-4,
    n_channels: int = 1,
    rank_fraction: float = 0.75,
    candidates: np.ndarray | None = None,
):
    """Ordered-statistic CFAR: the noise level is the rank-th smallest training cell.

    Returns (detection mask, threshold map, noise estimate map), where the noise
    estimate is the order statistic scaled to the mean of Gamma(K) noise (for SNR only).

    candidates: optional boolean map; the order statistic is computed only there (it is
    the slow part). Other cells get an infinite threshold and a NaN noise estimate.
    Passing the local maxima gives exactly the same points after peak grouping.
    """
    a, b = guard[0] + train[0], guard[1] + train[1]
    p = np.pad(power.astype(np.float32), ((a, a), (0, 0)), mode="reflect")
    p = np.pad(p, ((0, 0), (b, b)), mode="wrap")
    win = sliding_window_view(p, (2 * a + 1, 2 * b + 1))
    ring = _ring_mask(guard, train)
    n = int(ring.sum())
    rank = max(1, min(n, int(round(rank_fraction * n))))
    alpha = os_alpha(n, rank, pfa, n_channels)
    # Expected rank-th order statistic of Gamma(K) noise, to turn it into a mean level.
    to_mean = n_channels / gamma_dist.ppf(beta_dist.mean(rank, n - rank + 1), n_channels)

    if candidates is None:
        order_stat = np.partition(win[..., ring], rank - 1, axis=-1)[..., rank - 1]
        threshold = alpha * order_stat
        noise = order_stat * to_mean
    else:
        ri, di = np.nonzero(candidates)
        threshold = np.full(power.shape, np.inf, dtype=np.float32)
        noise = np.full(power.shape, np.nan, dtype=np.float32)
        if len(ri):
            cells = win[ri, di][:, ring]
            order_stat = np.partition(cells, rank - 1, axis=-1)[:, rank - 1]
            threshold[ri, di] = alpha * order_stat
            noise[ri, di] = order_stat * to_mean
    return power > threshold, threshold.astype(np.float32), noise.astype(np.float32)


def local_maxima(power: np.ndarray) -> np.ndarray:
    """Cells that are the largest of their 3 x 3 neighbourhood (Doppler wraps)."""
    return power >= ndimage.maximum_filter(power, size=3, mode=("mirror", "wrap"))


def peak_grouping(power: np.ndarray, mask: np.ndarray) -> np.ndarray:
    """Keep only detections that are the largest cell of their 3 x 3 neighbourhood."""
    return mask & local_maxima(power)


def gamma_tail(threshold_factor: float, n_channels: int) -> float:
    """P(Gamma(K) > x): used by tests and the theory curves."""
    return float(1.0 - gammainc(n_channels, threshold_factor))
