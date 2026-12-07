"""Demo animation: camera, range-Doppler map and point cloud with labelled objects.

Writes assets/demo.gif (README, kept under 8 MB) and reports/demo/demo.mp4 (for the
post and the demo video). Frames are processed live with the chosen settings.

Usage: python scripts/make_demo.py --sequence 2019_05_09_mlms003 --start 420 --frames 300
"""

from __future__ import annotations

import argparse
import shutil
import subprocess

import matplotlib.image as mpimg
from make_figures import birdseye, rd_map

from fmcwpipe.config import REPO_ROOT, load_config
from fmcwpipe.io import frame_paths, image_path, label_path, load_frame, load_labels, sequence_dir
from fmcwpipe.pipeline import load_settings, process_frame
from fmcwpipe.reporting import REPORTS, settings_path, use_style


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--settings", default="final")
    ap.add_argument("--sequence", required=True)
    ap.add_argument("--start", type=int, default=0, help="first radar frame number")
    ap.add_argument("--frames", type=int, default=150)
    ap.add_argument("--step", type=int, default=2, help="use every N-th frame")
    args = ap.parse_args()

    plt = use_style()
    from matplotlib.animation import FFMpegWriter, FuncAnimation, PillowWriter

    cfg = load_config()
    s = load_settings(settings_path(args.settings))
    seq_dir = sequence_dir(args.sequence)
    paths = [p for p in frame_paths(seq_dir) if int(p.stem) >= args.start]
    paths = paths[: args.frames : args.step]

    fig, axs = plt.subplots(
        1, 3, figsize=(12.8, 4.2), dpi=80, gridspec_kw={"width_ratios": [1.35, 1, 1]}
    )

    def draw(i):
        p = paths[i]
        k = int(p.stem)
        res = process_frame(load_frame(p), cfg, s, k)
        labels = load_labels(label_path(seq_dir, k))
        for ax in axs:
            ax.clear()
        img = image_path(seq_dir, k)
        if img.exists():
            axs[0].imshow(mpimg.imread(img)[::3, ::3])
        axs[0].set_axis_off()
        axs[0].set_title("Camera (reference only)")
        rd_map(axs[1], res.power, cfg, res.points)
        birdseye(axs[2], res.points, labels, cfg, "Radar points and labelled objects")
        fig.suptitle(f"{args.sequence}, frame {k}: {len(res.points)} points", fontsize=10)
        return []

    anim = FuncAnimation(fig, draw, frames=len(paths), blit=False)
    fps = 30 / args.step
    gif = REPO_ROOT / "assets" / "demo.gif"
    if shutil.which("ffmpeg"):
        # MP4 first, then a GIF from it with one shared 128-colour palette (about 10x
        # smaller than a GIF written frame by frame, because of the camera photo).
        out = REPORTS / "demo" / "demo.mp4"
        out.parent.mkdir(parents=True, exist_ok=True)
        fig.set_dpi(150)
        anim.save(out, writer=FFMpegWriter(fps=fps, bitrate=2500))
        print(f"{out}: {out.stat().st_size / 1e6:.2f} MB, {len(paths)} frames at {fps:g} fps")
        palette = (
            "fps=10,scale=960:-1:flags=lanczos,split[s0][s1];"
            "[s0]palettegen=max_colors=128:stats_mode=diff[p];"
            "[s1][p]paletteuse=dither=bayer:bayer_scale=5:diff_mode=rectangle"
        )
        cmd = ["ffmpeg", "-y", "-loglevel", "error", "-i", str(out), "-vf", palette, str(gif)]
        subprocess.run(cmd, check=True)
    else:
        anim.save(gif, writer=PillowWriter(fps=fps))
    print(f"{gif}: {gif.stat().st_size / 1e6:.2f} MB")
    plt.close(fig)


if __name__ == "__main__":
    main()
