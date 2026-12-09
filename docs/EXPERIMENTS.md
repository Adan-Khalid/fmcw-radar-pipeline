# Experiments

One row per run that produces a number used anywhere. Baseline first, then one change at a time. All runs are deterministic: simulated frames use fixed seeds (2026 and up), real frames are processed without randomness, and rerunning a simulation reproduces its CSV byte for byte. `scripts/reproduce_reports.sh` rebuilds every file in `reports/` from the cached point clouds and the recordings (the demo animation is made separately by `scripts/make_demo.py`).

## Simulated truth (`scripts/sim_checks.py --settings final`, output in `reports/sim/`)

| ID | What | Result |
| --- | --- | --- |
| S1 | Windows: sidelobes, sidelobe points from one strong target, a target 40 dB weaker six range bins away (`windows.csv`) | sidelobe points per strong target: no window 90.8, Hann 3.5, Blackman 3.4, Chebyshev 3.6, Hamming 8.2, Taylor 16.7; weak target found in 0 of 20 trials with no window or Taylor, 19 of 20 with Hamming, 20 of 20 with Hann, Blackman and Chebyshev |
| S2 | Angle FFT size 8 to 256, with and without parabolic interpolation (`angle_padding.csv`, 300 targets) | RMS angle error: 8 points 4.87°; 64 points with interpolation 0.129°; no gain beyond 64 |
| S3 | TDM correction against speed, target simulated with and without the TX2 motion phase (`tdm_correction.csv`) | at 6 m/s and 20°: 4.37° error without the correction, 0.00° with it; applied to data without the motion phase it adds -4.25°; at 10 m/s (beyond ±8.08) the corrected error is 12.0° |
| S4 | Detection and RMS error against SNR per raw sample, with the Cramer-Rao bound (`accuracy_vs_snr.csv`, 100 targets per level, frames without the TX2 motion phase) | detection 0 at -45 dB, 0.21 at -40 dB, 0.99 at -35 dB, 1 from -30 dB; at -20 dB: 4.8 mm, 1.19 mm/s, 0.21° (bound 1.70 mm, 0.48 mm/s, 0.12°); at 0 dB: 2.5 mm, 0.65 mm/s, 0.023° |
| S5 | High-SNR error floor, moving and stationary targets at 0 dB (`error_floor.csv`) | range 2.6 mm (0.012 bin moving, 0.011 bin stationary), the same for both: the floor comes from the peak fit; speed 0.76 mm/s moving against 0.13 mm/s stationary: motion during the frame matters for speed |
| S6 | False-alarm rate on noise-only frames, CA and OS, design 1e-3 and 1e-4, Hann and no windows (`cfar_false_alarms.csv`, 627,300 cells each) | Hann: 1.1e-3 and 1.3e-4 for both detectors; no windows: 1.0e-3 and 1.1e-4. The excess with Hann comes from correlated neighbouring cells |

## Real recordings, tuning days

Data: the 12 recordings of 2019-04-09 and 2019-04-30, every third frame (3,598 frames), 3,720 moving labelled pedestrians, cyclists and cars in the scored area (1 m to 27.6 m, within ±50°). Settings: `configs/pipeline_<name>.yaml`. Files: `reports/real/tuning/comparison.csv` and `found_controls.csv`.

"Found" is a radar point within 0.5 m of a moving labelled road user; "chance" is the same test with the labels moved to random angles at their own range.

| ID | Settings | Change from | Found (0.5 m) | Chance | Stray moving points per frame | Median angle error (deg) | Points per frame | Decision |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| E1 | `baseline` (minimal) | no windows, 8-point angle FFT, CA-CFAR | 0.430 | 0.141 | 21.6 | 3.13 | 80.1 | baseline |
| E2 | `win_hann` | E1 + Hann | 0.420 | 0.115 | 15.0 | 3.13 | 47.8 | kept (D8) |
| E3 | `win_blackman` | E1 + Blackman | 0.420 | 0.111 | 12.7 | 3.13 | 41.6 | not kept (D8) |
| E4 | `win_chebyshev60` | E1 + Chebyshev 60 dB | 0.420 | 0.117 | 14.5 | 3.13 | 47.3 | not kept (D8) |
| E5 | `hann_pad64` (standard) | E2 + 64-point angle FFT, interpolation, coupling correction | 0.884 | 0.137 | 12.3 | 1.02 | 47.8 | kept (D9) |
| E6 | `cfar_os` (= `final`) | E5 + OS-CFAR | 0.905 | 0.153 | 7.9 | 1.01 | 49.2 | kept (D10) |
| E7 | `static_removed` | E5 + static clutter removal | 0.887 | 0.115 | 12.7 | 1.06 | 40.6 | not kept (D11) |
| E8 | `tdm_on` | E5 + TDM correction | 0.816 | 0.142 | 12.6 | 1.43 | 47.8 | not kept (D12) |

| ID | What | Output | Result |
| --- | --- | --- | --- |
| E9 | Radar speed against labelled radial speed, E6 settings, moving objects at 1 to 7 m/s | `speed_agreement.csv` (`scripts/speed_check.py`) | least-squares slope 0.65, 0.92, 0.95 and orthogonal-fit slope 0.71, 0.97, 1.16 (pedestrians, cyclists, cars); median difference near 0; median absolute difference 0.40 to 0.76 m/s |
| E10 | Conventions: range direction, angle sign, speed sign, label frame offset, two recordings | `reports/checks/conventions.csv` (`scripts/check_conventions.py --settings final`) | range not flipped, positive azimuth to +x, positive speed away; no offset within ±1 frame clearly better than 0 |
| E13 | CFAR false-alarm sweep, design Pfa 1e-2 to 1e-6, CA (standard chain) and OS (final chain) | `cfar_sweep.csv`, `found_controls.csv`, `reports/figures/cfar_operating_curve.png` | OS-CFAR finds more moving road users than CA-CFAR at every number of stray points tried |
| E14 | TDM variants on the final chain: no correction, TDM correction, TX2 phase calibration (the -0.67 rad step removed from the TX2 half), both; angle of each object's strongest moving point | `tdm_calibration.csv`, `reports/figures/tdm_real.png` | median angle error 1.12°, 1.48°, 2.40°, 2.55°; slope against speed +0.09, -0.50, +0.02, -0.50 degrees per m/s |
| E15 | Phase jump between antenna 4 (TX1) and 5 (TX2) on strong moving points, with simulated controls | `reports/checks/tdm_phase.csv`, `reports/figures/tdm_phase.png` (`scripts/tdm_phase_check.py`) | controls behave as expected (slope 1.01 with the motion phase, 0.02 without); recordings: offset -0.67 rad, spread 0.52 rad against the "present" model and 0.71 rad against "removed"; not conclusive on its own; the offset is mostly receiver phase mismatch (E16) |
| E16 | Is the step between the halves a TX2 offset or a receiver mismatch? Strongest moving point within 1 m of each labelled pedestrian or cyclist, SNR at least 20 dB, labelled azimuth within ±40°, every 10th tuning-day frame (650 points); receiver phases fitted against the labelled angles inside each half; criteria fixed before the run | `reports/checks/receiver_phase.csv` (`scripts/receiver_phase_check.py`) | all three criteria hold: the TX2-minus-TX1 phase is the same on all four receivers (spread 0.004 rad, criterion below 0.15); RX1 minus RX4 is -0.40 rad (-0.49 to -0.33) and RX2 minus RX1 +0.35 rad; removing the receiver phases takes the jump offset from -0.63 rad (-0.67 to -0.58) to -0.11 (-0.21 to 0.05), at least halving it; the TX2 offset against the labels is -0.11 rad (-0.21 to 0.05, includes zero), at most a third of the jump. The step is mostly receiver phase mismatch at the junction of the halves |

## Test days, scored once per chain (every frame)

Data: the 10 recordings of 2019-05-09 and 2019-05-29 (8,980 frames); 9 of them hold moving labelled road users in the scored area: 7,560 moving (3,241 pedestrians, 3,313 cyclists, 1,006 cars), 6,508 static, 5,967 without a reference speed. Brackets: 95 % intervals from resampling recordings (`scripts/found_controls.py`).

| ID | Settings | Found within 0.5 m | Found within 1 m | Stray moving points per frame | Median angle error, common 6,442 objects (deg) | Points per frame |
| --- | --- | --- | --- | --- | --- | --- |
| E11a | `baseline` (minimal) | 0.372 (0.262 to 0.457) | 0.693 (0.536 to 0.804) | 23.7 | 2.91 | 77.4 |
| E11b | `hann_pad64` (standard) | 0.757 (0.635 to 0.866) | 0.941 (0.900 to 0.976) | 13.6 | 1.87 | 47.4 |
| E11c | `final` | 0.798 (0.689 to 0.894) | 0.960 (0.933 to 0.983) | 9.2 | 1.94 | 50.5 |
| chance | labels at random angles, final chain's points | 0.139 | 0.307 | | | |

Per recording, the final chain's 1 m figure ranges from 0.865 to 1.000 (minimal chain 0.109 to 0.919), `found_per_recording.csv`. Other measures (`comparison.csv`): speed-matched 0.440, 0.518, 0.545; share of moving points on a labelled object 0.43, 0.30, 0.47. The final chain was frozen before any test-day result was seen; the minimal and standard chains were scored afterwards as references, with no choice made on them.

## Processing time (`scripts/time_pipeline.py --settings baseline hann_pad64 final`)

| ID | What | Result (`reports/runtime/runtime.csv`) |
| --- | --- | --- |
| E12 | 300 frames of 2019_04_30_mlms000, one process and one thread, Intel Core i7-10610U | median 29.0, 29.4 and 37.2 ms per frame (minimal, standard, final); 95th percentile 34.1, 33.3 and 43.3 ms |
