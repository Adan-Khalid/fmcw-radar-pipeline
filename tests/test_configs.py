"""The config files load and hold the values published in the dataset's config.py."""

import yaml


def test_radar_config_values_are_numbers(radar_yaml):
    # PyYAML reads 77.0e9 as text; write exponents with a sign (77.0e+9).
    for section in ("carrier", "chirp", "frame", "antennas", "physics"):
        for key, value in radar_yaml[section].items():
            assert isinstance(value, (int, float)), f"{section}.{key} is {value!r}"


def test_radar_config_matches_dataset(radar_yaml):
    assert radar_yaml["carrier"]["start_frequency_hz"] == 77.0e9
    assert radar_yaml["carrier"]["bandwidth_hz"] == 0.67e9
    assert radar_yaml["carrier"]["slope_hz_per_s"] == 21.0e12
    assert radar_yaml["chirp"]["duration_s"] == 60.0e-6
    assert radar_yaml["chirp"]["adc_samples"] == 128
    assert radar_yaml["chirp"]["sample_rate_hz"] == 4.0e6
    assert radar_yaml["frame"]["loops"] == 255


def test_frame_shape_matches_settings(radar_yaml):
    samples, loops, n_rx, n_tx = radar_yaml["frame_shape"]
    assert samples == radar_yaml["chirp"]["adc_samples"]
    assert loops == radar_yaml["frame"]["loops"]
    assert n_rx == radar_yaml["antennas"]["n_rx"]
    assert n_tx == radar_yaml["antennas"]["n_tx"]


def test_paths_config_loads(repo_root):
    with open(repo_root / "configs" / "paths.yaml", encoding="utf-8") as f:
        paths = yaml.safe_load(f)
    assert {"data_root", "subfolders", "reports"} <= set(paths)
