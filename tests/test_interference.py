"""Interference injection checked against closed forms (docs/DECISIONS.md D13 to D16)."""

from __future__ import annotations

import math

import numpy as np
import pytest

from fmcwpipe.config import load_config
from fmcwpipe.interference import (
    Interferer,
    Receiver,
    burst,
    crossings,
    draw_interferers,
    frame_interference,
    frame_rng,
    hit_mask,
    hit_share,
    inject,
    load_interference_config,
    noise_power,
    unit_interference,
)


@pytest.fixture(scope="module")
def setup():
    cfg = load_config()
    icfg = load_interference_config()
    return cfg, icfg, Receiver.from_config(cfg, icfg)


def test_receive_band_from_config(setup):
    cfg, _, rx = setup
    assert rx.f_hi == pytest.approx(3.6e6)
    assert rx.f_lo == pytest.approx(175e3)
    assert rx.fs_high == pytest.approx(32 * cfg.sample_rate_hz)
    bins = rx.band_bins(128)
    assert bins[0] == 6 and bins[-1] == 115  # 31.25 kHz bins


@pytest.mark.parametrize("ds_mhz_us", [2.0, 10.0, 40.0])
def test_burst_energy_matches_closed_form(setup, ds_mhz_us):
    """Energy reaching the samples = A^2 x (band width / slope difference) x f_s."""
    cfg, _, rx = setup
    ds = ds_mhz_us * 1e12
    u_cross = 16e-6  # band entry near the middle of the 32 us window
    span = rx.aa_stop / ds
    b = burst(rx, u_cross - span, u_cross + span, ds, u_cross, 0.3, cfg.adc_samples)
    assert b is not None
    energy = np.sum(np.abs(b[1]) ** 2)
    expected = (rx.f_hi - rx.f_lo) / ds * rx.fs
    # the designed filter's edges cost 2.4 % (reports/interference/model_check.csv)
    assert energy / expected == pytest.approx(0.976, abs=0.01)


def test_burst_sits_where_the_beat_is_in_band(setup):
    cfg, _, rx = setup
    ds = 4e12
    u_cross = 10e-6  # f_b = 0 here; inside the band from u_cross + f_lo/ds to + f_hi/ds
    b = burst(rx, 0.0, 30e-6, ds, u_cross, 0.0, cfg.adc_samples)
    n0, s = b
    peak_n = n0 + int(np.argmax(np.abs(s)))
    t_mid = u_cross + 0.5 * (rx.f_lo + rx.f_hi) / ds
    assert abs(peak_n - t_mid * rx.fs) <= 2
    # far from the crossing nothing arrives (beyond the filter's reach)
    full = np.zeros(cfg.adc_samples, complex)
    full[n0 : n0 + len(s)] = s
    assert np.abs(full[: int((u_cross - 7e-6) * rx.fs)]).max() < 1e-3


def test_filter_passes_one_side_only(setup):
    """The image side (negative beat frequencies) is rejected, the band is passed."""
    _, _, rx = setup
    h = rx.band_filter()
    n = np.arange(len(h)) - (len(h) - 1) / 2

    def gain_db(f):
        return 20 * np.log10(abs(np.sum(h * np.exp(-2j * np.pi * f * n / rx.fs_high))))

    assert abs(gain_db(1.9e6)) < 0.01
    assert abs(gain_db(0.5e6)) < 0.01 and abs(gain_db(3.3e6)) < 0.01
    for f in (-0.5e6, -1.9e6, -3.3e6, 5e6, 20e6):
        assert gain_db(f) < -60


def test_gentle_filter_keeps_the_band_and_softens_the_edges(setup):
    """Half the length: still unit gain mid-band, more leaks just outside the band."""
    _, _, rx = setup
    gentle = rx.with_taps(769)

    def gain_db(r, f):
        h = r.band_filter()
        n = np.arange(len(h)) - (len(h) - 1) / 2
        return 20 * np.log10(abs(np.sum(h * np.exp(-2j * np.pi * f * n / r.fs_high))))

    assert abs(gain_db(gentle, 1.9e6)) < 0.01
    above = rx.f_hi + 0.3e6
    assert gain_db(gentle, above) > gain_db(rx, above) + 10
    with pytest.raises(ValueError):
        rx.with_taps(768)


def test_crossings_match_brute_force(setup):
    """Slots where their ramp meets ours inside the sampling window, found two ways."""
    cfg, icfg, rx = setup
    it = Interferer(40e12, 30e-6, 47e-6, 3e-6, -200e6, 10.0)
    found = crossings(cfg, rx, [it])
    window = cfg.adc_samples / cfg.sample_rate_hz
    in_window = {
        c.slot for c in found if 0.0 <= c.u_cross <= window and c.u_start <= c.u_cross <= c.u_end
    }
    expect = set()
    u = np.linspace(0, window, 4001)
    for j in range(cfg.loops * cfg.n_tx):
        t = j * cfg.chirp_duration_s + u
        m = np.floor((t - it.start_time_s) / it.period_s)
        v = t - (it.start_time_s + m * it.period_s)  # time into their ramp
        active = v <= it.ramp_s
        f_ours = cfg.slope_hz_per_s * u
        f_theirs = it.start_offset_hz + it.slope_hz_per_s * v
        d = f_ours - f_theirs
        sign_change = (np.sign(d[:-1]) != np.sign(d[1:])) & active[:-1] & active[1:]
        if sign_change.any() and (m[:-1][sign_change] == m[1:][sign_change]).any():
            expect.add(j)
    assert in_window == expect
    assert len(expect) > 20  # the test interferer really does cross often


def test_draws_are_reproducible_and_in_range(setup):
    cfg, icfg, _ = setup
    a = draw_interferers(frame_rng(1, "seq", 5), cfg, icfg, 3)
    b = draw_interferers(frame_rng(1, "seq", 5), cfg, icfg, 3)
    c = draw_interferers(frame_rng(1, "seq", 6), cfg, icfg, 3)
    assert a == b and a != c
    lo, hi = icfg["interferers"]["slope_hz_per_s"]
    many = draw_interferers(np.random.default_rng(0), cfg, icfg, 500)
    for it in many:
        assert lo <= it.slope_hz_per_s <= hi
        assert abs(it.slope_hz_per_s - cfg.slope_hz_per_s) >= 1e12
        assert it.period_s > it.ramp_s
        assert -it.slope_hz_per_s * it.ramp_s <= it.start_offset_hz <= cfg.sampled_bandwidth_hz


def test_receivers_see_plane_wave_phase(setup):
    cfg, _, rx = setup
    it = Interferer(40e12, 30e-6, 47e-6, 3e-6, -200e6, 25.0)
    u_cube, n = unit_interference(cfg, rx, [it], np.random.default_rng(0))
    assert n > 0
    hit = np.abs(u_cube[:, :, 0, :]) > 0.1
    ratio = u_cube[:, :, 1, :][hit] / u_cube[:, :, 0, :][hit]
    step = np.pi * np.sin(np.radians(25.0))  # half-wavelength spacing
    assert np.allclose(np.angle(ratio), step, atol=1e-9)
    assert np.allclose(np.abs(ratio), 1.0)


def test_hit_mask_with_a_margin_keeps_only_strong_hits(setup):
    cfg, _, rx = setup
    it = Interferer(40e12, 30e-6, 47e-6, 3e-6, -200e6, 0.0)
    u, _ = unit_interference(cfg, rx, [it], np.random.default_rng(1))
    clean = np.zeros(cfg.frame_shape, np.complex64)
    _, truth = inject(clean, u, 20.0, 2.0)
    assert np.array_equal(hit_mask(u, 20.0, 2.0), truth)
    strong = hit_mask(u, 20.0, 2.0, 10.0)
    assert strong.any() and not (strong & ~truth).any() and strong.sum() < truth.sum()
    p = 100.0 * 2.0 * (np.abs(u) ** 2).mean(axis=2)
    assert np.array_equal(strong[:, :, 0, :], p > 20.0)


def test_inject_scales_to_inr_and_marks_hits(setup):
    cfg, _, rx = setup
    rng = np.random.default_rng(3)
    clean = rng.standard_normal(cfg.frame_shape) + 1j * rng.standard_normal(cfg.frame_shape)
    clean = (clean * math.sqrt(2.0 / 2)).astype(np.complex64)  # noise power 2 per sample
    it = Interferer(40e12, 30e-6, 47e-6, 3e-6, -200e6, 0.0)
    u_cube, _ = unit_interference(cfg, rx, [it], np.random.default_rng(0))
    out, mask = inject(clean, u_cube, 20.0, 2.0)
    added = out.astype(complex) - clean
    assert np.allclose(added, math.sqrt(100 * 2.0) * u_cube, atol=1e-4)
    p = (np.abs(math.sqrt(100 * 2.0) * u_cube) ** 2).mean(axis=2)
    assert np.array_equal(mask[:, :, 0, :], p > 2.0)
    assert all(np.array_equal(mask[:, :, r, :], mask[:, :, 0, :]) for r in range(cfg.n_rx))
    _, mask_hi = inject(clean, u_cube, 40.0, 2.0)
    assert mask_hi.sum() > mask.sum()  # a stronger interferer hits more samples
    assert 0.0 < hit_share(mask) <= 1.0


def test_noise_power_estimate(setup):
    cfg, _, rx = setup
    rng = np.random.default_rng(11)
    sigma2 = 3.0
    frames = [
        (
            (rng.standard_normal(cfg.frame_shape) + 1j * rng.standard_normal(cfg.frame_shape))
            * math.sqrt(sigma2 / 2)
        ).astype(np.complex64)
        for _ in range(3)
    ]
    assert noise_power(frames, rx) == pytest.approx(sigma2, rel=0.02)


def test_frame_interference_count_draw(setup):
    cfg, icfg, rx = setup
    _, info = frame_interference(cfg, rx, icfg, "2019_04_09_test", 12)
    assert 1 <= info["count"] <= 3
    _, info2 = frame_interference(cfg, rx, icfg, "2019_04_09_test", 12, count=2)
    assert info2["count"] == 2 and len(info2["slopes_mhz_per_us"]) == 2
