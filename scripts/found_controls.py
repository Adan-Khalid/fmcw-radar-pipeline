"""How much of the "found" rate could come from chance, and how it depends on the gate.

Two checks on cached point clouds (held-out days by default; no setting is changed):
  1. Gate sweep: share of moving labelled road users with a point within 0.5, 1.0, 1.5
     and 2.0 m of the labelled centre.
  Both per class (pedestrian, cyclist, car) and for all three together.
  2. Chance level: the same test after moving every labelled object to a random azimuth
     inside the scored area at its own range (fixed seed). With the radar's points left
     where they are, this is how often a point falls inside the gate by chance.
Recordings, not frames, are the independent unit, so each rate also gets a 95 % bootstrap
interval over recordings, and the per-recording rates are written out.
Writes reports/real/<split>/found_controls.csv and found_per_recording.csv.

Usage: python scripts/found_controls.py --settings baseline hann_pad64 final
       python scripts/found_controls.py --split tuning --step 3 --settings baseline win_hann ...
"""

from __future__ import annotations

import argparse
from collections import defaultdict

import numpy as np
from evaluate_real import load_all_labels
from run_pipeline import cache_file, split_sequences

from fmcwpipe.config import load_config
from fmcwpipe.evaluate import MAIN_CLASSES, label_range_azimuth, label_speeds
from fmcwpipe.reporting import REPORTS, write_csv

GATES_M = (0.5, 1.0, 1.5, 2.0)
SEED = 2026


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--settings", nargs="+", default=["baseline", "hann_pad64", "final"])
    ap.add_argument("--split", default="test")
    ap.add_argument("--step", type=int, default=1, help="frame step of the cached run")
    args = ap.parse_args()
    cfg = load_config()
    rows, per_seq = [], []
    for name in args.settings:
        rng = np.random.default_rng(SEED)
        hits = defaultdict(int)
        totals = defaultdict(int)
        seq_hits = defaultdict(int)
        seq_totals = defaultdict(int)
        for seq in split_sequences(args.split):
            data = np.load(cache_file(name, args.step, seq))
            points = data["points"]
            frames = [int(k) for k in data["timings"][:, 0]]
            labels = load_all_labels(seq)
            speeds = label_speeds(labels, cfg.frame_period_s)
            order = np.argsort(points["frame"], kind="stable")
            pts_sorted = points[order]
            starts = np.searchsorted(pts_sorted["frame"], frames, side="left")
            ends = np.searchsorted(pts_sorted["frame"], frames, side="right")
            for k, a, b in zip(frames, starts, ends, strict=True):
                lab = labels.get(k)
                if lab is None or len(lab) == 0:
                    continue
                pts = pts_sorted[a:b]
                r, az = label_range_azimuth(lab)
                for i, row in enumerate(lab):
                    if int(row["cls"]) not in MAIN_CLASSES:
                        continue
                    if not (1.0 <= r[i] <= cfg.max_range_m - 1.0) or abs(az[i]) > 50.0:
                        continue
                    ground = speeds.get((k, int(row["uid"])), (np.nan, np.nan))[1]
                    if not (np.isfinite(ground) and ground >= 0.5):
                        continue
                    cls_name = MAIN_CLASSES[int(row["cls"])]
                    totals["all"] += 1
                    totals[cls_name] += 1
                    az_rand = np.radians(rng.uniform(-50.0, 50.0))
                    placed = {
                        "true": (float(row["px"]), float(row["py"])),
                        "random": (r[i] * np.sin(az_rand), r[i] * np.cos(az_rand)),
                    }
                    for where, (x, y) in placed.items():
                        d = np.hypot(pts["x_m"] - x, pts["y_m"] - y) if len(pts) else np.inf
                        for g in GATES_M:
                            hit = bool(np.any(d <= g))
                            hits[(where, "all", g)] += hit
                            hits[(where, cls_name, g)] += hit
                            seq_hits[(seq, where, g)] += hit
                    seq_totals[seq] += 1
        for where in ("true", "random"):
            for cls_name in ("all", *MAIN_CLASSES.values()):
                n = totals[cls_name]
                rows.append(
                    {
                        "settings": name,
                        "labels_at": where,
                        "class": cls_name,
                        "moving_objects": n,
                        **{
                            f"found_within_{g:g}_m": hits[(where, cls_name, g)] / n if n else ""
                            for g in GATES_M
                        },
                    }
                )
                if cls_name == "all":
                    lo_hi = bootstrap(seq_hits, seq_totals, where)
                    rows[-1].update(lo_hi)
                print(rows[-1])
        for seq in sorted(seq_totals):
            per_seq.append(
                {
                    "settings": name,
                    "sequence": seq,
                    "moving_objects": seq_totals[seq],
                    **{
                        f"found_within_{g:g}_m": seq_hits[(seq, "true", g)] / seq_totals[seq]
                        for g in GATES_M
                    },
                    **{
                        f"chance_within_{g:g}_m": seq_hits[(seq, "random", g)] / seq_totals[seq]
                        for g in GATES_M
                    },
                }
            )
    write_csv(REPORTS / "real" / args.split / "found_controls.csv", rows)
    write_csv(REPORTS / "real" / args.split / "found_per_recording.csv", per_seq)


def bootstrap(seq_hits, seq_totals, where, n_boot=2000):
    """95 % interval of the found rate when whole recordings are resampled.

    Frames of one recording are nearly the same, so the recording, not the frame, is
    the independent unit. Recordings without moving objects are left out.
    """
    rng = np.random.default_rng(SEED + 1)
    seqs = [s for s in sorted(seq_totals) if seq_totals[s] > 0]
    n = np.array([seq_totals[s] for s in seqs], dtype=float)
    out = {}
    for g in GATES_M:
        h = np.array([seq_hits[(s, where, g)] for s in seqs], dtype=float)
        idx = rng.integers(0, len(seqs), size=(n_boot, len(seqs)))
        rates = h[idx].sum(axis=1) / n[idx].sum(axis=1)
        lo, hi = np.percentile(rates, [2.5, 97.5])
        out[f"found_within_{g:g}_m_ci_low"] = float(lo)
        out[f"found_within_{g:g}_m_ci_high"] = float(hi)
    return out


if __name__ == "__main__":
    main()
