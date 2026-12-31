"""The scoring rules, the shipped settings and the angle checks, on small made-up inputs."""

import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from fmcwpipe.cfar import local_maxima, os_cfar_2d
from fmcwpipe.config import load_config
from fmcwpipe.evaluate import point_precision
from fmcwpipe.interference import load_interference_config
from fmcwpipe.io import LABEL_DTYPE
from fmcwpipe.mitigation import detect_chip, repair_ar
from fmcwpipe.pipeline import process_frame
from fmcwpipe.pointcloud import POINT_DTYPE, parabolic_offset
from fmcwpipe.reporting import SPLITS, named_settings, read_csv, write_csv
from fmcwpipe.simulate import Target, simulate_frame

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))

import angle_reference_check  # noqa: E402
import compare_settings  # noqa: E402
import found_controls  # noqa: E402
import receiver_phase_check  # noqa: E402
import run_interference  # noqa: E402


@pytest.fixture(scope="module")
def cfg():
    return load_config()


def _labels(rows):
    return np.array(rows, dtype=LABEL_DTYPE)


def _points(rows):
    """Points from (frame, x, y, speed) rows."""
    p = np.zeros(len(rows), dtype=POINT_DTYPE)
    for i, (k, x, y, v) in enumerate(rows):
        p[i] = (k, np.hypot(x, y), np.degrees(np.arctan2(x, y)), v, x, y, 20.0, 0, 0)
    return p


# Settings ------------------------------------------------------------------


def test_final_settings_are_the_ones_the_docs_describe():
    s = named_settings("final")
    assert (s.range_window, s.doppler_window, s.angle_window) == ("hann", "hann", "rect")
    assert (s.angle_nfft, s.interpolate, s.coupling_correction) == (64, True, True)
    assert (s.cfar, s.pfa, s.os_rank_fraction) == ("os", 1e-4, 0.75)
    assert s.tdm_correction and not s.remove_static


def test_label_scoring_chain_differs_from_final_only_in_the_tdm_correction():
    a, b = dict(named_settings("final").__dict__), dict(named_settings("final_no_tdm").__dict__)
    assert {k for k in a if a[k] != b[k]} == {"name", "tdm_correction"}


def test_split_keeps_tuning_and_test_days_apart():
    assert SPLITS["tuning"] == ("2019-04-09", "2019-04-30")
    assert SPLITS["test"] == ("2019-05-09", "2019-05-29")


def test_interference_settings_are_the_ones_chosen_on_the_tuning_days(repo_root):
    icfg = load_interference_config()
    assert icfg["strong_mask_db"] == 10.0
    rows = read_csv(repo_root / "reports" / "interference" / "tuning" / "choices.csv")
    best = {r["run"] for r in rows if r["rank"] == "1"}
    for det in ("chip", "residual"):
        for rep in run_interference.REPAIRS:
            c = icfg["detectors"][det][rep]
            assert f"{det}_k{c['k']:g}_w{c['widen']}+{rep}" in best


# Point cloud ---------------------------------------------------------------


def test_parabola_offset_is_exact_on_a_parabola():
    y = [-((x - 0.3) ** 2) for x in (-1.0, 0.0, 1.0)]
    assert parabolic_offset(*(np.array([v]) for v in y))[0] == pytest.approx(0.3)


@pytest.mark.parametrize("speed", [-7.5, 7.5])
def test_coupling_correction_moves_the_range_the_right_way(cfg, speed):
    tgt = Target(15.0, speed, 0.0, 0.0)
    pts = process_frame(simulate_frame(cfg, [tgt], noise_std=0.0), cfg, named_settings("final"))
    p = pts.points[np.argmax(pts.points["snr_db"])]
    # uncorrected, the range is off by about 28 mm at this speed
    assert p["range_m"] == pytest.approx(15.0 + speed * cfg.active_time_s / 2, abs=0.01)


def test_os_threshold_is_the_same_with_and_without_candidates():
    power = np.random.default_rng(5).gamma(8, 1.0, size=(64, 64)).astype(np.float32)
    cand = local_maxima(power)
    _, full, noise = os_cfar_2d(power, (2, 2), (8, 4), 1e-3, 8)
    _, fast, fast_noise = os_cfar_2d(power, (2, 2), (8, 4), 1e-3, 8, 0.75, cand)
    assert np.allclose(full[cand], fast[cand]) and np.allclose(noise[cand], fast_noise[cand])


# Scores --------------------------------------------------------------------


def test_stray_points_use_the_gate_and_the_scored_area():
    labels = {0: _labels([(1, 0, 0.0, 10.0, 0.7, 0.7)])}  # a pedestrian: gate 1.5 m
    pts = _points(
        [
            (0, 0.0, 11.0, 1.0),  # on the object
            (0, 0.0, 12.0, 1.0),  # 2 m away: stray
            (0, 0.0, 28.0, 1.0),  # beyond the scored area
            (0, 9.0, 4.0, 1.0),  # outside 50 degrees
            (0, 0.0, 15.0, 0.1),  # not moving
        ]
    )
    assert point_precision(pts, labels, [0], 28.5) == (2, 1)


def test_clean_frame_agreement_uses_a_half_metre_gate(cfg):
    pts = _points([(0, 0.3, 10.0, 0.0), (0, 0.8, 20.0, 0.0)])
    clean = np.array([[0.0, 10.0], [0.0, 20.0]])
    none = np.zeros((0, 2))
    res = SimpleNamespace(points=pts, power=np.ones((4, 4)))
    row = run_interference.score(res, 0, None, none, none, clean, np.ones((4, 4), dtype=bool), cfg)
    assert (row["points_near_clean"], row["clean_points_kept"]) == (1, 1)


def test_interference_summary_counts_agreement_and_stray_points(monkeypatch, tmp_path):
    # one frame in each of two recordings: 8 of 10 points near a clean one, 6 of 12 clean
    # points kept, 9 moving points of which 5 lie on labelled objects
    sums = dict.fromkeys(run_interference.SUM_KEYS, 0)
    sums.update(points=10, points_near_clean=8, clean_points=12, clean_points_kept=6)
    sums.update(moving_points=9, moving_points_on_labels=5, moving_objects=2)
    common = {"frame": 0, "inr_db": 20, "count_setting": "1-3", "filter": "", "noise_power": 1.0}
    rows = [
        {"sequence": seq, "run": run, "floor_db": floor, **common, **sums}
        for seq in ("a", "b")
        for run, floor in (("clean", 10.0), ("none", 13.0))
    ]
    write_csv(tmp_path / "cache" / "rows.csv", rows)
    monkeypatch.setattr(run_interference, "cache_dir", lambda *a: tmp_path / "cache")
    monkeypatch.setattr(run_interference, "REPORTS", tmp_path)
    run_interference.summarise("test", 9)
    out = read_csv(tmp_path / "interference" / "test" / "summary.csv")
    none = next(r for r in out if r["run"] == "none")
    f1 = 2 * 0.8 * 0.5 / 1.3
    assert float(none["clean_point_f1"]) == pytest.approx(f1, rel=1e-4)
    assert float(none["clean_point_f1_ci_low"]) == pytest.approx(f1, rel=1e-4)
    assert float(none["stray_moving_points_per_frame"]) == pytest.approx(4.0)
    assert float(none["stray_ci_high"]) == pytest.approx(4.0)
    assert float(none["noise_floor_rise_db"]) == pytest.approx(3.0)


def _run_found_controls(monkeypatch, tmp_path, labels, chains):
    """Run found_controls.main() on made-up points of one recording per entry of `chains`."""
    for name, points in chains.items():
        timings = np.column_stack([sorted(labels), np.zeros(len(labels))])
        np.savez(tmp_path / f"{name}.npz", points=points, timings=timings)
    monkeypatch.setattr(found_controls, "split_sequences", lambda split: ["one"])
    monkeypatch.setattr(found_controls, "cache_file", lambda n, step, seq: tmp_path / f"{n}.npz")
    monkeypatch.setattr(found_controls, "load_all_labels", lambda seq: labels)
    monkeypatch.setattr(found_controls, "REPORTS", tmp_path)
    monkeypatch.setattr(sys, "argv", ["found_controls.py", "--settings", *chains])
    found_controls.main()
    return tmp_path / "real" / "test"


def test_found_rates_count_moving_objects_and_chance_stays_in_the_scored_area(
    monkeypatch, tmp_path
):
    period = load_config().frame_period_s
    # a walker at 0.8 m/s, another at 0.3 m/s (too slow to count as moving)
    labels = {
        k: _labels(
            [
                (1, 0, 0.0, 10.0 + 0.8 * period * k, 0.7, 0.7),
                (2, 0, 3.0, 15.0 + 0.3 * period * k, 0.7, 0.7),
            ]
        )
        for k in range(200)
    }
    ring = [
        (k, s * r * np.sin(a), r * np.cos(a), 0.0)
        for k, r in enumerate(10.0 + 0.8 * period * np.arange(200))
        for s in (-1, 1)
        for a in np.radians(np.arange(55, 91, 1.0))
    ]
    walker = [(k, 0.0, 10.0 + 0.8 * period * k, 0.8) for k in range(200)]
    pole = [(k, 0.0, 10.0 + 0.8 * period * k, 0.0) for k in range(200)]
    out = _run_found_controls(
        monkeypatch,
        tmp_path,
        labels,
        {"pole": _points(sorted(pole + ring)), "walker": _points(sorted(walker + ring))},
    )
    rows = {
        (r["settings"], r["labels_at"]): r
        for r in read_csv(out / "found_controls.csv")
        if r["class"] == "all"
    }
    n = int(rows[("walker", "true")]["moving_objects"])
    assert 150 < n <= 200  # the 0.8 m/s walker only, where the speed fit has enough frames
    assert float(rows[("walker", "true")]["found_within_0.5_m"]) == 1.0
    assert float(rows[("walker", "true")]["moving_point_within_0.5_m"]) == 1.0
    assert float(rows[("pole", "true")]["found_within_0.5_m"]) == 1.0
    assert float(rows[("pole", "true")]["moving_point_within_0.5_m"]) == 0.0
    # the ring sits at the walker's range but outside +-50 degrees, so chance can only meet
    # the walker itself
    assert float(rows[("walker", "random")]["found_within_0.5_m"]) < 0.12


def test_paired_gain_weights_recordings_by_their_objects():
    def rec(name, seq, n, found):
        return {
            "settings": name,
            "sequence": seq,
            "moving_objects": n,
            "found_within_0.5_m": found,
            "found_within_1_m": found,
        }

    per_seq = [
        rec("old", "a", 100, 0.5),
        rec("old", "b", 300, 0.6),
        rec("new", "a", 100, 0.7),
        rec("new", "b", 300, 0.6),
    ]
    (row,) = found_controls.paired_gains(per_seq)
    assert (row["settings"], row["against"]) == ("new", "old")
    assert row["gain_within_0.5_m"] == pytest.approx(0.05)
    assert row["recordings_better_0.5_m"] == 1
    assert row["gain_within_0.5_m_ci_low"] >= 0.0
    # by hand: shares 1/4 and 3/4, gains 0.2 and 0, mean 0.05, t(0.975, 1) = 12.706
    half = 12.706 * np.sqrt(2.0 * ((0.25 * 0.15) ** 2 + (0.75 * 0.05) ** 2))
    assert row["gain_within_0.5_m_t_high"] == pytest.approx(0.05 + half, rel=1e-4)
    assert row["gain_within_0.5_m_t_low"] == pytest.approx(0.05 - half, rel=1e-4)


def test_found_rate_interval_resamples_all_recordings_at_95_percent():
    # 20 recordings of equal size, one of them all found, the others not: the number of
    # times that one is drawn is binomial(20, 1/20), whose 97.5 % point is 3
    seqs = [f"r{i:02d}" for i in range(20)]
    totals = dict.fromkeys(seqs, 10)
    hits = {(s, "true", g): 0 for s in seqs for g in found_controls.GATES_M}
    for g in found_controls.GATES_M:
        hits[("r07", "true", g)] = 10
    out = found_controls.bootstrap(hits, totals, "true")
    assert out["found_within_0.5_m_ci_low"] == 0.0
    assert out["found_within_0.5_m_ci_high"] == pytest.approx(3 / 20)


def test_angle_drift_interval_is_95_percent_over_recordings():
    # 40 recordings whose slopes are spread evenly over 0 to 1: the mean slope is 0.5 with a
    # standard error of 0.289 / sqrt(40) = 0.0456
    x = np.tile([-3.0, 3.0], 10)
    groups = [(x, s * x) for s in np.linspace(0, 1, 40)]
    slope, lo, hi, kept, used, at_zero = angle_reference_check.slope_with_interval(groups)
    assert (kept, used) == (40 * 20, 40)
    assert slope == pytest.approx(0.5, abs=0.01)
    assert at_zero == pytest.approx(0.0, abs=1e-6)
    assert (hi - lo) / 2 == pytest.approx(1.96 * 0.0456, rel=0.1)


def test_chance_positions_cover_the_whole_scored_area(monkeypatch, tmp_path):
    period = load_config().frame_period_s
    r = 10.0 + 0.8 * period * np.arange(300)
    labels = {k: _labels([(1, 0, 0.0, r[k], 0.7, 0.7)]) for k in range(300)}
    # points at the walker's range from 25 to 49 degrees on both sides: a random angle within
    # +-50 degrees meets them about half of the time
    pts = [
        (k, s * r[k] * np.sin(a), r[k] * np.cos(a), 0.0)
        for k in range(300)
        for s in (-1, 1)
        for a in np.radians(np.arange(25, 49.5, 1.0))
    ]
    out = _run_found_controls(monkeypatch, tmp_path, labels, {"arc": _points(pts)})
    rows = read_csv(out / "found_controls.csv")
    row = next(q for q in rows if q["class"] == "all" and q["labels_at"] == "random")
    assert 0.45 < float(row["found_within_0.5_m"]) < 0.65
    assert int(row["label_tracks"]) == 1


def test_common_objects_are_those_every_chain_found(monkeypatch, tmp_path):
    def row(uid, detected, az):
        return {
            "sequence": "s",
            "frame": 0,
            "uid": uid,
            "cls": 0,
            "motion": "moving",
            "detected": detected,
            "azimuth_error_deg": az,
            "range_error_m": 0.1,
            "label_radial_speed_mps": 1.0,
            "azimuth_strongest_error_deg": az,
            "snr_db": 20.0,
        }

    folder = tmp_path / "eval" / "tuning"
    write_csv(folder / "a_rows.csv", [row(1, True, 1.0), row(2, True, 9.0)])
    write_csv(folder / "b_rows.csv", [row(1, True, 3.0), row(2, False, 0.0)])
    monkeypatch.setattr(compare_settings, "CACHE", tmp_path)
    rows = [{"settings": "a"}, {"settings": "b"}]
    compare_settings.add_common_subset("tuning", rows)
    assert [r["common_moving_objects"] for r in rows] == [1, 1]
    assert rows[0]["common_median_abs_azimuth_error_deg"] == pytest.approx(1.0)


# Interference repair and detection -----------------------------------------


def test_ar_blend_trusts_the_nearer_side(cfg):
    n = np.arange(cfg.adc_samples)
    left, right = np.exp(1j * 0.3 * n), 3.0 * np.exp(-1j * 0.9 * n)
    x = np.where(n < 65, left, right)
    frame = (x[:, None, None, None] * np.ones(cfg.frame_shape)).astype(np.complex64)
    mask = np.zeros(cfg.frame_shape, bool)
    mask[60:70] = True
    out = repair_ar(frame, mask, order=8, context=32)[:, 0, 0, 0]
    assert abs(out[60] - left[60]) < 0.5 and abs(out[69] - right[69]) < 0.5


def test_chip_detector_flags_a_jump_without_a_level_change(cfg):
    frame = np.ones(cfg.frame_shape, dtype=np.complex64)
    frame[50] = -1.0  # same magnitude, opposite sign: only the difference shows it
    m = detect_chip(frame, 2.0, 0)
    assert m[50].all() and not m[:50].any() and not m[53:].any()


# Angle reference -----------------------------------------------------------


def test_one_transmitter_angle_is_free_of_the_motion_phase(cfg):
    frame = simulate_frame(
        cfg, [Target(12.0, 5.0, 10.0, 0.0)], rng=np.random.default_rng(3), tdm_motion=True
    )
    m = angle_reference_check.measure(frame, cfg, named_settings("final"))
    m = m[np.argmin(np.abs(m[:, 2] - 5.0))]
    assert m[7] == pytest.approx(10.0, abs=0.5)  # one transmitter at a time
    assert m[6] == pytest.approx(10.0, abs=0.3)  # 8 antennas, corrected
    assert abs(m[5] - 10.0) > 3.0  # 8 antennas, not corrected
    assert m[1] == pytest.approx(m[0], abs=0.1)  # jump between the halves = pi f


def test_a_tx2_offset_looks_like_receiver_mismatch_if_labels_share_the_array_angle():
    rx, tx2 = receiver_phase_check.shared_angle_model(-0.63, 4)
    assert rx == pytest.approx(-0.35, abs=0.03)
    assert tx2 == pytest.approx(-0.16, abs=0.03)
    assert abs(tx2) <= 0.63 / 3  # so criterion C3 passes although TX2 holds the whole step
