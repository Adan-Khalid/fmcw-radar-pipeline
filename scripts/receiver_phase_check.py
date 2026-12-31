"""Is the phase jump between the two transmitter halves a TX2 offset or receiver mismatch?

The virtual array is antennas 1 to 4 (TX1 with RX1 to RX4) followed by 5 to 8 (TX2 with
RX1 to RX4). Write the phase of antenna 4 t + r (t = 0, 1; r = 0 to 3) for a target with
phase step psi per antenna as

    phi = psi (4 t + r) + e_r + tau t + m t,

with e_r a fixed phase of receiver r, tau a fixed phase of TX2 against TX1 and m the TDM
motion phase. scripts/tdm_phase_check.py measures the jump from antenna 4 to 5 after
removing the mean step inside the halves; that jump equals -(4/3)(e_3 - e_0) + tau + m,
so a receiver mismatch between RX1 and RX4 looks like a TX2 offset there.

Without the true angle, a straight-line part of e_r cannot be told from tau (it moves into
psi); the labelled angle (pi sin(azimuth) per antenna) fixes psi. This script measures, on
the tuning days, the strongest moving point within 1 m of each labelled pedestrian or
cyclist (SNR at least 20 dB, speed at least 1 m/s, labelled azimuth within 40 degrees):

- the TX2-minus-TX1 phase on each receiver, relative to RX1 (no labels needed);
- the bend in the receiver phases: differences between the steps inside a half (no labels);
- the receiver phases e_r against the labelled angle, inside each half, so tau and m cancel;
- the jump offset of tdm_phase_check.py before and after removing those receiver phases;
- tau against the labelled angle, with the motion phase taken as present (as the jump fit
  in tdm_phase_check.py does) and as absent.

Criteria, fixed before the first run. The jump is read as mostly receiver mismatch if
  C1: the four TX2-minus-TX1 phases span less than 0.15 rad,
  C2: removing the receiver phases at least halves the size of the jump offset, and
  C3: |tau| (motion phase present) is at most a third of the size of the jump offset.
95 % intervals come from resampling whole recordings (1,000 times).

Limit of this check: it trusts the labelled angle, and scripts/angle_reference_check.py shows
that the labels carry the radar's own 8-antenna angle error. If they do, a pure TX2 offset
also passes C1 to C3. shared_angle_model() works out what the fit would return in that case,
and its rows are written next to the measured ones (if_labels_share_array_angle_...).

Writes reports/checks/receiver_phase.csv.
Usage: python scripts/receiver_phase_check.py [--step 10]
"""

from __future__ import annotations

import argparse

import numpy as np
from run_pipeline import split_sequences
from tdm_phase_check import wrap

from fmcwpipe.config import load_config
from fmcwpipe.io import frame_number, frame_paths, load_frame, load_sequence_labels, sequence_dir
from fmcwpipe.mimo import virtual_array
from fmcwpipe.pipeline import process_frame
from fmcwpipe.rangedoppler import doppler_fft, range_fft
from fmcwpipe.reporting import REPORTS, named_settings, write_csv

SEED = 2026
CLASSES = (0, 80)  # pedestrians and cyclists: small, so the labelled centre is on the object
GATE_M = 1.0
SPAN_MAX = 0.15


def frame_points(frame, labels, cfg, s, min_speed=1.0, min_snr_db=20.0, max_abs_az=40.0):
    """(8-antenna values, Doppler cycles per loop, labelled azimuth in degrees), one row per
    labelled pedestrian or cyclist with a strong moving point within GATE_M of its centre."""
    res = process_frame(frame, cfg, s)
    p = res.points
    p = p[(np.abs(p["speed_mps"]) >= min_speed) & (p["snr_db"] >= min_snr_db)]
    lab = labels[np.isin(labels["cls"], CLASSES)]
    if len(p) == 0 or len(lab) == 0:
        return None
    az_l = np.degrees(np.arctan2(lab["px"], lab["py"]))
    lab, az_l = lab[np.abs(az_l) <= max_abs_az], az_l[np.abs(az_l) <= max_abs_az]
    rdv = virtual_array(doppler_fft(range_fft(frame, s.range_window), s.doppler_window))
    n_d = rdv.shape[1]
    xs, fs, azs = [], [], []
    for one, az in zip(lab, az_l, strict=True):
        d = np.hypot(p["x_m"] - one["px"], p["y_m"] - one["py"])
        near = np.flatnonzero(d <= GATE_M)
        if len(near) == 0:
            continue
        k = near[np.argmax(p["snr_db"][near])]
        xs.append(rdv[p["range_bin"][k], p["doppler_bin"][k], :])
        fs.append((float(p["doppler_bin"][k]) - n_d // 2) / n_d)
        azs.append(az)
    if not xs:
        return None
    return np.array(xs), np.array(fs), np.array(azs)


def wmean(a, w):
    """Weighted circular mean of angles a (last axis: points)."""
    return np.angle(np.sum(w * np.exp(1j * a), axis=-1))


def jump(x, nrx):
    """tdm_phase_check.py's jump: antenna nrx+1 against nrx, mean in-half step removed."""
    steps = np.concatenate(
        [x[:, 1:nrx] * np.conj(x[:, : nrx - 1]), x[:, nrx + 1 :] * np.conj(x[:, nrx:-1])], axis=1
    )
    psi = np.angle(steps.sum(axis=1))
    return np.angle(x[:, nrx] * np.conj(x[:, nrx - 1]) * np.exp(-1j * psi))


def statistics(x, f, psi_l, w, nrx, sign):
    """All measures for one weighting of the points (w: weight per point)."""
    out = {}
    # TX2 minus TX1 on each receiver, relative to RX1 (labels not needed)
    d = np.angle(x[:, nrx:] * np.conj(x[:, :nrx]))  # (points, receivers)
    rel = [0.0] + [float(wmean(wrap(d[:, r] - d[:, 0]), w)) for r in range(1, nrx)]
    for r in range(1, nrx):
        out[f"tx2_minus_tx1_rx{r + 1}_minus_rx1_rad"] = rel[r]
    out["tx2_minus_tx1_span_rad"] = max(rel) - min(rel)
    # bend in the receiver phases: second differences of the steps inside each half
    steps_tx1 = np.angle(x[:, 1:nrx] * np.conj(x[:, : nrx - 1]))  # (points, nrx-1)
    steps_tx2 = np.angle(x[:, nrx + 1 :] * np.conj(x[:, nrx:-1]))
    for i in range(nrx - 2):
        g = np.concatenate(
            [
                wrap(steps_tx1[:, i + 1] - steps_tx1[:, i]),
                wrap(steps_tx2[:, i + 1] - steps_tx2[:, i]),
            ]
        )
        out[f"step_bend_{i + 1}_rad"] = float(wmean(g, np.concatenate([w, w])))
    # receiver phases against the labelled angle, inside each half (tau and m cancel)
    e = np.zeros(nrx)
    for r in range(1, nrx):
        a1 = wrap(np.angle(x[:, r] * np.conj(x[:, 0])) - sign * r * psi_l)
        a2 = wrap(np.angle(x[:, nrx + r] * np.conj(x[:, nrx])) - sign * r * psi_l)
        e[r] = float(wmean(np.concatenate([a1, a2]), np.concatenate([w, w])))
        out[f"rx{r + 1}_minus_rx1_rad"] = float(e[r])
    out["rx1_minus_rx4_rad"] = float(-e[nrx - 1])
    # jump offset (motion phase present, as in tdm_phase_check.py) before and after
    j = jump(x, nrx)
    out["jump_offset_rad"] = float(wmean(wrap(j - np.pi * f), w))
    out["jump_offset_if_motion_removed_rad"] = float(wmean(j, w))
    xc = x * np.exp(-1j * np.tile(e, 2))[None, :]
    jc = jump(xc, nrx)
    out["jump_offset_receivers_removed_rad"] = float(wmean(wrap(jc - np.pi * f), w))
    # TX2 offset against the labelled angle
    t = wrap(d - sign * nrx * psi_l[:, None])  # (points, receivers)
    out["tx2_offset_rad"] = float(wmean(wrap(t - np.pi * f[:, None]).ravel(), np.repeat(w, nrx)))
    out["tx2_offset_if_motion_removed_rad"] = float(wmean(t.ravel(), np.repeat(w, nrx)))
    out["jump_from_parts_rad"] = float(
        wrap(-(nrx / (nrx - 1)) * e[nrx - 1] + out["tx2_offset_rad"])
    )
    return out


def shared_angle_model(jump_offset, nrx):
    """(RX1 minus RX4, TX2 offset) this check would report if the whole jump were a TX2 offset
    and the labelled angle were the angle of the uncorrected 8-antenna array."""
    phase = np.repeat([0.0, jump_offset], nrx)  # target straight ahead, receivers in phase
    n_fft = 4096
    peak = np.argmax(np.abs(np.fft.fft(np.exp(1j * phase), n_fft)))
    psi_label = wrap(2 * np.pi * peak / n_fft)  # step per antenna the array would read
    return float((nrx - 1) * psi_label), float(wrap(jump_offset - nrx * psi_label))


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--settings", default="final_no_tdm")
    ap.add_argument("--step", type=int, default=10, help="use every N-th frame")
    args = ap.parse_args()
    cfg = load_config()
    s = named_settings(args.settings)
    nrx = cfg.n_rx

    xs, fs, azs, recs = [], [], [], []
    seqs = split_sequences("tuning")
    for i, seq in enumerate(seqs):
        paths = frame_paths(sequence_dir(seq))[:: args.step]
        labels = load_sequence_labels(sequence_dir(seq), [frame_number(p) for p in paths])
        n0 = len(xs)
        for path in paths:
            got = frame_points(load_frame(path), labels[frame_number(path)], cfg, s)
            if got is None:
                continue
            x, f, az = got
            xs += list(x)
            fs += list(f)
            azs += list(az)
            recs += [i] * len(f)
        print(f"{seq}: {len(xs) - n0} points", flush=True)
    x, f, az, rec = np.array(xs), np.array(fs), np.array(azs), np.array(recs)
    psi_l = np.pi * np.sin(np.radians(az))

    # Which way the array's phase grows with azimuth: the sign that fits the in-half steps.
    step = np.angle(
        np.sum(x[:, 1:nrx] * np.conj(x[:, : nrx - 1]), axis=1)
        + np.sum(x[:, nrx + 1 :] * np.conj(x[:, nrx:-1]), axis=1)
    )
    spreads = {sg: float(np.mean(np.abs(wrap(step - sg * psi_l)))) for sg in (1, -1)}
    sign = min(spreads, key=spreads.get)
    print(
        f"phase step sign {sign:+d} "
        f"(mean misfit {spreads[sign]:.2f} against {spreads[-sign]:.2f} rad)"
    )

    point_w = np.ones(len(f))
    est = statistics(x, f, psi_l, point_w, nrx, sign)
    rng = np.random.default_rng(SEED)
    boot = []
    for _ in range(1000):
        pick = rng.integers(0, len(seqs), len(seqs))
        w_rec = np.bincount(pick, minlength=len(seqs)).astype(float)
        boot.append(statistics(x, f, psi_l, w_rec[rec], nrx, sign))

    rows = []
    for key, val in est.items():
        b = np.array([bb[key] for bb in boot])
        # intervals of angles around the estimate, so a wrap at +-pi does not split them
        b = val + wrap(b - val)
        lo, hi = np.percentile(b, [2.5, 97.5])
        rows.append({"measure": key, "value": val, "ci_low": float(lo), "ci_high": float(hi)})
    rx, tx2 = shared_angle_model(est["jump_offset_rad"], nrx)
    for key, val in (("rx1_minus_rx4_rad", rx), ("tx2_offset_rad", tx2)):
        rows.append({"measure": f"if_labels_share_array_angle_{key}", "value": val})
    rows.append({"measure": "points", "value": len(f), "ci_low": "", "ci_high": ""})
    rows.append({"measure": "recordings", "value": len(seqs), "ci_low": "", "ci_high": ""})

    c1 = est["tx2_minus_tx1_span_rad"] < SPAN_MAX
    c2 = abs(est["jump_offset_receivers_removed_rad"]) <= 0.5 * abs(est["jump_offset_rad"])
    c3 = abs(est["tx2_offset_rad"]) <= abs(est["jump_offset_rad"]) / 3
    for name, ok in (
        ("C1_span_below_0.15_rad", c1),
        ("C2_jump_at_least_halved", c2),
        ("C3_tx2_offset_at_most_a_third", c3),
    ):
        rows.append(
            {"measure": name, "value": "pass" if ok else "fail", "ci_low": "", "ci_high": ""}
        )
    write_csv(REPORTS / "checks" / "receiver_phase.csv", rows)
    for r in rows:
        print(r)


if __name__ == "__main__":
    main()
