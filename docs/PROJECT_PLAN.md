# Design overview

How the repository is organised: the stages of the work, where each result comes from, the package layout and the conventions every function follows.

## Stages

| Stage | What was made | Checked by |
| --- | --- | --- |
| Requirements | `docs/REQUIREMENTS.md`: chirp settings, derived limits, requirement table with pass or fail, link budget | `tests/test_config_limits.py`, `reports/limits/` |
| Theory | `docs/LEARNING.md`: beat signal, range and Doppler FFTs, virtual array and angle FFT, TDM motion phase, CFAR thresholds for summed channels | derivations re-checked in code tests |
| Python chain | `src/fmcwpipe` | tests on simulated frames and made-up files (`tests/`) |
| MATLAB chain | `matlab/+fmcw`, `matlab/studies`, `matlab/tests` | written to mirror the Python code; run in MATLAB R2026b and checked against Python (`reports/matlab/python_comparison.csv`) |
| Simulated truth | detection and accuracy against SNR with the Cramer-Rao bound, CFAR false alarms, windows, zero padding, TDM | `scripts/sim_checks.py`, `reports/sim/` |
| Recordings | conventions checked against labels, design choices on the tuning days, final settings scored on the held-out days, a second time after the TDM correction was turned on | `scripts/check_conventions.py`, `run_pipeline.py`, `evaluate_real.py`, `reports/real/` |
| Write-up | README, `docs/report.pdf`, demo animation | every number read from `reports/` |

## Package layout (Python)

| Module | Main functions | Input to output |
| --- | --- | --- |
| `fmcwpipe.config` | `load_config`, `RadarConfig` (derived limits as properties), `limits_table` | YAML file to settings and limits |
| `fmcwpipe.io` | `data_root`, `list_sequences`, `frame_paths`, `load_frame`, `load_labels` | recording folder to frame cube and label table |
| `fmcwpipe.simulate` | `Target`, `simulate_frame` | settings and target list to frame cube |
| `fmcwpipe.rangedoppler` | `range_fft`, `remove_static`, `doppler_fft`, `range_axis`, `speed_axis`, `get_window` | frame cube to range-Doppler cube |
| `fmcwpipe.mimo` | `virtual_array`, `tdm_phasor`, `angle_fft`, `angle_axis_deg` | range-Doppler cube to angle spectrum |
| `fmcwpipe.cfar` | `ca_cfar_2d`, `os_cfar_2d`, `ca_alpha`, `os_alpha`, `peak_grouping` | power map to detections and threshold |
| `fmcwpipe.pointcloud` | `detections_to_points` | detections to points (range, azimuth, speed, x, y, SNR) |
| `fmcwpipe.pipeline` | `Settings`, `load_settings`, `process_frame`, `process_sequence` | frame cube to point cloud, with timing |
| `fmcwpipe.evaluate` | `label_speeds`, `match_frame`, `evaluate_sequence`, `summarise`, `point_precision` | points and labels to scores |
| `fmcwpipe.reporting` | `use_style`, `write_csv`, `named_settings`, `SPLITS` | helpers for the scripts |

The MATLAB functions in `matlab/+fmcw` use the same names in camelCase (`fmcw.rangeFft`, `fmcw.caCfar2d`) and the same array orders.

## Conventions

- Frame cube: complex, shape (samples, chirp loops, RX, TX) = (128, 255, 4, 2), the order the recordings store.
- Virtual array: 8 elements, TX1 with RX1 to RX4, then TX2 with RX1 to RX4.
- Units: SI inside the code (m, s, Hz, m/s, radians); degrees only in outputs and plots.
- Coordinates: radar at the origin, y forward along boresight, x lateral, matching the labels (px lateral, py forward). Positive azimuth is towards +x and positive speed is moving away; both were checked on the recordings (`reports/checks/conventions.csv`).

## Interference from other radars

The recordings contain no interference from other radars, so it is added to the real frames from a physical model, and the same frame without it is the truth for every measure. Detection and repair run on the raw samples before the range window; the chain after that is unchanged (final settings). Design choices: `docs/DECISIONS.md` D13 to D19.

| Step | Module and main functions | Input to output |
| --- | --- | --- |
| Noise level | `fmcwpipe.interference.noise_power` | frames of one recording to noise power per sample (D15) |
| Interferers | `fmcwpipe.interference.draw_interferers` | seed, recording and frame to interferer slopes, timings, start frequencies and directions (D16) |
| Bursts | `fmcwpipe.interference.crossings`, `burst` | interferers to crossing times per chirp, then each burst made at 128 MHz through the receive filter and decimated (D13, D14) |
| Injection | `fmcwpipe.interference.inject` | clean frame, bursts and INR to interfered frame, true mask and share of hit chirps |
| Detection | `fmcwpipe.mitigation.detect_chip`, `detect_residual` (statistics: `chip_statistics`, `residual_statistic`) | frame to mask of flagged samples, the same on all receivers (D17) |
| Repair | `fmcwpipe.mitigation.repair_zero`, `repair_taper`, `repair_linear`, `repair_ar` (helpers: `gaps` lists every flagged run with its good neighbours, `burg` fits AR models to many contexts at once) | frame and mask to repaired frame (D18) |
| Scoring | `scripts/run_interference.py` | tuning or test days to `reports/interference/<split>/` (D19) |
| Results figure | `scripts/interference_results_figure.py` | test-day summary to `reports/figures/interference_results.png` |

Conventions:

- A mask is a boolean array with the frame's shape (128, 255, 4, 2); a burst hits the 4 receivers of a chirp at the same samples, so detector masks are the same on all four.
- Bursts are made once per frame at unit strength and scaled by the square root of INR x sigma² for each level, so every detector and repair at every INR sees the same crossings.
- Settings (filter, interferer ranges, INR grid, detector and repair settings, seeds) live in `configs/interference.yaml`; every output CSV records the frames, the seed and the settings it used.
- `scripts/interference_model_check.py` compares the burst models (D13); `scripts/chirp_start_check.py` measures the transient at the start of each chirp (D17); `scripts/interference_figures.py` draws one tuning-day frame (bursts, masks, repairs, range-Doppler maps); `scripts/export_interference_for_matlab.py` writes the frame the MATLAB study checks.
- The headline setting is also run on the test days with a gentler receive filter (`receiver.gentle_filter_taps`, D13); its rows carry `filter = gentle` in the summaries.
- MATLAB counterparts (`fmcw.injectInterference`, `fmcw.detectBursts`, the four repairs and `studies/study_interference.m`) mirror the Python functions and are checked against a Python export of one frame.

## Tools

Python with NumPy and SciPy, pytest, ruff, GitHub Actions, Matplotlib and FFmpeg for figures; base MATLAB for the second implementation (two optional comparison lines use the Signal Processing Toolbox if it is there).
