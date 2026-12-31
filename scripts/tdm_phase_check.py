"""Direct test: do the recordings carry the second transmitter's motion phase?

In each chirp loop TX2 fires one chirp after TX1, so a moving target's echo on the TX2
half of the virtual array (antennas 5 to 8) should be rotated by an extra pi * f, where
f is the Doppler phase step per loop in cycles. Across the array the phase otherwise
grows by the same step psi from antenna to antenna, so the extra rotation shows up as
a jump between antenna 4 and antenna 5:

    jump = angle(x5 * conj(x4) * exp(-j psi)),  psi from the steps inside each half.

If the motion phase is present, jump = pi * f (a line of slope 1 against pi * f); if it
was removed before the data were stored, jump = 0. A fixed phase step between the two
halves adds a constant b to either model. Both models are fitted and the one that leaves
the smaller spread wins. b holds any TX2 offset and also the phase of RX1 against RX4,
which meet at this jump; scripts/receiver_phase_check.py looks at the two. The same
measurement on simulated frames with and without the motion phase is the control.

This check keeps points of every speed. A car faster than the radar's 8.08 m/s limit wraps
around to another speed, which puts its jump off by pi, so the fitted slope over all points
is too low. scripts/angle_reference_check.py repeats the measurement below 4 m/s.

Writes reports/checks/tdm_phase.csv and reports/figures/tdm_phase.png.
Usage: python scripts/tdm_phase_check.py [--step 10]
"""

from __future__ import annotations

import argparse

import numpy as np
from run_pipeline import split_sequences

from fmcwpipe.config import load_config
from fmcwpipe.io import frame_paths, load_frame, sequence_dir
from fmcwpipe.mimo import virtual_array
from fmcwpipe.pipeline import process_frame
from fmcwpipe.rangedoppler import doppler_fft, range_fft
from fmcwpipe.reporting import REPORTS, named_settings, use_style, write_csv
from fmcwpipe.simulate import Target, simulate_frame

SEED = 2026


def jumps(frame, cfg, s, min_speed=1.0, min_snr_db=20.0, max_abs_az=40.0):
    """(Doppler cycles per loop, jump in radians) for the strong moving points of a frame."""
    res = process_frame(frame, cfg, s)
    rdv = virtual_array(doppler_fft(range_fft(frame, s.range_window), s.doppler_window))
    p = res.points
    sel = (
        (np.abs(p["speed_mps"]) >= min_speed)
        & (p["snr_db"] >= min_snr_db)
        & (np.abs(p["azimuth_deg"]) <= max_abs_az)
    )
    p = p[sel]
    n_d = rdv.shape[1]
    x = rdv[p["range_bin"], p["doppler_bin"], :]  # (points, 8)
    nrx = cfg.n_rx
    steps = np.concatenate(
        [x[:, 1:nrx] * np.conj(x[:, : nrx - 1]), x[:, nrx + 1 :] * np.conj(x[:, nrx:-1])], axis=1
    )
    psi = np.angle(steps.sum(axis=1))
    jump = np.angle(x[:, nrx] * np.conj(x[:, nrx - 1]) * np.exp(-1j * psi))
    cycles = (p["doppler_bin"].astype(float) - n_d // 2) / n_d
    return cycles, jump


def wrap(a):
    return np.angle(np.exp(1j * np.asarray(a)))


def circ_mean(a):
    return float(np.angle(np.mean(np.exp(1j * np.asarray(a)))))


def circ_std(a):
    """Circular standard deviation in radians."""
    r = np.abs(np.mean(np.exp(1j * np.asarray(a))))
    return float(np.sqrt(-2 * np.log(max(r, 1e-12))))


def compare_models(cycles, jump):
    """Two explanations of the measured jump, each with one constant offset b.

    present:  jump = pi f + b  (TX2 motion phase in the data, plus a fixed channel phase)
    removed:  jump = b         (motion phase removed before storage)
    Returns the fitted offsets, the circular spread of what each model leaves unexplained,
    and the slope of (jump - b_present) against pi f with that offset taken out.
    """
    x = np.pi * cycles
    b_present = circ_mean(jump - x)
    b_removed = circ_mean(jump)
    resid_present = wrap(jump - x - b_present)
    slope = float(np.sum(x * wrap(jump - b_present)) / np.sum(x * x))
    return {
        "offset_if_present_rad": b_present,
        "spread_if_present_rad": circ_std(resid_present),
        "offset_if_removed_rad": b_removed,
        "spread_if_removed_rad": circ_std(wrap(jump - b_removed)),
        "slope_after_offset": slope,
    }


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--settings", default="final_no_tdm")
    ap.add_argument("--step", type=int, default=10, help="use every N-th frame")
    args = ap.parse_args()
    cfg = load_config()
    s = named_settings(args.settings)

    rec_f, rec_j = [], []
    for seq in split_sequences("tuning"):
        for path in frame_paths(sequence_dir(seq))[:: args.step]:
            f, j = jumps(load_frame(path), cfg, s)
            rec_f.append(f)
            rec_j.append(j)
    rec_f, rec_j = np.concatenate(rec_f), np.concatenate(rec_j)

    rng = np.random.default_rng(SEED)
    sim = {}
    for motion in (True, False):
        fs, js = [], []
        for _ in range(60):
            tgt = Target(rng.uniform(3, 25), rng.uniform(-7.5, 7.5), rng.uniform(-35, 35), -15.0)
            if abs(tgt.speed_mps) < 1.0:
                continue
            f, j = jumps(simulate_frame(cfg, [tgt], rng=rng, tdm_motion=motion), cfg, s)
            fs.append(f)
            js.append(j)
        sim[motion] = (np.concatenate(fs), np.concatenate(js))

    rows = [
        {
            "data": "recordings (tuning days)",
            "points": len(rec_f),
            "median_abs_jump_rad": float(np.median(np.abs(rec_j))),
            **compare_models(rec_f, rec_j),
        }
    ]
    for motion, (f, j) in sim.items():
        rows.append(
            {
                "data": f"simulated, motion phase {'present' if motion else 'removed'}",
                "points": len(f),
                "median_abs_jump_rad": float(np.median(np.abs(j))),
                **compare_models(f, j),
            }
        )
    write_csv(REPORTS / "checks" / "tdm_phase.csv", rows)
    for r in rows:
        print(r)

    plt = use_style()
    fig, ax = plt.subplots(figsize=(6.4, 4.0))
    ax.hexbin(np.pi * rec_f, rec_j, gridsize=45, cmap="Greys", mincnt=1, bins="log")
    for motion, colour in ((True, "#d1495b"), (False, "#1f5fa8")):
        f, j = sim[motion]
        label = "simulated, motion phase " + ("present" if motion else "removed")
        ax.scatter(np.pi * f, j, s=8, color=colour, alpha=0.6, label=label)
    xs = np.linspace(-np.pi / 2, np.pi / 2, 50)
    ax.plot(xs, xs, color="#d1495b", lw=1, ls="--")
    ax.axhline(0, color="#1f5fa8", lw=1, ls="--")
    ax.set_xlabel("Expected extra phase on TX2, pi x f (rad)")
    ax.set_ylabel("Measured phase jump, antenna 4 to 5 (rad)")
    b = rows[0]["offset_if_present_rad"]
    ax.plot(xs, xs + b, color="black", lw=1.2, label=f"pi f {b:+.2f} rad (fit to recordings)")
    ax.set_title(f"Recordings (grey, {len(rec_f)} moving points, tuning days)")
    ax.legend(fontsize=8, loc="upper left")
    fig.savefig(REPORTS / "figures" / "tdm_phase.png")
    plt.close(fig)


if __name__ == "__main__":
    main()
