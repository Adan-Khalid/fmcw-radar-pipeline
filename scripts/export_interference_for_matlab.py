"""Export one interfered frame and the Python results for the MATLAB cross-check.

Writes data/export/interference_crosscheck.mat (git ignores data/) with:
  adcData          the clean recorded frame (complex single)
  noise_power      sigma^2 of its recording (D15)
  interferers      struct of columns: slope, ramp, period, startTime, startOffset, azimuthDeg
  crossings        Python's crossing list [slot interferer uStart uEnd slopeDiff uCross]
  phases           the phase of each crossing, in that order
  unit             the unit-amplitude interference cube (complex double)
  inr_db, interfered, true_mask
  chip_mask, residual_mask   detector masks (settings in `detectors`, for the AR repair)
  repaired_zero, repaired_taper, repaired_linear, repaired_ar   repairs with the true mask
  taper_length, ar_order, ar_context, sequence, frame_number
Read by matlab/studies/study_interference.m.

Usage: python scripts/export_interference_for_matlab.py [--sequence 2019_04_30_mlms000]
                                                       [--frame 300] [--inr 30]
"""

from __future__ import annotations

import argparse

import numpy as np
import scipy.io

from fmcwpipe.config import REPO_ROOT, load_config
from fmcwpipe.interference import (
    Receiver,
    crossings,
    draw_interferers,
    frame_rng,
    inject,
    load_interference_config,
    noise_power,
    unit_interference,
)
from fmcwpipe.io import frame_number, frame_paths, load_frame, sequence_dir
from fmcwpipe.mitigation import detect_chip, detect_residual, repair

EXPORT = REPO_ROOT / "data" / "export"


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--sequence", default="2019_04_30_mlms000")
    ap.add_argument("--frame", type=int, default=300)
    ap.add_argument("--inr", type=float, default=30.0)
    args = ap.parse_args()

    cfg = load_config()
    icfg = load_interference_config()
    rx = Receiver.from_config(cfg, icfg)
    paths = frame_paths(sequence_dir(args.sequence))
    pick = np.unique(np.linspace(0, len(paths) - 1, icfg["noise"]["frames_per_recording"]))
    sigma2 = noise_power((load_frame(paths[int(i)]) for i in pick.round()), rx)
    src = [p for p in paths if frame_number(p) == args.frame]
    if not src:
        raise SystemExit(f"frame {args.frame} not found")
    clean = load_frame(src[0])

    # the same draws as frame_interference(), with the phases kept for MATLAB
    rng = frame_rng(icfg["seed"], args.sequence, args.frame, 0)
    lo, hi = icfg["interferers"]["count"]
    count = int(rng.integers(lo, hi + 1))
    its = draw_interferers(rng, cfg, icfg, count)
    cr = crossings(cfg, rx, its)
    phases = rng.uniform(0.0, 2 * np.pi, size=len(cr))
    unit, _ = unit_interference(cfg, rx, its, phases=phases)
    interfered, truth = inject(clean, unit, args.inr, sigma2)

    det = icfg["detectors"]
    rep = icfg["repairs"]
    out = {
        "adcData": clean,
        "noise_power": sigma2,
        "interferers": {
            "slope": np.array([i.slope_hz_per_s for i in its]),
            "ramp": np.array([i.ramp_s for i in its]),
            "period": np.array([i.period_s for i in its]),
            "startTime": np.array([i.start_time_s for i in its]),
            "startOffset": np.array([i.start_offset_hz for i in its]),
            "azimuthDeg": np.array([i.azimuth_deg for i in its]),
        },
        "crossings": np.array(
            [[c.slot, c.interferer, c.u_start, c.u_end, c.slope_diff, c.u_cross] for c in cr],
            dtype=np.float64,
        ).reshape(-1, 6),
        "phases": phases,
        "unit": unit,
        "inr_db": args.inr,
        "interfered": interfered,
        "true_mask": truth,
        "detectors": {
            "chip_k": float(det["chip"]["ar"]["k"]),
            "chip_widen": float(det["chip"]["ar"]["widen"]),
            "residual_k": float(det["residual"]["ar"]["k"]),
            "residual_widen": float(det["residual"]["ar"]["widen"]),
            "residual_target_factor": float(det["residual"]["target_factor"]),
        },
        "chip_mask": detect_chip(interfered, det["chip"]["ar"]["k"], det["chip"]["ar"]["widen"]),
        "residual_mask": detect_residual(
            interfered,
            det["residual"]["ar"]["k"],
            det["residual"]["ar"]["widen"],
            det["residual"]["target_factor"],
        ),
        "repaired_zero": repair(interfered, truth, "zero"),
        "repaired_taper": repair(interfered, truth, "taper", **rep["taper"]),
        "repaired_linear": repair(interfered, truth, "linear"),
        "repaired_ar": repair(interfered, truth, "ar", **rep["ar"]),
        "taper_length": float(rep["taper"]["length"]),
        "ar_order": float(rep["ar"]["order"]),
        "ar_context": float(rep["ar"]["context"]),
        "sequence": args.sequence,
        "frame_number": float(args.frame),
    }
    EXPORT.mkdir(parents=True, exist_ok=True)
    dest = EXPORT / "interference_crosscheck.mat"
    scipy.io.savemat(dest, out, oned_as="column", do_compression=True)
    print(
        f"{count} interferers, {len(cr)} crossings, hit samples {int(truth[:, :, 0, :].sum())}; "
        f"wrote {dest.relative_to(REPO_ROOT)} ({dest.stat().st_size / 1e6:.1f} MB)"
    )


if __name__ == "__main__":
    main()
