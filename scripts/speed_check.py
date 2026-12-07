"""Do radar speeds and labelled speeds agree in scale? (Tuning days, chosen settings.)

For moving labelled objects with a point in the gate and a labelled radial speed
between 1 and 7 m/s, fits measured = a * labelled + b per class and reports the slope,
the median difference and how many differences fall within 0.5 m/s.
A slope near 1 with a wide spread means the labels are noisy, not the radar biased.
An ordinary least-squares slope is pulled towards 0 when the labelled speed (the x
axis) is itself noisy, so an orthogonal fit is reported too.
Writes reports/real/tuning/speed_agreement.csv.

Usage: python scripts/speed_check.py [--settings cfar_os]
"""

from __future__ import annotations

import argparse
import csv

import numpy as np

from fmcwpipe.evaluate import MAIN_CLASSES
from fmcwpipe.reporting import CACHE, REPORTS, write_csv


def _f(x):
    return float(x) if x not in ("", None) else np.nan


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--settings", default="cfar_os")
    args = ap.parse_args()
    path = CACHE / "eval" / "tuning" / f"{args.settings}_rows.csv"
    with open(path, newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    out = []
    for cls, name in MAIN_CLASSES.items():
        sel = [
            r
            for r in rows
            if int(r["cls"]) == cls
            and r["moving"] == "True"
            and r["detected"] == "True"
            and r["speed_known"] == "True"
        ]
        vl = np.array([_f(r["label_radial_speed_mps"]) for r in sel])
        vm = np.array([_f(r["speed_mps"]) for r in sel])
        ok = np.isfinite(vl) & np.isfinite(vm) & (np.abs(vl) > 1) & (np.abs(vl) < 7)
        e = vm[ok] - vl[ok]
        slope, intercept = np.polyfit(vl[ok], vm[ok], 1)
        # Orthogonal (total least squares) fit: noise in the labels does not pull it to 0.
        xy = np.column_stack([vl[ok], vm[ok]])
        xy = xy - xy.mean(axis=0)
        _, _, vt = np.linalg.svd(xy, full_matrices=False)
        tls_slope = vt[0, 1] / vt[0, 0]
        out.append(
            {
                "class": name,
                "objects": int(ok.sum()),
                "slope": float(slope),
                "orthogonal_fit_slope": float(tls_slope),
                "intercept_mps": float(intercept),
                "correlation": float(np.corrcoef(vl[ok], vm[ok])[0, 1]),
                "median_difference_mps": float(np.median(e)),
                "median_abs_difference_mps": float(np.median(np.abs(e))),
                "share_within_0.5_mps": float(np.mean(np.abs(e) <= 0.5)),
            }
        )
        print({k: (round(v, 3) if isinstance(v, float) else v) for k, v in out[-1].items()})
    write_csv(REPORTS / "real" / "tuning" / "speed_agreement.csv", out)


if __name__ == "__main__":
    main()
