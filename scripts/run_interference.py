"""Interference study on the recordings: inject, detect, repair, run the chain, score.

For every frame used, the clean frame runs through the final chain once. Then
interference from other radars is added (drawn per frame from a fixed seed,
docs/DECISIONS.md D16), each detector and repair of the stage's grid is applied, the
chain runs again, and the result is scored against the labels and against the clean
frame's points (D19).

Stages:
  tuning  tuning days (every 54th frame) at INR 20 and 40 dB with 1 to 3 interferers:
          each detector's threshold and widening for each repair, and the repair
          settings with the true mask; the summary ranks each family by mean agreement
          with the clean frame's points (F1) and writes choices.csv
  test    held-out days (every 9th frame) with the chosen settings at every INR, plus
          exactly 1, 2 and 3 interferers at 20 dB, plus the headline setting with a
          gentler receive filter

Per-frame rows go to data/cache/interference/<stage>/step<N>/<sequence>.csv (one file
per recording, reused unless --force); --summarise turns them into
reports/interference/<stage>/summary.csv, per_recording.csv, gain_over_none.csv (each
repair against no repair, paired over the same resampled recordings) and noise_power.csv.

Usage:
  python scripts/run_interference.py --stage tuning --step 54 --workers 2
  python scripts/run_interference.py --stage tuning --step 54 --summarise
  python scripts/run_interference.py --stage test --step 9 --workers 2
  python scripts/run_interference.py --stage test --step 9 --summarise
"""

from __future__ import annotations

import argparse
import os
import time
import zlib
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor, as_completed
from dataclasses import dataclass, field

import numpy as np
from evaluate_real import load_all_labels
from run_pipeline import split_sequences

from fmcwpipe.config import load_config
from fmcwpipe.evaluate import MAIN_CLASSES, label_range_azimuth, label_speeds, point_precision
from fmcwpipe.interference import (
    Receiver,
    frame_interference,
    hit_mask,
    hit_share,
    inject,
    load_interference_config,
    noise_power,
)
from fmcwpipe.io import frame_number, frame_paths, load_frame, sequence_dir
from fmcwpipe.mitigation import (
    REPAIRS,
    chip_statistics,
    frame_mask,
    mask_counts,
    repair,
    residual_statistic,
    widen,
)
from fmcwpipe.pipeline import process_frame
from fmcwpipe.reporting import CACHE, REPORTS, named_settings, read_csv, write_csv

CHAIN = "final_no_tdm"  # scored before the TDM correction was turned on (D12)
CHANCE_SEED = 2026
MATCH_M = 0.5  # clean-frame agreement: a point within this distance of a point of the other set
GATES = (0.5, 1.0)
DESIGNED, GENTLE = "designed", "gentle"  # receive filter of a grid entry (D13)


@dataclass(frozen=True)
class Run:
    name: str
    detector: str | None = None  # None (no repair), "oracle", "oracle_strong", "chip", "residual"
    det: dict = field(default_factory=dict)
    repair: str | None = None
    rep: dict = field(default_factory=dict)


def _det_params(icfg: dict, det: str, rep: str) -> dict:
    if det == "oracle":
        return {}
    d = icfg["detectors"][det]
    p = dict(d[rep])
    if det == "residual":
        p["target_factor"] = d["target_factor"]
    return p


def _rep_params(icfg: dict, name: str) -> dict:
    return dict(icfg["repairs"].get(name, {}))


def tuning_grid(icfg: dict) -> list[tuple[float, int | None, list[Run], str]]:
    t = icfg["tuning"]
    tf = icfg["detectors"]["residual"]["target_factor"]
    sweep_rep = {rep: dict(t["repairs"].get(rep, {})) for rep in REPAIRS}  # repairs for the sweep
    runs = [Run("none")]
    for det, ks in (("chip", t["chip_k"]), ("residual", t["residual_k"])):
        for rep in REPAIRS:
            for k in ks:
                for w in t["widen"]:
                    p = {"k": k, "widen": w}
                    if det == "residual":
                        p["target_factor"] = tf
                    name = f"{det}_k{k:g}_w{w}+{rep}"
                    runs.append(Run(name, det, p, rep, sweep_rep[rep]))
    for rep in REPAIRS:
        runs.append(Run(f"strong+{rep}", "oracle_strong", {}, rep, sweep_rep[rep]))
    runs.append(Run("oracle+zero", "oracle", {}, "zero"))
    for n in t["taper_length"]:
        runs.append(Run(f"oracle+taper_L{n}", "oracle", {}, "taper", {"length": n}))
    runs.append(Run("oracle+linear", "oracle", {}, "linear"))
    for p, m in t["ar"]:
        runs.append(Run(f"oracle+ar_p{p}_M{m}", "oracle", {}, "ar", {"order": p, "context": m}))
    return [(float(inr), None, runs, DESIGNED) for inr in t["inr_db"]]


def chosen_runs(icfg: dict, strong: bool = False) -> list[Run]:
    runs = [Run("none")]
    for det in ("oracle", "chip", "residual"):
        for rep in REPAIRS:
            runs.append(
                Run(f"{det}+{rep}", det, _det_params(icfg, det, rep), rep, _rep_params(icfg, rep))
            )
    if strong:  # the strong-mask reference (D19), on the INR sweep only
        runs += [
            Run(f"strong+{rep}", "oracle_strong", {}, rep, _rep_params(icfg, rep))
            for rep in REPAIRS
        ]
    return runs


def test_grid(icfg: dict) -> list[tuple[float, int | None, list[Run], str]]:
    runs = chosen_runs(icfg)
    head = float(icfg["headline"]["inr_db"])
    grid = [(float(inr), None, chosen_runs(icfg, strong=True), DESIGNED) for inr in icfg["inr_db"]]
    grid += [(head, int(c), runs, DESIGNED) for c in icfg["fixed_counts"]]
    grid.append((head, None, runs, GENTLE))
    return grid


GRIDS = {"tuning": tuning_grid, "test": test_grid}
STAGE_SPLIT = {"tuning": "tuning", "test": "test"}


TUNING_FAMILIES = {
    **{
        f"{det} detector with {rep}": (f"{det}_", f"+{rep}")
        for det in ("chip", "residual")
        for rep in REPAIRS
    },
    "smooth-window blanking length (true mask)": ("oracle+taper_", ""),
    "AR order and context (true mask)": ("oracle+ar_", ""),
}


def rank_tuning(out: list[dict], dest) -> None:
    """Mean agreement with the clean frame (F1) over the tuning INR levels, per setting;
    the best setting of each family is the choice (docs/DECISIONS.md D19)."""
    by_run = defaultdict(list)
    for r in out:
        if r["run"] != "clean":
            by_run[r["run"]].append(r)
    rows = []
    for family, (prefix, suffix) in TUNING_FAMILIES.items():
        cand = sorted(
            (
                (float(np.mean([r["clean_point_f1"] for r in rs])), run, rs)
                for run, rs in by_run.items()
                if run.startswith(prefix) and run.endswith(suffix)
            ),
            key=lambda c: -c[0],
        )
        for rank, (f1, run, rs) in enumerate(cand, start=1):
            rows.append(
                {
                    "family": family,
                    "rank": rank,
                    "run": run,
                    "mean_clean_point_f1": f1,
                    "mean_found_within_0.5_m": float(
                        np.mean([r["found_within_0.5_m"] for r in rs])
                    ),
                    "mean_stray_moving_points_per_frame": float(
                        np.mean([r["stray_moving_points_per_frame"] for r in rs])
                    ),
                    "mean_mask_precision": float(np.mean([r["mask_precision"] for r in rs])),
                    "mean_mask_recall": float(np.mean([r["mask_recall"] for r in rs])),
                    "inr_levels": len(rs),
                }
            )
            if rank == 1:
                print(f"choice for {family}: {run} (mean F1 {f1:.3f})")
    write_csv(dest / "choices.csv", rows)


def cache_dir(stage: str, step: int, smoke: bool = False):
    """Per-frame rows; smoke tests (--max-frames) go to their own folder."""
    return CACHE / "interference" / (f"{stage}_smoke" if smoke else stage) / f"step{step}"


def cache_path(stage: str, step: int, seq: str, smoke: bool = False):
    return cache_dir(stage, step, smoke) / f"{seq}.csv"


# Scoring -------------------------------------------------------------------


def moving_targets(labels, speeds, k, cfg, rng):
    """Labelled moving road users in the scored area (as in scripts/found_controls.py),
    with a chance position for each: the same range at a random azimuth."""
    true_xy, chance_xy = [], []
    if labels is None or len(labels) == 0:
        return np.zeros((0, 2)), np.zeros((0, 2))
    r, az = label_range_azimuth(labels)
    for i, row in enumerate(labels):
        if int(row["cls"]) not in MAIN_CLASSES:
            continue
        if not (1.0 <= r[i] <= cfg.max_range_m - 1.0) or abs(az[i]) > 50.0:
            continue
        ground = speeds.get((k, int(row["uid"])), (np.nan, np.nan))[1]
        if not (np.isfinite(ground) and ground >= 0.5):
            continue
        a = np.radians(rng.uniform(-50.0, 50.0))
        true_xy.append((float(row["px"]), float(row["py"])))
        chance_xy.append((r[i] * np.sin(a), r[i] * np.cos(a)))
    return np.array(true_xy).reshape(-1, 2), np.array(chance_xy).reshape(-1, 2)


def _nearest(a_xy: np.ndarray, b_xy: np.ndarray) -> np.ndarray:
    """Distance from each point of a to the nearest point of b (inf if b is empty)."""
    if len(a_xy) == 0:
        return np.zeros(0)
    if len(b_xy) == 0:
        return np.full(len(a_xy), np.inf)
    d = np.hypot(a_xy[:, None, 0] - b_xy[None, :, 0], a_xy[:, None, 1] - b_xy[None, :, 1])
    return d.min(axis=1)


def score(res, k, labels, targets, chance, clean_xy, band, cfg) -> dict:
    pts = res.points
    xy = np.column_stack([pts["x_m"], pts["y_m"]]) if len(pts) else np.zeros((0, 2))
    d_true, d_chance = _nearest(targets, xy), _nearest(chance, xy)
    moving, on_labels = point_precision(pts, {k: labels}, [k], cfg.max_range_m)
    floor = float(np.median(res.power[band]))
    row = {
        "moving_objects": len(targets),
        "moving_points": moving,
        "moving_points_on_labels": on_labels,
        "points": len(pts),
        "points_near_clean": int((_nearest(xy, clean_xy) <= MATCH_M).sum()),
        "clean_points": len(clean_xy),
        "clean_points_kept": int((_nearest(clean_xy, xy) <= MATCH_M).sum()),
        "floor_db": 10 * np.log10(floor) if floor > 0 else np.nan,
    }
    for g in GATES:
        row[f"found_{g:g}"] = int((d_true <= g).sum())
        row[f"chance_{g:g}"] = int((d_chance <= g).sum())
    return row


# One recording -------------------------------------------------------------


def _detect(run: Run, frame, truth, cache, n_rx):
    """Mask of the run's detector and the time it took (statistics shared across runs)."""
    if run.detector is None:
        return None, 0.0
    if run.detector == "oracle":
        return truth, 0.0
    if run.detector == "oracle_strong":
        return cache["strong"], 0.0
    t0 = time.perf_counter()
    if run.detector == "chip":
        if "chip" not in cache:
            cache["chip"] = (chip_statistics(frame), time.perf_counter() - t0)
        (amp, diff), t_stat = cache["chip"]
        flagged = (amp > run.det["k"]) | (diff > run.det["k"])
    elif run.detector == "residual":
        key = ("residual", run.det["target_factor"])
        if key not in cache:
            cache[key] = (residual_statistic(frame, run.det["target_factor"]), 0.0)
            cache[key] = (cache[key][0], time.perf_counter() - t0)
        stat, t_stat = cache[key]
        flagged = stat > run.det["k"]
    else:
        raise ValueError(run.detector)
    t1 = time.perf_counter()
    mask = frame_mask(widen(flagged, int(run.det["widen"])), n_rx)
    return mask, t_stat + time.perf_counter() - t1


def run_sequence(stage: str, seq: str, step: int, max_frames: int | None) -> tuple[str, int, float]:
    t_start = time.perf_counter()
    cfg = load_config()
    icfg = load_interference_config()
    rx = Receiver.from_config(cfg, icfg)
    receivers = {DESIGNED: rx, GENTLE: rx.with_taps(int(icfg["receiver"]["gentle_filter_taps"]))}
    chain = named_settings(CHAIN)
    band = rx.band_bins(cfg.adc_samples)
    paths = frame_paths(sequence_dir(seq))
    pick = np.unique(np.linspace(0, len(paths) - 1, icfg["noise"]["frames_per_recording"]))
    sigma2 = noise_power((load_frame(paths[int(i)]) for i in pick.round()), rx)
    labels = load_all_labels(seq)
    speeds = label_speeds(labels, cfg.frame_period_s)
    grid = GRIDS[stage](icfg)
    use = paths[::step][:max_frames] if max_frames else paths[::step]
    rows = []
    for p in use:
        k = frame_number(p)
        clean = load_frame(p)
        lab = labels.get(k)
        rng = np.random.default_rng([CHANCE_SEED, zlib.crc32(seq.encode()), k])
        targets, chance = moving_targets(lab, speeds, k, cfg, rng)
        t0 = time.perf_counter()
        res0 = process_frame(clean, cfg, chain, k)
        t_chain0 = time.perf_counter() - t0
        pts0 = res0.points
        clean_xy = np.column_stack([pts0["x_m"], pts0["y_m"]]) if len(pts0) else np.zeros((0, 2))
        base = {"sequence": seq, "frame": k, "noise_power": sigma2}
        rows.append(
            {
                **base,
                "inr_db": "",
                "count_setting": "",
                "run": "clean",
                **score(res0, k, lab, targets, chance, clean_xy, band, cfg),
                "t_chain_ms": 1e3 * t_chain0,
            }
        )
        made = {}
        for inr, count, runs, filt in grid:
            if (count, filt) not in made:
                made[count, filt] = frame_interference(cfg, receivers[filt], icfg, seq, k, count)
            u_cube, info = made[count, filt]
            interfered, truth = inject(clean, u_cube, inr, sigma2)
            setting = {
                "inr_db": inr,
                "count_setting": "drawn" if count is None else count,
                "filter": filt,
                "count": info["count"],
                "crossings": info["crossings"],
                "hit_share": hit_share(truth),
                "true_hit_samples": int(truth[:, :, 0, :].sum()),
            }
            # samples hit well above the noise only (tuning analysis, D19)
            cache = {"strong": hit_mask(u_cube, inr, sigma2, icfg["strong_mask_db"])}
            for run in runs:
                mask, t_det = _detect(run, interfered, truth, cache, cfg.n_rx)
                t1 = time.perf_counter()
                fixed = (
                    interfered
                    if run.repair is None
                    else repair(interfered, mask, run.repair, **run.rep)
                )
                t_rep = time.perf_counter() - t1
                t2 = time.perf_counter()
                res = process_frame(fixed, cfg, chain, k)
                t_chain = time.perf_counter() - t2
                row = {
                    **base,
                    **setting,
                    "run": run.name,
                    "detector": run.detector or "",
                    "repair": run.repair or "",
                    **score(res, k, lab, targets, chance, clean_xy, band, cfg),
                    "t_detect_ms": 1e3 * t_det,
                    "t_repair_ms": 1e3 * t_rep,
                    "t_chain_ms": 1e3 * t_chain,
                }
                if mask is not None:
                    tp, fp, fn = mask_counts(mask, truth)
                    row.update(mask_tp=tp, mask_fp=fp, mask_fn=fn)
                rows.append(row)
    write_csv(cache_path(stage, step, seq, smoke=bool(max_frames)), rows)
    return seq, len(use), time.perf_counter() - t_start


# Summary -------------------------------------------------------------------

SUM_KEYS = (
    "moving_objects",
    "found_0.5",
    "found_1",
    "chance_0.5",
    "chance_1",
    "moving_points",
    "moving_points_on_labels",
    "points",
    "points_near_clean",
    "clean_points",
    "clean_points_kept",
    "mask_tp",
    "mask_fp",
    "mask_fn",
)


def _f(v):
    return float(v) if v not in ("", None) else np.nan


def _stat(fn, rs, key):
    """fn (np.nanmean or np.nanmedian) of a column, NaN if no row has it (clean rows)."""
    v = np.array([_f(r.get(key)) for r in rs])
    return float(fn(v)) if np.isfinite(v).any() else np.nan


def bootstrap_rate(per_seq: dict, n_boot: int = 2000, seed: int = CHANCE_SEED + 1):
    """95 % interval of sum(hits) / sum(totals) when whole recordings are resampled."""
    seqs = [s for s in sorted(per_seq) if per_seq[s][1] > 0]
    if not seqs:
        return np.nan, np.nan
    h = np.array([per_seq[s][0] for s in seqs], dtype=float)
    n = np.array([per_seq[s][1] for s in seqs], dtype=float)
    idx = np.random.default_rng(seed).integers(0, len(seqs), size=(n_boot, len(seqs)))
    rates = h[idx].sum(axis=1) / n[idx].sum(axis=1)
    lo, hi = np.percentile(rates, [2.5, 97.5])
    return float(lo), float(hi)


# Per-recording sums behind the clean-frame F1 and the stray-point rate
REC_KEYS = (
    "points_near_clean",
    "points",
    "clean_points_kept",
    "clean_points",
    "moving_points",
    "moving_points_on_labels",
)


def f1_stray(s: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Clean-frame F1 and stray moving points per frame from summed counts.

    s has the REC_KEYS sums in its last axis, plus the frame count as the last entry.
    """
    with np.errstate(invalid="ignore", divide="ignore"):
        prec = s[..., 0] / s[..., 1]
        rec = s[..., 2] / s[..., 3]
        f1 = 2 * prec * rec / (prec + rec)
        stray = (s[..., 4] - s[..., 5]) / s[..., 6]
    return f1, stray


def recording_sums(rs: list[dict]) -> tuple[list[str], np.ndarray]:
    """Sorted recordings and, per recording, the REC_KEYS sums and the frame count."""
    acc = defaultdict(lambda: np.zeros(len(REC_KEYS) + 1))
    for r in rs:
        acc[r["sequence"]] += [_f(r[k]) for k in REC_KEYS] + [1.0]
    seqs = sorted(acc)
    return seqs, np.array([acc[s] for s in seqs])


def bootstrap_f1_stray(sums: np.ndarray, n_boot: int = 2000, seed: int = CHANCE_SEED + 2):
    """F1 and stray rate for resamples of whole recordings (same draws for every group)."""
    idx = np.random.default_rng(seed).integers(0, len(sums), size=(n_boot, len(sums)))
    return f1_stray(sums[idx].sum(axis=1))


def summarise(stage: str, step: int, smoke: bool = False) -> None:
    folder = cache_dir(stage, step, smoke)
    rows = []
    for f in sorted(folder.glob("*.csv")):
        rows += read_csv(f)
    if not rows:
        raise FileNotFoundError(f"no cached rows in {folder}: run the stage first")
    clean_floor = {
        (r["sequence"], r["frame"]): _f(r["floor_db"]) for r in rows if r["run"] == "clean"
    }
    groups = defaultdict(list)
    for r in rows:
        filt = "" if r["run"] == "clean" else (r.get("filter") or DESIGNED)
        groups[(r["inr_db"], r["count_setting"], filt, r["run"])].append(r)
    out, per_rec, noise, boots = [], [], {}, {}
    for r in rows:
        noise[r["sequence"]] = _f(r["noise_power"])
    for (inr, count, filt, run), rs in groups.items():
        rec_seqs, rec_sums = recording_sums(rs)
        f1_b, stray_b = bootstrap_f1_stray(rec_sums)
        boots[(inr, count, filt, run)] = (rec_seqs, f1_b, stray_b)
        f1_rec, stray_rec = f1_stray(rec_sums)
        tot = {k: np.nansum([_f(r.get(k)) for r in rs]) for k in SUM_KEYS}
        frames = len(rs)
        by_seq = defaultdict(lambda: [0.0, 0.0])
        for r in rs:
            by_seq[r["sequence"]][0] += _f(r["found_0.5"])
            by_seq[r["sequence"]][1] += _f(r["moving_objects"])
        lo, hi = bootstrap_rate(by_seq)
        n_mov = tot["moving_objects"]
        prec = tot["points_near_clean"] / tot["points"] if tot["points"] else np.nan
        rec = tot["clean_points_kept"] / tot["clean_points"] if tot["clean_points"] else np.nan
        rise = [_f(r["floor_db"]) - clean_floor[(r["sequence"], r["frame"])] for r in rs]
        tp, fp, fn = tot["mask_tp"], tot["mask_fp"], tot["mask_fn"]
        has_mask = rs[0].get("detector", "") not in ("", None)
        out.append(
            {
                "inr_db": inr,
                "count_setting": count,
                "filter": filt,
                "run": run,
                "detector": rs[0].get("detector", ""),
                "repair": rs[0].get("repair", ""),
                "frames": frames,
                "recordings": len(by_seq),
                "moving_objects": int(n_mov),
                "found_within_0.5_m": tot["found_0.5"] / n_mov if n_mov else np.nan,
                "found_within_0.5_m_ci_low": lo,
                "found_within_0.5_m_ci_high": hi,
                "found_within_1_m": tot["found_1"] / n_mov if n_mov else np.nan,
                "chance_within_0.5_m": tot["chance_0.5"] / n_mov if n_mov else np.nan,
                "chance_within_1_m": tot["chance_1"] / n_mov if n_mov else np.nan,
                "stray_moving_points_per_frame": (
                    tot["moving_points"] - tot["moving_points_on_labels"]
                )
                / frames,
                "points_per_frame": tot["points"] / frames,
                "clean_point_precision": prec,
                "clean_point_recall": rec,
                "clean_point_f1": 2 * prec * rec / (prec + rec) if prec + rec > 0 else np.nan,
                "clean_point_f1_ci_low": float(np.nanpercentile(f1_b, 2.5)),
                "clean_point_f1_ci_high": float(np.nanpercentile(f1_b, 97.5)),
                "stray_ci_low": float(np.nanpercentile(stray_b, 2.5)),
                "stray_ci_high": float(np.nanpercentile(stray_b, 97.5)),
                "noise_floor_rise_db": float(np.nanmean(rise)),
                "hit_share": _stat(np.nanmean, rs, "hit_share"),
                "crossings_per_frame": _stat(np.nanmean, rs, "crossings"),
                "mask_precision": tp / (tp + fp) if has_mask and tp + fp > 0 else np.nan,
                "mask_recall": tp / (tp + fn) if has_mask and tp + fn > 0 else np.nan,
                "flagged_share": ((tp + fp) / (frames * 255 * 2 * 128) if has_mask else np.nan),
                "t_detect_ms_median": _stat(np.nanmedian, rs, "t_detect_ms"),
                "t_repair_ms_median": _stat(np.nanmedian, rs, "t_repair_ms"),
                "t_chain_ms_median": _stat(np.nanmedian, rs, "t_chain_ms"),
            }
        )
        rec_at = {s: i for i, s in enumerate(rec_seqs)}
        for seq, (h, n) in sorted(by_seq.items()):
            per_rec.append(
                {
                    "inr_db": inr,
                    "count_setting": count,
                    "filter": filt,
                    "run": run,
                    "sequence": seq,
                    "moving_objects": int(n),
                    "found_within_0.5_m": h / n if n else np.nan,
                    "clean_point_f1": float(f1_rec[rec_at[seq]]),
                    "stray_moving_points_per_frame": float(stray_rec[rec_at[seq]]),
                }
            )
    out.sort(key=lambda r: (r["filter"], str(r["count_setting"]), _f(r["inr_db"]), r["run"]))
    gains = []
    for (inr, count, filt, run), (seqs_r, f1_b, stray_b) in sorted(boots.items()):
        ref = boots.get((inr, count, filt, "none"))
        if run in ("none", "clean") or ref is None or ref[0] != seqs_r:
            continue
        d_f1, d_stray = f1_b - ref[1], stray_b - ref[2]
        gains.append(
            {
                "inr_db": inr,
                "count_setting": count,
                "filter": filt,
                "run": run,
                "f1_gain_over_none": float(np.nanmedian(d_f1)),
                "f1_gain_ci_low": float(np.nanpercentile(d_f1, 2.5)),
                "f1_gain_ci_high": float(np.nanpercentile(d_f1, 97.5)),
                "f1_gain_positive_share": float(np.mean(d_f1 > 0)),
                "stray_change_ci_low": float(np.nanpercentile(d_stray, 2.5)),
                "stray_change_ci_high": float(np.nanpercentile(d_stray, 97.5)),
            }
        )
    dest = folder.parent / "summary" if smoke else REPORTS / "interference" / stage
    write_csv(dest / "summary.csv", out)
    write_csv(dest / "per_recording.csv", per_rec)
    write_csv(dest / "gain_over_none.csv", gains)
    write_csv(
        dest / "noise_power.csv",
        [
            {"sequence": s, "noise_power": v, "noise_power_db": 10 * np.log10(v)}
            for s, v in sorted(noise.items())
        ],
    )
    for r in out:
        stray = r["stray_moving_points_per_frame"]
        print(
            f"{r['inr_db']!s:>5} {r['count_setting']!s:>5} {r['filter']:<8s} {r['run']:<26s}"
            f" found0.5 {r['found_within_0.5_m']:.3f}  stray {stray:.1f}"
            f"  F1 {r['clean_point_f1']:.3f}  rise {r['noise_floor_rise_db']:.2f} dB"
            f"  maskP {r['mask_precision']:.2f} R {r['mask_recall']:.2f}"
        )
    if stage == "tuning":
        rank_tuning(out, dest)
    print("wrote", dest)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--stage", choices=sorted(GRIDS), required=True)
    ap.add_argument("--step", type=int, default=3, help="use every N-th frame")
    ap.add_argument("--workers", type=int, default=2)
    ap.add_argument("--max-frames", type=int, default=None, help="smoke tests only")
    ap.add_argument("--sequences", nargs="*", default=None, help="limit to these recordings")
    ap.add_argument("--force", action="store_true", help="recompute cached recordings")
    ap.add_argument("--summarise", action="store_true", help="only write the summary")
    args = ap.parse_args()
    smoke = args.max_frames is not None
    if args.summarise:
        summarise(args.stage, args.step, smoke)
        return
    for var in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
        os.environ[var] = "1"
    seqs = args.sequences or split_sequences(STAGE_SPLIT[args.stage])
    jobs = [
        s for s in seqs if args.force or not cache_path(args.stage, args.step, s, smoke).exists()
    ]
    print(f"{len(jobs)} recordings to do", flush=True)
    with ProcessPoolExecutor(max_workers=args.workers) as ex:
        futs = [ex.submit(run_sequence, args.stage, s, args.step, args.max_frames) for s in jobs]
        for fut in as_completed(futs):
            seq, n, dt = fut.result()
            rate = dt / max(n, 1)
            print(f"{seq}  {n:4d} frames  {dt:7.1f} s  ({rate:.2f} s per frame)", flush=True)


if __name__ == "__main__":
    main()
