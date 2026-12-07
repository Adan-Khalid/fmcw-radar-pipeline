"""Check sign and timing conventions on real recordings against the labels.

Four questions, each answered by trying both (or several) options and keeping the
one that matches the labelled positions best:
  1. Range direction: does range bin b mean range b * dR, or is the axis flipped?
  2. Angle sign: is positive azimuth towards +x (label px), or mirrored?
  3. Speed sign: is positive speed moving away from the radar?
  4. Frame offset: does radar frame k belong to label file k, or k + offset?

Uses two tuning-day sequences only. Writes reports/checks/conventions.csv.
Usage: python scripts/check_conventions.py [--settings hann_pad64]
"""

from __future__ import annotations

import argparse

import numpy as np

from fmcwpipe.config import load_config
from fmcwpipe.evaluate import evaluate_sequence
from fmcwpipe.io import frame_number, frame_paths, label_path, load_labels, sequence_dir
from fmcwpipe.pipeline import load_settings, process_sequence
from fmcwpipe.reporting import REPORTS, settings_path, write_csv

SEQUENCES = ("2019_04_30_mlms000", "2019_04_09_pms1000")


def moving_summary(rows):
    mov = [r for r in rows if r["moving"]]
    det = [r for r in mov if r["detected"]]
    spd = [
        r
        for r in det
        if r["speed_known"] and 1.0 < abs(r["label_radial_speed_mps"]) and not r["beyond_v_max"]
    ]
    agree = [np.sign(r["speed_mps"]) == np.sign(r["label_radial_speed_mps"]) for r in spd]
    return {
        "moving_objects": len(mov),
        "detection_rate": len(det) / len(mov) if mov else np.nan,
        "median_abs_range_error_m": float(np.median([abs(r["range_error_m"]) for r in det]))
        if det
        else np.nan,
        "median_abs_azimuth_error_deg": float(np.median([abs(r["azimuth_error_deg"]) for r in det]))
        if det
        else np.nan,
        "speed_sign_agreement": float(np.mean(agree)) if agree else np.nan,
        "speed_objects": len(agree),
    }


def flipped(points, cfg, what):
    p = points.copy()
    if what == "range":
        p["range_m"] = cfg.max_range_m - p["range_m"]
    if what == "angle":
        p["azimuth_deg"] = -p["azimuth_deg"]
    if what == "speed":
        p["speed_mps"] = -p["speed_mps"]
    p["x_m"] = p["range_m"] * np.sin(np.radians(p["azimuth_deg"]))
    p["y_m"] = p["range_m"] * np.cos(np.radians(p["azimuth_deg"]))
    return p


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--settings", default="hann_pad64")
    args = ap.parse_args()
    cfg = load_config()
    s = load_settings(settings_path(args.settings))
    out = []
    for seq in SEQUENCES:
        seq_dir = sequence_dir(seq)
        frames = [frame_number(p) for p in frame_paths(seq_dir)]
        points, _ = process_sequence(seq_dir, cfg, s)
        labels = {k: load_labels(label_path(seq_dir, k)) for k in range(0, max(frames) + 8)}

        def run(pts, offset=0, labels=labels, frames=frames):
            lab = {k: labels.get(k + offset, np.zeros(0, labels[0].dtype)) for k in frames}
            return evaluate_sequence(
                pts, lab, cfg.frame_period_s, cfg.max_speed_mps, cfg.max_range_m
            )

        variants = [("as computed", points, 0)]
        variants += [(f"{w} flipped", flipped(points, cfg, w), 0) for w in ("range", "angle")]
        variants += [(f"label offset {o:+d}", points, o) for o in (-3, -2, -1, 1, 2, 3)]
        for name, pts, off in variants:
            row = {"sequence": seq, "variant": name, **moving_summary(run(pts, off))}
            out.append(row)
            print({k: (round(v, 3) if isinstance(v, float) else v) for k, v in row.items()})
    write_csv(REPORTS / "checks" / "conventions.csv", out)


if __name__ == "__main__":
    main()
