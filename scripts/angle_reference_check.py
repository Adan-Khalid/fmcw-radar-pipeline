"""Which angle is right for a moving object: with the TDM correction, without it, or the label?

TX2 fires one chirp after TX1, so on a moving object the TX2 half of the virtual array
carries an extra phase pi f (f: Doppler phase step per loop, in cycles). An 8-antenna angle
that ignores it is wrong by an amount that grows with radial speed. The four receivers of ONE
transmitter sample the same chirp, so the angle from them cannot contain that phase. It is
coarser, but it is a reference that needs neither the labels nor a camera.

For every strong moving point (SNR at least 20 dB, 0.5 m/s or faster, within 40 degrees):

- jump:    phase step between the two halves of the array, beyond the step inside each half.
           Slope against pi f: 1 if the motion phase is in the recordings, 0 if it is not.
           Points below 4 m/s only: a car faster than the radar's 8.08 m/s limit wraps around
           to another speed, and its phase is then off by pi. No labels are used.
- azimuth: 8-antenna azimuth, without and with the TDM correction, minus the one-transmitter
           azimuth; slope against radial speed. 0 is right.
- label:   label azimuth minus the one-transmitter azimuth, for points within 2.5 m of a
           labelled object whose labelled radial speed agrees within 1 m/s; slope against
           speed. 0 if the label is independent of the radar's motion phase.

at_zero_speed_deg is the constant part of each difference: the fixed phase step between the
two halves (scripts/receiver_phase_check.py) moves the 8-antenna angle against the
one-transmitter angle, and nothing here says which of the two is right about that constant.

Slopes are robust line fits (points further than 3 robust deviations dropped); 95 % intervals
resample whole recordings. The decision (docs/DECISIONS.md D12) rests on the tuning days; the
test days are shown as a repeat. A simulated frame set with the motion phase is the control.

Writes reports/checks/angle_reference.csv and reports/figures/angle_reference.png.
Usage: python scripts/angle_reference_check.py [--step 10] [--workers 2]
"""

from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace

import numpy as np
from run_pipeline import split_sequences

from fmcwpipe.config import load_config
from fmcwpipe.evaluate import label_range_azimuth, label_speeds
from fmcwpipe.io import frame_number, frame_paths, load_frame, load_sequence_labels, sequence_dir
from fmcwpipe.mimo import virtual_array
from fmcwpipe.pipeline import process_frame
from fmcwpipe.pointcloud import detections_to_points
from fmcwpipe.rangedoppler import doppler_fft, range_fft
from fmcwpipe.reporting import CACHE, REPORTS, named_settings, use_style, write_csv
from fmcwpipe.simulate import Target, simulate_frame

SEED = 2026
MIN_SPEED, MIN_SNR_DB, MAX_AZ = 0.5, 20.0, 40.0
JUMP_MAX_SPEED = 4.0
LABEL_GATE_M, LABEL_SPEED_TOL = 2.5, 1.0
N_BOOT = 1000
ANGLES = {
    "azimuth_without_correction": "8 antennas, no correction",
    "azimuth_with_correction": "8 antennas, TDM correction",
    "label_azimuth": "label",
}


def measure(frame, cfg, s):
    """Columns pi f, jump (rad), radial speed, x, y, then azimuths (degrees): without the
    correction, with it, and from the receivers of one transmitter at a time."""
    off = replace(s, tdm_correction=False)
    res = process_frame(frame, cfg, off)
    rdv = virtual_array(doppler_fft(range_fft(frame, s.range_window), s.doppler_window))
    p0 = res.points
    p1 = detections_to_points(
        rdv,
        res.power,
        res.noise,
        res.mask,
        cfg,
        s.angle_nfft,
        s.angle_window,
        True,
        s.interpolate,
        0,
        s.coupling_correction,
    )
    keep = (
        (np.abs(p0["speed_mps"]) >= MIN_SPEED)
        & (p0["snr_db"] >= MIN_SNR_DB)
        & (np.abs(p0["azimuth_deg"]) <= MAX_AZ)
    )
    p0, p1 = p0[keep], p1[keep]
    x = rdv[p0["range_bin"], p0["doppler_bin"], :]
    n = cfg.n_rx
    inside = np.concatenate(
        [x[:, 1:n] * np.conj(x[:, : n - 1]), x[:, n + 1 :] * np.conj(x[:, n:-1])], axis=1
    )
    psi = np.angle(inside.sum(axis=1))  # phase step per antenna, same transmitter only
    jump = np.angle(x[:, n] * np.conj(x[:, n - 1]) * np.exp(-1j * psi))
    cycles = p0["speed_mps"].astype(float) * 2 * cfg.chirp_repetition_s / cfg.wavelength_m
    one_tx = np.degrees(np.arcsin(np.clip(psi / (2 * np.pi * cfg.rx_spacing_wavelengths), -1, 1)))
    return np.column_stack(
        [
            np.pi * cycles,
            jump,
            p0["speed_mps"],
            p0["x_m"],
            p0["y_m"],
            p0["azimuth_deg"],
            p1["azimuth_deg"],
            one_tx,
        ]
    )


def recording_points(job):
    """measure() for every step-th frame of a recording, plus the matched label azimuth (NaN
    without a match). Kept in data/cache/angle_reference/, because reading the raw frames is
    the slow part; delete that folder after a change to measure()."""
    seq, step = job
    cached = CACHE / "angle_reference" / f"step{step}" / f"{seq}.npy"
    if cached.exists():
        return seq, np.load(cached)
    cfg = load_config()
    s = named_settings("final")
    folder = sequence_dir(seq)
    paths = frame_paths(folder)
    labels = load_sequence_labels(folder, [frame_number(p) for p in paths])
    speeds = label_speeds(labels, cfg.frame_period_s)
    out = []
    for path in paths[::step]:
        k = frame_number(path)
        m = measure(load_frame(path), cfg, s)
        extra = np.full((len(m), 1), np.nan)
        lab = labels.get(k)
        if lab is not None and len(lab) and len(m):
            az = label_range_azimuth(lab)[1]
            v_lab = np.array([speeds.get((k, int(u)), (np.nan, np.nan))[0] for u in lab["uid"]])
            d = np.hypot(m[:, 3:4] - lab["px"][None, :], m[:, 4:5] - lab["py"][None, :])
            j = np.argmin(d, axis=1)
            ok = (d[np.arange(len(m)), j] <= LABEL_GATE_M) & (
                np.abs(v_lab[j] - m[:, 2]) <= LABEL_SPEED_TOL
            )
            extra[ok, 0] = az[j[ok]]
        out.append(np.hstack([m, extra]))
    points = np.vstack(out) if out else np.zeros((0, 9))
    cached.parent.mkdir(parents=True, exist_ok=True)
    np.save(cached, points)
    return seq, points


def wrap(a):
    return np.angle(np.exp(1j * np.asarray(a)))


def robust_slope(x, y):
    """(slope, intercept, kept points) of a line fit that drops outliers and refits."""
    keep = np.ones(len(x), dtype=bool)
    c = np.zeros(2)
    for _ in range(6):
        c = np.polyfit(x[keep], y[keep], 1)
        r = y - np.polyval(c, x)
        sd = 1.4826 * np.median(np.abs(r[keep] - np.median(r[keep])))
        keep = np.abs(r) <= 3 * max(sd, 1e-6)
    return c[0], c[1], keep


def slope_with_interval(groups):
    """Slope over all groups together, its 95 % interval (resampling groups), the points
    kept, the groups used and the value of the line at zero."""
    groups = [g for g in groups if len(g[0])]
    x = np.concatenate([g[0] for g in groups])
    y = np.concatenate([g[1] for g in groups])
    slope, at_zero, keep = robust_slope(x, y)
    owner = np.concatenate([np.full(len(g[0]), i) for i, g in enumerate(groups)])
    parts = [np.flatnonzero(keep & (owner == i)) for i in range(len(groups))]
    parts = [p for p in parts if len(p)]
    rng = np.random.default_rng(SEED)
    boot = []
    for _ in range(N_BOOT):
        i = np.concatenate([parts[j] for j in rng.integers(0, len(parts), len(parts))])
        boot.append(np.polyfit(x[i], y[i], 1)[0])
    lo, hi = np.percentile(boot, [2.5, 97.5])
    return float(slope), float(lo), float(hi), int(keep.sum()), len(parts), float(at_zero)


def jump_groups(data):
    """Jump minus its fixed offset, so that a line fit does not cross the +-pi wrap."""
    sel = [d[np.abs(d[:, 2]) <= JUMP_MAX_SPEED] for d in data]
    allp = np.vstack(sel)
    grid = np.linspace(-0.5, 1.5, 201)
    fits = [np.abs(np.mean(np.exp(1j * (allp[:, 1] - g * allp[:, 0])))) for g in grid]
    g = grid[int(np.argmax(fits))]
    b = np.angle(np.mean(np.exp(1j * (allp[:, 1] - g * allp[:, 0]))))
    return [(d[:, 0], g * d[:, 0] + wrap(d[:, 1] - g * d[:, 0] - b)) for d in sel], float(b)


def simulated_control(cfg, s, n=60):
    rng = np.random.default_rng(SEED)
    out = []
    for _ in range(n):
        tgt = Target(rng.uniform(3, 25), rng.uniform(-7.5, 7.5), rng.uniform(-35, 35), -15.0)
        m = measure(simulate_frame(cfg, [tgt], rng=rng, tdm_motion=True), cfg, s)
        out.append(np.hstack([m, np.full((len(m), 1), np.nan)]))
    return out


def summarise(name, unit, data):
    groups, offset = jump_groups(data)
    v, lo, hi, n, g, _ = slope_with_interval(groups)
    rows = [
        dict(data=name, measure="jump_slope", value=v, ci_low=lo, ci_high=hi, unit="rad per rad"),
        dict(data=name, measure="jump_offset", value=offset, unit="rad"),
    ]
    rows[0].update(points=n, groups=g, resampled=unit)
    for col, measure_name in ((5, "azimuth_without_correction"), (6, "azimuth_with_correction")):
        v, lo, hi, n, g, b = slope_with_interval([(d[:, 2], d[:, col] - d[:, 7]) for d in data])
        rows.append(dict(data=name, measure=measure_name, value=v, ci_low=lo, ci_high=hi))
        rows[-1].update(unit="deg per m/s", points=n, groups=g, resampled=unit)
        rows[-1]["at_zero_speed_deg"] = b
    if any(np.isfinite(d[:, 8]).any() for d in data):
        lab = [d[np.isfinite(d[:, 8])] for d in data]
        v, lo, hi, n, g, b = slope_with_interval([(d[:, 2], d[:, 8] - d[:, 7]) for d in lab])
        rows.append(dict(data=name, measure="label_azimuth", value=v, ci_low=lo, ci_high=hi))
        rows[-1].update(unit="deg per m/s", points=n, groups=g, resampled=unit)
        rows[-1]["at_zero_speed_deg"] = b
    return rows


def figure(tuning, test):
    plt = use_style()
    fig, axes = plt.subplots(1, 3, figsize=(12.5, 4.0), layout="constrained")
    both = np.vstack(tuning + test)
    ax = axes[0]
    ax.hexbin(both[:, 0], both[:, 1], gridsize=45, cmap="Greys", mincnt=1, bins="log")
    groups, b = jump_groups(tuning)
    xs = np.linspace(-np.pi / 2, np.pi / 2, 50)
    ax.plot(xs, xs + b, color="#d1495b", lw=1.6, label=f"motion phase present: pi f {b:+.2f}")
    ax.axhline(b, color="#1f5fa8", lw=1.4, ls="--", label="motion phase removed")
    ax.set_xlabel("Extra phase expected on TX2, pi f (rad)")
    ax.set_ylabel("Phase jump between the halves (rad)")
    ax.set_title("No labels used, tuning and test days")
    ax.legend(fontsize=8, loc="lower right")
    colours = ("#1f5fa8", "#2a9d8f", "#d1495b")
    bins = np.arange(-8, 8.01, 1.0)
    for ax, data, title in ((axes[1], tuning, "Tuning days"), (axes[2], test, "Test days")):
        d = np.vstack(data)
        for col, label, colour in zip((5, 6, 8), ANGLES.values(), colours, strict=True):
            y = d[:, col] - d[:, 7]
            mid, med = [], []
            for lo, hi in zip(bins[:-1], bins[1:], strict=True):
                sel = (d[:, 2] >= lo) & (d[:, 2] < hi) & np.isfinite(y)
                if sel.sum() >= 15:
                    mid.append((lo + hi) / 2)
                    med.append(np.median(y[sel]))
            ax.plot(mid, med, "o-", label=label, color=colour)
        lo, hi = ax.get_ylim()
        ax.set_ylim(lo, hi + 0.35 * (hi - lo))  # room for the legend
        ax.set_xlabel("Radial speed (m/s)")
        ax.set_ylabel("Azimuth minus one-transmitter azimuth (deg)")
        ax.set_title(f"{title}: medians per 1 m/s")
        ax.legend(fontsize=8, loc="upper left")
    fig.savefig(REPORTS / "figures" / "angle_reference.png")
    plt.close(fig)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--step", type=int, default=10, help="use every N-th frame")
    ap.add_argument("--workers", type=int, default=2)
    args = ap.parse_args()
    cfg = load_config()
    rows, data = [], {}
    with ProcessPoolExecutor(max_workers=args.workers) as ex:
        for split in ("tuning", "test"):
            jobs = [(q, args.step) for q in split_sequences(split)]
            data[split] = [m for _, m in ex.map(recording_points, jobs)]
            rows += summarise(f"{split} days", "recordings", data[split])
    rows += summarise(
        "simulated, motion phase present",
        "targets",
        simulated_control(cfg, named_settings("final")),
    )
    fields = "data measure value ci_low ci_high unit points groups resampled".split()
    fields.append("at_zero_speed_deg")
    write_csv(REPORTS / "checks" / "angle_reference.csv", rows, fields)
    for r in rows:
        print({k: (round(v, 3) if isinstance(v, float) else v) for k, v in r.items()})
    figure(data["tuning"], data["test"])


if __name__ == "__main__":
    main()
