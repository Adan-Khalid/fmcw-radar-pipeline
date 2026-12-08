"""Every headline number, read from the CSV files in reports/ (used by make_report.py).

load_numbers() returns a flat dict of formatted strings, so the report quotes exactly
what the scripts wrote. Run it on its own to print them all.
"""

from __future__ import annotations

from fmcwpipe.reporting import REPORTS, read_csv

CHAINS = ("baseline", "hann_pad64", "final")


def _f(x) -> float:
    return float(x) if x not in ("", None) else float("nan")


def pct(x, nd=1) -> str:
    return f"{100 * _f(x):.{nd}f} %"


def num(x, nd=3) -> str:
    return f"{_f(x):.{nd}g}"


def load_numbers() -> dict:
    n = {}
    lim = {r["quantity"]: r for r in read_csv(REPORTS / "limits" / "radar_limits.csv")}
    for key, q in (
        ("range_res", "Range resolution"),
        ("max_range", "Maximum range"),
        ("axis_range", "Range axis end (sampling limit)"),
        ("speed_res", "Speed resolution"),
        ("max_speed", "Maximum unambiguous speed"),
        ("angle_res", "Angle resolution at boresight"),
    ):
        n[key] = num(lim[q]["value"])

    lb = {r["object"]: r for r in read_csv(REPORTS / "limits" / "link_budget.csv")}
    ped = lb["pedestrian"]
    n["lb_ped_margin_boresight"] = f"{_f(ped['margin_at_max_range_boresight_db']):.1f}"
    n["lb_ped_margin_edge"] = f"{_f(ped['margin_at_max_range_beam_edge_db']):.1f}"
    n["lb_ped_margin_edge_fluct"] = f"{_f(ped['margin_at_max_range_beam_edge_fluctuating_db']):.1f}"

    lab = {r["class"]: r for r in read_csv(REPORTS / "data" / "label_stats.csv")}
    n["label_range_max"] = f"{_f(lab['all']['range_max_m']):.1f}"
    n["label_speed_max"] = f"{_f(lab['all']['abs_radial_speed_max_mps']):.1f}"
    n["car_wrap_share"] = pct(lab["car"]["share_faster_than_v_max"])

    # Held-out days: found within gates, chance, intervals, per class, per recording
    fc = read_csv(REPORTS / "real" / "test" / "found_controls.csv")
    for r in fc:
        tag = f"{r['settings']}_{r['labels_at']}_{r['class']}"
        for g in ("0.5", "1"):
            n[f"found_{tag}_{g}"] = pct(r[f"found_within_{g}_m"])
            lo, hi = r.get(f"found_within_{g}_m_ci_low"), r.get(f"found_within_{g}_m_ci_high")
            if lo:
                n[f"ci_{tag}_{g}"] = f"{100 * _f(lo):.1f} to {100 * _f(hi):.1f} %"
        n[f"objects_{r['class']}"] = f"{int(r['moving_objects']):,}"
    per = read_csv(REPORTS / "real" / "test" / "found_per_recording.csv")
    for c in CHAINS:
        vals = [_f(r["found_within_1_m"]) for r in per if r["settings"] == c]
        n[f"perrec_{c}_1_min"] = pct(min(vals))
        n[f"perrec_{c}_1_max"] = pct(max(vals))
        n["recordings_scored"] = str(len(vals))

    comp = {r["settings"]: r for r in read_csv(REPORTS / "real" / "test" / "comparison.csv")}
    for c in CHAINS:
        r = comp[c]
        n[f"{c}_az_median"] = f"{_f(r['moving_median_abs_azimuth_error_deg']):.2f}"
        n[f"{c}_az_common"] = f"{_f(r['common_median_abs_azimuth_error_deg']):.2f}"
        n[f"{c}_range_median"] = f"{_f(r['moving_median_abs_range_error_m']):.2f}"
        n[f"{c}_speed_median"] = f"{_f(r['moving_median_abs_speed_error_mps']):.2f}"
        n[f"{c}_speed_matched"] = pct(r["moving_speed_matched_rate"])
        n[f"{c}_stray"] = f"{_f(r['moving_points_off_labels_per_frame']):.1f}"
        n[f"{c}_on_labels"] = pct(r["moving_points_on_labels_share"], 0)
        n[f"{c}_points"] = f"{_f(r['points_per_frame']):.1f}"
        n[f"{c}_static_found"] = f"{_f(r['static_detection_rate']):.3f}"
        n[f"{c}_unknown_found"] = f"{_f(r['unknown_speed_detection_rate']):.3f}"
        n[f"{c}_snr_median"] = f"{_f(r['moving_median_snr_db']):.0f}"
    n["common_objects"] = f"{int(comp['final']['common_moving_objects']):,}"
    n["static_objects"] = f"{int(comp['final']['static_objects']):,}"
    n["unknown_objects"] = f"{int(comp['final']['unknown_speed_objects']):,}"
    n["moving_objects"] = f"{int(comp['final']['moving_objects']):,}"

    rt = {r["settings"]: r for r in read_csv(REPORTS / "runtime" / "runtime.csv")}
    for c in CHAINS:
        n[f"{c}_ms"] = f"{_f(rt[c]['processing_median_ms']):.1f}"
        n[f"{c}_ms_p95"] = f"{_f(rt[c]['processing_p95_ms']):.1f}"
    n["cpu"] = rt["final"]["cpu"]

    acc = {
        int(_f(r["snr_per_sample_db"])): r
        for r in read_csv(REPORTS / "sim" / "accuracy_vs_snr.csv")
    }
    for snr in (-20, 0):
        r = acc[snr]
        n[f"sim_{snr}_range_mm"] = f"{1e3 * _f(r['rms_range_error_m']):.1f}"
        n[f"sim_{snr}_speed_mms"] = f"{1e3 * _f(r['rms_speed_error_mps']):.2f}"
        n[f"sim_{snr}_angle"] = f"{_f(r['rms_angle_error_deg']):.2f}"
        n[f"crlb_{snr}_range_mm"] = f"{1e3 * _f(r['crlb_range_m']):.2f}"
        n[f"crlb_{snr}_speed_mms"] = f"{1e3 * _f(r['crlb_speed_mps']):.3f}"
        n[f"crlb_{snr}_angle"] = f"{_f(r['crlb_angle_deg']):.3f}"
    floor = {r["targets"]: r for r in read_csv(REPORTS / "sim" / "error_floor.csv")}
    for key, label in (("moving", "moving (up to 7.5 m/s)"), ("stationary", "stationary")):
        n[f"floor_{key}_mm"] = f"{1e3 * _f(floor[label]['rms_range_error_m']):.1f}"
        n[f"floor_{key}_bins"] = f"{_f(floor[label]['rms_range_error_bins']):.3f}"

    for r in read_csv(REPORTS / "sim" / "cfar_false_alarms.csv"):
        w = r["windows"].split("/")[0]
        n[f"pfa_{w}_{r['cfar']}_{r['design_pfa']}"] = f"{_f(r['measured_pfa']):.2g}"

    for r in read_csv(REPORTS / "real" / "tuning" / "speed_agreement.csv"):
        n[f"slope_{r['class']}"] = f"{_f(r['slope']):.2f}"
        n[f"tls_{r['class']}"] = f"{_f(r['orthogonal_fit_slope']):.2f}"

    tdm = {r["settings"]: r for r in read_csv(REPORTS / "real" / "tuning" / "tdm_calibration.csv")}
    for c in ("cfar_os", "tdm_os", "cal_os", "cal_tdm_os"):
        n[f"tdm_{c}_slope"] = f"{_f(tdm[c]['azimuth_error_slope_deg_per_mps']):+.2f}"
        n[f"tdm_{c}_median"] = f"{_f(tdm[c]['median_abs_azimuth_error_strongest_deg']):.2f}"
    ph = read_csv(REPORTS / "checks" / "tdm_phase.csv")[0]
    n["tdm_phase_offset"] = f"{_f(ph['offset_if_present_rad']):.2f}"
    return n


if __name__ == "__main__":
    for k, v in load_numbers().items():
        print(f"{k:<40s} {v}")
