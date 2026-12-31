"""Build docs/report.pdf (and docs/report.html) from the files in reports/.

Every number in the report is read from a CSV written by another script, so the
report can be rebuilt after any rerun. The PDF is printed with a Chromium-based
browser in headless mode (Microsoft Edge or Google Chrome).

Usage: python scripts/make_report.py [--browser PATH]
"""

from __future__ import annotations

import argparse
import shutil
import subprocess
from pathlib import Path

from report_numbers import load_numbers

from fmcwpipe.config import REPO_ROOT
from fmcwpipe.reporting import REPORTS, read_csv

DOCS = REPO_ROOT / "docs"
TITLE = "FMCW Radar Pipeline from Raw ADC to 3D Point Cloud, Evaluated on Measured Automotive Data"
BROWSERS = [
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    "msedge",
    "google-chrome",
    "chromium",
]


def f(x, nd=3):
    """Format a CSV value to nd significant digits."""
    try:
        v = float(x)
    except (TypeError, ValueError):
        return str(x)
    return f"{v:.{nd}g}"


def pct(x, nd=1):
    return f"{100 * float(x):.{nd}f} %"


def table(header, rows):
    th = "".join(f"<th>{h}</th>" for h in header)
    body = "".join("<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in rows)
    return f"<table><thead><tr>{th}</tr></thead><tbody>{body}</tbody></table>"


def fig(path, caption, width="100%"):
    rel = Path(path).relative_to(REPO_ROOT).as_posix()
    return (
        f'<figure><img src="../{rel}" style="width:{width}" alt="{caption}">'
        f"<figcaption>{caption}</figcaption></figure>"
    )


def build_html() -> str:
    N = load_numbers()
    conv = read_csv(REPORTS / "checks" / "conventions.csv")
    win = read_csv(REPORTS / "sim" / "windows.csv")
    pad = read_csv(REPORTS / "sim" / "angle_padding.csv")
    fa = read_csv(REPORTS / "sim" / "cfar_false_alarms.csv")
    tdm_sim = {r["speed_mps"]: r for r in read_csv(REPORTS / "sim" / "tdm_correction.csv")}
    tun = {r["settings"]: r for r in read_csv(REPORTS / "real" / "tuning" / "comparison.csv")}
    tun_fc = {
        (r["settings"], r["labels_at"]): r
        for r in read_csv(REPORTS / "real" / "tuning" / "found_controls.csv")
        if r["class"] == "all"
    }
    rt = {r["settings"]: r for r in read_csv(REPORTS / "runtime" / "runtime.csv")}
    pad8 = next(r for r in pad if r["angle_nfft"] == "8" and r["interpolate"] == "False")
    pad64 = next(r for r in pad if r["angle_nfft"] == "64" and r["interpolate"] == "True")
    rect = next(r for r in win if r["window"] == "rect")
    hann = next(r for r in win if r["window"] == "hann")
    six = next(v for k, v in tdm_sim.items() if abs(float(k) - 6.0) < 1e-6)

    chains = ("baseline", "hann_pad64", "final_no_tdm", "final")
    chain_name = {
        "baseline": "Minimal",
        "hann_pad64": "Standard",
        "final_no_tdm": "Final, TDM correction off",
        "final": "Final",
    }

    req_rows = [
        [
            "Range resolution (bin spacing)",
            "c / (2 B<sub>s</sub>)",
            N["range_res"] + " m",
            "≤ 0.5 m",
            "pass (Hann main lobe 1.47 bins wide at 3 dB)",
        ],
        [
            "Maximum range (inside the IF band)",
            "0.9 c f<sub>s</sub> / (2 S)",
            N["max_range"] + " m",
            f"≥ 26 m (farthest label {N['label_range_max']} m)",
            "fail, narrowly: every label still lies inside",
        ],
        [
            "Speed resolution",
            "λ / (2 N T<sub>c</sub>)",
            N["speed_res"] + " m/s",
            "≤ 0.2 m/s",
            "pass",
        ],
        [
            "Maximum speed",
            "λ / (4 T<sub>c</sub>)",
            "±" + N["max_speed"] + " m/s",
            f"≥ {N['label_speed_max']} m/s (fastest label)",
            f"fail ({N['car_wrap_share']} of car labels wrap)",
        ],
        ["Angle resolution", "λ / (N<sub>v</sub> d)", N["angle_res"] + "°", "≤ 10°", "fail"],
        [
            "Processing time per frame",
            "measured, one thread",
            N["final_ms"] + " ms",
            "≤ 33.3 ms (30 frames per second)",
            "fail in Python",
        ],
    ]

    tune_names = [
        "baseline",
        "win_hann",
        "win_blackman",
        "win_chebyshev60",
        "hann_pad64",
        "cfar_os",
        "tdm_os",
        "static_removed",
        "tdm_on",
    ]
    tune_label = {
        "baseline": "Minimal: no windows, 8-point angle FFT, CA-CFAR",
        "win_hann": "+ Hann windows",
        "win_blackman": "+ Blackman windows",
        "win_chebyshev60": "+ Chebyshev 60 dB windows",
        "hann_pad64": "Standard: Hann, angle FFT padded to 64, CA-CFAR",
        "cfar_os": "standard + OS-CFAR",
        "tdm_os": "Final: standard + OS-CFAR + TDM correction",
        "static_removed": "standard + clutter removal",
        "tdm_on": "standard + TDM correction",
    }
    tune_rows = [
        [
            tune_label[n],
            pct(tun_fc[(n, "true")]["found_within_0.5_m"]),
            pct(tun_fc[(n, "random")]["found_within_0.5_m"]),
            f(tun[n]["moving_points_off_labels_per_frame"]),
            f(tun[n]["moving_median_abs_azimuth_error_deg"]),
            f(tun[n]["points_per_frame"]),
        ]
        for n in tune_names
    ]

    held = []
    for label, key in (("within 0.5 m", "0.5"), ("within 1 m", "1")):
        held.append(
            [f"Moving road users with a point {label}"]
            + [f"{N[f'found_{c}_true_all_{key}']} ({N[f'ci_{c}_true_all_{key}']})" for c in chains]
            + [N[f"found_final_random_all_{key}"]]
        )
    held.append(
        ["&nbsp;&nbsp;same, counting only points that move themselves, within 0.5 m"]
        + [N[f"moving_{c}_true_all_0.5"] for c in chains]
        + [N["moving_final_random_all_0.5"]]
    )
    for cls in ("pedestrian", "cyclist", "car"):
        held.append(
            [f"&nbsp;&nbsp;{cls}s ({N['objects_' + cls]}), within 1 m"]
            + [N[f"found_{c}_true_{cls}_1"] for c in chains]
            + [N[f"found_final_random_{cls}_1"]]
        )
    for label, key in (
        ("Median angle difference from the label, objects all find (deg)", "az_common"),
        ("Median angle difference from the label, objects each finds (deg)", "az_median"),
        ("Median range difference from the label (m)", "range_median"),
        ("Median speed difference from the label (m/s)", "speed_median"),
        ("Speed-matched (strongest moving point within 0.5 m/s)", "speed_matched"),
        ("Stray moving points per frame", "stray"),
        ("Share of moving points on a labelled object", "on_labels"),
        ("Points per frame", "points"),
        ("Processing time per frame, median (ms)", "ms"),
    ):
        held.append([label] + [N[f"{c}_{key}"] for c in chains] + [""])

    fa_rows = [
        [
            r["windows"],
            r["cfar"].upper(),
            f(r["design_pfa"]),
            f(r["measured_pfa"], 2),
            r["false_alarms"],
            r["cells"],
        ]
        for r in fa
    ]
    win_rows = [
        [
            r["window"],
            f(r["peak_sidelobe_db"]),
            f(r["mainlobe_3db_width_bins"]),
            f(r["processing_loss_db"]),
            f(r["ghost_points_per_strong_target"]),
            f(r["weak_target_found_rate"]),
        ]
        for r in win
    ]
    conv_rows = [
        [
            r["sequence"],
            r["variant"],
            f(r["detection_rate"]),
            f(r["median_abs_azimuth_error_deg"]),
            f(r["speed_sign_agreement"]),
        ]
        for r in conv
        if r["variant"] in ("as computed", "range flipped", "angle flipped")
    ]

    def itf_cell(inr, run):
        k = f"itf_{inr}_{run}_f1"
        return f"{N[k]} ({N[k + '_lo']} to {N[k + '_hi']})"

    itf_rows = [
        [label] + [itf_cell(inr, run) for inr in (20, 30, 40)]
        for label, run in (
            ("No repair", "none"),
            ("Chip-style detector + AR", "chip_ar"),
            ("Residual detector + AR", "residual_ar"),
            ("Strong-hit mask + AR (reference)", "strong_ar"),
            ("True mask + AR (reference)", "oracle_ar"),
        )
    ]
    itf_rows.append(
        ["Stray moving points per frame (no repair / chip-style + AR / residual + AR)"]
        + [
            " / ".join(N[f"itf_{inr}_{run}_stray"] for run in ("none", "chip_ar", "residual_ar"))
            for inr in (20, 30, 40)
        ]
    )
    rt_rows = [
        [
            chain_name[c],
            f(rt[c]["load_median_ms"]),
            f(rt[c]["range_fft_median_ms"]),
            f(rt[c]["doppler_fft_median_ms"]),
            f(rt[c]["cfar_median_ms"]),
            f(rt[c]["points_median_ms"]),
            f(rt[c]["processing_median_ms"]),
            f(rt[c]["processing_p95_ms"]),
        ]
        for c in chains
    ]
    tdm_rows = [
        ["no correction", N["tdm_cfar_os_median"], N["tdm_cfar_os_slope"]],
        ["TDM motion correction (used)", N["tdm_tdm_os_median"], N["tdm_tdm_os_slope"]],
        [
            f"TX2 phase calibration ({N['tdm_phase_offset']} rad removed)",
            N["tdm_cal_os_median"],
            N["tdm_cal_os_slope"],
        ],
        ["calibration + TDM correction", N["tdm_cal_tdm_os_median"], N["tdm_cal_tdm_os_slope"]],
    ]

    ref_rows = [
        [label] + [f"{N[f'ang_{d}_{k}']} ({N[f'ang_{d}_{k}_ci']})" for d in ("tuning", "test")]
        for label, k in (
            ("8 antennas, no correction", "off"),
            ("8 antennas, TDM correction (used)", "on"),
            ("Label", "label"),
        )
    ]

    css = """
    @page { size: A4; margin: 15mm 14mm; }
    body { font-family: 'Segoe UI', Arial, sans-serif; font-size: 9.6pt; line-height: 1.36;
           color: #1a1a1a; }
    h1 { font-size: 15.5pt; margin: 0 0 2pt 0; }
    h2 { font-size: 12pt; margin: 12pt 0 4pt 0; border-bottom: 1px solid #bbb; }
    .sub { color: #555; margin-bottom: 8pt; }
    .abstract { background: #f3f5f8; padding: 7pt 10pt; border-left: 3px solid #1f5fa8; }
    table { border-collapse: collapse; margin: 6pt 0; font-size: 8.5pt; width: 100%; }
    th, td { border-bottom: 1px solid #ddd; padding: 2.2pt 5pt; text-align: left; }
    th { background: #eef1f5; }
    figure { margin: 6pt 0; page-break-inside: avoid; }
    figcaption { font-size: 8.3pt; color: #444; }
    code { font-size: 8.5pt; }
    .refs li { font-size: 8.5pt; }
    """
    # MATLAB wording follows reports/matlab/: only a checked run changes it.
    if N["matlab_ran"] == "yes":
        older = N["matlab_changed"] not in ("0", "")
        matlab_condition = (
            " Both sides ran without the motion correction, which has not been run in MATLAB yet."
            if older
            else ""
        )
        matlab_chain = (
            f"(<code>matlab/+fmcw</code>, run in MATLAB (base) {N['matlab_version']}; on the "
            f"cross-check frame it finds the same {N['matlab_points']} points as Python, "
            "<code>reports/matlab/</code>)"
        )
        matlab_limit = (
            f"<li>The MATLAB version was run once ({N['matlab_version']}) on one recorded frame "
            "and simulated targets, and checked against Python; the held-out scores come from "
            "the Python code. Its optional cross-check against a vendor toolbox CFAR detector "
            "was not run for this release."
            + (
                f" {N['matlab_changed']} settings files have changed since that run, one of them "
                "to turn the motion correction on, so the correction is not checked in MATLAB."
                if older
                else ""
            )
            + "</li>"
        )
        matlab_summary = (
            f" The chain is written twice, in MATLAB and in Python. In MATLAB "
            f"{N['matlab_version']} its {N['matlab_tests']} unit tests and "
            f"{N['matlab_studies_passed']} studies pass, and on a recorded frame it finds "
            f"{N['matlab_points']} points; the Python code finds the same {N['matlab_points']}, "
            f"at most {N['matlab_range_diff']} m apart.{matlab_condition}"
        )
        matlab_fig = fig(
            REPORTS / "matlab" / "real_point_cloud.png",
            f"Recorded frame 100 processed and drawn by the MATLAB code ({N['matlab_version']}): "
            f"{N['matlab_points']} points coloured by radial speed and the labelled road users.",
            width="62%",
        )
    else:
        matlab_chain = "(<code>matlab/+fmcw</code>, not yet run)"
        matlab_limit = (
            "<li>The MATLAB version has not been run yet; every number here comes from the "
            "Python code.</li>"
        )
        matlab_summary = ""
        matlab_fig = ""
    return f"""<!doctype html><html><head><meta charset="utf-8">
<title>{TITLE}: design report</title><style>{css}</style></head><body>
<h1>{TITLE}</h1>
<div class="sub">Design report. Adan Khalid, BE Electrical Engineering, NUST College of
Electrical and Mechanical Engineering.</div>
<div class="abstract"><b>Summary.</b> Raw samples from a 77 GHz TI AWR1843 radar (2 transmit
and 4 receive antennas) are turned into a point cloud of range, azimuth and radial speed, and
every stage is checked against simulated targets with known truth and against labelled road
users in recordings from a university campus. On {N["recordings_scored"]} held-out recordings
with moving road users, the final chain puts a radar point within 0.5 m of
{N["found_final_true_all_0.5"]} of {N["moving_objects"]} labelled positions of about
{N["label_tracks"]} moving pedestrians, cyclists and cars (standard chain
{N["found_hann_pad64_true_all_0.5"]}, minimal chain {N["found_baseline_true_all_0.5"]}; chance
level {N["found_final_random_all_0.5"]}). The gain over the standard chain is
{N["gain_final_hann_pad64_0.5"]} points; with nine recordings it is not certain (95 % interval
{N["gain_final_hann_pad64_0.5_ci"]} from resampling, {N["gain_final_hann_pad64_0.5_t"]} from a t
distribution). The labels lean towards the angle of a radar without motion correction
(section 5), so the same chain with
its correction switched off scores no lower on them, {N["found_final_no_tdm_true_all_0.5"]},
although its angles are worse. The final chain leaves
{N["final_stray"]} stray moving points per frame against {N["hann_pad64_stray"]} (standard) and
{N["baseline_stray"]} (minimal). With simulated bursts from other radars at an interference-to-noise
ratio of 40 dB, finding the hit samples and filling them by AR prediction raises the agreement
with the clean frame's points from {N["itf_40_none_f1"]} to {N["itf_40_chip_ar_f1"]}
(F1, chip-style detector).{matlab_summary}</div>

<h2>1. Radar and data</h2>
<p>Data: University of Washington, "Raw ADC Data of 77GHz MMWave radar for Automotive
Object Detection" (IEEE DataPort, doi 10.21227/xm40-jx59, CC BY 4.0): 22 recordings of about
30 s on four days in 2019, one MAT file of 128 samples × 255 chirp loops × 4 receivers ×
2 transmitters per frame at 30 frames per second, and camera-based labels (class and centre
position) for every frame. Settings were chosen on two recording days (2019-04-09 and
2019-04-30, every third frame) and scored on the other two (2019-05-09 and 2019-05-29, every
frame), so whole recordings stay on one side. One setting, the motion correction, was changed
after the first test-day scores; section 5 gives the reason and section 6 shows both. Because
frames of one recording are nearly the same, intervals below come from resampling whole
recordings.</p>
<p>Conventions were checked against the labels rather than assumed (two tuning
recordings, moving objects, 1.5 m gate, 2.5 m for cars):</p>
{
        table(
            ["Recording", "Variant", "Found", "Median angle difference (deg)", "Speed sign agrees"],
            conv_rows,
        )
    }

<h2>2. Requirements and radar design</h2>
<p>The chirp is fixed by the recordings: 21 MHz/us slope, 128 complex samples at 4 Msps
(32 us, a sampled sweep of 672 MHz), and the two transmitters taking turns every 60 us, so the
same transmitter repeats every 120 us. The scene's needs come from the labels of the tuning
days.</p>
{table(["Quantity", "Formula", "This radar", "Scene needs", "Result"], req_rows)}
<p>Link budget (12 dBm transmit power and 15 dB noise figure from the AWR1843 data sheet,
10.5 dBi peak antenna gain from the board guide, window loss and 3 dB assumed losses,
Albersheim's equation for Pd 0.9 and Pfa 1e-4 with 8 channels): a −5 dBsm pedestrian at the
{N["axis_range"]} m end of the range axis has {N["lb_ped_margin_boresight"]} dB of margin at
boresight, so there range is set by the sample rate and the chip's filters
({N["max_range"]} m), not by power. At the ±50° edge of the scored area the antenna pattern
costs 12 dB two-way and the margin drops to {N["lb_ped_margin_edge"]} dB; a fluctuating
(Swerling 1) pedestrian there would be {N["lb_ped_margin_edge_fluct"].lstrip("-")} dB short.
The budget is an upper limit: found road users on the test days have a median SNR
{N["budget_gap_min"]} to {N["budget_gap_max"]} dB below it, depending on class and range
(reports/real/test/snr_vs_budget.csv).
The digital filters also need a transition band near the band edge, and the last range bins
hold leakage wrapped round from zero range, so points beyond 27.6 m are not scored.</p>

<h2>3. Signal chain</h2>
<p>Range FFT over the samples of each chirp; Doppler FFT over the 255 chirp loops; the
2 × 4 antennas combined into 8 virtual antennas; the power summed over them; 2-D CFAR with a
threshold factor computed for the sum of 8 channels (Gamma-distributed noise, the classical
non-coherent integration case); peak grouping (one point per local maximum); parabolic
refinement of range and speed; the phase that motion adds between the two transmitters removed;
a zero-padded angle FFT per detection; and the range shift caused by the target's own Doppler
frequency removed. The same chain is written in Python
(<code>src/fmcwpipe</code>, used for every number here) and in MATLAB
{matlab_chain}.</p>
{fig(REPORTS / "figures" / "pipeline_stages.png", "One held-out frame through every stage.")}
{matlab_fig}

<h2>4. Checks against simulated truth</h2>
<p>The simulator moves each target during and between chirps. The accuracy figures below are
for frames with the second transmitter's motion phase, which the chain corrects; without the
correction the angle error at 6 m/s would be {
        f(six["error_deg_motion_raw"], 2)
    }°. At −20 dB per raw sample, which in the range-Doppler
map is −20 + 10 log10(128 × 255) − 3.5 dB window loss ≈ 22 dB (moving road users in the
recordings have a median of {N["hann_pad64_snr_median"]} dB against the CA-CFAR noise
estimate and {N["final_snr_median"]} dB against the OS-CFAR one), the RMS errors
are {N["sim_-20_range_mm"]} mm, {N["sim_-20_speed_mms"]} mm/s and {N["sim_-20_angle"]}°, well
inside a resolution cell. At high SNR the range error levels off at about
{N["floor_stationary_mm"]} mm (about 1 % of a bin) for moving and
stationary targets alike, so the floor comes from the peak fit itself, not from motion during
the frame. The Cramér-Rao bound
(Rife and Boorstyn) is drawn for reference; it assumes no window, so the windowed chain stays
above it. Zero padding the angle FFT to 64 points with interpolation cuts the angle error from
{f(pad8["rms_error_deg"])} to {f(pad64["rms_error_deg"])} degrees RMS.</p>
{
        fig(
            REPORTS / "figures" / "sim_accuracy.png",
            "Simulated targets: detection rate and RMS errors against SNR per raw sample, "
            "with the Cramér-Rao bound.",
        )
    }
<p>False alarms on noise-only frames: with no windows the measured rate sits at the design
value; with Hann windows it is slightly higher, because windowed cells are correlated and the
training cells are less independent than the theory assumes.</p>
{table(["Windows", "CFAR", "Design Pfa", "Measured Pfa", "False alarms", "Cells"], fa_rows)}
<p>Windows: one strong target produces {f(rect["ghost_points_per_strong_target"])} sidelobe
points with no window and {f(hann["ghost_points_per_strong_target"])} with Hann, and a target
40 dB weaker six range bins away is found {pct(rect["weak_target_found_rate"], 0)} and
{pct(hann["weak_target_found_rate"], 0)} of the time.</p>
{
        table(
            [
                "Window",
                "Peak sidelobe (dB)",
                "3 dB width (bins)",
                "SNR loss (dB)",
                "Sidelobe points",
                "Weak target found",
            ],
            win_rows,
        )
    }

<h2>5. Design choices on the tuning days</h2>
<p>Each step was added to the best chain so far and kept only if it helped, except the motion
correction, which is kept on the label-free evidence below although it lowers this score;
the standard chain
adds three things in one step (padding, interpolation, range correction). "Found" is a
radar point within 0.5 m of a moving labelled road user; the chance column is the same test
with the labels moved to random angles at the same range.</p>
{
        table(
            [
                "Settings",
                "Found",
                "Chance",
                "Stray moving pts/frame",
                "Angle minus label (deg)",
                "Points/frame",
            ],
            tune_rows,
        )
    }
<p>Hann windows do not find more objects but remove many sidelobe points; zero padding with
interpolation is the largest gain, because an 8-point angle FFT moves points up to about 10°
away from the object; OS-CFAR keeps the found rate and cuts stray points, and the false-alarm
sweep shows it ahead of CA-CFAR at every operating point tried. Static clutter removal deletes
parked objects without helping moving ones.</p>
{
        fig(
            REPORTS / "figures" / "cfar_operating_curve.png",
            "Found within 0.5 m against stray moving points per frame, CA and OS-CFAR, design Pfa "
            "from 1e-2 to 1e-6.",
            "70%",
        )
    }
<p>TDM motion correction. In each loop TX2 fires 60 us after TX1, so a moving target's TX2 echo
carries an extra phase that bends the 8-antenna angle. The four receivers of one transmitter
sample the same chirp, so an angle from them alone cannot contain that phase. It is coarser, but
it needs neither labels nor a camera. How each azimuth drifts away from it with speed, in degrees
per m/s (0 is right; strong moving points, every 10th frame, 95 % intervals over recordings):</p>
{table(["Azimuth", "Tuning days", "Test days"], ref_rows)}
<p>The phase jump between the two halves, which needs no angle at all, grows by
{N["ang_tuning_jump"]} rad ({N["ang_tuning_jump_ci"]}) per rad of expected motion phase on the
tuning days and {N["ang_test_jump"]} ({N["ang_test_jump_ci"]}) on the test days; 1 means the phase
is there. So the correction is right and the chain uses it. The labels drift like the uncorrected
radar on the tuning days; on the test days their drift is smaller and less certain. How the
labels got the radar's angle is not documented; the dataset's paper says that its camera results
were calibrated by hand.</p>
{
        fig(
            REPORTS / "figures" / "angle_reference.png",
            "Left: phase jump between the transmitter halves against the expected motion phase. "
            "Middle and right: azimuth minus the one-transmitter azimuth. The leftmost bin on the "
            "tuning days holds cars beyond 8.08 m/s, whose speed wraps around: there the "
            "correction makes the angle worse.",
        )
    }
<p>A score against the labels therefore favours the wrong angle:</p>
{
        table(
            [
                "Variant",
                "Median difference from the label (deg)",
                "Drift against the label (deg per m/s)",
            ],
            tdm_rows,
        )
    }
<p>Version 1.0.0 of this report read that table as an error of the correction and left it off. That
was wrong. A fixed step of about {N["ang_tuning_offset"]} rad between the halves also remains
({N["tdm_phase_offset"]} rad in the calibration above, which was fitted on other points). It
moves the 8-antenna azimuth by a constant {N["ang_tuning_on_const"].lstrip("-")}° against the
one-transmitter azimuth. Whether it sits in the receivers or in the second transmitter cannot be
told from labels that may share it (reports/checks/receiver_phase.csv), so it is not corrected.</p>
{
        fig(
            REPORTS / "figures" / "tdm_real.png",
            "Tuning days: median radar angle minus label angle against labelled radial speed for "
            "four variants. Flat means the same drift as the labels.",
            "70%",
        )
    }

<h2>6. Results on the held-out days</h2>
<p>Minimal: no windows, 8-point angle FFT, CA-CFAR. Standard: Hann windows, 64-point angle
FFT with interpolation, range-Doppler coupling correction, CA-CFAR. Final: standard with
OS-CFAR and the TDM motion correction. The first three columns were run once on the held-out days.
The correction was switched on after that, on the evidence of section 5, and the last chain was
then scored on the same days, so they were looked at twice. Brackets are 95 % intervals from
resampling recordings.</p>
{
        table(
            ["Measure (moving road users)", *[chain_name[c] for c in chains], "Chance (final)"],
            held,
        )
    }
<p>With the correction off, OS-CFAR finds
{
        N["gain_final_no_tdm_hann_pad64_0.5"].lstrip("+")
    } points more within 0.5 m than the standard chain (95 %
interval {N["gain_final_no_tdm_hann_pad64_0.5_ci"]} from resampling the same recordings,
{N["gain_final_no_tdm_hann_pad64_0.5_t"]} from a t distribution, better in
{N["gain_final_no_tdm_hann_pad64_0.5_better"]}). Switching the correction on changes the share by
{N["gain_final_final_no_tdm_0.5"]} points ({N["gain_final_final_no_tdm_0.5_ci"]}).</p>
<p>Per recording, the final chain's found rate within 1 m ranges from
{N["perrec_final_1_min"]} to {N["perrec_final_1_max"]} (minimal chain
{N["perrec_baseline_1_min"]} to {N["perrec_baseline_1_max"]}). Speed differences come largely from
the labels: on the tuning days, radar and labelled speeds agree in scale (orthogonal-fit slope
{N["tls_cyclist"]} for cyclists and {N["tls_car"]} for cars), while for pedestrians the
slope is {N["tls_pedestrian"]}. Static labelled objects ({N["static_objects"]}) are found
within 1.5 m (cars 2.5 m) at {N["final_static_found"]}, but that gate is wide: with
the moving objects placed at random angles, {N["found_final_random_all_1.5"]} have a point within
1.5 m; {N["unknown_objects"]} objects have
no reference speed and are counted apart.</p>
{
        fig(
            REPORTS / "figures" / "errors_test.png",
            "Held-out days: range, angle and speed differences from the labels.",
        )
    }
<p>Processing time per frame on {N["cpu"]} (one process, one thread, Python with NumPy,
other programs open; the chains take turns on every frame), in
milliseconds:</p>
{
        table(
            [
                "Chain",
                "Load",
                "Range FFT",
                "Doppler FFT",
                "CFAR",
                "Points",
                "Median total",
                "95th percentile",
            ],
            rt_rows,
        )
    }

<h2>7. Interference from other radars</h2>
<p>When another radar's chirp sweeps through this radar's band, its tone passes the receive
filter for a moment and leaves a short burst in the samples; the FFTs spread it over the whole
range-Doppler map and the noise floor rises. The recordings contain no other radars, so bursts
from one to three simulated radars (chirp settings drawn per frame from a fixed seed, passed
through a model of the receive filter) are added to the recorded frames at an
interference-to-noise ratio (INR) of 0 to 40 dB; at 20 dB, {N["itf_20_hit_share"]} of the
chirps carry a burst. Two detectors find the hit samples: a chip-style one (sample magnitude
and sample-to-sample jump against the chirp's mean, after TI SWRA725) and a residual one
(targets' range bins removed, each sample compared with the median over the frame's chirps
at the same position). Four repairs replace them: zeroing, blanking with a smooth window
({N["itf_cfg_taper"]} samples of taper), a straight line, and AR prediction (Burg, order
{N["itf_cfg_ar_order"]}, {N["itf_cfg_ar_context"]} samples of context on each side). Two
masks built from the known interference serve as references: the true mask (every sample
lifted above the noise) and the strong-hit mask (lifted at least 10 dB above).</p>
<p>All thresholds and repair settings were chosen on the tuning days (every 54th frame) and
left unchanged for the test days, scored on every ninth frame ({N["itf_frames"]} frames,
{N["itf_recordings"]} recordings). The score is the F1 of the repaired frame's points against
the clean frame's points (matched within 0.5 m; speed is not compared, and points moved to random
angles at their own range reach {N["itf_chance_f1"]}); brackets are 95 % intervals from resampling
whole recordings. This study was run with the TDM correction off on both sides of the
comparison.</p>
{table(["Agreement with the clean frame (F1)", "INR 20 dB", "INR 30 dB", "INR 40 dB"], itf_rows)}
{
        fig(
            REPORTS / "figures" / "interference_results.png",
            "Test days: F1 and stray moving points against INR, and every mask and repair at "
            "30 dB.",
        )
    }
<p>AR repair gives the largest gain: against no repair on the same resampled recordings, the
chip-style detector with AR adds {N["itf_20_chip_ar_gain"]} to the F1 at 20 dB
({N["itf_20_chip_ar_gain_lo"]} to {N["itf_20_chip_ar_gain_hi"]}) and {N["itf_40_chip_ar_gain"]}
at 40 dB. Repairing every hit sample is usually worse than repairing only the strongly hit
ones: zeroing
the true mask at 20 dB gives {N["itf_20_oracle_zero_f1"]}, below no repair
({N["itf_20_none_f1"]}), and even with AR the true mask trails the strong-hit mask at 30 dB
({N["itf_30_oracle_ar_f1"]} against {N["itf_30_strong_ar_f1"]}). Cutting samples from some
chirps and not others modulates strong echoes from chirp to chirp, which the Doppler FFT turns
into false moving points: blanking with the true mask gives {N["itf_0_oracle_taper_stray"]}
stray moving points per frame even at 0 dB (no repair: {N["itf_0_none_stray"]}). Blanking also
inflates a "found within 0.5 m" score simply by making more points
({N["itf_20_oracle_taper_points"]} points per frame at 20 dB against {N["itf_clean_points"]}),
which is why the F1 against the clean frame is the main score. Below 20 dB the residual
detector flags nothing; the chip-style detector still flags {N["itf_10_chip_ar_flagged"]} of
the samples at 10 dB, only {N["itf_10_chip_ar_mask_p_pct"]} of them on interference, but AR
refills them so closely that the F1 barely moves ({N["itf_10_chip_ar_f1"]} against
{N["itf_10_none_f1"]}). The gain holds with exactly one, two or three other radars and with a
receive filter half as long, and the tuning days gave the same picture (no repair
{N["itf_tuning_20_none_f1"]} and {N["itf_tuning_40_none_f1"]} at 20 and 40 dB, against
{N["itf_20_none_f1"]} and {N["itf_40_none_f1"]} here). The AR repair is the slow step in Python:
in the scoring run at 20 dB it took a median of {N["itf_20_chip_ar_t_repair"]} ms per frame
after the chip-style detector, against {N["itf_clean_chain_ms"]} ms for the whole chain in the
same run (two scoring processes shared the laptop; timed by itself the chain takes
{N["final_no_tdm_ms"]} ms).</p>
{
        fig(
            REPORTS / "figures" / "interference_chirp.png",
            "One tuning-day chirp at 20 dB: the burst, the true and detected masks, and the "
            "four repairs against the clean samples.",
            "85%",
        )
    }
{
        fig(
            REPORTS / "figures" / "interference_before_after.png",
            "One tuning-day frame at 40 dB: clean, interfered with no repair, and after the "
            "residual detector and AR repair, which restores the moving objects near 10 m but "
            "leaves false points in columns at a few fixed speeds and, at all speeds, beyond 24 m.",
        )
    }

<h2>8. Limitations</h2>
<ul>
<li>Labels come from a camera detector with a depth estimate, so differences from them include
the label's own error; the simulated checks show the chain's own accuracy. The labelled azimuths
also lean towards the radar's uncorrected angle, so they cannot rank angle methods.</li>
<li>"Found" means a point within a distance of the labelled centre, not that the point came
from that object; the chance level and the stray-point count bound how much that matters.
Unlabelled road users make the stray-point count an upper bound on false points.</li>
<li>No antenna channel calibration is applied. The step between the transmitter halves leaves a
constant azimuth offset of about {N["ang_tuning_on_const"].lstrip("-")}° unexplained.</li>
<li>The virtual array is one horizontal line: no elevation. Cars above ±8.08 m/s alias in
speed, and the motion correction then bends their angle instead of straightening it.</li>
<li>The interference is simulated with a model of the receive filter (whose shape TI does not
publish) and added to recorded frames; no recording with real interfering radars was used, and
the other radars' settings span chosen ranges, not a survey of radars on the road. Its score is
agreement with the clean frame, not with the labels.</li>
{matlab_limit}
<li>Daytime recordings from one campus in 2019, from a parked radar; no hardware of my own.</li>
</ul>

<h2>References</h2>
<ol class="refs">
<li>X. Gao, Y. Luo, G. Xing, S. Roy, H. Liu, "Raw ADC Data of 77GHz MMWave radar for Automotive
Object Detection", IEEE DataPort, 2022, doi 10.21227/xm40-jx59.</li>
<li>X. Gao et al., "RAMP-CNN: A Novel Neural Network for Enhanced Automotive Radar Object
Recognition", IEEE Sensors Journal, vol. 21, no. 4, pp. 5119-5132, 2021.</li>
<li>Texas Instruments, "AWR1843 Single-Chip 77- and 79-GHz FMCW Radar Sensor", data sheet
SWRS222D, 2024; "xWR1843 Evaluation Module (xWR1843BOOST) Single-Chip mmWave Sensing
Solution", user's guide SPRUIM4B, 2020.</li>
<li>Texas Instruments, "Interference Mitigation on the AWR294x Transceiver", application
note SWRA725, 2021.</li>
<li>S. Neemat, O. Krasnov, A. Yarovoy, "An Interference Mitigation Technique for FMCW Radar
Using Beat-Frequencies Interpolation in the STFT Domain", IEEE Transactions on Microwave Theory
and Techniques, vol. 67, no. 3, pp. 1207-1220, 2019.</li>
<li>H. Rohling, "Radar CFAR Thresholding in Clutter and Multiple Target Situations", IEEE
Transactions on Aerospace and Electronic Systems, vol. 19, no. 4, pp. 608-621, 1983.</li>
<li>W. J. Albersheim, "A Closed-Form Approximation to Robertson's Detection
Characteristics", Proceedings of the IEEE, vol. 69, no. 7, p. 839, 1981.</li>
<li>D. C. Rife and R. R. Boorstyn, "Single-Tone Parameter Estimation from Discrete-Time
Observations", IEEE Transactions on Information Theory, vol. 20, no. 5, pp. 591-598, 1974.</li>
</ol>
</body></html>"""


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--browser")
    args = ap.parse_args()
    html = DOCS / "report.html"
    html.write_text(build_html(), encoding="utf-8")
    browser = args.browser or next(
        (b for b in BROWSERS if Path(b).exists() or shutil.which(b)), None
    )
    if browser is None:
        print(f"wrote {html}; no Edge or Chrome found, print it to PDF by hand")
        return
    pdf = DOCS / "report.pdf"
    subprocess.run(
        [
            browser,
            "--headless",
            "--disable-gpu",
            "--no-pdf-header-footer",
            f"--print-to-pdf={pdf}",
            html.resolve().as_uri(),
        ],
        check=True,
        timeout=120,
    )
    print(f"wrote {html} and {pdf} ({pdf.stat().st_size / 1e6:.2f} MB)")


if __name__ == "__main__":
    main()
