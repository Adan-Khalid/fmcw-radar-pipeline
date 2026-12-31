# Experiments

One row per run that produces a number used anywhere. Baseline first, then one step at a time (E5 adds three things together). All runs are deterministic: simulated frames use fixed seeds (2026 and up), real frames are processed without randomness, and rerunning a simulation reproduces its CSV byte for byte. `scripts/reproduce_reports.sh` rebuilds every file in `reports/` from the cached point clouds and the recordings (the demo animation is made separately by `scripts/make_demo.py`).

## Simulated truth (`scripts/sim_checks.py --settings final`, output in `reports/sim/`)

| ID | What | Result |
| --- | --- | --- |
| S1 | Windows: sidelobes, sidelobe points from one strong target, a target 40 dB weaker six range bins away (`windows.csv`) | sidelobe points per strong target: no window 90.8, Hann 3.5, Blackman 3.4, Chebyshev 3.6, Hamming 8.2, Taylor 16.7; weak target found in 0 of 20 trials with no window or Taylor, 19 of 20 with Hamming, 20 of 20 with Hann, Blackman and Chebyshev |
| S2 | Angle FFT size 8 to 256, with and without parabolic interpolation (`angle_padding.csv`, 300 targets) | RMS angle error: 8 points 4.87°; 64 points with interpolation 0.129°; no gain beyond 64 |
| S3 | TDM correction against speed, target simulated with and without the TX2 motion phase (`tdm_correction.csv`) | at 6 m/s and 20°: 4.37° error without the correction, 0.00° with it; applied to data without the motion phase it adds -4.25°; at 10 m/s (beyond ±8.08) the corrected error is 12.0° |
| S4 | Detection and RMS error against SNR per raw sample, with the Cramer-Rao bound (`accuracy_vs_snr.csv`, 100 targets per level, frames with the TX2 motion phase and the chain's correction on) | detection 0 at -45 dB, 0.21 at -40 dB, 0.97 at -35 dB, 1 from -30 dB; at -20 dB: 4.6 mm, 1.25 mm/s, 0.19° (bound 1.70 mm, 0.48 mm/s, 0.12°); at 0 dB: 2.4 mm, 0.66 mm/s, 0.022° |
| S5 | High-SNR error floor, moving and stationary targets at 0 dB (`error_floor.csv`) | range 2.6 mm (0.012 bin moving, 0.011 bin stationary), the same for both: the floor comes from the peak fit; speed 0.76 mm/s moving against 0.13 mm/s stationary: motion during the frame matters for speed |
| S6 | False-alarm rate on noise-only frames, CA and OS, design 1e-3 and 1e-4, Hann and no windows (`cfar_false_alarms.csv`, 627,300 cells each) | Hann: 1.1e-3 and 1.3e-4 for both detectors; no windows: 1.0e-3 and 1.1e-4. The excess with Hann comes from correlated neighbouring cells |

## Real recordings, tuning days

Data: the 12 recordings of 2019-04-09 and 2019-04-30, every third frame (3,598 frames), 3,720 moving labelled pedestrians, cyclists and cars in the scored area (1 m to 27.6 m, within ±50°). Settings: `configs/pipeline_<name>.yaml`. Files: `reports/real/tuning/comparison.csv` and `found_controls.csv`.

"Found" is a radar point within 0.5 m of a moving labelled road user; "chance" is the same test with the labels moved to random angles at their own range.

| ID | Settings | Change from | Found (0.5 m) | Chance | Stray moving points per frame | Median angle minus label (deg) | Points per frame | Decision |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| E1 | `baseline` (minimal) | no windows, 8-point angle FFT, CA-CFAR | 0.430 | 0.141 | 21.6 | 3.13 | 80.1 | baseline |
| E2 | `win_hann` | E1 + Hann | 0.420 | 0.115 | 15.0 | 3.13 | 47.8 | kept (D8) |
| E3 | `win_blackman` | E1 + Blackman | 0.420 | 0.111 | 12.7 | 3.13 | 41.6 | not kept (D8) |
| E4 | `win_chebyshev60` | E1 + Chebyshev 60 dB | 0.420 | 0.117 | 14.5 | 3.13 | 47.3 | not kept (D8) |
| E5 | `hann_pad64` (standard) | E2 + 64-point angle FFT, interpolation, coupling correction | 0.884 | 0.137 | 12.3 | 1.02 | 47.8 | kept (D9) |
| E6 | `cfar_os` (= `final_no_tdm`) | E5 + OS-CFAR | 0.905 | 0.153 | 7.9 | 1.01 | 49.2 | kept (D10) |
| E7 | `static_removed` | E5 + static clutter removal | 0.887 | 0.115 | 12.7 | 1.06 | 40.6 | not kept (D11) |
| E8 | `tdm_on` | E5 + TDM correction | 0.816 | 0.142 | 12.6 | 1.43 | 47.8 | scores worse because the labels share the uncorrected angle; correction kept, see E17 (D12) |

| ID | What | Output | Result |
| --- | --- | --- | --- |
| E9 | Radar speed against labelled radial speed, E6 settings, moving objects at 1 to 7 m/s | `speed_agreement.csv` (`scripts/speed_check.py`) | least-squares slope 0.65, 0.92, 0.95 and orthogonal-fit slope 0.71, 0.97, 1.16 (pedestrians, cyclists, cars); median difference near 0; median absolute difference 0.40 to 0.76 m/s |
| E10 | Conventions: range direction, angle sign, speed sign, label frame offset, two recordings | `reports/checks/conventions.csv` (`scripts/check_conventions.py --settings final_no_tdm`) | range not flipped, positive azimuth to +x, positive speed away; no offset within ±1 frame clearly better than 0 |
| E13 | CFAR false-alarm sweep, design Pfa 1e-2 to 1e-6, CA (standard chain) and OS (final chain without the TDM correction) | `cfar_sweep.csv`, `found_controls.csv`, `reports/figures/cfar_operating_curve.png` | OS-CFAR finds more moving road users than CA-CFAR at every number of stray points tried |
| E14 | TDM variants on the final chain: no correction, TDM correction, TX2 phase calibration (the -0.67 rad step removed from the TX2 half), both; angle of each object's strongest moving point | `tdm_calibration.csv`, `reports/figures/tdm_real.png` | median difference from the label 1.12°, 1.48°, 2.40°, 2.55°; slope against speed +0.09, -0.50, +0.02, -0.50 degrees per m/s. Flat without the correction because the labels carry the same error (E17) |
| E15 | Phase jump between antenna 4 (TX1) and 5 (TX2) on strong moving points, with simulated controls | `reports/checks/tdm_phase.csv`, `reports/figures/tdm_phase.png` (`scripts/tdm_phase_check.py`) | controls behave as expected (slope 1.01 with the motion phase, 0.02 without); recordings: offset -0.67 rad, spread 0.52 rad against the "present" model and 0.71 rad against "removed", so the motion phase is present; the fitted slope of 0.52 is too low because cars beyond the speed limit wrap around (E17 repeats it below 4 m/s) |
| E16 | Is the step between the halves a TX2 offset or a receiver mismatch? Strongest moving point within 1 m of each labelled pedestrian or cyclist, SNR at least 20 dB, labelled azimuth within ±40°, every 10th tuning-day frame (650 points); receiver phases fitted against the labelled angles inside each half; criteria fixed before the run | `reports/checks/receiver_phase.csv` (`scripts/receiver_phase_check.py`) | all three criteria hold: the TX2-minus-TX1 phase is the same on all four receivers (spread 0.004 rad, criterion below 0.15); RX1 minus RX4 is -0.40 rad (-0.49 to -0.33) and RX2 minus RX1 +0.35 rad; removing the receiver phases takes the jump offset from -0.63 rad (-0.67 to -0.58) to -0.11 (-0.21 to 0.05), at least halving it; the TX2 offset against the labels is -0.11 rad (-0.21 to 0.05, includes zero), at most a third of the jump. This trusts the labelled angle. E17 shows that the labels carry the radar's own angle error; if they share the array's angle, a pure TX2 offset would give almost the same fit (RX1 minus RX4 -0.36 rad, TX2 offset -0.15 rad, last rows of the CSV) and pass all three criteria. So the check cannot tell the two apart |
| E17 | Which angle is right for a moving object? 8-antenna azimuth with and without the TDM correction, and the labelled azimuth, against the azimuth from the receivers of one transmitter at a time, which cannot contain the motion phase; strong moving points (SNR at least 20 dB, 0.5 m/s or faster, within ±40°), every 10th frame of all 22 recordings; phase jump fitted below 4 m/s | `reports/checks/angle_reference.csv`, `reports/figures/angle_reference.png` (`scripts/angle_reference_check.py`) | tuning days: jump slope 0.95 (0.78 to 1.06), so the motion phase is present; azimuth drift 0.70 degrees per m/s (0.63 to 0.73) without the correction, -0.02 (-0.08 to 0.01) with it, labels 0.66 (0.48 to 0.75). Test days, as a repeat: 1.04 (0.96 to 1.16), 0.74 (0.66 to 0.84), 0.03 (-0.05 to 0.12), labels 0.38 (-0.01 to 0.61). Simulation: 1.01, 0.73, 0.00. The correction is turned on (D12) |

## Test days (every frame)

Data: the 10 recordings of 2019-05-09 and 2019-05-29 (8,980 frames); 9 of them hold moving labelled road users in the scored area: 7,560 moving labelled positions (3,241 pedestrians, 3,313 cyclists, 1,006 cars; one per object and frame, from 96 label tracks), 6,508 static, 5,967 without a reference speed. Brackets: 95 % intervals from resampling recordings (`scripts/found_controls.py`).

| ID | Settings | Found within 0.5 m | Found within 1 m | Stray moving points per frame | Median angle difference from the label, common 6,441 objects (deg) | Points per frame |
| --- | --- | --- | --- | --- | --- | --- |
| E11a | `baseline` (minimal) | 0.372 (0.262 to 0.457) | 0.693 (0.536 to 0.804) | 23.7 | 2.91 | 77.4 |
| E11b | `hann_pad64` (standard) | 0.757 (0.635 to 0.866) | 0.941 (0.900 to 0.976) | 13.6 | 1.87 | 47.4 |
| E11c | `final_no_tdm` (called `final` in version 1.0.0) | 0.798 (0.689 to 0.894) | 0.960 (0.933 to 0.983) | 9.2 | 1.94 | 50.5 |
| E11d | `final` (with the TDM correction) | 0.793 (0.695 to 0.881) | 0.959 (0.931 to 0.983) | 9.2 | 2.12 | 50.5 |
| chance | labels at random angles, final chain's points | 0.139 | 0.304 | | | |

Counting only points that move themselves (0.3 m/s or faster), found within 0.5 m: 0.360, 0.662, 0.726, 0.726; chance 0.104 (`found_controls.csv`).

Paired differences on the same recordings, found within 0.5 m (`paired_gain.csv`): E11c minus E11b +4.1 points (2.6 to 6.5 from resampling, 1.7 to 6.5 from a t distribution, better in 9 of 9 recordings); E11d minus E11b +3.6 (0.2 to 7.2, or -0.5 to 7.7 from a t distribution, 7 of 9), so not certain with nine recordings; E11d minus E11c -0.5 (-3.5 to 1.7, 4 of 9), so the correction neither raises nor lowers this score by an amount that can be told from zero. The labels lean towards the uncorrected angle (E17), so this score cannot show what the correction gains.

Per recording, the final chain's 1 m figure ranges from 0.854 to 1.000 (minimal chain 0.109 to 0.919), `found_per_recording.csv`. Other measures (`comparison.csv`): speed-matched 0.440, 0.518, 0.545, 0.545; share of moving points on a labelled object 0.43, 0.30, 0.47, 0.48.

Order of the runs: E11c was frozen before any test-day result was seen; E11a and E11b were scored afterwards as references, with no choice made on them. E11d came last, after version 1.0.0: the correction was turned on because of the tuning-day evidence in E17, and the test days were then scored a second time. They are therefore no longer untouched for E11d, and both rows stay in the table.

## Processing time (`scripts/time_pipeline.py --settings baseline hann_pad64 final_no_tdm final`)

| ID | What | Result (`reports/runtime/runtime.csv`) |
| --- | --- | --- |
| E12 | 300 frames of 2019_04_30_mlms000, one process and one thread, Intel Core i7-10610U | median 35.4, 35.9, 48.1 and 47.5 ms per frame (minimal, standard, final without the TDM correction, final); 95th percentile 46.7, 46.2, 60.9 and 60.0 ms. The four take turns on every frame, so they see the same load; the correction itself costs nothing measurable. The laptop was not idle (30 to 60 % total load from other programs). Version 1.0.0 gave 29.0, 29.4 and 37.2 ms on a quieter laptop, timed one chain after the other; a run at about 70 % load gave 53.4, 53.6, 71.1 and 70.7 ms |

## Interference from other radars (`reports/interference/`)

| ID | What | Result |
| --- | --- | --- |
| I1 | Burst models against the closed-form energy A² x (time in band) x f_s, slope differences 0.25 to 64 MHz/us, 32 crossing times each, seed 7 (`scripts/interference_model_check.py`, `model_check.csv`) | full receive-filter model 0.976 at every slope difference; simple model 0.976 to 0.977 on average up to 4 MHz/us, but per burst from nothing to 1.17 times at 16 MHz/us and to 4.7 times at 64, missing 53 % of bursts at 32 MHz/us and 75 % at 64; median burst length (samples within 20 dB of the in-band level) 71 to 2 samples for the full model, 58 to 0 for the simple one |
| I2 | Start of each chirp in clean frames, and what the detectors flag there with no interference: 10 frames from each of the 12 tuning-day recordings (`scripts/chirp_start_check.py`, `chirp_start.csv`) | first four samples at 3.3, 2.8, 2.4 and 2.1 times the typical level (a settling transient in every chirp); share of clean samples flagged at k = 2: chip-style 2.2 %, residual with a per-chirp median 3.5 %, residual with a per-position median over chirps 0.03 % (at k = 1.5: 9.4 %, 9.2 % and 2.7 %). The residual detector uses the per-position median from here on (D17) |
| I3 | Two earlier tuning sweeps on every 54th tuning-day frame, whose files were replaced by the next sweep (no numbers kept) | first sweep (residual k up to 4, chip-style k up to 6, blanking length up to 8, AR order up to 16 with 64 context samples): several best settings were the largest tried, and zeroing with a detector agreed better with the clean frame than zeroing with the true mask, so the true mask is not a best case for repairs that throw samples away. The grid was widened (k up to 8, length up to 16, AR order up to 24 with 96 samples) and a second reference was added: the samples hit at least 10 dB above the noise (the strong mask). Second sweep: the AR setting came out inside the grid (order 16, 64 samples), but zeroing and blanking still did best at the largest k and blanking length, with blanking still improving. For the last sweep the repairs were set to the settings the true mask chose, the grid was widened again (k up to 16, length up to 32), and the rule was fixed beforehand that its choices are used as they come |
| I4 | Last tuning sweep, every 54th tuning-day frame (204 frames, 12 recordings, 194 moving road users), INR 20 and 40 dB, 1 to 3 interferers per frame (`reports/interference/tuning/summary.csv`, `choices.csv`) | choices and F1 in the table below. AR order 16 with 64 context samples is inside the grid (mean F1 0.729; order 16 with 96 samples 0.728, order 24 with 96 samples 0.718). Three choices are again the largest value tried and are used as they come: blanking length 32 (0.537, against 0.534 at length 16, with more stray moving points: 84.8 against 70.4 per frame), and residual k 16 for blanking (0.693, k 12: 0.672) and for linear interpolation (0.695, k 12: 0.693). At 20 dB those two residual settings flag well under 0.01 % of samples, so they leave the frame almost as it is and act on strong bursts only. With every repair the strong mask agrees with the clean frame at least as well as the true mask, at both levels |
| I5 | Test days, once, with the I4 settings unchanged: every ninth frame (1,000 frames, 10 recordings, 855 moving road users), INR 0 to 40 dB with 1 to 3 interferers, exactly 1, 2 and 3 interferers at 20 dB, and the gentle filter at 20 dB; 138 chain runs per frame (`reports/interference/test/summary.csv`, `gain_over_none.csv`, `per_recording.csv`) | table below; intervals from 2,000 resamples of whole recordings (seed 2028), gains over no repair paired over the same resamples. AR is the best repair for every mask from 20 dB up, and the strong mask with AR is best of all. At 0 and 10 dB the residual detector flags nothing and the chip-style detector at its AR setting flags about 1.1 to 1.2 % of the samples, almost all of them false, with F1 within 0.003 of no repair, while every repair with the true mask falls below no repair at 10 dB (AR too: 0.952 against 0.958), and all but AR at 20 dB. True mask with blanking: 226 points per frame at 20 dB (clean 50.4) and 27.8 stray moving points per frame even at 0 dB (clean 9.3). Fixed counts of 1, 2 and 3 interferers at 20 dB, chip-style + AR: 0.923, 0.885, 0.863 against 0.894, 0.844, 0.815 with no repair; gentle filter: 0.894 against 0.853. Median AR repair time per frame: 363 ms after the chip-style detector, 13 ms after the residual one, 154 ms with the strong mask; the chain itself 89 ms |

Agreement with the clean frame's points (F1) at INR 20 / 40 dB for the chosen settings, from I4. No repair: 0.834 / 0.292, with 11.9 / 103.6 stray moving points per frame (clean frames: 8.1) and the noise floor 1.03 / 12.72 dB higher. Blanking here is at length 16, the length the detectors and the strong mask were run with.

| Repair | Chip-style k, widening | F1 | Residual k, widening | F1 | True mask F1 | Strong mask F1 |
| --- | --- | --- | --- | --- | --- | --- |
| Zeroing | 4, 0 | 0.842 / 0.476 | 8, 0 | 0.844 / 0.484 | 0.506 / 0.473 | 0.708 / 0.478 |
| Smooth-window blanking | 8, 0 | 0.805 / 0.544 | 16, 0 | 0.835 / 0.552 | 0.548 / 0.519 | 0.552 / 0.541 |
| Linear interpolation | 3, 0 | 0.851 / 0.567 | 16, 2 | 0.835 / 0.555 | 0.643 / 0.494 | 0.731 / 0.546 |
| AR prediction (order 16, 64 samples) | 3, 2 | 0.890 / 0.644 | 8, 2 | 0.865 / 0.673 | 0.896 / 0.562 | 0.917 / 0.701 |

Test days (I5): agreement with the clean frame's points (F1) at INR 20 / 30 / 40 dB. No repair: 0.849 / 0.509 / 0.313, with 13.2 / 59.2 / 104.3 stray moving points per frame (clean frames: 9.3). Intervals are in `summary.csv`.

| Repair | Chip-style detector | Residual detector | True mask | Strong mask |
| --- | --- | --- | --- | --- |
| Zeroing | 0.851 / 0.666 / 0.491 | 0.857 / 0.717 / 0.500 | 0.494 / 0.444 / 0.447 | 0.693 / 0.502 / 0.446 |
| Smooth-window blanking (length 32) | 0.799 / 0.543 / 0.513 | 0.849 / 0.496 / 0.520 | 0.517 / 0.508 / 0.496 | 0.522 / 0.517 / 0.508 |
| Linear interpolation | 0.869 / 0.636 / 0.526 | 0.849 / 0.606 / 0.493 | 0.541 / 0.482 / 0.449 | 0.634 / 0.540 / 0.477 |
| AR prediction (order 16, 64 samples) | 0.890 / 0.809 / 0.628 | 0.868 / 0.828 / 0.637 | 0.906 / 0.728 / 0.516 | 0.927 / 0.856 / 0.686 |
