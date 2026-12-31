"""How much of the "found" rate could come from chance, and how it depends on the gate.

Two checks on cached point clouds (held-out days by default; no setting is changed):
  1. Gate sweep: share of moving labelled road users with a point within 0.5, 1.0, 1.5
     and 2.0 m of the labelled centre.
  Both per class (pedestrian, cyclist, car) and for all three together.
  2. Chance level: the same test after moving every labelled object to a random azimuth
     inside the scored area at its own range (fixed seed). With the radar's points left
     where they are, this is how often a point falls inside the gate by chance.
Each labelled object counts once in every frame; "label_tracks" is the number of different label
tracks behind those counts (a track that breaks counts twice).
"moving_point_within" counts only points that move themselves (0.3 m/s or faster), so a wall
or pole next to the object does not count.
Recordings, not frames, are the independent unit, so each rate also gets a 95 % bootstrap
interval over recordings, and the per-recording rates are written out.
Writes reports/real/<split>/found_controls.csv, found_per_recording.csv and, for the test
days, paired_gain.csv (difference between two chains on the same objects, resampled over the
same recordings).

Usage: python scripts/found_controls.py --settings baseline hann_pad64 final_no_tdm final
       python scripts/found_controls.py --split tuning --step 3 --settings baseline win_hann ...
"""

from __future__ import annotations

import argparse
from collections import defaultdict

import numpy as np
from evaluate_real import load_all_labels
from run_pipeline import cache_file, split_sequences
from scipy.stats import t as student_t

from fmcwpipe.config import load_config
from fmcwpipe.evaluate import (
    MAIN_CLASSES,
    MOVING_POINT_MPS,
    label_range_azimuth,
    label_speeds,
)
from fmcwpipe.reporting import REPORTS, write_csv

GATES_M = (0.5, 1.0, 1.5, 2.0)
SEED = 2026


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    chains = ["baseline", "hann_pad64", "final_no_tdm", "final"]
    ap.add_argument("--settings", nargs="+", default=chains)
    ap.add_argument("--split", default="test")
    ap.add_argument("--step", type=int, default=1, help="frame step of the cached run")
    args = ap.parse_args()
    cfg = load_config()
    rows, per_seq = [], []
    for name in args.settings:
        rng = np.random.default_rng(SEED)
        hits = defaultdict(int)
        totals = defaultdict(int)
        tracks = defaultdict(set)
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
                    for c in ("all", cls_name):
                        tracks[c].add((seq, int(row["uid"])))
                    az_rand = np.radians(rng.uniform(-50.0, 50.0))
                    placed = {
                        "true": (float(row["px"]), float(row["py"])),
                        "random": (r[i] * np.sin(az_rand), r[i] * np.cos(az_rand)),
                    }
                    for where, (x, y) in placed.items():
                        d = np.hypot(pts["x_m"] - x, pts["y_m"] - y)
                        d_moving = d[np.abs(pts["speed_mps"]) >= MOVING_POINT_MPS]
                        for g in GATES_M:
                            near = bool(np.any(d_moving <= g))
                            hits[(where, cls_name, g, "moving")] += near
                            hits[(where, "all", g, "moving")] += near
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
                        "label_tracks": len(tracks[cls_name]),
                        **{
                            f"found_within_{g:g}_m": hits[(where, cls_name, g)] / n if n else ""
                            for g in GATES_M
                        },
                    }
                )
                for g in GATES_M:
                    near = hits[(where, cls_name, g, "moving")]
                    rows[-1][f"moving_point_within_{g:g}_m"] = near / n if n else ""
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
    if args.split == "test":
        write_csv(REPORTS / "real" / args.split / "paired_gain.csv", paired_gains(per_seq))


def paired_gains(per_seq, n_boot=2000):
    """Found rate of each chain minus each earlier chain in the list, with two 95 % intervals:
    from resampling the same recordings for both, and from a t distribution over the
    recordings, which is wider and more honest when there are only a few of them."""
    names = list(dict.fromkeys(r["settings"] for r in per_seq))
    by = {(r["settings"], r["sequence"]): r for r in per_seq if r["moving_objects"]}
    seqs = sorted({q for _, q in by})
    n = np.array([by[(names[0], q)]["moving_objects"] for q in seqs], dtype=float)
    idx = np.random.default_rng(SEED + 1).integers(0, len(seqs), size=(n_boot, len(seqs)))
    rows = []
    for i, new in enumerate(names):
        for old in names[:i]:
            row = {"settings": new, "against": old, "recordings": len(seqs)}
            for g in GATES_M[:2]:
                key = f"found_within_{g:g}_m"
                gain = np.array([by[(new, q)][key] - by[(old, q)][key] for q in seqs])
                boot = (gain * n)[idx].sum(axis=1) / n[idx].sum(axis=1)
                mean = float((gain * n).sum() / n.sum())
                row[f"gain_within_{g:g}_m"] = mean
                row[f"gain_within_{g:g}_m_ci_low"] = float(np.percentile(boot, 2.5))
                row[f"gain_within_{g:g}_m_ci_high"] = float(np.percentile(boot, 97.5))
                m = len(seqs)
                part = n / n.sum() * (gain - mean)
                half = np.nan  # one recording says nothing about the spread between them
                if m > 1:
                    half = np.sqrt(m / (m - 1) * (part**2).sum()) * student_t.ppf(0.975, m - 1)
                row[f"gain_within_{g:g}_m_t_low"] = float(mean - half)
                row[f"gain_within_{g:g}_m_t_high"] = float(mean + half)
                row[f"recordings_better_{g:g}_m"] = int((gain > 0).sum())
            rows.append(row)
    return rows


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
