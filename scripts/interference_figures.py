"""Figures of one interfered frame: the bursts, the masks, the repairs and the maps.

Uses a frame from the tuning days, so no held-out frame is looked at before scoring.
Writes to reports/figures/:
  interference_chirp.png       one chirp, receiver 1: clean and interfered magnitude,
                               the true mask and both detectors' masks, then the four
                               repairs (with the true mask) against the clean samples
  interference_before_after.png  range-Doppler maps with the point cloud: clean frame,
                               interfered frame with no repair, and after detection and
                               repair (at --map-inr, 40 dB by default, where the bursts
                               are easy to see)

Usage: python scripts/interference_figures.py [--sequence 2019_04_30_mlms000] [--frame 300]
           [--inr 20] [--map-inr 40] [--detector residual] [--repair ar]
"""

from __future__ import annotations

import argparse

import numpy as np
from run_pipeline import split_sequences

from fmcwpipe.config import load_config
from fmcwpipe.interference import (
    Receiver,
    frame_interference,
    inject,
    load_interference_config,
    noise_power,
)
from fmcwpipe.io import frame_number, frame_paths, load_frame, sequence_dir
from fmcwpipe.mitigation import REPAIRS, detect_chip, detect_residual, repair, runs
from fmcwpipe.pipeline import process_frame
from fmcwpipe.rangedoppler import range_axis, speed_axis
from fmcwpipe.reporting import REPORTS, named_settings, use_style

FIG = REPORTS / "figures"
CHAIN = "final_no_tdm"  # scored before the TDM correction was turned on (D12)
REPAIR_NAMES = {
    "zero": "Zeroing",
    "taper": "Smooth-window blanking",
    "linear": "Linear",
    "ar": "AR",
}


def repair_params(icfg: dict, name: str) -> dict:
    return dict(icfg["repairs"].get(name, {}))


def detect(frame, icfg: dict, detector: str, rep: str):
    d = icfg["detectors"][detector]
    if detector == "chip":
        return detect_chip(frame, d[rep]["k"], d[rep]["widen"])
    return detect_residual(frame, d[rep]["k"], d[rep]["widen"], d["target_factor"])


def pick_chirp(truth) -> tuple[int, int]:
    """The chirp with the most hit samples (receiver 1)."""
    hits = truth[:, :, 0, :].sum(axis=0)
    loop, tx = np.unravel_index(int(np.argmax(hits)), hits.shape)
    return int(loop), int(tx)


def strip(ax, rows: list[tuple[str, np.ndarray]]):
    img = np.array([m.astype(float) for _, m in rows])
    ax.imshow(img, aspect="auto", cmap="Greys", vmin=0, vmax=1.4, interpolation="nearest")
    ax.set_yticks(range(len(rows)), [name for name, _ in rows])
    ax.set_xlabel("Sample in the chirp")
    ax.grid(False)


def fig_chirp(plt, clean, interfered, truth, masks, repaired, loop, tx, title):
    n = np.arange(clean.shape[0])
    c = clean[:, loop, 0, tx]
    fig = plt.figure(figsize=(12, 9))
    gs = fig.add_gridspec(4, 2, height_ratios=[1.3, 0.55, 1, 1], hspace=0.55, wspace=0.22)
    ax = fig.add_subplot(gs[0, :])
    ax.plot(n, np.abs(interfered[:, loop, 0, tx]), color="#d1495b", lw=1, label="interfered")
    ax.plot(n, np.abs(c), color="0.2", lw=1, label="clean")
    ax.set_xlabel("Sample in the chirp")
    ax.set_ylabel("|x| (ADC counts)")
    ax.set_title(title)
    ax.legend(loc="upper right")
    ax = fig.add_subplot(gs[1, :])
    strip(
        ax,
        [("true", truth[:, loop, 0, tx])]
        + [(name, m[:, loop, 0, tx]) for name, m in masks.items()],
    )
    ax.set_title("Hit samples: true, and as each detector flags them")
    gaps = runs(truth[:, loop, 0, tx])
    a, b = max(gaps, key=lambda g: g[1] - g[0])  # the longest gap, b not included
    lo, hi = max(0, a - 20), min(len(n), b + 20)
    for i, name in enumerate(REPAIRS):
        ax = fig.add_subplot(gs[2 + i // 2, i % 2])
        r = repaired[name][:, loop, 0, tx]
        for j, (ga, gb) in enumerate(g for g in gaps if g[1] > lo and g[0] < hi):
            ax.axvspan(ga - 0.5, gb - 0.5, color="0.9", label="hit samples" if j == 0 else None)
        ax.plot(n[lo:hi], c.real[lo:hi], color="0.2", lw=1.2, label="clean")
        ax.plot(n[lo:hi], r.real[lo:hi], color=f"C{i}", lw=1.2, ls="--", label="repaired")
        ax.set_title(f"{REPAIR_NAMES[name]} (true mask)")
        ax.set_xlabel("Sample in the chirp")
        ax.set_ylabel("Real part")
        y0, y1 = ax.get_ylim()
        ax.set_ylim(y0, y1 + 0.45 * (y1 - y0))  # room for the legend above the traces
        ax.legend(loc="upper center", ncol=3, fontsize=8)
    fig.savefig(FIG / "interference_chirp.png")
    plt.close(fig)


def fig_maps(plt, cfg, results, titles):
    """Range-Doppler maps on one colour scale (set by the clean frame), with the points."""
    dbs = [10 * np.log10(res.power + 1e-12) for res in results]
    vmin, vmax = np.percentile(dbs[0], 30), dbs[0].max()
    r = range_axis(cfg, results[0].power.shape[0])
    v = speed_axis(cfg, results[0].power.shape[1])
    fig, axs = plt.subplots(1, 3, figsize=(15, 4.8), sharey=True, constrained_layout=True)
    for ax, db, res, title in zip(axs, dbs, results, titles, strict=True):
        im = ax.imshow(
            db,
            origin="lower",
            aspect="auto",
            cmap="viridis",
            extent=[v[0], v[-1], r[0], r[-1]],
            vmin=vmin,
            vmax=vmax,
        )
        pts = res.points
        if len(pts):
            ax.scatter(
                pts["speed_mps"],
                pts["range_m"],
                s=14,
                facecolors="none",
                edgecolors="white",
                linewidths=0.8,
            )
        ax.set_title(f"{title}\n{len(pts)} points")
        ax.set_xlabel("Radial speed (m/s)")
        ax.grid(False)
    axs[0].set_ylabel("Range (m)")
    fig.colorbar(im, ax=axs, fraction=0.025, pad=0.01).set_label("Power (dB), one scale")
    fig.savefig(FIG / "interference_before_after.png")
    plt.close(fig)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--sequence", default="2019_04_30_mlms000")
    ap.add_argument("--frame", type=int, default=300)
    ap.add_argument("--inr", type=float, default=None, help="chirp figure; default: headline")
    ap.add_argument("--map-inr", type=float, default=40.0, help="range-Doppler figure")
    ap.add_argument("--detector", default="residual", choices=["chip", "residual"])
    ap.add_argument("--repair", default="ar", choices=list(REPAIRS))
    args = ap.parse_args()
    if args.sequence not in split_sequences("tuning"):
        raise SystemExit(f"{args.sequence} is not a tuning-day recording")
    plt = use_style()
    FIG.mkdir(parents=True, exist_ok=True)
    cfg = load_config()
    icfg = load_interference_config()
    rx = Receiver.from_config(cfg, icfg)
    inr = icfg["headline"]["inr_db"] if args.inr is None else args.inr

    paths = frame_paths(sequence_dir(args.sequence))
    pick = np.unique(np.linspace(0, len(paths) - 1, icfg["noise"]["frames_per_recording"]))
    sigma2 = noise_power((load_frame(paths[int(i)]) for i in pick.round()), rx)
    src = [p for p in paths if frame_number(p) == args.frame]
    if not src:
        raise SystemExit(f"frame {args.frame} not found")
    clean = load_frame(src[0])
    u_cube, info = frame_interference(cfg, rx, icfg, args.sequence, args.frame)
    interfered, truth = inject(clean, u_cube, inr, sigma2)
    if not truth.any():
        raise SystemExit("no sample of this frame is hit at this level; pick another frame")

    masks = {
        "chip-style": detect(interfered, icfg, "chip", args.repair),
        "residual": detect(interfered, icfg, "residual", args.repair),
    }
    repaired = {
        name: repair(interfered, truth, name, **repair_params(icfg, name)) for name in REPAIRS
    }
    loop, tx = pick_chirp(truth)
    n_it = info["count"]
    fig_chirp(
        plt,
        clean,
        interfered,
        truth,
        masks,
        repaired,
        loop,
        tx,
        f"Chirp {loop} of TX{tx + 1}, receiver 1: {n_it} other radar{'s' * (n_it > 1)} "
        f"at INR {inr:g} dB",
    )

    chain = named_settings(CHAIN)
    inr = args.map_inr
    interfered, truth = inject(clean, u_cube, inr, sigma2)
    mask = detect(interfered, icfg, args.detector, args.repair)
    fixed = repair(interfered, mask, args.repair, **repair_params(icfg, args.repair))
    det_name = "chip-style" if args.detector == "chip" else "residual"
    results = [process_frame(f, cfg, chain, args.frame) for f in (clean, interfered, fixed)]
    fig_maps(
        plt,
        cfg,
        results,
        [
            "Clean frame",
            f"Interfered, INR {inr:g} dB, no repair",
            f"{det_name.capitalize()} detector, {REPAIR_NAMES[args.repair]} repair",
        ],
    )
    print(
        f"{args.sequence} frame {args.frame}: {n_it} interferers, {info['crossings']} crossings; "
        f"wrote interference_chirp.png and interference_before_after.png"
    )


if __name__ == "__main__":
    main()
