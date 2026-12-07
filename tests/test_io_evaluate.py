"""Label reading and the comparison with labelled positions, on small made-up files."""

import numpy as np
import pytest

from fmcwpipe.evaluate import evaluate_sequence, label_speeds, match_frame, summarise, wrap_speed
from fmcwpipe.io import LABEL_DTYPE, load_labels, sequence_day
from fmcwpipe.pointcloud import POINT_DTYPE


def test_load_labels_handles_decimals_and_empty(tmp_path):
    f = tmp_path / "0000000003.csv"
    f.write_text("12.00,2,1.5,10.0,1.8,4.5\n3,0,-2.0,5.0,0.7,0.7\n")
    lab = load_labels(f)
    assert lab["uid"].tolist() == [12, 3]
    assert lab["cls"].tolist() == [2, 0]
    empty = tmp_path / "0000000004.csv"
    empty.write_text("")
    assert len(load_labels(empty)) == 0
    assert len(load_labels(tmp_path / "missing.csv")) == 0


def test_sequence_day():
    assert sequence_day("2019_04_30_mlms000") == "2019-04-30"


def _labels(rows):
    return np.array(rows, dtype=LABEL_DTYPE)


def _points(rows, frame=0):
    p = np.zeros(len(rows), dtype=POINT_DTYPE)
    for i, (x, y, v, snr) in enumerate(rows):
        p[i] = (frame, np.hypot(x, y), np.degrees(np.arctan2(x, y)), v, x, y, snr, 0, 0)
    return p


def test_label_speeds_radial_and_jump_rejection():
    period = 1 / 30
    frames = {k: _labels([(1, 0, 0.0, 5.0 + 0.1 * k, 0.7, 0.7)]) for k in range(10)}
    sp = label_speeds(frames, period)
    radial, ground = sp[(5, 1)]
    assert radial == pytest.approx(3.0, rel=1e-3)  # 0.1 m per frame at 30 frames per second
    frames[8] = _labels([(1, 0, 0.0, 50.0, 0.7, 0.7)])  # a label jump
    assert (5, 1) not in label_speeds(frames, period)


def test_match_frame_gate_and_weighting():
    labels = _labels([(1, 0, 0.0, 10.0, 0.7, 0.7), (2, 2, 5.0, 15.0, 1.8, 4.5)])
    pts = _points([(0.2, 10.1, 1.0, 20.0), (0.0, 9.9, 1.2, 10.0), (-8.0, 3.0, 0.0, 15.0)])
    rows = match_frame(pts, labels)
    assert rows[0]["detected"] and rows[0]["n_points"] == 2
    assert rows[0]["speed_mps"] == pytest.approx(1.0)  # strongest point
    assert not rows[1]["detected"]


def test_wrap_speed():
    assert wrap_speed(15.0, 8.0) == pytest.approx(-1.0)
    assert wrap_speed(-3.0, 8.0) == pytest.approx(-3.0)


def test_evaluate_and_summarise():
    period = 1 / 30
    frames = {k: _labels([(1, 80, 0.0, 8.0 + 0.1 * k, 0.6, 1.7)]) for k in range(10)}
    pts = np.concatenate([_points([(0.0, 8.0 + 0.1 * k, 3.0, 20.0)], frame=k) for k in range(10)])
    rows = evaluate_sequence(pts, frames, period, v_max=8.0, max_range_m=28.0)
    assert len(rows) == 10 and all(r["detected"] for r in rows)
    summary = {(s["class"], s["motion"]): s for s in summarise(rows)}
    s = summary[("cyclist", "moving")]
    assert s["detection_rate"] == 1.0
    assert s["median_abs_speed_error_mps"] == pytest.approx(0.0, abs=1e-4)


def test_speed_comes_from_strongest_moving_point():
    labels = _labels([(1, 0, 0.0, 10.0, 0.7, 0.7)])
    # A strong static point (parked car edge) and a weaker moving point on the walker.
    pts = _points([(0.3, 10.2, 0.0, 30.0), (0.0, 10.0, 1.1, 12.0), (0.1, 9.8, -3.0, 5.0)])
    row = match_frame(pts, labels, radial=[1.0], v_max=8.0)[0]
    assert row["speed_mps"] == pytest.approx(1.1)
    assert row["speed_matched"]
    # A weak sidelobe point with the right speed does not count if it is not the strongest.
    pts = _points([(0.0, 10.0, 3.0, 20.0), (0.1, 9.9, 1.0, 3.0)])
    assert not match_frame(pts, labels, radial=[1.0], v_max=8.0)[0]["speed_matched"]
