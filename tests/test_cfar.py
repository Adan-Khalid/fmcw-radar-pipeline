"""CFAR threshold factors agree with closed forms and with a Monte Carlo run."""

import numpy as np
import pytest

from fmcwpipe.cfar import (
    ca_alpha,
    ca_cfar_2d,
    ca_pfa,
    local_maxima,
    n_training_cells,
    os_alpha,
    os_cfar_2d,
    os_pfa,
    os_pfa_exponential,
    peak_grouping,
)


def test_training_cell_count():
    assert n_training_cells((2, 2), (8, 4)) == 21 * 13 - 5 * 5


def test_ca_single_channel_closed_form():
    n, pfa = 24, 1e-4
    alpha = ca_alpha(n, pfa, 1)
    assert alpha == pytest.approx(n * (pfa ** (-1 / n) - 1), rel=1e-8)


def test_ca_more_channels_needs_lower_factor():
    # Averaging K channels makes noise less spiky, so the same Pfa needs a lower factor.
    assert ca_alpha(248, 1e-4, 8) < ca_alpha(248, 1e-4, 1)
    assert ca_pfa(ca_alpha(248, 1e-5, 8), 248, 8) == pytest.approx(1e-5, rel=1e-6)


def test_os_matches_exponential_closed_form():
    n, k = 40, 30
    for alpha in (5.0, 10.0, 20.0):
        assert os_pfa(alpha, n, k, 1) == pytest.approx(os_pfa_exponential(alpha, n, k), rel=1e-4)


@pytest.mark.parametrize("detector", ["ca", "os"])
def test_monte_carlo_false_alarm_rate(detector):
    rng = np.random.default_rng(3)
    k_ch, pfa = 8, 1e-3
    power = rng.gamma(k_ch, 1.0, size=(256, 256)).astype(np.float32)
    if detector == "ca":
        mask, _, noise = ca_cfar_2d(power, (2, 2), (8, 4), pfa, k_ch)
    else:
        mask, _, noise = os_cfar_2d(power, (2, 2), (8, 4), pfa, k_ch, 0.75)
    measured = mask.mean()
    assert 0.5 * pfa < measured < 2.0 * pfa
    assert np.median(noise) == pytest.approx(k_ch, rel=0.05)


def test_os_alpha_monotonic_in_pfa():
    assert os_alpha(248, 186, 1e-6, 8) > os_alpha(248, 186, 1e-3, 8)


def test_peak_grouping_keeps_local_maxima():
    p = np.ones((10, 10), dtype=np.float32)
    p[5, 5], p[5, 6] = 10, 8
    mask = p > 5
    kept = peak_grouping(p, mask)
    assert kept[5, 5] and not kept[5, 6]


def test_os_candidates_give_same_peaks():
    rng = np.random.default_rng(5)
    power = rng.gamma(8, 1.0, size=(64, 64)).astype(np.float32)
    power[20, 30] = 200.0
    power[40, 10] = 120.0
    full, _, _ = os_cfar_2d(power, (2, 2), (8, 4), 1e-3, 8)
    cand = local_maxima(power)
    fast, _, _ = os_cfar_2d(power, (2, 2), (8, 4), 1e-3, 8, 0.75, cand)
    assert np.array_equal(peak_grouping(power, full), peak_grouping(power, fast))
    assert fast[20, 30] and fast[40, 10]
