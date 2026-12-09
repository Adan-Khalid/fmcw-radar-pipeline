"""Test-day interference results as one figure, from reports/interference/test/summary.csv.

Writes reports/figures/interference_results.png with three panels:
  (a) agreement with the clean frame's points (F1) against INR
  (b) stray moving points per frame against INR, with the clean frame's level
  (c) every mask and repair at one INR, against no repair

Bands and error bars are 95 % intervals from resampling whole recordings. The strong
and true masks use the known interference, so they are references, not detectors.

Usage: python scripts/interference_results_figure.py [--inr 30]
"""

from __future__ import annotations

import argparse

import numpy as np

from fmcwpipe.reporting import REPORTS, read_csv, use_style

SRC = REPORTS / "interference" / "test" / "summary.csv"
OUT = REPORTS / "figures" / "interference_results.png"

# run name, label, colour, line style
LINES = [
    ("none", "No repair", "7f7f7f", "-"),
    ("chip+ar", "Chip-style detector + AR", "1f5fa8", "-"),
    ("residual+ar", "Residual detector + AR", "2a9d8f", "-"),
    ("strong+ar", "Strong-hit mask + AR (reference)", "d1495b", "--"),
    ("oracle+ar", "True mask + AR (reference)", "6c4f9e", ":"),
]
MASKS = [
    ("chip", "Chip-style", "1f5fa8"),
    ("residual", "Residual", "2a9d8f"),
    ("strong", "Strong-hit (ref.)", "d1495b"),
    ("oracle", "True (ref.)", "6c4f9e"),
]
REPAIRS = [("zero", "Zeroing"), ("taper", "Blanking"), ("linear", "Linear"), ("ar", "AR")]


def _v(r: dict, key: str) -> float:
    return float(r[key]) if r.get(key, "") != "" else np.nan


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--inr", type=float, default=30.0, help="INR of panel (c)")
    args = ap.parse_args()
    rows = [r for r in read_csv(SRC) if r["count_setting"] == "drawn" and r["filter"] == "designed"]
    clean = next(r for r in read_csv(SRC) if r["run"] == "clean")
    by = {(float(r["inr_db"]), r["run"]): r for r in rows}
    inrs = sorted({float(r["inr_db"]) for r in rows})

    plt = use_style()
    fig, axs = plt.subplots(1, 3, figsize=(15, 4.6), constrained_layout=True)
    for run, label, colour, ls in LINES:
        rs = [by[(i, run)] for i in inrs]
        for ax, key, lo, hi in (
            (axs[0], "clean_point_f1", "clean_point_f1_ci_low", "clean_point_f1_ci_high"),
            (axs[1], "stray_moving_points_per_frame", "stray_ci_low", "stray_ci_high"),
        ):
            y = [_v(r, key) for r in rs]
            ax.plot(inrs, y, ls, color=f"#{colour}", marker="o", ms=4, label=label)
            ax.fill_between(
                inrs,
                [_v(r, lo) for r in rs],
                [_v(r, hi) for r in rs],
                color=f"#{colour}",
                alpha=0.12,
                lw=0,
            )
    axs[0].set_ylim(0, 1.02)
    axs[0].set_ylabel("Agreement with the clean frame's points (F1)")
    axs[0].set_title("(a) Point cloud kept")
    axs[1].axhline(_v(clean, "stray_moving_points_per_frame"), color="#333333", lw=0.8)
    axs[1].annotate(
        "clean frame",
        (inrs[0], _v(clean, "stray_moving_points_per_frame")),
        xytext=(0, 4),
        textcoords="offset points",
        fontsize=8,
    )
    axs[1].set_ylabel("Stray moving points per frame")
    axs[1].set_title("(b) False moving points")
    for ax in axs[:2]:
        ax.set_xlabel("Interference-to-noise ratio, INR (dB)")
        ax.set_xticks(inrs)
    axs[0].legend(loc="lower left")

    ax = axs[2]
    width = 0.2
    x = np.arange(len(REPAIRS))
    for j, (mask, label, colour) in enumerate(MASKS):
        rs = [by[(args.inr, f"{mask}+{rep}")] for rep, _ in REPAIRS]
        y = np.array([_v(r, "clean_point_f1") for r in rs])
        err = np.array(
            [
                y - [_v(r, "clean_point_f1_ci_low") for r in rs],
                [_v(r, "clean_point_f1_ci_high") for r in rs] - y,
            ]
        )
        ax.bar(
            x + (j - 1.5) * width,
            y,
            width,
            color=f"#{colour}",
            label=label,
            yerr=err,
            capsize=2,
            error_kw={"lw": 0.8},
        )
    none = by[(args.inr, "none")]
    ax.axhline(_v(none, "clean_point_f1"), color="#7f7f7f", lw=1.2, label="No repair")
    ax.set_xticks(x, [name for _, name in REPAIRS])
    ax.set_ylim(0, 1.02)
    ax.set_ylabel("F1")
    ax.set_title(f"(c) Every mask and repair at INR {args.inr:g} dB")
    ax.legend(loc="upper left", ncol=2)
    ax.grid(axis="x", visible=False)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(OUT)
    plt.close(fig)
    print("wrote", OUT)


if __name__ == "__main__":
    main()
