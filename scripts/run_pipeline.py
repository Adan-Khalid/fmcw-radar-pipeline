"""Run the pipeline over the recordings of one split and cache the point clouds.

Cache (not in git): data/cache/points/<settings>/step<N>/<sequence>.npz holding
`points` (structured array) and `timings` (frame, load, range_fft, doppler_fft, cfar,
points; seconds). Sequences run in parallel processes, one sequence per process.

Usage:
  python scripts/run_pipeline.py --settings baseline win_hann --split tuning --step 3
  python scripts/run_pipeline.py --settings final --split test
  python scripts/run_pipeline.py --settings cfar_os_pfa1e-06 --split tuning --step 3
  (a name ending in _pfa<value> is that settings file with another false-alarm probability)
"""

from __future__ import annotations

import argparse
import os
import time
from concurrent.futures import ProcessPoolExecutor, as_completed

import numpy as np

from fmcwpipe.config import load_config
from fmcwpipe.io import list_sequences, sequence_day, sequence_dir
from fmcwpipe.pipeline import process_sequence
from fmcwpipe.reporting import CACHE, SPLITS, named_settings


def split_sequences(split: str) -> list[str]:
    seqs = list_sequences()
    if split == "all":
        return seqs
    return [s for s in seqs if sequence_day(s) in SPLITS[split]]


def cache_file(settings: str, step: int, seq: str):
    return CACHE / "points" / settings / f"step{step}" / f"{seq}.npz"


def _run_one(settings: str, seq: str, step: int) -> tuple[str, str, int, float]:
    cfg = load_config()
    s = named_settings(settings)
    t0 = time.perf_counter()
    points, timings = process_sequence(sequence_dir(seq), cfg, s, frame_step=step)
    out = cache_file(settings, step, seq)
    out.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(out, points=points, timings=timings)
    return settings, seq, len(timings), time.perf_counter() - t0


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--settings", nargs="+", required=True)
    ap.add_argument("--split", choices=["tuning", "test", "all"], default="tuning")
    ap.add_argument("--step", type=int, default=1, help="use every N-th frame")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--force", action="store_true", help="recompute cached sequences")
    args = ap.parse_args()

    # One thread per process: the processes already use every core.
    for var in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
        os.environ[var] = "1"

    jobs = [
        (name, seq)
        for name in args.settings
        for seq in split_sequences(args.split)
        if args.force or not cache_file(name, args.step, seq).exists()
    ]
    print(f"{len(jobs)} sequence runs to do")
    with ProcessPoolExecutor(max_workers=args.workers) as ex:
        futures = [ex.submit(_run_one, name, seq, args.step) for name, seq in jobs]
        for fut in as_completed(futures):
            name, seq, n, dt = fut.result()
            print(f"{name:<18s} {seq}  {n:4d} frames  {dt:6.1f} s", flush=True)


if __name__ == "__main__":
    main()
