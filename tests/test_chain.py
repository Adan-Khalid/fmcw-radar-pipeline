"""Simulated targets land where the theory says, through every stage of the chain."""

import numpy as np
import pytest

from fmcwpipe.config import load_config
from fmcwpipe.mimo import angle_axis_deg, angle_fft, virtual_array
from fmcwpipe.pipeline import Settings, process_frame
from fmcwpipe.rangedoppler import (
    doppler_fft,
    get_window,
    power_map,
    range_axis,
    range_fft,
    remove_static,
    speed_axis,
)
from fmcwpipe.simulate import Target, simulate_frame


@pytest.fixture(scope="module")
def cfg():
    return load_config()


def test_frame_shape_and_dtype(cfg):
    frame = simulate_frame(cfg, [Target(10.0)])
    assert frame.shape == (128, 255, 4, 2)
    assert frame.dtype == np.complex64


def test_range_and_speed_bins(cfg):
    tgt = Target(range_m=10.0, speed_mps=3.0, azimuth_deg=0.0, snr_db=0.0)
    frame = simulate_frame(cfg, [tgt], noise_std=0.0, tdm_motion=False)
    p = power_map(doppler_fft(range_fft(frame, "hann"), "hann"))
    ri, di = np.unravel_index(np.argmax(p), p.shape)
    assert abs(range_axis(cfg)[ri] - 10.0) <= cfg.range_resolution_m
    assert abs(speed_axis(cfg)[di] - 3.0) <= cfg.speed_resolution_mps


def test_window_keeps_tone_amplitude(cfg):
    tgt = Target(range_m=cfg.range_resolution_m * 40, snr_db=0.0)  # exactly on bin 40
    frame = simulate_frame(cfg, [tgt], noise_std=0.0)
    for name in ("rect", "hann", "blackman"):
        rc = range_fft(frame, name)
        assert np.abs(rc[40, 0, 0, 0]) == pytest.approx(1.0, rel=1e-3)
        assert len(get_window(name, 16)) == 16


def test_static_removal_kills_zero_doppler(cfg):
    frame = simulate_frame(
        cfg, [Target(8.0, 0.0, 0.0, 10.0), Target(15.0, 2.0, 0.0, 10.0)], noise_std=0.0
    )
    rc = remove_static(range_fft(frame, "hann"), axis=1)
    p = power_map(doppler_fft(rc, "hann"))
    r = range_axis(cfg)
    static_bin = np.argmin(np.abs(r - 8.0))
    moving_bin = np.argmin(np.abs(r - 15.0))
    assert p[static_bin].max() < 1e-6 * p[moving_bin].max()


def test_virtual_array_order():
    x = np.zeros((1, 4, 2))
    x[0, :, 0] = [0, 1, 2, 3]  # TX1 with RX1..RX4
    x[0, :, 1] = [4, 5, 6, 7]  # TX2 with RX1..RX4
    assert virtual_array(x)[0].tolist() == list(range(8))


@pytest.mark.parametrize("az", [-40.0, -12.0, 0.0, 20.0, 45.0])
def test_angle_sign_and_value(cfg, az):
    frame = simulate_frame(cfg, [Target(12.0, 0.0, az, 0.0)], noise_std=0.0)
    rdv = virtual_array(doppler_fft(range_fft(frame, "hann"), "hann"))
    p = (np.abs(rdv) ** 2).sum(-1)
    ri, di = np.unravel_index(np.argmax(p), p.shape)
    spec = np.abs(angle_fft(rdv[ri, di], n_fft=1024)) ** 2
    est = angle_axis_deg(1024)[np.argmax(spec)]
    assert est == pytest.approx(az, abs=0.5)


def test_pipeline_finds_simulated_targets(cfg):
    targets = [
        Target(6.0, -2.0, -25.0, -10.0),
        Target(14.0, 1.5, 10.0, -10.0),
        Target(22.0, 4.0, 30.0, -10.0),
    ]
    frame = simulate_frame(cfg, targets, rng=np.random.default_rng(1), tdm_motion=False)
    s = Settings(
        range_window="hann", doppler_window="hann", angle_nfft=64, interpolate=True, pfa=1e-6
    )
    pts = process_frame(frame, cfg, s).points
    for t in targets:
        r_mid = t.range_m + t.speed_mps * cfg.active_time_s / 2  # the target moves during the frame
        d = np.hypot(pts["range_m"] - r_mid, pts["speed_mps"] - t.speed_mps)
        best = pts[np.argmin(d)]
        assert abs(best["range_m"] - r_mid) < 0.05
        assert abs(best["speed_mps"] - t.speed_mps) < 0.02
        assert abs(best["azimuth_deg"] - t.azimuth_deg) < 1.5


def test_tdm_correction_removes_angle_bias(cfg):
    tgt = Target(10.0, 6.0, 0.0, 0.0)
    frame = simulate_frame(cfg, [tgt], noise_std=0.0, tdm_motion=True)
    base = Settings(range_window="hann", doppler_window="hann", angle_nfft=256, interpolate=True)
    off = process_frame(frame, cfg, base).points
    on = process_frame(frame, cfg, Settings(**{**base.__dict__, "tdm_correction": True})).points
    az_off = off["azimuth_deg"][np.argmax(off["snr_db"])]
    az_on = on["azimuth_deg"][np.argmax(on["snr_db"])]
    assert abs(az_on) < 0.5
    assert abs(az_off) > 3.0
