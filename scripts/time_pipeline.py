"""Processing time per frame, one process and one thread, on this machine.

Runs the first --frames frames of one recording (after a few warm-up frames) and
writes reports/runtime/runtime.csv: median and 95th percentile per stage and in total,
for each settings name, with the CPU's name. The settings take turns on every frame, so
they are compared under the same load. Close other heavy programs first; the numbers
depend on the CPU. Thread pools are limited to one thread before NumPy loads
(NumPy's FFT runs on one thread anyway).

Usage: python scripts/time_pipeline.py --settings baseline hann_pad64 final_no_tdm final
"""

from __future__ import annotations

import os

for _var in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ[_var] = "1"

import argparse  # noqa: E402
import platform  # noqa: E402
import time  # noqa: E402

import numpy as np  # noqa: E402

from fmcwpipe.config import load_config  # noqa: E402
from fmcwpipe.io import frame_paths, load_frame, sequence_dir  # noqa: E402
from fmcwpipe.pipeline import STAGES, load_settings, process_frame  # noqa: E402
from fmcwpipe.reporting import REPORTS, settings_path, write_csv  # noqa: E402


def cpu_name() -> str:
    """Marketing name of the CPU (Windows registry, /proc/cpuinfo, or platform)."""
    try:
        import winreg

        key = winreg.OpenKey(
            winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\CentralProcessor\0"
        )
        return str(winreg.QueryValueEx(key, "ProcessorNameString")[0]).strip()
    except (ImportError, OSError):
        pass
    try:
        with open("/proc/cpuinfo", encoding="utf-8") as fh:
            for line in fh:
                if line.startswith("model name"):
                    return line.split(":", 1)[1].strip()
    except OSError:
        pass
    return platform.processor() or platform.machine()


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--settings", nargs="+", required=True)
    ap.add_argument("--sequence", default="2019_04_30_mlms000")
    ap.add_argument("--frames", type=int, default=300)
    args = ap.parse_args()
    cfg = load_config()
    paths = frame_paths(sequence_dir(args.sequence))[: args.frames + 5]
    chains = {name: load_settings(settings_path(name)) for name in args.settings}
    times = {name: [] for name in chains}
    for i, p in enumerate(paths):
        t0 = time.perf_counter()
        frame = load_frame(p)
        t_load = time.perf_counter() - t0
        # every chain sees the same frame in turn, starting with a different one each time,
        # so whatever else the computer is doing slows all of them alike
        order = list(chains)
        k = i % len(order)
        for name in order[k:] + order[:k]:
            res = process_frame(frame, cfg, chains[name])
            if i >= 5:  # warm-up frames are not counted
                times[name].append([t_load] + [res.timings_s[s] for s in STAGES])
    rows = []
    for name in chains:
        t = np.array(times[name]) * 1e3
        total = t[:, 1:].sum(axis=1)
        row = {"settings": name, "frames": len(t)}
        for j, stage in enumerate(("load",) + STAGES):
            row[f"{stage}_median_ms"] = float(np.median(t[:, j]))
        row["processing_median_ms"] = float(np.median(total))
        row["processing_p95_ms"] = float(np.percentile(total, 95))
        row["frames_per_second_median"] = 1e3 / row["processing_median_ms"]
        row["cpu"] = cpu_name()
        row["threads"] = 1
        row["cores"] = os.cpu_count()
        rows.append(row)
        print({k: (round(v, 2) if isinstance(v, float) else v) for k, v in row.items()})
    write_csv(REPORTS / "runtime" / "runtime.csv", rows)


if __name__ == "__main__":
    main()
