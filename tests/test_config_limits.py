"""Derived limits match the hand calculation in docs/REQUIREMENTS.md."""

import pytest

from fmcwpipe.config import limits_table, load_config


@pytest.fixture(scope="module")
def cfg():
    return load_config()


def test_sampling_and_bandwidth(cfg):
    assert cfg.sampling_time_s == pytest.approx(32e-6)
    assert cfg.sampled_bandwidth_hz == pytest.approx(672e6)
    assert cfg.chirp_repetition_s == pytest.approx(120e-6)


def test_range_limits(cfg):
    assert cfg.range_resolution_m == pytest.approx(0.2231, abs=1e-4)
    assert cfg.max_range_m == pytest.approx(28.55, abs=0.01)
    # 128 bins of one resolution cell each cover the whole unambiguous range
    assert cfg.max_range_m == pytest.approx(cfg.adc_samples * cfg.range_resolution_m)
    assert cfg.usable_range_m == pytest.approx(25.70, abs=0.01)


def test_speed_limits(cfg):
    assert cfg.wavelength_m == pytest.approx(3.8765e-3, rel=1e-4)
    assert cfg.max_speed_mps == pytest.approx(8.076, abs=1e-3)
    assert cfg.speed_resolution_mps == pytest.approx(0.06334, abs=1e-5)


def test_angle_and_timing(cfg):
    assert cfg.n_virtual == 8
    assert cfg.angle_resolution_deg == pytest.approx(14.32, abs=0.01)
    assert cfg.max_angle_deg == pytest.approx(90.0)
    assert cfg.duty_cycle == pytest.approx(0.918, abs=1e-3)
    assert cfg.frame_bytes == 1_044_480


def test_limits_table_complete(cfg):
    names = [row["quantity"] for row in limits_table(cfg)]
    assert "Range resolution" in names and "Maximum unambiguous speed" in names
