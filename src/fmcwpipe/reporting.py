"""Small helpers for scripts: figure style, CSV writing, settings and data splits."""

from __future__ import annotations

import csv
import math
from pathlib import Path

from .config import REPO_ROOT

STYLE = REPO_ROOT / "assets" / "style.mplstyle"
REPORTS = REPO_ROOT / "reports"
CACHE = REPO_ROOT / "data" / "cache"

# Split by recording day (fixed before any result was looked at; docs/DECISIONS.md D6).
SPLITS = {
    "tuning": ("2019-04-09", "2019-04-30"),
    "test": ("2019-05-09", "2019-05-29"),
}


def use_style():
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    plt.style.use(str(STYLE))
    return plt


def write_csv(path: Path, rows: list[dict], fields: list[str] | None = None, digits: int = 6):
    """Write dict rows; floats rounded to `digits` significant digits."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fields = fields or list(dict.fromkeys(k for r in rows for k in r))
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            w.writerow({k: _fmt(r.get(k), digits) for k in fields})


def read_csv(path: Path) -> list[dict]:
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def _fmt(v, digits):
    if isinstance(v, float):
        if math.isnan(v):
            return ""
        return f"{v:.{digits}g}"
    return v


def settings_path(name: str) -> Path:
    return REPO_ROOT / "configs" / f"pipeline_{name}.yaml"


def named_settings(name: str):
    """Settings by name. "<base>_pfa<value>" is the base file with another false-alarm
    probability, for example "cfar_os_pfa1e-06" (used by the CFAR operating-curve sweep)."""
    from dataclasses import replace

    from .pipeline import load_settings

    if "_pfa" in name:
        base, value = name.rsplit("_pfa", 1)
        return replace(load_settings(settings_path(base)), name=name, pfa=float(value))
    return load_settings(settings_path(name))
