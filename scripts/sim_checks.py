"""Checks against simulated truth: every number here has a known right answer.

Writes to reports/sim/ and reports/figures/:
  windows.csv, sim_windows.png             sidelobes, ghost points and masking per window
  angle_padding.csv, sim_angle_padding.png angle error against zero padding and interpolation
  tdm_correction.csv, sim_tdm.png          angle error against speed, TDM correction on and off
  accuracy_vs_snr.csv, sim_accuracy.png    detection and error against SNR, with the
                                           Cramer-Rao bound (final settings)
  error_floor.csv                          high-SNR range error, moving and stationary targets
  cfar_false_alarms.csv                    measured false-alarm rate in noise-only frames,
                                           Hann windows and no windows

Usage: python scripts/sim_checks.py [--settings final] [--quick] [--only accuracy ...]
"""

from __future__ import annotations

import argparse
from dataclasses import replace

import numpy as np

from fmcwpipe.cfar import ca_cfar_2d, os_cfar_2d
from fmcwpipe.config import load_config
from fmcwpipe.mimo import virtual_array
from fmcwpipe.pipeline import Settings, load_settings, process_frame
from fmcwpipe.pointcloud import detections_to_points
from fmcwpipe.rangedoppler import (
    WINDOW_NAMES,
    doppler_fft,
    get_window,
    range_axis,
    range_fft,
)
from fmcwpipe.reporting import REPORTS, settings_path, use_style, write_csv
from fmcwpipe.simulate import Target, simulate_frame

SIM = REPORTS / "sim"
FIG = REPORTS / "figures"
SEED = 2026


def window_shape(name: str, n: int = 128, pad: int = 64):
    """Peak sidelobe level, 3 dB width and processing loss of one window."""
    w = get_window(name, n)
    spec = np.abs(np.fft.fft(w, n * pad)) / w.sum()
    db = 20 * np.log10(spec + 1e-15)
    half = db[: n * pad // 2]
    first_null = np.argmax(np.diff(half) > 0)  # end of the main lobe
    psl = half[first_null:].max()
    width_3db = 2 * np.argmax(half < -3.0) / pad
    loss = 10 * np.log10(n * np.sum(w**2) / np.sum(w) ** 2)
    return psl, width_3db, loss


def nearest(points, r, v, gate_r=0.3, gate_v=0.2):
    """The point closest to (r, v) if it lies inside the gates, else None."""
    if len(points) == 0:
        return None
    d = np.hypot((points["range_m"] - r) / gate_r, (points["speed_mps"] - v) / gate_v)
    i = np.argmin(d)
    return points[i] if d[i] <= 1.0 else None


def check_windows(cfg, base: Settings, n_seeds: int):
    """Window trade-offs on simulated frames.

    OS-CFAR is used here so that a strong neighbour does not raise the threshold
    (that is CFAR masking, a different effect); only the window changes.
    """
    rows = []
    rb, vb = cfg.range_resolution_m, cfg.speed_resolution_mps
    shift = cfg.active_time_s / 2  # mid-frame range offset per m/s
    profiles = {}
    for name in WINDOW_NAMES:
        s = replace(base, range_window=name, doppler_window=name, cfar="os", pfa=1e-4)
        psl, width, loss = window_shape(name)
        weak_found = 0
        ghosts = []
        for seed in range(n_seeds):
            rng = np.random.default_rng(SEED + seed)
            # A strong target alone: points that are not the target are sidelobe ghosts.
            strong = Target(10.0, 1.0, 0.0, 10.0)
            pts = process_frame(simulate_frame(cfg, [strong], rng=rng), cfg, s).points
            far = (np.abs(pts["range_m"] - 10.0 - shift) > 1.5 * rb) | (
                np.abs(pts["speed_mps"] - 1.0) > 1.5 * vb
            )
            ghosts.append(int(far.sum()))
            # The same target with a 40 dB weaker one 6 range bins further, same speed.
            weak = Target(10.0 + 6 * rb, 1.0, 0.0, -30.0)
            pts = process_frame(simulate_frame(cfg, [strong, weak], rng=rng), cfg, s).points
            weak_found += nearest(pts, weak.range_m + shift, 1.0, 0.4 * rb, 0.5 * vb) is not None
            if seed == 0:
                frame = simulate_frame(cfg, [strong, weak], rng=rng)
                dop = doppler_fft(range_fft(frame, name), name)
                di = int(np.argmax(np.abs(dop[45, :, 0, 0])))
                profiles[name] = 10 * np.log10(np.abs(dop[:, di, 0, 0]) ** 2 + 1e-12)
        rows.append(
            {
                "window": name,
                "peak_sidelobe_db": psl,
                "mainlobe_3db_width_bins": width,
                "processing_loss_db": loss,
                "ghost_points_per_strong_target": float(np.mean(ghosts)),
                "weak_target_found_rate": weak_found / n_seeds,
                "trials": n_seeds,
            }
        )
    write_csv(SIM / "windows.csv", rows)

    plt = use_style()
    fig, ax = plt.subplots(figsize=(6.4, 3.6))
    r = range_axis(cfg)
    for name in ("rect", "hann", "blackman"):
        prof = profiles[name] - profiles[name].max()
        ax.plot(r, prof, label=name)
    ax.axvline(10.0 + 6 * rb, color="black", ls=":", lw=1)
    ax.text(10.0 + 6 * rb + 0.2, -10, "40 dB weaker\ntarget", fontsize=8)
    ax.set_xlim(5, 16)
    ax.set_ylim(-90, 5)
    ax.set_xlabel("Range (m)")
    ax.set_ylabel("Power (dB, strongest = 0)")
    ax.set_title("Window sidelobes hide or reveal a weak target")
    ax.legend()
    fig.savefig(FIG / "sim_windows.png")
    plt.close(fig)
    return rows


def check_angle_padding(cfg, base: Settings, n_trials: int):
    rng = np.random.default_rng(SEED)
    configs = [(n, interp) for n in (8, 16, 32, 64, 128, 256) for interp in (False, True)]
    errs = {c: [] for c in configs}
    for _ in range(n_trials):
        az = rng.uniform(-50, 50)
        tgt = Target(rng.uniform(3, 25), rng.uniform(-6, 6), az, -15.0)
        frame = simulate_frame(cfg, [tgt], rng=rng, tdm_motion=False)
        rdv = virtual_array(doppler_fft(range_fft(frame, base.range_window), base.doppler_window))
        power = (np.abs(rdv) ** 2).sum(-1)
        ri, di = np.unravel_index(np.argmax(power), power.shape)
        mask = np.zeros_like(power, dtype=bool)
        mask[ri, di] = True
        noise = np.ones_like(power)
        for n, interp in configs:
            p = detections_to_points(rdv, power, noise, mask, cfg, n, "rect", False, interp)
            errs[(n, interp)].append(p["azimuth_deg"][0] - az)
    rows = []
    for (n, interp), e in errs.items():
        e = np.asarray(e)
        rows.append(
            {
                "angle_nfft": n,
                "interpolate": interp,
                "rms_error_deg": np.sqrt(np.mean(e**2)),
                "median_abs_error_deg": np.median(np.abs(e)),
                "trials": n_trials,
            }
        )
    write_csv(SIM / "angle_padding.csv", rows)

    plt = use_style()
    fig, ax = plt.subplots(figsize=(5.6, 3.4))
    for interp, label in ((False, "peak bin only"), (True, "with parabolic interpolation")):
        sel = [r for r in rows if r["interpolate"] == interp]
        ax.plot(
            [r["angle_nfft"] for r in sel], [r["rms_error_deg"] for r in sel], "o-", label=label
        )
    ax.set_xscale("log", base=2)
    ax.set_xlabel("Angle FFT size (8 antennas, zero padded)")
    ax.set_ylabel("RMS angle error (degrees)")
    ax.set_title("Zero padding and interpolation in the angle FFT")
    ax.legend()
    fig.savefig(FIG / "sim_angle_padding.png")
    plt.close(fig)
    return rows


def check_tdm(cfg, base: Settings):
    s = replace(base, angle_nfft=256, interpolate=True)
    rows = []
    for v in np.arange(-16.0, 16.01, 0.5):
        out = {"speed_mps": v}
        for hw_motion in (True, False):
            frame = simulate_frame(
                cfg, [Target(12.0, v, 20.0, 0.0)], noise_std=0.0, tdm_motion=hw_motion
            )
            for corr in (False, True):
                pts = process_frame(frame, cfg, replace(s, tdm_correction=corr)).points
                best = pts[np.argmax(pts["snr_db"])]
                hw = "motion" if hw_motion else "no_motion"
                key = f"error_deg_{hw}_{'corr' if corr else 'raw'}"
                out[key] = float(best["azimuth_deg"] - 20.0)
        rows.append(out)
    write_csv(SIM / "tdm_correction.csv", rows)

    plt = use_style()
    fig, ax = plt.subplots(figsize=(6.0, 3.4))
    v = [r["speed_mps"] for r in rows]
    ax.plot(v, [r["error_deg_motion_raw"] for r in rows], label="no correction")
    ax.plot(v, [r["error_deg_motion_corr"] for r in rows], label="with TDM correction")
    for x in (-cfg.max_speed_mps, cfg.max_speed_mps):
        ax.axvline(x, color="#7f7f7f", ls=":", lw=1)
    ax.set_xlabel("Target speed (m/s); dotted lines: +-v_max")
    ax.set_ylabel("Angle error (degrees)")
    ax.set_title("Moving targets bend the angle unless TX2 is corrected")
    ax.legend()
    fig.savefig(FIG / "sim_tdm.png")
    plt.close(fig)
    return rows


def crlb_rms(cfg, snr_db: float, azimuth_deg: float) -> tuple[float, float, float]:
    """Cramer-Rao bound (standard deviation) for range, speed and angle of one point target.

    For a complex tone in white noise with per-sample SNR eta, N samples and M independent
    snapshots (each with its own phase), the frequency in cycles per sample has
    var >= 6 / ((2 pi)^2 eta M N (N^2 - 1)) (Rife and Boorstyn, 1974). Range uses the
    128 samples of a chirp (M = loops x antennas), speed the 255 loops (M = samples x
    antennas), angle the 8 antennas (M = samples x loops). The bound assumes no window and
    a known noise level, so a windowed estimator cannot reach it.
    """
    eta = 10 ** (snr_db / 10)
    ns, nl, nv = cfg.adc_samples, cfg.loops, cfg.n_virtual

    def sd_cycles(n, m):
        return np.sqrt(6.0 / ((2 * np.pi) ** 2 * eta * m * n * (n**2 - 1)))

    sd_range = cfg.c * cfg.sample_rate_hz / (2 * cfg.slope_hz_per_s) * sd_cycles(ns, nl * nv)
    sd_speed = cfg.wavelength_m / (2 * cfg.chirp_repetition_s) * sd_cycles(nl, ns * nv)
    sd_u = sd_cycles(nv, ns * nl) / cfg.rx_spacing_wavelengths  # in sin(azimuth)
    sd_angle = np.degrees(sd_u / np.cos(np.radians(azimuth_deg)))
    return sd_range, sd_speed, sd_angle


def check_accuracy(cfg, s: Settings, n_trials: int):
    rng = np.random.default_rng(SEED + 1)
    rows = []
    for snr in range(-50, 1, 5):
        det, er, ev, ea, cr = 0, [], [], [], []
        for _ in range(n_trials):
            tgt = Target(rng.uniform(2, 27), rng.uniform(-7.5, 7.5), rng.uniform(-45, 45), snr)
            pts = process_frame(
                simulate_frame(cfg, [tgt], rng=rng, tdm_motion=s.tdm_correction), cfg, s
            ).points
            r_mid = tgt.range_m + tgt.speed_mps * cfg.active_time_s / 2
            p = nearest(pts, r_mid, tgt.speed_mps)
            if p is None:
                continue
            det += 1
            er.append(p["range_m"] - r_mid)
            ev.append(p["speed_mps"] - tgt.speed_mps)
            ea.append(p["azimuth_deg"] - tgt.azimuth_deg)
            cr.append(np.square(crlb_rms(cfg, snr, tgt.azimuth_deg)))
        cr = np.sqrt(np.mean(cr, axis=0)) if cr else [np.nan] * 3
        rows.append(
            {
                "snr_per_sample_db": snr,
                "detection_rate": det / n_trials,
                "rms_range_error_m": float(np.sqrt(np.mean(np.square(er)))) if er else np.nan,
                "rms_speed_error_mps": float(np.sqrt(np.mean(np.square(ev)))) if ev else np.nan,
                "rms_angle_error_deg": float(np.sqrt(np.mean(np.square(ea)))) if ea else np.nan,
                "crlb_range_m": float(cr[0]),
                "crlb_speed_mps": float(cr[1]),
                "crlb_angle_deg": float(cr[2]),
                "trials": n_trials,
            }
        )
    write_csv(SIM / "accuracy_vs_snr.csv", rows)

    plt = use_style()
    fig, axs = plt.subplots(1, 4, figsize=(16, 3.6), gridspec_kw={"wspace": 0.38})
    x = [r["snr_per_sample_db"] for r in rows]
    axs[0].plot(x, [r["detection_rate"] for r in rows], "o-")
    axs[0].set_ylabel("Detection rate")
    axs[0].set_title("Detection")
    specs = [
        (axs[1], "rms_range_error_m", "crlb_range_m", 1e3, "Range error (mm)", "Range"),
        (axs[2], "rms_speed_error_mps", "crlb_speed_mps", 1e3, "Speed error (mm/s)", "Speed"),
        (axs[3], "rms_angle_error_deg", "crlb_angle_deg", 1.0, "Angle error (degrees)", "Angle"),
    ]
    for ax, key, bound, scale, ylabel, title in specs:
        ax.plot(x, [r[key] * scale for r in rows], "o-", label="pipeline, RMS")
        ax.plot(x, [r[bound] * scale for r in rows], "k--", lw=1, label="Cramer-Rao bound")
        ax.set_yscale("log")
        ax.set_ylabel(ylabel)
        ax.set_title(title)
        ax.legend(fontsize=8)
    for ax in axs:
        ax.set_xlabel("SNR per raw sample (dB)")
    fig.suptitle("Simulated targets: accuracy against SNR", fontsize=11, y=1.03)
    fig.savefig(FIG / "sim_accuracy.png")
    plt.close(fig)
    return rows


def check_error_floor(cfg, s: Settings, n_trials: int):
    """Why the range error stops falling at high SNR: moving and stationary targets."""
    rows = []
    for label, vmax in (("moving (up to 7.5 m/s)", 7.5), ("stationary", 0.0)):
        rng = np.random.default_rng(SEED + 3)
        er, ev = [], []
        for _ in range(n_trials):
            v = rng.uniform(-vmax, vmax) if vmax else 0.0
            tgt = Target(rng.uniform(2, 27), v, rng.uniform(-45, 45), 0.0)
            pts = process_frame(simulate_frame(cfg, [tgt], rng=rng), cfg, s).points
            r_mid = tgt.range_m + v * cfg.active_time_s / 2
            p = nearest(pts, r_mid, v)
            if p is not None:
                er.append(p["range_m"] - r_mid)
                ev.append(p["speed_mps"] - v)
        rms_r = float(np.sqrt(np.mean(np.square(er))))
        rows.append(
            {
                "targets": label,
                "snr_per_sample_db": 0,
                "rms_range_error_m": rms_r,
                "rms_range_error_bins": rms_r / cfg.range_resolution_m,
                "rms_speed_error_mps": float(np.sqrt(np.mean(np.square(ev)))),
                "trials": len(er),
            }
        )
    write_csv(SIM / "error_floor.csv", rows)
    return rows


def check_false_alarms(cfg, s: Settings, n_frames: int):
    """Measured false-alarm rate in noise-only frames, with Hann and with no windows."""
    rows = []
    valid = range_axis(cfg) >= s.min_range_m
    for window in ("hann", "rect"):
        rng = np.random.default_rng(SEED + 2)
        counts = {}
        total = 0
        for _ in range(n_frames):
            frame = simulate_frame(cfg, [], rng=rng)
            rdv = virtual_array(doppler_fft(range_fft(frame, window), window))
            power = (np.abs(rdv) ** 2).sum(-1)
            total += valid.sum() * power.shape[1]
            for det in ("ca", "os"):
                for pfa in (1e-3, 1e-4):
                    if det == "ca":
                        mask = ca_cfar_2d(power, s.guard, s.train, pfa, cfg.n_virtual)[0]
                    else:
                        mask = os_cfar_2d(
                            power, s.guard, s.train, pfa, cfg.n_virtual, s.os_rank_fraction
                        )[0]
                    counts[(det, pfa)] = counts.get((det, pfa), 0) + mask[valid].sum()
        rows += [
            {
                "cfar": d,
                "design_pfa": p,
                "measured_pfa": c / total,
                "false_alarms": int(c),
                "cells": total,
                "windows": f"{window}/{window}",
            }
            for (d, p), c in counts.items()
        ]
    write_csv(SIM / "cfar_false_alarms.csv", rows)
    return rows


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--settings", default="final")
    ap.add_argument("--quick", action="store_true", help="fewer trials (for a fast look)")
    ap.add_argument("--only", nargs="*", help="run only these checks (names as printed)")
    args = ap.parse_args()
    cfg = load_config()
    s = load_settings(settings_path(args.settings))
    k = 0.2 if args.quick else 1.0
    SIM.mkdir(parents=True, exist_ok=True)
    FIG.mkdir(parents=True, exist_ok=True)
    for name, fn in (
        ("windows", lambda: check_windows(cfg, s, int(20 * k))),
        ("angle padding", lambda: check_angle_padding(cfg, s, int(300 * k))),
        ("tdm", lambda: check_tdm(cfg, s)),
        ("accuracy", lambda: check_accuracy(cfg, s, int(100 * k))),
        ("error floor", lambda: check_error_floor(cfg, s, int(100 * k))),
        ("false alarms", lambda: check_false_alarms(cfg, s, int(20 * k))),
    ):
        if args.only and name not in args.only:
            continue
        rows = fn()
        print(f"--- {name}")
        for r in rows[:14]:
            print({kk: (round(vv, 4) if isinstance(vv, float) else vv) for kk, vv in r.items()})


if __name__ == "__main__":
    main()
