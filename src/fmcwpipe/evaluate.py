"""Compare point clouds with labelled object positions.

A labelled object counts as detected when at least one point lies within a gate
(metres, by class) of its labelled centre. For detected objects:
  range and azimuth: power-weighted mean of the points in the gate;
  speed: the strongest point in the gate, among its moving points (|v| >= 0.3 m/s) when
  the object itself moves radially. Speeds near +-v_max wrap, so they are not averaged.
The object is speed-matched when that speed is within 0.5 m/s of the labelled radial
speed. Using the strongest point, not any point, keeps weak sidelobe points (which can
have any speed) from producing a match by chance.
Reference speeds come from a straight-line fit to the labelled positions over
+-5 frames (0.33 s).
The strongest point's azimuth is also kept (azimuth_strongest_deg), for checks that should
not mix in static points lying inside a moving object's gate.
Choices and their reasons: docs/DECISIONS.md D7.
"""

from __future__ import annotations

from collections import defaultdict

import numpy as np

from .io import CLASS_NAMES

GATE_M = {0: 1.5, 80: 1.5, 1: 1.5, 2: 2.5, 3: 2.0, 5: 4.0, 7: 4.0}
MAIN_CLASSES = {0: "pedestrian", 80: "cyclist", 2: "car"}
SPEED_TOLERANCE_MPS = 0.5
MOVING_POINT_MPS = 0.3


def label_range_azimuth(labels: np.ndarray):
    r = np.hypot(labels["px"], labels["py"])
    az = np.degrees(np.arctan2(labels["px"], labels["py"]))
    return r, az


def label_speeds(
    labels_by_frame: dict[int, np.ndarray],
    frame_period_s: float,
    half_window: int = 5,
    max_ground_speed: float = 20.0,
) -> dict:
    """{(frame, uid): (radial speed, ground speed)} from labelled positions.

    Straight-line fit of range, px and py against time over the frames k - half_window
    to k + half_window where the ID appears (at least 2 * half_window of the
    2 * half_window + 1 frames). A fit smooths the camera's depth noise far better than
    a two-point difference. Skipped when the ID is doubled in a frame, or when the
    fitted ground speed is above max_ground_speed (a label jump, not motion).
    """
    pos = defaultdict(dict)
    for k, lab in labels_by_frame.items():
        uids, counts = np.unique(lab["uid"], return_counts=True)
        doubled = set(uids[counts > 1].tolist())
        for row in lab:
            if int(row["uid"]) not in doubled:
                pos[int(row["uid"])][k] = (float(row["px"]), float(row["py"]))
    out = {}
    need = 2 * half_window
    for uid, track in pos.items():
        for k in track:
            ks = [j for j in range(k - half_window, k + half_window + 1) if j in track]
            if len(ks) < need:
                continue
            t = (np.array(ks) - k) * frame_period_s
            xy = np.array([track[j] for j in ks])
            r = np.hypot(xy[:, 0], xy[:, 1])
            vx, vy, vr = (np.polyfit(t, y, 1)[0] for y in (xy[:, 0], xy[:, 1], r))
            ground = float(np.hypot(vx, vy))
            if ground > max_ground_speed:
                continue
            out[(k, uid)] = (float(vr), ground)
    return out


def point_precision(
    points: np.ndarray,
    labels_by_frame: dict[int, np.ndarray],
    frames,
    max_range_m: float,
    min_speed_mps: float = 0.3,
    max_abs_azimuth_deg: float = 50.0,
    min_range_m: float = 1.0,
    gates: dict = GATE_M,
) -> tuple[int, int]:
    """(moving points in the scored area, how many of them lie on a labelled object).

    Moving points (|speed| >= min_speed_mps) away from every labelled object are mostly
    false alarms (sidelobes, ghosts, multipath), since moving things in this scene are
    road users. Unlabelled road users exist, so this is a lower bound on precision.
    """
    by_frame = defaultdict(list)
    for idx, k in enumerate(points["frame"]):
        by_frame[int(k)].append(idx)
    total = explained = 0
    for k in frames:
        pts = points[by_frame.get(int(k), [])]
        if len(pts) == 0:
            continue
        sel = (
            (np.abs(pts["speed_mps"]) >= min_speed_mps)
            & (pts["range_m"] >= min_range_m)
            & (pts["range_m"] <= max_range_m - 1.0)
            & (np.abs(pts["azimuth_deg"]) <= max_abs_azimuth_deg)
        )
        pts = pts[sel]
        total += len(pts)
        labels = labels_by_frame.get(int(k))
        if labels is None or len(labels) == 0 or len(pts) == 0:
            continue
        near = np.zeros(len(pts), dtype=bool)
        for lab in labels:
            gate = gates.get(int(lab["cls"]), 2.0)
            near |= np.hypot(pts["x_m"] - lab["px"], pts["y_m"] - lab["py"]) <= gate
        explained += int(near.sum())
    return total, explained


def wrap_speed(dv: np.ndarray, v_max: float) -> np.ndarray:
    """Speed difference folded into [-v_max, v_max): the Doppler FFT cannot tell them apart."""
    return (np.asarray(dv) + v_max) % (2 * v_max) - v_max


def match_frame(
    points: np.ndarray,
    labels: np.ndarray,
    gates: dict = GATE_M,
    radial: np.ndarray | None = None,
    v_max: float = np.inf,
    speed_tolerance: float = SPEED_TOLERANCE_MPS,
) -> list[dict]:
    """One row per labelled object of a frame.

    radial: labelled radial speed per object (NaN if unknown). When given, the row also
    says whether the object's speed (see the module notes) matches it within
    speed_tolerance, after folding by 2 v_max: the stricter test that the points really
    are that object.
    """
    rows = []
    radial = np.full(len(labels), np.nan) if radial is None else np.asarray(radial, float)
    r_lab, az_lab = label_range_azimuth(labels)
    w_all = 10 ** (points["snr_db"].astype(np.float64) / 10) if len(points) else np.zeros(0)
    for i, lab in enumerate(labels):
        cls = int(lab["cls"])
        gate = gates.get(cls, 2.0)
        row = {
            "uid": int(lab["uid"]),
            "cls": cls,
            "class": CLASS_NAMES.get(cls, str(cls)),
            "label_range_m": float(r_lab[i]),
            "label_azimuth_deg": float(az_lab[i]),
            "detected": False,
            "n_points": 0,
            "range_m": np.nan,
            "azimuth_deg": np.nan,
            "speed_mps": np.nan,
            "azimuth_strongest_deg": np.nan,
            "snr_db": np.nan,
            "speed_matched": False,
        }
        if len(points):
            d = np.hypot(points["x_m"] - lab["px"], points["y_m"] - lab["py"])
            sel = d <= gate
            if sel.any():
                w = w_all[sel]
                v, snr = points["speed_mps"][sel], points["snr_db"][sel]
                moving = np.abs(v) >= MOVING_POINT_MPS
                if np.isfinite(radial[i]) and abs(radial[i]) >= MOVING_POINT_MPS and moving.any():
                    cand = np.nonzero(moving)[0]
                else:
                    cand = np.arange(len(v))
                best = cand[np.argmax(snr[cand])]
                row.update(
                    detected=True,
                    n_points=int(sel.sum()),
                    range_m=float(np.sum(w * points["range_m"][sel]) / w.sum()),
                    azimuth_deg=float(np.sum(w * points["azimuth_deg"][sel]) / w.sum()),
                    speed_mps=float(v[best]),
                    azimuth_strongest_deg=float(points["azimuth_deg"][sel][best]),
                    snr_db=float(snr[best]),
                )
                if np.isfinite(radial[i]):
                    dv = wrap_speed(v[best] - radial[i], v_max)
                    row["speed_matched"] = bool(abs(dv) <= speed_tolerance)
        rows.append(row)
    return rows


def evaluate_sequence(
    points: np.ndarray,
    labels_by_frame: dict[int, np.ndarray],
    frame_period_s: float,
    v_max: float,
    max_range_m: float,
    max_abs_azimuth_deg: float = 50.0,
    min_range_m: float = 1.0,
    moving_threshold_mps: float = 0.5,
    frames=None,
) -> list[dict]:
    """Rows for every labelled object inside the evaluated area, in every processed frame.

    labels_by_frame should hold every frame of the sequence (the reference speeds need
    the neighbours); `frames` limits which frames are scored (default: all of them).

    Evaluated area: min_range_m to max_range_m - 1 m in range and within
    +-max_abs_azimuth_deg (the antenna's 6 dB beamwidth is about +-50 degrees).
    """
    speeds = label_speeds(labels_by_frame, frame_period_s)
    by_frame = defaultdict(list)
    for idx, k in enumerate(points["frame"]):
        by_frame[int(k)].append(idx)
    rows = []
    for k in sorted(labels_by_frame) if frames is None else frames:
        labels = labels_by_frame.get(k)
        if labels is None or len(labels) == 0:
            continue
        pts = points[by_frame.get(k, [])]
        radial = [speeds.get((k, int(u)), (np.nan, np.nan))[0] for u in labels["uid"]]
        for row in match_frame(pts, labels, radial=radial, v_max=v_max):
            if not (min_range_m <= row["label_range_m"] <= max_range_m - 1.0):
                continue
            if abs(row["label_azimuth_deg"]) > max_abs_azimuth_deg:
                continue
            radial, ground = speeds.get((k, row["uid"]), (np.nan, np.nan))
            row.update(
                frame=k,
                label_radial_speed_mps=radial,
                label_ground_speed_mps=ground,
                moving=bool(ground >= moving_threshold_mps) if np.isfinite(ground) else False,
                motion=(
                    "unknown"
                    if not np.isfinite(ground)
                    else ("moving" if ground >= moving_threshold_mps else "static")
                ),
                speed_known=bool(np.isfinite(radial)),
            )
            row["range_error_m"] = row["range_m"] - row["label_range_m"]
            row["azimuth_error_deg"] = row["azimuth_deg"] - row["label_azimuth_deg"]
            row["azimuth_strongest_error_deg"] = (
                row["azimuth_strongest_deg"] - row["label_azimuth_deg"]
            )
            if row["detected"] and row["speed_known"]:
                row["speed_error_mps"] = float(wrap_speed(row["speed_mps"] - radial, v_max))
            else:
                row["speed_error_mps"] = np.nan
            row["beyond_v_max"] = bool(abs(radial) > v_max) if np.isfinite(radial) else False
            rows.append(row)
    return rows


def summarise(rows: list[dict], group_keys=("class", "motion")) -> list[dict]:
    """Detection rate and median absolute errors per group (main classes only).

    motion is "moving" (fitted ground speed at least 0.5 m/s), "static" (below) or
    "unknown" (the label track is too short or too broken for a speed fit).
    """
    groups = defaultdict(list)
    for r in rows:
        if r["cls"] not in MAIN_CLASSES:
            continue
        groups[tuple(r[k] for k in group_keys)].append(r)
        groups[("all",) + tuple(r[k] for k in group_keys[1:])].append(r)
    out = []
    for key, rs in sorted(groups.items(), key=lambda kv: str(kv[0])):
        det = [r for r in rs if r["detected"]]
        spd = [r for r in det if r["moving"] and r["speed_known"] and not r["beyond_v_max"]]
        known = [r for r in rs if r["speed_known"]]
        out.append(
            {
                **dict(zip(group_keys, key, strict=True)),
                "objects": len(rs),
                "detected": len(det),
                "detection_rate": len(det) / len(rs) if rs else np.nan,
                "speed_known_objects": len(known),
                "speed_matched_rate": (
                    sum(r["speed_matched"] for r in known) / len(known) if known else np.nan
                ),
                "median_abs_range_error_m": _med_abs([r["range_error_m"] for r in det]),
                "median_abs_azimuth_error_deg": _med_abs([r["azimuth_error_deg"] for r in det]),
                "speed_objects": len(spd),
                "median_abs_speed_error_mps": _med_abs([r["speed_error_mps"] for r in spd]),
            }
        )
    return out


def _med_abs(values) -> float:
    v = np.abs(np.asarray(values, dtype=np.float64))
    v = v[np.isfinite(v)]
    return float(np.median(v)) if len(v) else np.nan
