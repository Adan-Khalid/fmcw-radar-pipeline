"""Export one recorded frame and the Python results for the MATLAB cross-check.

Writes, under data/export/ (git ignores data/):
  matlab_crosscheck.mat
      adcData        the raw frame (complex single, samples x loops x RX x TX)
      settings       the processing settings, as a struct of plain fields
      python_power   range-Doppler power map, python_noise CFAR noise level,
      python_mask    final detections, python_points  the points (one column per field)
      labels         labelled objects of the frame (uid, cls, px, py, wid, len)
      sequence, frame_number
  <sequence>/radar_raw_frame/<frame>.mat and <sequence>/text_labels/<frame>.csv
      copies of the original files, read by matlab/studies/study_real_frame.m

Upload the data/export folder to MATLAB Drive as described in matlab/README.md.

Usage: python scripts/export_for_matlab.py [--sequence 2019_04_30_mlms000] [--frame 100]
                                           [--settings final]
"""

from __future__ import annotations

import argparse
import shutil
from dataclasses import asdict

import numpy as np
import scipy.io

from fmcwpipe.config import REPO_ROOT, RadarConfig, load_config
from fmcwpipe.io import frame_number, frame_paths, label_path, load_frame, load_labels, sequence_dir
from fmcwpipe.pipeline import Settings, load_settings, process_frame
from fmcwpipe.reporting import settings_path

EXPORT = REPO_ROOT / "data" / "export"


def settings_struct(s: Settings) -> dict:
    """Settings as MATLAB-friendly values: numbers as doubles, None as [], tuples as rows.

    Whole numbers are stored as doubles on purpose: MATLAB keeps int64 values as integers,
    and integer arithmetic there rounds (for example a fractional bin index).
    """
    out = {}
    for key, value in asdict(s).items():
        if value is None:
            out[key] = np.zeros((0, 0))
        elif isinstance(value, bool):
            out[key] = value
        elif isinstance(value, (int, float)):
            out[key] = float(value)
        elif isinstance(value, tuple):
            out[key] = np.array(value, dtype=np.float64)
        else:
            out[key] = value
    return out


def build_export(
    frame: np.ndarray,
    cfg: RadarConfig,
    s: Settings,
    frame_no: int,
    labels: np.ndarray,
    sequence: str,
) -> dict:
    """Run the Python chain on one frame and collect everything MATLAB needs to compare."""
    res = process_frame(frame, cfg, s, frame_no)
    points = {name: res.points[name].astype(np.float64) for name in res.points.dtype.names}
    label_rows = (
        np.column_stack([labels[n].astype(np.float64) for n in labels.dtype.names])
        if len(labels)
        else np.zeros((0, 6))
    )
    return {
        "adcData": frame.astype(np.complex64),
        "settings": settings_struct(s),
        "python_power": res.power.astype(np.float32),
        "python_noise": res.noise.astype(np.float32),
        "python_mask": res.mask.astype(bool),
        "python_points": points,
        "labels": label_rows,
        "sequence": sequence,
        "frame_number": float(frame_no),
    }


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--sequence", default="2019_04_30_mlms000")
    ap.add_argument("--frame", type=int, default=100)
    ap.add_argument("--settings", default="final")
    args = ap.parse_args()

    name = args.settings
    if not settings_path(name).exists():
        print(f"{settings_path(name).name} not found, using hann_pad64")
        name = "hann_pad64"
    cfg = load_config()
    s = load_settings(settings_path(name))

    seq_dir = sequence_dir(args.sequence)
    matches = [p for p in frame_paths(seq_dir) if frame_number(p) == args.frame]
    if not matches:
        raise SystemExit(f"frame {args.frame} not found in {seq_dir}")
    src_frame = matches[0]
    src_label = label_path(seq_dir, args.frame)

    data = build_export(
        load_frame(src_frame), cfg, s, args.frame, load_labels(src_label), args.sequence
    )
    EXPORT.mkdir(parents=True, exist_ok=True)
    out = EXPORT / "matlab_crosscheck.mat"
    scipy.io.savemat(out, data, oned_as="column", do_compression=True)

    frame_dst = EXPORT / args.sequence / "radar_raw_frame" / src_frame.name
    frame_dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src_frame, frame_dst)
    written = [out, frame_dst]
    if src_label.exists():
        label_dst = EXPORT / args.sequence / "text_labels" / src_label.name
        label_dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src_label, label_dst)
        written.append(label_dst)

    print(
        f"settings {s.name}: {len(data['python_points']['range_m'])} points, "
        f"power map {data['python_power'].shape}, {len(data['labels'])} labelled objects"
    )
    for path in written:
        print(f"wrote {path.relative_to(REPO_ROOT)} ({path.stat().st_size / 1e6:.2f} MB)")


if __name__ == "__main__":
    main()
