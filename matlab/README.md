# MATLAB code

The same signal chain as the Python package `src/fmcwpipe`, written from the equations in base MATLAB with the Signal Processing Toolbox (windows) and the Statistics and Machine Learning Toolbox (the OS-CFAR threshold). Function names mirror the Python ones in camelCase, with the same steps, inputs, outputs and array order. It has not been run yet: all numbers in this repository come from the Python code.

## Layout

| Folder or file | What it holds |
| --- | --- |
| `+fmcw/` | Reusable functions, called as `fmcw.<name>(...)` |
| `studies/` | One script per study; each prints its numbers and saves figures to `reports/matlab/` |
| `tests/TestFmcwChain.m` | `matlab.unittest` tests on simulated frames (the same checks as the Python tests) |
| `run_all.m` | Runs the tests and every study in order |

### Functions in `+fmcw`

| Stage | Functions | Python counterpart |
| --- | --- | --- |
| Settings | `radarConfig`, `defaultSettings`, `readSettings`, `pipelineSettings`, `repoRoot` | `config.py`, `pipeline.load_settings` |
| Reading data | `loadFrame`, `loadLabels` | `io.py` |
| Simulation | `simulateFrame` | `simulate.py` |
| Range and Doppler | `windowFor`, `rangeFft`, `removeStatic`, `dopplerFft`, `rangeAxis`, `speedAxis`, `powerMap` | `rangedoppler.py` |
| Virtual array and angle | `virtualArray`, `tdmPhasor`, `angleFft`, `angleAxisDeg`, `binToAzimuthDeg` | `mimo.py` |
| Detection | `caPfa`, `caAlpha`, `caCfar2d`, `osPfa`, `osAlpha`, `osCfar2d`, `localMaxima`, `peakGrouping`, `padIndex` | `cfar.py` |
| Points | `parabolicOffset`, `detectionsToPoints` | `pointcloud.py` |
| Whole frame | `processFrame` | `pipeline.process_frame` |
| Interference from other radars | `interferenceReceiver`, `interferenceCrossings`, `interferenceBurst`, `unitInterference`, `injectInterference`, `noisePowerEstimate` | `interference.py` |
| Finding and repairing bursts | `detectBursts`, `mitigateZero`, `mitigateTaper`, `mitigateLinear`, `burgAr`, `mitigateAR` | `mitigation.py` |

### Studies

| Script | What it does | Output in `reports/matlab/` |
| --- | --- | --- |
| `study_requirements.m` | Radar limits and link budget; compares the limits with the Python numbers, PASS or FAIL | `radar_limits_matlab.csv`, `link_budget_matlab.png` |
| `study_simulated_frame.m` | Three known targets through the chain; PASS or FAIL per target | `sim_range_doppler.png`, `sim_targets.csv` |
| `study_real_frame.m` | One recorded frame: range-Doppler map, point cloud and labelled objects | `real_range_doppler.png`, `real_point_cloud.png`, `real_frame_points.csv` |
| `study_crosscheck_python.m` | Same frame and settings as the Python run; compares power map and points, PASS or FAIL | `crosscheck_python.csv` |
| `study_toolbox_crosscheck.m` | CA-CFAR against `phased.CFARDetector2D`, PASS or FAIL (needs a Phased Array System Toolbox licence; skips without one) | `toolbox_crosscheck.csv` |
| `study_interference.m` | Interference model, detectors and repairs recomputed from the Python inputs, PASS or FAIL per step | `interference_crosscheck.csv`, `interference_chirp_matlab.png` |

## Conventions

- One frame is a complex array `frame(sample, chirpLoop, rx, tx)`, size 128 x 255 x 4 x 2, the order the recordings store.
- The range-Doppler cube on the virtual array is `rdv(rangeBin, dopplerBin, k)` with k = (tx - 1) x 4 + rx, so TX1 with RX1 to RX4 comes first. MATLAB stores arrays column by column, so a plain `reshape` gives this order.
- Indices are 1-based. Range bin b is at (b - 1) x 0.223 m. After `fftshift`, Doppler bin d has (d - 1 - floor(N/2)) / N cycles per loop. Python bins are these minus 1.
- Settings use the same field names and the same files as the Python code (`configs/pipeline_*.yaml`, read by `fmcw.readSettings`).

## Running in MATLAB Online

1. On your computer: `uv run python scripts/export_for_matlab.py` and `uv run python scripts/export_interference_for_matlab.py` (both need the recording 2019_04_30_mlms000). These write `data/export/` with `matlab_crosscheck.mat` (one recorded frame, the settings and the Python results), `interference_crosscheck.mat` and a copy of that frame and its label file.
2. In MATLAB Drive, make one folder (for example `fmcw-radar-pipeline`) and upload into it, keeping the folder names: `matlab/`, `configs/`, `data/export/` and `reports/limits/`.
3. In MATLAB Online, open `fmcw-radar-pipeline/matlab` and run `run_all`.
4. Download `fmcw-radar-pipeline/reports/matlab/` into the repository's `reports/matlab/` and keep the printed output. Screenshots of the MATLAB window, if you take any, go in `assets/matlab/`.

To run one piece on its own: `addpath` the `matlab` folder, then call a study by name (for example `study_simulated_frame`) or `runtests('tests')`.
