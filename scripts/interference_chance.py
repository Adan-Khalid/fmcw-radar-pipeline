"""How high is the clean-frame agreement (F1) of the interference study by chance?

The study scores a repaired frame by matching its points to the points of the same frame
without interference, within 0.5 m on the ground plan (speed is not compared). Static points
are everywhere, so unrelated points match too. Here the clean frame's points are compared
with themselves after every point is moved to a random azimuth inside the scored area at its
own range, on every test-day frame the study used, with a fixed seed.

Reads the cached points of the chain the study used (scripts/run_pipeline.py --settings
final_no_tdm --split test). Writes reports/interference/test/f1_chance.csv.
Usage: python scripts/interference_chance.py [--step 9]
"""

from __future__ import annotations

import argparse

import numpy as np
from run_interference import CHAIN, CHANCE_SEED, MATCH_M, _nearest, f1_stray
from run_pipeline import cache_file, split_sequences

from fmcwpipe.reporting import REPORTS, write_csv


def chance_counts(xy: np.ndarray, rng) -> list[int]:
    """[moved points near a clean point, points, clean points near a moved one, clean points]."""
    r = np.hypot(xy[:, 0], xy[:, 1])
    az = np.radians(rng.uniform(-50.0, 50.0, len(xy)))
    moved = np.column_stack([r * np.sin(az), r * np.cos(az)])
    near = int((_nearest(moved, xy) <= MATCH_M).sum())
    kept = int((_nearest(xy, moved) <= MATCH_M).sum())
    return [near, len(xy), kept, len(xy)]


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--step", type=int, default=9, help="frame step of the study")
    args = ap.parse_args()
    rng = np.random.default_rng(CHANCE_SEED)
    sums = []
    for seq in split_sequences("test"):
        data = np.load(cache_file(CHAIN, 1, seq))
        pts, frames = data["points"], data["timings"][:, 0].astype(int)[:: args.step]
        total = np.zeros(4)
        for k in frames:
            p = pts[pts["frame"] == k]
            total += chance_counts(np.column_stack([p["x_m"], p["y_m"]]), rng)
        sums.append([*total, 0.0, 0.0, len(frames)])
    sums = np.array(sums)
    f1, _ = f1_stray(sums.sum(axis=0))
    pick = rng.integers(0, len(sums), (2000, len(sums)))
    lo, hi = np.percentile(f1_stray(sums[pick].sum(axis=1))[0], [2.5, 97.5])
    row = {"settings": CHAIN, "frames": int(sums[:, 6].sum()), "recordings": len(sums)}
    row.update(chance_f1=float(f1), ci_low=float(lo), ci_high=float(hi), seed=CHANCE_SEED)
    write_csv(REPORTS / "interference" / "test" / "f1_chance.csv", [row])
    print(row)


if __name__ == "__main__":
    main()
