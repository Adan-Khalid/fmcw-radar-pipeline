"""Hero GIF and social preview, built only from the MATLAB run in reports/matlab/.

Writes
  assets/matlab_hero.gif      the MATLAB range-Doppler map of recorded frame 100, the MATLAB
                              point cloud, then the same points turning in 3D (x, y and
                              radial speed) with the labelled road users
  assets/social-preview.png   1280 x 640 picture for the repository page

Reads reports/matlab/real_range_doppler.png, real_point_cloud.png, real_frame_points.csv,
environment.csv and python_comparison.csv (all from the MATLAB run and its import), and
the label file of the same frame in data/export/ (scripts/export_for_matlab.py), which the
MATLAB study also drew.

Usage: python scripts/make_matlab_visuals.py
"""

from __future__ import annotations

import csv
import io
from pathlib import Path

import numpy as np
from PIL import Image

from fmcwpipe.io import CLASS_NAMES, load_labels
from fmcwpipe.reporting import use_style

REPO_ROOT = Path(__file__).resolve().parents[1]
RES = REPO_ROOT / "reports" / "matlab"
ASSETS = REPO_ROOT / "assets"
SEQUENCE, FRAME = "2019_04_30_mlms000", 100
LABELS = REPO_ROOT / "data" / "export" / SEQUENCE / "text_labels" / f"{FRAME:010d}.csv"
SIZE = (840, 600)  # GIF frame size in pixels


def read_csv(path: Path) -> list[dict]:
    with path.open(newline="", encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def matlab_release() -> str:
    return read_csv(RES / "environment.csv")[0]["release"]


def python_agreement() -> tuple[int, int]:
    """MATLAB points and points the Python implementation also found, from the import."""
    row = next(
        r
        for r in read_csv(RES / "python_comparison.csv")
        if r["check"] == "real-frame points against Python"
    )
    if row["status"] != "PASS":
        raise SystemExit("the MATLAB points did not pass the comparison with Python")
    return int(float(row["value"])), int(float(row["limit"]))


def fit(img: Image.Image, size=SIZE) -> Image.Image:
    """The image scaled to fit inside size, centred on white."""
    img = img.convert("RGB")
    scale = min(size[0] / img.width, size[1] / img.height)
    small = img.resize((round(img.width * scale), round(img.height * scale)), Image.LANCZOS)
    canvas = Image.new("RGB", size, "white")
    canvas.paste(small, ((size[0] - small.width) // 2, (size[1] - small.height) // 2))
    return canvas


def orbit_frames(plt, points: list[dict], labels: np.ndarray, release: str, n: int = 60):
    x = np.array([float(p["xM"]) for p in points])
    y = np.array([float(p["yM"]) for p in points])
    v = np.array([float(p["speedMps"]) for p in points])
    vmax = max(8.0, float(np.abs(v).max()))
    with plt.rc_context({"savefig.bbox": "standard", "axes.grid": True}):
        fig = plt.figure(figsize=(SIZE[0] / 100, SIZE[1] / 100), dpi=100)
        ax = fig.add_axes([-0.04, -0.02, 0.92, 0.98], projection="3d")
        sc = ax.scatter(x, y, v, c=v, cmap="turbo", vmin=-vmax, vmax=vmax, s=16, depthshade=False)
        for lab in labels:
            x0, y0 = lab["px"] - lab["wid"] / 2, lab["py"] - lab["len"] / 2
            bx = [x0, x0 + lab["wid"], x0 + lab["wid"], x0, x0]
            by = [y0, y0, y0 + lab["len"], y0 + lab["len"], y0]
            ax.plot(bx, by, [0] * 5, color="black", lw=1.4)
            name = CLASS_NAMES.get(int(lab["cls"]), "object")
            ax.text(lab["px"], lab["py"] + lab["len"] / 2 + 0.6, 0, name, fontsize=9)
        ax.scatter([0], [0], [0], marker="^", color="black", s=60)
        ax.set_xlim(-15, 15)
        ax.set_ylim(0, 29)
        ax.set_zlim(-vmax, vmax)
        ax.set_xlabel("x (m), lateral")
        ax.set_ylabel("y (m), forward")
        ax.set_zlabel("radial speed (m/s)")
        fig.suptitle(
            f"Recorded frame {FRAME} in MATLAB {release}: {len(points)} points in 3D", y=0.96
        )
        fig.colorbar(sc, cax=fig.add_axes([0.89, 0.25, 0.022, 0.5]), label="radial speed (m/s)")
        frames = []
        for k in range(n):
            ax.view_init(elev=22, azim=-90 + 360 * k / n)
            buf = io.BytesIO()
            fig.savefig(buf, format="png", dpi=100)
            frames.append(Image.open(buf).convert("RGB").resize(SIZE))
        plt.close(fig)
    return frames


def crossfade(a: Image.Image, b: Image.Image, steps: int = 6) -> list[Image.Image]:
    return [Image.blend(a, b, (i + 1) / (steps + 1)) for i in range(steps)]


def make_gif(plt, release: str) -> Path:
    points = read_csv(RES / "real_frame_points.csv")
    labels = load_labels(LABELS)
    rd = fit(Image.open(RES / "real_range_doppler.png"))
    pc = fit(Image.open(RES / "real_point_cloud.png"))
    orbit = orbit_frames(plt, points, labels, release)
    frames = [rd, *crossfade(rd, pc), pc, *crossfade(pc, orbit[0]), *orbit]
    durations = [2200] + [80] * 6 + [2200] + [80] * 6 + [100] * len(orbit)
    durations[-1] = 1200
    out = ASSETS / "matlab_hero.gif"
    pal = [f.quantize(colors=256, method=Image.Quantize.MEDIANCUT) for f in frames]
    pal[0].save(
        out, save_all=True, append_images=pal[1:], duration=durations, loop=0, optimize=True
    )
    return out


def make_social(plt, release: str) -> Path:
    found, total = python_agreement()
    with plt.rc_context({"savefig.bbox": "standard"}):  # keep exactly 1280 x 640
        fig = plt.figure(figsize=(12.8, 6.4), dpi=100)
        fig.text(0.03, 0.95, "FMCW Radar Pipeline", fontsize=28, weight="bold", va="top")
        fig.text(
            0.03,
            0.85,
            "Raw ADC samples of a 77 GHz automotive radar to a point cloud.",
            fontsize=15,
        )
        fig.text(
            0.03,
            0.79,
            f"MATLAB {release} finds {total} points on a recorded frame; "
            f"Python agrees on {found} of {total}.",
            fontsize=15,
        )
        for box, name in (
            ([0.01, 0.02, 0.56, 0.73], "real_range_doppler.png"),
            ([0.58, 0.02, 0.41, 0.73], "real_point_cloud.png"),
        ):
            ax = fig.add_axes(box)
            ax.imshow(Image.open(RES / name).convert("RGB"))
            ax.set_axis_off()
        out = ASSETS / "social-preview.png"
        fig.savefig(out, dpi=100)
        plt.close(fig)
    return out


def main() -> None:
    if not LABELS.is_file():
        raise SystemExit(
            f"{LABELS.relative_to(REPO_ROOT)} missing: run scripts/export_for_matlab.py"
        )
    plt = use_style()
    release = matlab_release()
    for out in (make_gif(plt, release), make_social(plt, release)):
        print(f"wrote {out.relative_to(REPO_ROOT)} ({out.stat().st_size / 1e6:.2f} MB)")


if __name__ == "__main__":
    main()
