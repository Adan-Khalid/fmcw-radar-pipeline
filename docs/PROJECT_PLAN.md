# Design overview

How the repository is organised: the stages of the work, where each result comes from, the package layout and the conventions every function follows.

## Stages

| Stage | What was made | Checked by |
| --- | --- | --- |
| Requirements | `docs/REQUIREMENTS.md`: chirp settings, derived limits, requirement table with pass or fail, link budget | `tests/test_config_limits.py`, `reports/limits/` |
| Theory | `docs/LEARNING.md`: beat signal, range and Doppler FFTs, virtual array and angle FFT, TDM motion phase, CFAR thresholds for summed channels | derivations re-checked in code tests |
| Python chain | `src/fmcwpipe` | 39 tests on simulated frames (`tests/`) |
| MATLAB chain | `matlab/+fmcw`, `matlab/studies`, `matlab/tests` | written to mirror the Python code; not yet run |
| Simulated truth | detection and accuracy against SNR with the Cramer-Rao bound, CFAR false alarms, windows, zero padding, TDM | `scripts/sim_checks.py`, `reports/sim/` |
| Recordings | conventions checked against labels, design choices on the tuning days, final settings scored once on the held-out days | `scripts/check_conventions.py`, `run_pipeline.py`, `evaluate_real.py`, `reports/real/` |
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

## Tools

Python with NumPy and SciPy, pytest, ruff, GitHub Actions, Matplotlib and FFmpeg for figures; MATLAB (base, Signal Processing and Statistics toolboxes) for the second implementation.
