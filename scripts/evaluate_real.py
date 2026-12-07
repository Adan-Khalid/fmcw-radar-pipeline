"""Score cached point clouds against the labelled positions.

For each settings name writes reports/real/<split>/<settings>/:
  summary.csv        detection rate and median errors per class, moving and static
  per_sequence.csv   moving-object detection, points per frame per sequence
Row-level results (one row per labelled object per frame) go to the cache:
  data/cache/eval/<split>/<settings>_rows.csv

Usage: python scripts/evaluate_real.py --settings baseline win_hann --split tuning --step 3
"""

from __future__ import annotations

import argparse

import numpy as np
from run_pipeline import cache_file, split_sequences

from fmcwpipe.config import load_config
from fmcwpipe.evaluate import MAIN_CLASSES, evaluate_sequence, point_precision, summarise
from fmcwpipe.io import frame_number, frame_paths, label_path, load_labels, sequence_dir
from fmcwpipe.reporting import CACHE, REPORTS, write_csv


def load_all_labels(seq: str) -> dict[int, np.ndarray]:
    seq_dir = sequence_dir(seq)
    frames = [frame_number(p) for p in frame_paths(seq_dir)]
    return {k: load_labels(label_path(seq_dir, k)) for k in range(0, max(frames) + 1)}


def evaluate_settings(name: str, split: str, step: int, cfg) -> list[dict]:
    all_rows, per_seq = [], []
    for seq in split_sequences(split):
        f = cache_file(name, step, seq)
        if not f.exists():
            raise FileNotFoundError(f"{f} missing: run scripts/run_pipeline.py first")
        data = np.load(f)
        points, timings = data["points"], data["timings"]
        frames = [int(k) for k in timings[:, 0]]
        labels = load_all_labels(seq)
        rows = evaluate_sequence(
            points, labels, cfg.frame_period_s, cfg.max_speed_mps, cfg.max_range_m, frames=frames
        )
        for r in rows:
            r["sequence"] = seq
        all_rows += rows
        n_moving_pts, n_explained = point_precision(points, labels, frames, cfg.max_range_m)
        mov = [r for r in rows if r["moving"] and r["cls"] in MAIN_CLASSES]
        known = [r for r in mov if r["speed_known"]]
        per_seq.append(
            {
                "sequence": seq,
                "frames": len(frames),
                "points_per_frame": len(points) / max(len(frames), 1),
                "moving_objects": len(mov),
                "moving_detection_rate": np.mean([r["detected"] for r in mov]) if mov else np.nan,
                "moving_speed_matched_rate": (
                    np.mean([r["speed_matched"] for r in known]) if known else np.nan
                ),
                "moving_points": n_moving_pts,
                "moving_points_on_labels": n_explained,
                "static_objects": sum(
                    1 for r in rows if r["motion"] == "static" and r["cls"] in MAIN_CLASSES
                ),
                "unknown_speed_objects": sum(
                    1 for r in rows if r["motion"] == "unknown" and r["cls"] in MAIN_CLASSES
                ),
            }
        )
    out = REPORTS / "real" / split / name
    write_csv(out / "summary.csv", summarise(all_rows))
    write_csv(out / "per_sequence.csv", per_seq)
    write_csv(CACHE / "eval" / split / f"{name}_rows.csv", all_rows)
    return all_rows


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--settings", nargs="+", required=True)
    ap.add_argument("--split", choices=["tuning", "test"], default="tuning")
    ap.add_argument("--step", type=int, default=1)
    args = ap.parse_args()
    cfg = load_config()
    for name in args.settings:
        rows = evaluate_settings(name, args.split, args.step, cfg)
        print(f"--- {name}: {len(rows)} labelled objects scored")
        for r in summarise(rows):
            if r["class"] == "all":
                print({k: (round(v, 3) if isinstance(v, float) else v) for k, v in r.items()})


if __name__ == "__main__":
    main()
