"""Figures for the README and the report, from the recordings and the reports/ files.

Writes to reports/figures/ (hero and social preview to assets/):
  pipeline_stages.png  one frame through every stage
  assets/hero.png      camera, range-Doppler map and point cloud with labels
  comparison.png       design choices on the tuning days
  tdm_real.png         angle error against speed, four TDM variants (tuning days)
  cfar_operating_curve.png  found against stray points, CA and OS over a Pfa sweep
  errors_test.png      range, angle and speed errors on the held-out days
  snr_vs_range.png     measured SNR of labelled objects against the link budget

Usage: python scripts/make_figures.py [--settings final] [--sequence S --frame K]
"""

from __future__ import annotations

import argparse
import csv
from collections import defaultdict

import numpy as np
import yaml
from matplotlib.patches import Rectangle
from radar_limits import processing_loss_db, snr_per_channel_db

from fmcwpipe.config import REPO_ROOT, load_config
from fmcwpipe.evaluate import GATE_M, MAIN_CLASSES
from fmcwpipe.io import image_path, label_path, load_frame, load_labels, sequence_dir
from fmcwpipe.mimo import angle_axis_deg, angle_fft, virtual_array
from fmcwpipe.pipeline import load_settings, process_frame
from fmcwpipe.rangedoppler import doppler_fft, range_axis, range_fft, speed_axis
from fmcwpipe.reporting import CACHE, REPORTS, read_csv, settings_path, use_style

FIG = REPORTS / "figures"
CLASS_COLOURS = {0: "#d1495b", 80: "#e9a23b", 2: "#1f5fa8"}
CLASS_LABEL = {0: "pedestrian", 80: "cyclist", 2: "car"}


def load_rows(split: str, name: str) -> list[dict]:
    path = CACHE / "eval" / split / f"{name}_rows.csv"
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def _f(x):
    return float(x) if x not in ("", None) else np.nan


def pick_frame(rows: list[dict]) -> tuple[str, int]:
    """Test-day frame with the most speed-matched moving objects, preferring mixed classes."""
    score = defaultdict(lambda: [set(), 0])
    for r in rows:
        if r["moving"] == "True" and r["speed_matched"] == "True" and int(r["cls"]) in MAIN_CLASSES:
            key = (r["sequence"], int(r["frame"]))
            score[key][0].add(int(r["cls"]))
            score[key][1] += 1
    best = max(score.items(), key=lambda kv: (len(kv[1][0]), kv[1][1], -kv[0][1]))
    return best[0]


def draw_labels(ax, labels, show_text=True):
    for lab in labels:
        cls = int(lab["cls"])
        colour = CLASS_COLOURS.get(cls, "#7f7f7f")
        w, ln = float(lab["wid"]), float(lab["len"])
        ax.add_patch(
            Rectangle((lab["px"] - w / 2, lab["py"] - ln / 2), w, ln, fill=False, ec=colour, lw=1.4)
        )
        if show_text:
            right = lab["px"] > 8.0
            ax.text(
                lab["px"] - w / 2 - 0.3 if right else lab["px"] + w / 2 + 0.3,
                lab["py"],
                CLASS_LABEL.get(cls, ""),
                color=colour,
                fontsize=8,
                va="center",
                ha="right" if right else "left",
            )


SPEED_SCALE = 3.0  # m/s: colour saturates here so walkers and cyclists stand out


def birdseye(ax, pts, labels, cfg, title="Point cloud and labelled objects"):
    """Static points (|v| < 0.3 m/s) small and grey; moving points coloured by speed."""
    moving = np.abs(pts["speed_mps"]) >= 0.3
    ax.scatter(
        pts["x_m"][~moving],
        pts["y_m"][~moving],
        s=10,
        color="#c8c8c8",
        edgecolors="none",
        label="static",
    )
    sc = ax.scatter(
        pts["x_m"][moving],
        pts["y_m"][moving],
        c=np.clip(pts["speed_mps"][moving], -SPEED_SCALE, SPEED_SCALE),
        s=26,
        cmap="coolwarm",
        vmin=-SPEED_SCALE,
        vmax=SPEED_SCALE,
        edgecolors="black",
        linewidths=0.3,
    )
    draw_labels(ax, labels)
    ax.set_xlim(-15, 15)
    ax.set_ylim(0, cfg.max_range_m)
    ax.set_aspect("equal")
    ax.set_xlabel("x (m)")
    ax.set_ylabel("y, forward (m)")
    ax.set_title(title)
    return sc


def rd_map(ax, power, cfg, pts=None, title="Range-Doppler map"):
    r = range_axis(cfg, power.shape[0])
    v = speed_axis(cfg, power.shape[1])
    db = 10 * np.log10(power + 1e-12)
    im = ax.imshow(
        db,
        origin="lower",
        aspect="auto",
        cmap="viridis",
        extent=[v[0], v[-1], r[0], r[-1]],
        vmin=np.percentile(db, 30),
        vmax=db.max(),
    )
    if pts is not None and len(pts):
        ax.scatter(
            pts["speed_mps"],
            pts["range_m"],
            s=14,
            facecolors="none",
            edgecolors="white",
            linewidths=0.8,
        )
    ax.set_xlabel("Radial speed (m/s)")
    ax.set_ylabel("Range (m)")
    ax.set_title(title)
    ax.grid(False)
    return im


def camera(ax, seq, frame):
    import matplotlib.image as mpimg

    p = image_path(sequence_dir(seq), frame)
    if p.exists():
        ax.imshow(mpimg.imread(p))
    ax.set_axis_off()
    ax.set_title("Camera (for reference only)")


def fig_hero(plt, cfg, s, seq, frame):
    fr = load_frame(sequence_dir(seq) / "radar_raw_frame" / f"{frame:06d}.mat")
    res = process_frame(fr, cfg, s, frame)
    labels = load_labels(label_path(sequence_dir(seq), frame))
    fig, axs = plt.subplots(1, 3, figsize=(15, 4.8), gridspec_kw={"width_ratios": [1.35, 1, 1]})
    camera(axs[0], seq, frame)
    rd_map(axs[1], res.power, cfg, res.points)
    sc = birdseye(axs[2], res.points, labels, cfg)
    cb = fig.colorbar(sc, ax=axs[2], fraction=0.046, pad=0.02)
    cb.set_label("Radial speed (m/s), moving points")
    fig.suptitle(
        f"One radar frame: 1 MB of raw samples to {len(res.points)} points ({seq}, frame {frame})",
        fontsize=11,
    )
    for out in (REPO_ROOT / "assets" / "hero.png",):
        fig.savefig(out)
    plt.close(fig)


def fig_social(plt, cfg, s, seq, frame):
    """1280 x 640 social preview: title on the left, range-Doppler map and point cloud."""
    fr = load_frame(sequence_dir(seq) / "radar_raw_frame" / f"{frame:06d}.mat")
    res = process_frame(fr, cfg, s, frame)
    labels = load_labels(label_path(sequence_dir(seq), frame))
    fig = plt.figure(figsize=(12.8, 6.4), dpi=100)
    title = [  # the full project title, over four lines so it fits the left column
        "FMCW Radar Pipeline",
        "from Raw ADC to 3D Point Cloud,",
        "Evaluated on Measured",
        "Automotive Data",
    ]
    fig.text(0.04, 0.90, "\n".join(title), fontsize=19, weight="bold", va="top", linespacing=1.3)
    lines = [
        "77 GHz TI AWR1843, 2 TX x 4 RX",
        "range, Doppler, angle, CFAR",
        "checked against simulated truth",
        "and labelled road users",
    ]
    fig.text(0.04, 0.47, "\n".join(lines), fontsize=14, va="top", linespacing=1.5, color="#333333")
    fig.text(0.04, 0.10, "Python and MATLAB", fontsize=13, color="#1f5fa8", weight="bold")
    ax1 = fig.add_axes([0.47, 0.12, 0.21, 0.76])
    ax2 = fig.add_axes([0.73, 0.12, 0.25, 0.76])
    rd_map(ax1, res.power, cfg, res.points)
    birdseye(ax2, res.points, labels, cfg, "Points and labelled objects")
    with plt.rc_context({"savefig.bbox": "standard"}):  # keep exactly 1280 x 640
        fig.savefig(REPO_ROOT / "assets" / "social-preview.png", dpi=100)
    plt.close(fig)


def fig_stages(plt, cfg, s, seq, frame):
    fr = load_frame(sequence_dir(seq) / "radar_raw_frame" / f"{frame:06d}.mat")
    res = process_frame(fr, cfg, s, frame)
    labels = load_labels(label_path(sequence_dir(seq), frame))
    rc = range_fft(fr, s.range_window)
    rdv = virtual_array(doppler_fft(rc, s.doppler_window))
    fig, axs = plt.subplots(2, 3, figsize=(15, 9.4), gridspec_kw={"hspace": 0.42})
    ax = axs[0, 0]
    t = np.arange(cfg.adc_samples) / cfg.sample_rate_hz * 1e6
    ax.plot(t, fr[:, 0, 0, 0].real, lw=1, label="I")
    ax.plot(t, fr[:, 0, 0, 0].imag, lw=1, label="Q")
    ax.set_xlabel("Time within the chirp (us)")
    ax.set_ylabel("ADC counts")
    ax.set_title("1. Raw beat signal, one chirp")
    ax.legend()
    ax = axs[0, 1]
    ax.plot(range_axis(cfg), 20 * np.log10(np.abs(rc[:, 0, 0, 0]) + 1e-9))
    ax.set_xlabel("Range (m)")
    ax.set_ylabel("Amplitude (dB)")
    ax.set_title("2. Range FFT of that chirp")
    rd_map(axs[0, 2], res.power, cfg, None, "3. Doppler FFT: range-Doppler map")
    rd_map(axs[1, 0], res.power, cfg, res.points, f"4. CFAR detections ({len(res.points)})")
    ax = axs[1, 1]
    if len(res.points):
        moving = np.abs(res.points["speed_mps"]) >= 0.3
        snr = (
            np.where(moving, res.points["snr_db"], -np.inf)
            if moving.any()
            else res.points["snr_db"]
        )
        i = int(np.argmax(snr))
        p = res.points[i]
        spec = np.abs(angle_fft(rdv[p["range_bin"], p["doppler_bin"]], 256)) ** 2
        ax.plot(angle_axis_deg(256), 10 * np.log10(spec / spec.max()))
        ax.axvline(p["azimuth_deg"], color="#d1495b", ls="--", lw=1)
        ax.set_title(f"5. Angle FFT, strongest moving point ({p['azimuth_deg']:.1f} deg)")
    ax.set_xlim(-90, 90)
    ax.set_ylim(-40, 2)
    ax.set_xlabel("Azimuth (degrees)")
    ax.set_ylabel("Power (dB)")
    sc = birdseye(axs[1, 2], res.points, labels, cfg, "6. Point cloud with labelled objects")
    fig.colorbar(sc, ax=axs[1, 2], fraction=0.046, pad=0.02).set_label(
        "Radial speed (m/s), moving points"
    )
    fig.savefig(FIG / "pipeline_stages.png")
    plt.close(fig)


def fig_comparison(plt, names, labels):
    rows = {r["settings"]: r for r in read_csv(REPORTS / "real" / "tuning" / "comparison.csv")}
    for r in read_csv(REPORTS / "real" / "tuning" / "found_controls.csv"):
        if r["class"] == "all" and r["settings"] in rows:
            key = "found_05" if r["labels_at"] == "true" else "chance_05"
            rows[r["settings"]][key] = r["found_within_0.5_m"]
    names = [n for n in names if n in rows]
    fig, axs = plt.subplots(1, 3, figsize=(14, 3.8))
    metrics = [
        (
            "found_05",
            "Moving road users with a point\nwithin 0.5 m (higher is better)",
            "chance_05",
        ),
        (
            "moving_points_off_labels_per_frame",
            "Stray moving points per frame\n(away from labels; lower is better)",
            None,
        ),
        (
            "moving_median_abs_azimuth_error_deg",
            "Median angle error, degrees\n(lower is better)",
            None,
        ),
    ]
    y = np.arange(len(names))
    for ax, (key, title, chance_key) in zip(axs, metrics, strict=True):
        vals = [_f(rows[n][key]) for n in names]
        ax.barh(y, vals, color=["#7f7f7f" if n == "baseline" else "#1f5fa8" for n in names])
        if chance_key:
            ch = [_f(rows[n][chance_key]) for n in names]
            ax.scatter(ch, y, marker="|", s=220, color="#d1495b", zorder=3, label="chance level")
            ax.legend(fontsize=7, loc="upper right")
        for yi, v in zip(y, vals, strict=True):
            ax.text(v, yi, f" {v:.3g}", va="center", fontsize=8)
        ax.set_yticks(y)
        ax.set_yticklabels([labels.get(n, n) for n in names] if ax is axs[0] else [])
        ax.invert_yaxis()
        ax.set_title(title)
        ax.grid(axis="y", visible=False)
    fig.suptitle(
        "Design choices on the tuning days (every third frame of 12 recordings)",
        fontsize=11,
        y=1.06,
    )
    fig.savefig(FIG / "comparison.png")
    plt.close(fig)


def fig_tdm_real(plt, cfg):
    """Angle error against labelled speed on the tuning days, four TDM variants."""
    variants = [
        ("cfar_os", "no correction (chosen)"),
        ("tdm_os", "TDM motion correction"),
        ("cal_os", "TX2 phase calibration"),
        ("cal_tdm_os", "calibration + TDM correction"),
    ]
    fig, ax = plt.subplots(figsize=(6.6, 4.0))
    for name, label in variants:
        rows = [
            r
            for r in load_rows("tuning", name)
            if r["detected"] == "True"
            and r["motion"] == "moving"
            and r["speed_known"] == "True"
            and int(r["cls"]) in MAIN_CLASSES
        ]
        v = np.array([_f(r["label_radial_speed_mps"]) for r in rows])
        e = np.array([_f(r["azimuth_strongest_error_deg"]) for r in rows])
        ok = np.isfinite(v) & np.isfinite(e) & (np.abs(v) < cfg.max_speed_mps)
        bins = np.arange(-8, 8.01, 1.0)
        mid, med = [], []
        for a, b in zip(bins[:-1], bins[1:], strict=True):
            sel = ok & (v >= a) & (v < b)
            if sel.sum() >= 30:
                mid.append((a + b) / 2)
                med.append(np.median(e[sel]))
        ax.plot(mid, med, "o-", label=label, lw=2.2 if name == "cfar_os" else 1.4)
    ax.axhline(0, color="black", lw=0.8)
    ax.set_xlabel("Labelled radial speed (m/s)")
    ax.set_ylabel("Median angle error (degrees)")
    ax.set_title("Tuning days: angle error against speed")
    ax.legend(fontsize=8)
    fig.savefig(FIG / "tdm_real.png")
    plt.close(fig)


def fig_operating_curve(plt):
    """Found within 0.5 m against stray moving points, CA and OS over a Pfa sweep."""
    sweep = {r["settings"]: r for r in read_csv(REPORTS / "real" / "tuning" / "cfar_sweep.csv")}
    found = {
        r["settings"]: r
        for r in read_csv(REPORTS / "real" / "tuning" / "found_controls.csv")
        if r["labels_at"] == "true" and r["class"] == "all"
    }
    pfas = ("1e-02", "1e-03", None, "1e-05", "1e-06")
    fig, ax = plt.subplots(figsize=(6.4, 4.0))
    for base, label, colour in (
        ("hann_pad64", "CA-CFAR", "#7f7f7f"),
        ("cfar_os", "OS-CFAR", "#1f5fa8"),
    ):
        xs, ys, tags = [], [], []
        for p in pfas:
            name = base if p is None else f"{base}_pfa{p}"
            if name not in sweep or name not in found:
                continue
            xs.append(_f(sweep[name]["moving_points_off_labels_per_frame"]))
            ys.append(_f(found[name]["found_within_0.5_m"]))
            tags.append("1e-04" if p is None else p)
        ax.plot(xs, ys, "o-", color=colour, label=label)
        for x, y, t in zip(xs, ys, tags, strict=True):
            ax.annotate(
                t, (x, y), textcoords="offset points", xytext=(4, -10), fontsize=7, color=colour
            )
    ax.set_xscale("log")
    ax.set_xlabel("Stray moving points per frame (away from every label)")
    ax.set_ylabel("Moving road users with a point within 0.5 m")
    ax.set_title("Tuning days: detection against false points, design Pfa marked")
    ax.legend()
    fig.savefig(FIG / "cfar_operating_curve.png")
    plt.close(fig)


def fig_errors(plt, name):
    rows = [
        r
        for r in load_rows("test", name)
        if r["detected"] == "True" and r["moving"] == "True" and int(r["cls"]) in MAIN_CLASSES
    ]
    fig, axs = plt.subplots(1, 3, figsize=(14, 3.6))
    specs = [
        ("range_error_m", "Range error (m), beyond ±2 drawn at the edge", (-2, 2)),
        ("azimuth_error_deg", "Angle error (degrees)", (-15, 15)),
        ("speed_error_mps", "Speed error (m/s), beyond ±2 drawn at the edge", (-2, 2)),
    ]
    for ax, (key, xlabel, lim) in zip(axs, specs, strict=True):
        for cls, colour in CLASS_COLOURS.items():
            e = np.array([_f(r[key]) for r in rows if int(r["cls"]) == cls])
            e = e[np.isfinite(e)]
            if len(e):
                ax.hist(
                    np.clip(e, *lim),
                    bins=60,
                    range=lim,
                    histtype="step",
                    color=colour,
                    lw=1.4,
                    density=True,
                    label=f"{CLASS_LABEL[cls]} (median |e| {np.median(np.abs(e)):.2g})",
                )
        ax.set_xlabel(xlabel)
        ax.set_ylabel("Density")
        ax.legend(fontsize=7)
    fig.suptitle("Held-out days: errors of moving objects against labelled positions", fontsize=11)
    fig.savefig(FIG / "errors_test.png")
    plt.close(fig)


def fig_snr(plt, cfg, s, name):
    with open(REPO_ROOT / "configs" / "link_budget.yaml", encoding="utf-8") as fh:
        lb = yaml.safe_load(fh)
    loss = (
        processing_loss_db(s.range_window, cfg.adc_samples)
        + processing_loss_db(s.doppler_window, cfg.loops)
        + lb["other_losses_db"]
    )
    rows = [
        r
        for r in load_rows("test", name)
        if r["detected"] == "True"
        and r["speed_matched"] == "True"
        and int(r["cls"]) in MAIN_CLASSES
    ]
    fig, ax = plt.subplots(figsize=(6.6, 4.0))
    for cls, colour in CLASS_COLOURS.items():
        sel = [r for r in rows if int(r["cls"]) == cls]
        ax.scatter(
            [_f(r["label_range_m"]) for r in sel],
            [_f(r["snr_db"]) for r in sel],
            s=3,
            color=colour,
            alpha=0.25,
            edgecolors="none",
            label=f"{CLASS_LABEL[cls]}, measured",
        )
    r = np.linspace(1, cfg.max_range_m, 200)
    for rcs, ls in ((-5, ":"), (10, "--")):
        ax.plot(
            r,
            snr_per_channel_db(r, rcs, cfg, lb, loss),
            color="black",
            ls=ls,
            lw=1,
            label=f"link budget, {rcs:+d} dBsm",
        )
    ax.set_xlabel("Labelled range (m)")
    ax.set_ylabel("SNR over the local CFAR background (dB)")
    ax.set_title("Measured SNR against the thermal-noise link budget")
    ax.legend(fontsize=7, markerscale=4)
    fig.savefig(FIG / "snr_vs_range.png")
    plt.close(fig)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--settings", default="final")
    ap.add_argument("--sequence", default="2019_05_09_mlms003", help="held-out frame to draw")
    ap.add_argument("--frame", type=int, default=576, help="use --frame -1 to pick one")
    ap.add_argument("--only", nargs="*", help="subset of figure names")
    args = ap.parse_args()
    plt = use_style()
    FIG.mkdir(parents=True, exist_ok=True)
    cfg = load_config()
    s = load_settings(settings_path(args.settings))
    want = set(
        args.only or ["hero", "stages", "social", "comparison", "tdm", "operating", "errors", "snr"]
    )
    seq, frame = args.sequence, args.frame
    if frame is not None and frame < 0 and want & {"hero", "stages", "social"}:
        seq, frame = pick_frame(load_rows("test", args.settings))
        print("picked", seq, frame)
    if "hero" in want:
        fig_hero(plt, cfg, s, seq, frame)
    if "stages" in want:
        fig_stages(plt, cfg, s, seq, frame)
    if "social" in want:
        fig_social(plt, cfg, s, seq, frame)
    if "comparison" in want:
        with open(REPO_ROOT / "configs" / "comparison_labels.yaml", encoding="utf-8") as fh:
            labels = yaml.safe_load(fh)
        fig_comparison(plt, list(labels), labels)
    if "tdm" in want:
        fig_tdm_real(plt, cfg)
    if "operating" in want:
        fig_operating_curve(plt)
    if "errors" in want:
        fig_errors(plt, args.settings)
    if "snr" in want:
        fig_snr(plt, cfg, s, args.settings)
    _ = GATE_M


if __name__ == "__main__":
    main()
