"""Put the scores of several settings side by side.

Reads reports/real/<split>/<settings>/summary.csv and per_sequence.csv and writes
reports/real/<split>/comparison.csv (one row per settings name, in the order given).

Usage: python scripts/compare_settings.py --split tuning --settings baseline win_hann ...
"""

from __future__ import annotations

import argparse
import csv

import numpy as np

from fmcwpipe.evaluate import MAIN_CLASSES
from fmcwpipe.reporting import CACHE, REPORTS, read_csv, write_csv


def _f(x):
    return float(x) if x not in ("", None) else float("nan")


def compare(split: str, names: list[str]) -> list[dict]:
    rows = []
    for name in names:
        d = REPORTS / "real" / split / name
        summary = {(r["class"], r["motion"]): r for r in read_csv(d / "summary.csv")}
        per_seq = read_csv(d / "per_sequence.csv")
        frames = sum(int(r["frames"]) for r in per_seq)
        ppf = sum(_f(r["points_per_frame"]) * int(r["frames"]) for r in per_seq) / frames
        mov = summary[("all", "moving")]
        n_mp = sum(int(r["moving_points"]) for r in per_seq)
        n_ex = sum(int(r["moving_points_on_labels"]) for r in per_seq)
        sta = summary.get(("all", "static"), {})
        unk = summary.get(("all", "unknown"), {})
        row = {
            "settings": name,
            "moving_objects": int(mov["objects"]),
            "moving_detection_rate": _f(mov["detection_rate"]),
            "moving_speed_matched_rate": _f(mov["speed_matched_rate"]),
            "moving_median_abs_range_error_m": _f(mov["median_abs_range_error_m"]),
            "moving_median_abs_azimuth_error_deg": _f(mov["median_abs_azimuth_error_deg"]),
            "moving_median_abs_speed_error_mps": _f(mov["median_abs_speed_error_mps"]),
            "static_objects": int(sta.get("objects", 0) or 0),
            "static_detection_rate": _f(sta.get("detection_rate")),
            "unknown_speed_objects": int(unk.get("objects", 0) or 0),
            "unknown_speed_detection_rate": _f(unk.get("detection_rate")),
            "points_per_frame": ppf,
            "moving_points_per_frame": n_mp / frames,
            "moving_points_off_labels_per_frame": (n_mp - n_ex) / frames,
            "moving_points_on_labels_share": n_ex / n_mp if n_mp else float("nan"),
        }
        for cls in ("pedestrian", "cyclist", "car"):
            r = summary.get((cls, "moving"))
            row[f"{cls}_moving_objects"] = int(r["objects"]) if r else 0
            row[f"{cls}_moving_detection_rate"] = _f(r["detection_rate"]) if r else None
            row[f"{cls}_moving_speed_matched_rate"] = _f(r["speed_matched_rate"]) if r else None
        rows.append(row)
    add_common_subset(split, rows)
    return rows


def add_common_subset(split: str, rows: list[dict]) -> None:
    """Median errors on the moving objects that every compared chain detects.

    Each chain's own medians use the objects it found, so a chain that finds more
    hard objects can look worse; the common subset compares like with like.
    """
    found = {}
    for row in rows:
        path = CACHE / "eval" / split / f"{row['settings']}_rows.csv"
        with open(path, newline="", encoding="utf-8") as fh:
            found[row["settings"]] = {
                (r["sequence"], r["frame"], r["uid"]): r
                for r in csv.DictReader(fh)
                if r["motion"] == "moving"
                and r["detected"] == "True"
                and int(r["cls"]) in MAIN_CLASSES
            }
    common = set.intersection(*(set(v) for v in found.values()))
    for row in rows:
        sel = [found[row["settings"]][k] for k in common]
        row["common_moving_objects"] = len(common)
        for key, col in (
            ("azimuth_error_deg", "common_median_abs_azimuth_error_deg"),
            ("range_error_m", "common_median_abs_range_error_m"),
        ):
            v = np.abs([_f(r[key]) for r in sel])
            row[col] = float(np.median(v)) if len(v) else float("nan")
        # Angle bias against speed: slope of the strongest moving point's angle error
        # against the labelled radial speed (objects inside +-v_max). A motion phase that is
        # present but not corrected, or corrected but not present, shows up as a slope.
        own = list(found[row["settings"]].values())
        v_lab = np.array([_f(r["label_radial_speed_mps"]) for r in own])
        err = np.array([_f(r.get("azimuth_strongest_error_deg", "")) for r in own])
        ok = np.isfinite(v_lab) & np.isfinite(err) & (np.abs(v_lab) < 8.0)
        row["azimuth_error_slope_deg_per_mps"] = (
            float(np.polyfit(v_lab[ok], err[ok], 1)[0]) if ok.sum() > 10 else float("nan")
        )
        snr = np.array([_f(r["snr_db"]) for r in own])
        row["moving_median_snr_db"] = float(np.nanmedian(snr)) if len(snr) else float("nan")
        row["median_abs_azimuth_error_strongest_deg"] = (
            float(np.median(np.abs(err[ok]))) if ok.any() else float("nan")
        )


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--split", default="tuning")
    ap.add_argument("--settings", nargs="+", required=True)
    ap.add_argument("--out", default="comparison.csv")
    args = ap.parse_args()
    rows = compare(args.split, args.settings)
    write_csv(REPORTS / "real" / args.split / args.out, rows)
    keys = list(rows[0])
    for k in keys:
        vals = [r[k] for r in rows]
        print(
            f"{k:<38s}"
            + "".join(f"{v:>16.4g}" if isinstance(v, float) else f"{v!s:>16s}" for v in vals)
        )


if __name__ == "__main__":
    main()
