"""What the scene asks of the radar, measured from the labels of the tuning days.

Ranges, angles and radial speeds of the labelled road users set the targets in
docs/REQUIREMENTS.md. Only the tuning days are used, so the held-out days stay unseen.
Writes reports/data/label_stats.csv.

It also counts known problems in the label files of every recording (a data check, not
a result): empty files, whole numbers written with decimals ("12.00"), the undocumented
class code 1, and frames where one ID appears twice. Writes reports/data/label_issues.csv.

Usage: python scripts/label_stats.py
"""

from __future__ import annotations

import numpy as np
from evaluate_real import load_all_labels
from run_pipeline import split_sequences

from fmcwpipe.config import load_config
from fmcwpipe.evaluate import MAIN_CLASSES, label_range_azimuth, label_speeds
from fmcwpipe.io import load_labels, sequence_dir
from fmcwpipe.reporting import REPORTS, write_csv


def main():
    cfg = load_config()
    rng_all, az_all, vr_all, cls_all = [], [], [], []
    for seq in split_sequences("tuning"):
        labels = load_all_labels(seq)
        speeds = label_speeds(labels, cfg.frame_period_s)
        for k, lab in labels.items():
            if len(lab) == 0:
                continue
            r, az = label_range_azimuth(lab)
            for i, row in enumerate(lab):
                if int(row["cls"]) not in MAIN_CLASSES:
                    continue
                rng_all.append(r[i])
                az_all.append(az[i])
                cls_all.append(int(row["cls"]))
                vr_all.append(speeds.get((k, int(row["uid"])), (np.nan, np.nan))[0])
    rng_all, az_all, vr_all, cls_all = map(np.asarray, (rng_all, az_all, vr_all, cls_all))
    rows = []
    for cls in [None, *MAIN_CLASSES]:
        sel = np.ones(len(cls_all), bool) if cls is None else cls_all == cls
        v = np.abs(vr_all[sel])
        v = v[np.isfinite(v)]
        rows.append(
            {
                "class": "all" if cls is None else MAIN_CLASSES[cls],
                "labelled_objects": int(sel.sum()),
                "range_p95_m": float(np.percentile(rng_all[sel], 95)),
                "range_max_m": float(rng_all[sel].max()),
                "abs_azimuth_p95_deg": float(np.percentile(np.abs(az_all[sel]), 95)),
                "abs_radial_speed_p95_mps": float(np.percentile(v, 95)) if len(v) else np.nan,
                "abs_radial_speed_max_mps": float(v.max()) if len(v) else np.nan,
                "share_faster_than_v_max": float(np.mean(v > cfg.max_speed_mps))
                if len(v)
                else np.nan,
            }
        )
        print({k: (round(x, 3) if isinstance(x, float) else x) for k, x in rows[-1].items()})
    write_csv(REPORTS / "data" / "label_stats.csv", rows)
    write_csv(REPORTS / "data" / "label_issues.csv", label_issues())


def label_issues() -> list[dict]:
    rows = []
    for seq in split_sequences("all"):
        files = sorted((sequence_dir(seq) / "text_labels").glob("*.csv"))
        empty = decimals = class1 = doubled = 0
        for f in files:
            text = f.read_text(encoding="utf-8").strip()
            if not text:
                empty += 1
                continue
            lines = [ln.split(",") for ln in text.splitlines() if ln.strip()]
            if any("." in ln[0] or "." in ln[1] for ln in lines if len(ln) >= 2):
                decimals += 1
            lab = load_labels(f)
            if (lab["cls"] == 1).any():
                class1 += 1
            _, counts = np.unique(lab["uid"], return_counts=True)
            if (counts > 1).any():
                doubled += 1
        rows.append(
            {
                "sequence": seq,
                "label_files": len(files),
                "empty_files": empty,
                "files_with_decimal_ids_or_classes": decimals,
                "files_with_class_code_1": class1,
                "files_with_a_doubled_id": doubled,
            }
        )
    return rows


if __name__ == "__main__":
    main()
