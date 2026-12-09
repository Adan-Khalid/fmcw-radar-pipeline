"""How the recordings start each chirp, and what that does to the burst detectors.

On 10 clean frames spread through each tuning-day recording:
- level of each of the first samples of a chirp: median |x| over all chirps and
  channels at that sample position, over the median at positions 8 to 119;
- share of clean samples each detector flags (nothing should be flagged: there is no
  interference), in the whole chirp and in its first two samples, for the chip-style
  detector (TI's chirp-mean thresholds) and for the residual statistic with two
  references: the chirp's median (first version) and the median over the frame's
  chirps at the same sample position (the version used).

Writes reports/interference/chirp_start.csv (one row per recording and a row "all":
the mean over the recordings).

Usage: python scripts/chirp_start_check.py
"""

from __future__ import annotations

import numpy as np
from run_pipeline import split_sequences

from fmcwpipe.interference import load_interference_config
from fmcwpipe.io import frame_paths, load_frame, sequence_dir
from fmcwpipe.mitigation import chip_statistics, residual_magnitude
from fmcwpipe.reporting import REPORTS, write_csv

FIRST = 4  # sample positions reported
INNER = slice(8, 120)  # reference positions, away from both chirp edges
KS = (1.5, 2.0, 3.0)


def frame_row(frame: np.ndarray, target_factor: float) -> dict:
    out = {}
    level = np.median(np.abs(frame), axis=(1, 2, 3))
    ref = np.median(level[INNER])
    for n in range(FIRST):
        out[f"level_sample_{n}"] = level[n] / ref
    amp, diff = chip_statistics(frame)
    s = residual_magnitude(frame, target_factor)
    stats = {
        "chip": None,
        "residual_chirp_median": s / np.median(s, axis=0, keepdims=True),
        "residual_position_median": s / np.median(s, axis=1, keepdims=True),
    }
    for name, st in stats.items():
        for k in KS:
            m = (amp > k) | (diff > k) if name == "chip" else st > k
            out[f"{name}_k{k:g}_flagged"] = m.mean()
            out[f"{name}_k{k:g}_flagged_first2"] = m[:2].mean()
    return out


def main() -> None:
    icfg = load_interference_config()
    tf = float(icfg["detectors"]["residual"]["target_factor"])
    n_frames = int(icfg["noise"]["frames_per_recording"])
    rows = []
    for seq in split_sequences("tuning"):
        paths = frame_paths(sequence_dir(seq))
        pick = np.unique(np.linspace(0, len(paths) - 1, n_frames).round().astype(int))
        per = [frame_row(load_frame(paths[i]), tf) for i in pick]
        rows.append(
            {"sequence": seq, "frames": len(per)}
            | {k: float(np.mean([r[k] for r in per])) for k in per[0]}
        )
        print(seq, f"sample 0 level {rows[-1]['level_sample_0']:.2f}", flush=True)
    keys = [k for k in rows[0] if k not in ("sequence", "frames")]
    rows.append(
        {"sequence": "all", "frames": sum(r["frames"] for r in rows)}
        | {k: float(np.mean([r[k] for r in rows])) for k in keys}
    )
    dest = REPORTS / "interference" / "chirp_start.csv"
    write_csv(dest, rows)
    a = rows[-1]
    print(
        f"all: first samples at {[round(a[f'level_sample_{n}'], 2) for n in range(FIRST)]}"
        " of the inner level"
    )
    for name in ("chip", "residual_chirp_median", "residual_position_median"):
        print(name, {k: f"{a[f'{name}_k{k:g}_flagged']:.4f}" for k in KS})
    print("wrote", dest)


if __name__ == "__main__":
    main()
