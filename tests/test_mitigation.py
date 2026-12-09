"""Burst detectors and repairs on simulated frames (docs/DECISIONS.md D17, D18)."""

from __future__ import annotations

import numpy as np
import pytest

from fmcwpipe.config import load_config
from fmcwpipe.interference import (
    Interferer,
    Receiver,
    inject,
    load_interference_config,
    unit_interference,
)
from fmcwpipe.mitigation import (
    ar_predict,
    burg,
    detect_chip,
    detect_residual,
    frame_mask,
    gaps,
    mask_counts,
    repair,
    repair_ar,
    repair_linear,
    repair_taper,
    repair_zero,
    runs,
    taper_weights,
    widen,
)
from fmcwpipe.rangedoppler import range_fft
from fmcwpipe.simulate import Target, simulate_frame


@pytest.fixture(scope="module")
def cfg():
    return load_config()


@pytest.fixture(scope="module")
def interfered(cfg):
    """A target 10 dB above the noise, one interferer at INR 30 dB."""
    icfg = load_interference_config()
    rx = Receiver.from_config(cfg, icfg)
    clean = simulate_frame(cfg, [Target(10.0, 2.0, 5.0, 10.0)], 1.0, np.random.default_rng(4))
    it = Interferer(40e12, 30e-6, 47e-6, 3e-6, -200e6, -20.0)
    u_cube, _ = unit_interference(cfg, rx, [it], np.random.default_rng(1))
    frame, truth = inject(clean, u_cube, 30.0, 1.0)
    strong = (np.abs(np.sqrt(1000.0) * u_cube) ** 2).mean(axis=2) > 100.0  # 20 dB over noise
    return clean, frame, truth, strong


def test_widen_and_runs():
    m = np.zeros(10, bool)
    m[[3, 4, 8]] = True
    assert runs(m) == [(3, 5), (8, 9)]
    assert np.nonzero(widen(m, 1))[0].tolist() == [2, 3, 4, 5, 7, 8, 9]
    assert np.array_equal(widen(m, 0), m)


def test_gaps_list_every_run_with_its_good_neighbours():
    m = np.zeros((20, 2, 2), bool)
    m[[0, 1, 5, 6, 7, 15], 0, 1] = True
    m[19, 1, 0] = True
    loop, tx, start, stop, before, after = gaps(m)
    assert list(zip(loop, tx, start, stop, strict=True)) == [
        (0, 1, 0, 2),
        (0, 1, 5, 8),
        (0, 1, 15, 16),
        (1, 0, 19, 20),
    ]
    assert before.tolist() == [0, 3, 7, 19]
    assert after.tolist() == [3, 7, 4, 0]


def test_burg_with_a_first_valid_sample_ignores_what_comes_before():
    rng = np.random.default_rng(2)
    x = rng.standard_normal((3, 40)) + 1j * rng.standard_normal((3, 40))
    first = np.array([0, 7, 15])
    a = burg(x, 4, first)
    for r in range(3):
        assert np.allclose(a[r], burg(x[r : r + 1, first[r] :], 4)[0])


def test_taper_weights():
    m = np.zeros((20, 1), bool)
    m[10] = True
    w = taper_weights(m, 3)[:, 0]
    assert w[10] == 0.0
    assert w[9] == pytest.approx(0.5 - 0.5 * np.cos(np.pi / 4))
    assert w[7] == pytest.approx(0.5 - 0.5 * np.cos(3 * np.pi / 4))
    assert w[6] == 1.0 and w[14] == 1.0
    assert np.allclose(w[9:6:-1], w[11:14])  # symmetric around the gap


def _gap_mask(cfg, start, stop):
    m = np.zeros(cfg.frame_shape, bool)
    m[start:stop] = True
    return m


def test_zero_and_taper_touch_only_what_they_should(cfg, interfered):
    _, frame, _, _ = interfered
    m = _gap_mask(cfg, 50, 60)
    z = repair_zero(frame, m)
    assert np.all(z[50:60] == 0)
    assert np.array_equal(z[:50], frame[:50]) and np.array_equal(z[60:], frame[60:])
    t = repair_taper(frame, m, 4)
    assert np.all(t[50:60] == 0)
    assert np.array_equal(t[:46], frame[:46]) and np.array_equal(t[64:], frame[64:])
    assert np.all(np.abs(t[46:50]) <= np.abs(frame[46:50]) + 1e-6)


def test_linear_is_exact_on_a_straight_line(cfg):
    n = np.arange(cfg.adc_samples)
    x = ((1 + 2j) * n + 3)[:, None, None, None] * np.ones(cfg.frame_shape)
    frame = x.astype(np.complex64)
    m = _gap_mask(cfg, 40, 52)
    out = repair_linear(frame, m)
    assert np.allclose(out, frame, atol=1e-3)
    m_edge = _gap_mask(cfg, 0, 5)  # at the chirp's start the first good sample is held
    out = repair_linear(frame, m_edge)
    assert np.allclose(out[:5, 0, 0, 0], frame[5, 0, 0, 0])


def test_burg_predicts_tones():
    n = np.arange(64)
    x = np.exp(1j * 0.3 * n)[None, :]
    a = burg(x[:, :48], 1)
    assert np.allclose(a, [[1.0, -np.exp(1j * 0.3)]], atol=1e-10)
    pred = ar_predict(x[:, :48], a, 16)
    assert np.allclose(pred, x[:, 48:], atol=1e-10)
    # Burg picks its coefficients one order at a time, so two tones need more than
    # order 2 to be predicted almost exactly
    two = (np.exp(1j * 0.3 * n) + 0.5 * np.exp(-1j * 1.1 * n + 0.4j))[None, :]
    pred2 = ar_predict(two[:, :48], burg(two[:, :48], 8), 10)
    assert np.allclose(pred2, two[:, 48:58], atol=1e-5)
    noise = np.random.default_rng(0).standard_normal((3, 200)) + 0j
    k_bound = burg(noise, 12)  # stable: every reflection coefficient |k| <= 1
    roots = np.roots(k_bound[0])
    assert np.all(np.abs(roots) < 1.0)


def test_ar_fills_a_gap_in_two_tones(cfg):
    n = np.arange(cfg.adc_samples)
    x = np.exp(1j * 0.3 * n) + 0.5 * np.exp(-1j * 1.1 * n + 0.4j)
    frame = (x[:, None, None, None] * np.ones(cfg.frame_shape)).astype(np.complex64)
    m = _gap_mask(cfg, 60, 70)
    out = repair_ar(frame, m, order=8, context=32)
    assert np.allclose(out[60:70], frame[60:70], atol=1e-3)
    assert np.array_equal(out[:60], frame[:60]) and np.array_equal(out[70:], frame[70:])
    # gaps at both chirp edges and two gaps close together: one side each, or linear
    m2 = np.zeros(cfg.frame_shape, bool)
    m2[:6] = True
    m2[40:44] = True
    m2[50:55] = True  # 6 good samples between: too few for order 8 on that side
    m2[120:] = True
    out2 = repair_ar(frame, m2, order=8, context=32)
    for a0, b0 in ((0, 6), (40, 44), (50, 55), (120, 128)):
        assert np.allclose(out2[a0:b0], frame[a0:b0], atol=1e-3), (a0, b0)


def test_ar_restores_a_target_better_than_zeroing(cfg):
    clean = simulate_frame(cfg, [Target(8.0, 1.0, 0.0, 10.0)], 1.0, np.random.default_rng(9))
    m = _gap_mask(cfg, 58, 70)

    def peak_db(frame):
        p = np.abs(range_fft(frame, "hann")) ** 2
        return 10 * np.log10(p.mean(axis=(1, 2, 3)).max())

    ref = peak_db(clean)
    loss_zero = ref - peak_db(repair_zero(clean, m))
    loss_ar = ref - peak_db(repair_ar(clean, m, order=8, context=32))
    loss_lin = ref - peak_db(repair_linear(clean, m))
    assert loss_zero > 1.0
    assert abs(loss_ar) < 0.3
    assert abs(loss_ar) < loss_zero and abs(loss_ar) < abs(loss_lin)


def test_chip_detector_finds_strong_bursts(cfg, interfered):
    _, frame, truth, strong = interfered
    mask = detect_chip(frame, 2.0, 1)
    m = mask[:, :, 0, :]
    assert m[strong].mean() >= 0.95
    quiet = ~truth[:, :, 0, :].any(axis=0)  # chirps without any hit sample
    assert m[:, quiet].mean() < 0.02
    tp, fp, fn = mask_counts(mask, truth)
    assert tp > 0 and tp + fn == truth[:, :, 0, :].sum()


def test_residual_detector_finds_strong_bursts(cfg, interfered):
    _, frame, truth, strong = interfered
    m = detect_residual(frame, 3.0, 1)[:, :, 0, :]
    assert m[strong].mean() >= 0.95
    quiet = ~truth[:, :, 0, :].any(axis=0)
    assert m[:, quiet].mean() < 0.02


def test_residual_detector_ignores_a_transient_repeated_in_every_chirp(cfg):
    """A settling spike at the start of every chirp is not a burst."""
    clean = simulate_frame(cfg, [Target(10.0, 2.0, 5.0, 10.0)], 1.0, np.random.default_rng(5))
    frame = clean.copy()
    frame[:2] += np.array([12.0, 6.0])[:, None, None, None]  # same in every chirp
    assert detect_residual(frame, 2.0, 0)[:2].mean() < 0.01


def test_detector_masks_are_the_same_on_every_receiver(cfg, interfered):
    _, frame, _, _ = interfered
    for mask in (detect_chip(frame, 2.0, 1), detect_residual(frame, 3.0, 1)):
        assert all(np.array_equal(mask[:, :, r], mask[:, :, 0]) for r in range(cfg.n_rx))


def test_repairs_reduce_the_interference(cfg, interfered):
    clean, frame, truth, _ = interfered
    err = {"none": np.sum(np.abs(frame - clean) ** 2)}
    for name, kw in (
        ("zero", {}),
        ("taper", {"length": 4}),
        ("linear", {}),
        ("ar", {"order": 8, "context": 32}),
    ):
        out = repair(frame, truth, name, **kw)
        err[name] = np.sum(np.abs(out - clean) ** 2)
        assert err[name] < 0.5 * err["none"], name
    # a straight line across a gap in a 1.4 MHz tone can be further off than zero,
    # which is why linear interpolation suits slow beats; AR follows the tone
    assert err["ar"] < 0.5 * err["zero"]


def test_repairs_need_the_same_mask_on_every_receiver(cfg, interfered):
    _, frame, _, _ = interfered
    m = np.zeros(cfg.frame_shape, bool)
    m[10, 0, 1, 0] = True
    with pytest.raises(ValueError):
        repair_zero(frame, m)
    with pytest.raises(ValueError):
        repair(frame, m, "linear")
    good = frame_mask(np.zeros((cfg.adc_samples, cfg.loops, cfg.n_tx), bool), cfg.n_rx)
    assert np.array_equal(repair_ar(frame, good, 8, 32), frame)
