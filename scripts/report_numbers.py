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
    n.update(interference_numbers())
    return n


def _run_key(run: str) -> str:
    return run.replace("+", "_")


def interference_numbers() -> dict:
    """Test-day interference results, keyed itf_<inr>_<run>_<measure> (drawn count,
    designed filter), itf_n<count>_... (fixed counts) and itf_gentle_... (gentle filter)."""
    from fmcwpipe.interference import load_interference_config

    icfg = load_interference_config()
    n = {
        "itf_cfg_taper": str(icfg["repairs"]["taper"]["length"]),
        "itf_cfg_ar_order": str(icfg["repairs"]["ar"]["order"]),
        "itf_cfg_ar_context": str(icfg["repairs"]["ar"]["context"]),
    }
    test = REPORTS / "interference" / "test"
    f1 = {}
    for r in read_csv(test / "summary.csv"):
        if r["run"] == "clean":
            n["itf_frames"] = f"{int(r['frames']):,}"
            n["itf_recordings"] = r["recordings"]
            n["itf_clean_stray"] = f"{_f(r['stray_moving_points_per_frame']):.1f}"
            n["itf_clean_points"] = f"{_f(r['points_per_frame']):.1f}"
            n["itf_clean_chain_ms"] = f"{_f(r['t_chain_ms_median']):.0f}"
            continue
        if r["filter"] == "gentle":
            pre = "itf_gentle"
        elif r["count_setting"] == "drawn":
            pre = f"itf_{_f(r['inr_db']):g}"
        else:
            pre = f"itf_n{r['count_setting']}"
        k = f"{pre}_{_run_key(r['run'])}"
        f1[k] = _f(r["clean_point_f1"])
        n[f"{k}_f1"] = f"{f1[k]:.3f}"
        n[f"{k}_f1_lo"] = f"{_f(r['clean_point_f1_ci_low']):.3f}"
        n[f"{k}_f1_hi"] = f"{_f(r['clean_point_f1_ci_high']):.3f}"
        n[f"{k}_stray"] = f"{_f(r['stray_moving_points_per_frame']):.1f}"
        n[f"{k}_stray_lo"] = f"{_f(r['stray_ci_low']):.1f}"
        n[f"{k}_stray_hi"] = f"{_f(r['stray_ci_high']):.1f}"
        n[f"{k}_points"] = f"{_f(r['points_per_frame']):.0f}"
        n[f"{k}_found"] = pct(r["found_within_0.5_m"])
        n[f"{k}_chance"] = pct(r["chance_within_0.5_m"])
        n[f"{k}_rise"] = f"{_f(r['noise_floor_rise_db']):.1f}"
        n[f"{k}_mask_p"] = f"{_f(r['mask_precision']):.2f}"
        if r["mask_precision"]:
            n[f"{k}_mask_p_pct"] = pct(r["mask_precision"], 0)
        if r["flagged_share"]:
            n[f"{k}_flagged"] = pct(r["flagged_share"], 1)
        n[f"{k}_mask_r"] = f"{_f(r['mask_recall']):.2f}"
        n[f"{k}_t_detect"] = f"{_f(r['t_detect_ms_median']):.0f}"
        n[f"{k}_t_repair"] = f"{_f(r['t_repair_ms_median']):.0f}"
        if r["run"] == "none":
            n[f"{pre}_hit_share"] = pct(r["hit_share"], 0)
    for r in read_csv(test / "gain_over_none.csv"):
        if r["filter"] == "gentle":
            pre = "itf_gentle"
        elif r["count_setting"] == "drawn":
            pre = f"itf_{_f(r['inr_db']):g}"
        else:
            pre = f"itf_n{r['count_setting']}"
        k = f"{pre}_{_run_key(r['run'])}"
        # the observed gap between the two F1 values; the interval comes from the resamples
        n[f"{k}_gain"] = f"{f1[k] - f1[f'{pre}_none']:+.3f}"
        n[f"{k}_gain_lo"] = f"{_f(r['f1_gain_ci_low']):+.3f}"
        n[f"{k}_gain_hi"] = f"{_f(r['f1_gain_ci_high']):+.3f}"
    tun = REPORTS / "interference" / "tuning" / "summary.csv"
    for r in read_csv(tun):
        if r["run"] in ("none", "strong+ar", "chip+ar", "residual+ar") and r["inr_db"]:
            k = f"itf_tuning_{_f(r['inr_db']):g}_{_run_key(r['run'])}"
            n.setdefault(f"{k}_f1", f"{_f(r['clean_point_f1']):.3f}")
    return n


if __name__ == "__main__":
    for k, v in load_numbers().items():
        print(f"{k:<40s} {v}")
