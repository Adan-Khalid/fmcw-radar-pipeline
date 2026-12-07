"""Find and read the recordings: raw ADC frames, labels and camera images.

Layout of one sequence folder (see data/README.md):
    <data_root>/<sequence>/radar_raw_frame/000002.mat   (variable adcData)
    <data_root>/<sequence>/text_labels/0000000003.csv   (uid, class, px, py, wid, len)
    <data_root>/<sequence>/images_0/0000000000.jpg
"""

from __future__ import annotations

import csv
import os
import re
from pathlib import Path

import numpy as np
import scipy.io
import yaml

from .config import REPO_ROOT

DEFAULT_PATHS_CONFIG = REPO_ROOT / "configs" / "paths.yaml"
SEQUENCE_PATTERN = re.compile(r"^(\d{4})_(\d{2})_(\d{2})_\w+$")

LABEL_DTYPE = np.dtype(
    [("uid", "i4"), ("cls", "i4"), ("px", "f4"), ("py", "f4"), ("wid", "f4"), ("len", "f4")]
)

# Class codes used by the labels (dataset README); code 1 is undocumented.
CLASS_NAMES = {
    0: "pedestrian",
    1: "unknown",
    2: "car",
    3: "motorbike",
    5: "bus",
    7: "truck",
    80: "cyclist",
}


def load_paths(path: str | Path | None = None) -> dict:
    """configs/paths.yaml, with keys from configs/paths.local.yaml (not in git) on top."""
    path = Path(path) if path is not None else DEFAULT_PATHS_CONFIG
    with open(path, encoding="utf-8") as f:
        paths = yaml.safe_load(f)
    local = path.with_name("paths.local.yaml")
    if local.exists():
        with open(local, encoding="utf-8") as f:
            paths.update(yaml.safe_load(f) or {})
    return paths


def data_root(paths: dict | None = None) -> Path:
    """Folder holding the sequence folders. FMCW_DATA_ROOT wins over configs/paths.yaml."""
    env = os.environ.get("FMCW_DATA_ROOT", "").strip()
    if env:
        return Path(env)
    paths = paths or load_paths()
    root = Path(paths["data_root"])
    return root if root.is_absolute() else (REPO_ROOT / root).resolve()


def list_sequences(root: Path | None = None) -> list[str]:
    """Names of the sequence folders that hold radar frames, sorted."""
    root = root or data_root()
    return sorted(
        p.name
        for p in root.iterdir()
        if p.is_dir() and SEQUENCE_PATTERN.match(p.name) and (p / "radar_raw_frame").is_dir()
    )


def sequence_day(name: str) -> str:
    """'2019_04_30_mlms000' -> '2019-04-30'."""
    m = SEQUENCE_PATTERN.match(name)
    if not m:
        raise ValueError(f"not a sequence name: {name}")
    return f"{m.group(1)}-{m.group(2)}-{m.group(3)}"


def sequence_dir(name: str, root: Path | None = None) -> Path:
    return (root or data_root()) / name


def frame_paths(seq_dir: Path) -> list[Path]:
    """Radar frame files of one sequence, in frame order."""
    return sorted((Path(seq_dir) / "radar_raw_frame").glob("*.mat"), key=frame_number)


def frame_number(path: Path) -> int:
    return int(Path(path).stem)


def load_frame(path: str | Path) -> np.ndarray:
    """One frame as complex64, shape (samples, chirp loops, RX, TX)."""
    data = scipy.io.loadmat(str(path), variable_names=["adcData"])["adcData"]
    if data.ndim != 4:
        raise ValueError(f"{path}: expected a 4-D adcData array, got shape {data.shape}")
    return np.ascontiguousarray(data, dtype=np.complex64)


def label_path(seq_dir: Path, frame: int) -> Path:
    return Path(seq_dir) / "text_labels" / f"{frame:010d}.csv"


def image_path(seq_dir: Path, frame: int) -> Path:
    return Path(seq_dir) / "images_0" / f"{frame:010d}.jpg"


def load_labels(path: str | Path) -> np.ndarray:
    """Labelled objects of one frame. A missing or empty file means no labelled object.

    Some files write whole numbers as '12.00', so every field is read as a float first.
    """
    path = Path(path)
    rows = []
    if path.exists():
        with open(path, newline="", encoding="utf-8") as f:
            for row in csv.reader(f):
                if len(row) < 6:
                    continue
                v = [float(x) for x in row[:6]]
                rows.append((int(round(v[0])), int(round(v[1])), v[2], v[3], v[4], v[5]))
    return np.array(rows, dtype=LABEL_DTYPE)


def load_sequence_labels(seq_dir: Path, frames: list[int]) -> dict[int, np.ndarray]:
    """Labels for each frame number in `frames`."""
    return {k: load_labels(label_path(seq_dir, k)) for k in frames}
