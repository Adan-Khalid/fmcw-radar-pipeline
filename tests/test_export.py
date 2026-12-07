"""The MATLAB export holds what the MATLAB cross-check reads, in MATLAB-friendly types."""

import importlib.util

import numpy as np
import scipy.io

from fmcwpipe.config import REPO_ROOT, load_config
from fmcwpipe.io import LABEL_DTYPE
from fmcwpipe.pipeline import Settings
from fmcwpipe.simulate import Target, simulate_frame

_spec = importlib.util.spec_from_file_location(
    "export_for_matlab", REPO_ROOT / "scripts" / "export_for_matlab.py"
)
export = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(export)


def test_settings_struct_types():
    d = export.settings_struct(Settings(range_nfft=None, angle_nfft=64, guard=(2, 2)))
    assert d["range_nfft"].size == 0
    assert isinstance(d["angle_nfft"], float) and d["angle_nfft"] == 64.0
    assert d["guard"].dtype == np.float64 and d["guard"].tolist() == [2.0, 2.0]
    assert d["interpolate"] is False and d["cfar"] == "ca"


def test_export_round_trip(tmp_path):
    cfg = load_config()
    frame = simulate_frame(cfg, [Target(10.0, 1.0, 15.0, -10.0)], rng=np.random.default_rng(0))
    labels = np.array([(1, 0, 2.6, 9.6, 0.7, 0.7)], dtype=LABEL_DTYPE)
    s = Settings(range_window="hann", doppler_window="hann", angle_nfft=64, interpolate=True)
    data = export.build_export(frame, cfg, s, 7, labels, "2019_01_01_test")
    out = tmp_path / "x.mat"
    scipy.io.savemat(out, data, oned_as="column")
    back = scipy.io.loadmat(out, squeeze_me=False, struct_as_record=False)
    assert back["adcData"].shape == (128, 255, 4, 2)
    assert back["adcData"].dtype == np.complex64
    assert back["python_power"].shape == (128, 255)
    pts = back["python_points"][0, 0]
    n = len(data["python_points"]["range_m"])
    assert n > 0 and pts.range_m.shape == (n, 1) and pts.range_bin.shape == (n, 1)
    assert back["labels"].shape == (1, 6)
    assert back["settings"][0, 0].angle_nfft[0, 0] == 64.0
