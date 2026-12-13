# MATLAB code

The same signal chain as the Python package `src/fmcwpipe`, written from the equations in base MATLAB. No toolbox is needed: the windows and the OS-CFAR threshold are written out (`windowFor`, `osPfa`), and the one study that compares with the Phased Array System Toolbox CFAR is skipped, with the reason recorded, when that toolbox is not there. Function names mirror the Python ones in camelCase, with the same steps, inputs, outputs and array order. It was run in MATLAB R2026b; the results are in `reports/matlab/` (`summary.csv`, one row per test and study) and were checked against Python by `scripts/import_matlab_results.py`. Every other number in the repository comes from the Python code.

## Layout

| Folder or file | What it holds |
| --- | --- |
| `+fmcw/` | Reusable functions, called as `fmcw.<name>(...)` |
| `studies/` | One script per study; each prints its numbers, saves figures and tables to `reports/matlab/` and records PASS, FAIL or SKIP |
| `tests/TestFmcwChain.m` | `matlab.unittest` tests on simulated frames (the same checks as the Python tests) |
| `tests/TestInterference.m` | tests of the interference model, the burst detectors and the repairs |
| `run_all.m` | Runs the tests and every study, logs everything and packs the results into one zip |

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
| Recording results | `logResult` (one row of `reports/matlab/summary.csv`), `saveFigure` (PNG at 150 dpi, checked to be non-empty) | |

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

## What a run writes

Besides each study's tables and figures, `run_all` writes to `reports/matlab/`:

| File | What it holds |
| --- | --- |
| `run_log.txt` | Everything the run printed, starting with the MATLAB version |
| `summary.csv` | One row per test and per study: `name`, `status` (PASS, FAIL or SKIP), `key_number`, `unit`, `reason` |
| `environment.csv` | The MATLAB version, and whether each of the two optional toolboxes (Phased Array System, Signal Processing) was available |
| `bundle_manifest.json` | The commit and file checksums of the uploaded bundle, so the results can be matched to the code |

At the end it packs `reports/matlab/` into `matlab_results.zip` next to the `matlab` folder. A study that fails is recorded as FAIL with its error message, and the others still run.

These files are meant to be published, so the run never prints licence details or the list of installed products: it does not call plain `ver`, it checks the two optional toolboxes quietly (`license('test', ...)`, `exist`), and it replaces the folder it ran in with `<bundle>` in `run_log.txt` and `summary.csv`. `scripts/import_matlab_results.py` refuses, before unpacking anything, a results zip with a licence number, licence server or licence file details, a product list, or a home-folder path.

## Running in MATLAB Online

1. On your computer, once: `uv run python scripts/export_for_matlab.py` and `uv run python scripts/export_interference_for_matlab.py` (both need the recording 2019_04_30_mlms000). They write `data/export/` with `matlab_crosscheck.mat` (one recorded frame, the settings and the Python results), `interference_crosscheck.mat` and a copy of that frame and its label file.
2. `uv run python scripts/make_matlab_bundle.py` packs `matlab/`, `configs/`, `data/export/` and `reports/limits/` into one file, `data/export/fmcw_matlab_bundle.zip`, keeping the folder names.
3. Upload that zip to MATLAB Drive, then in the MATLAB Online command window:

   ```matlab
   cd(tempdir); unzip('/MATLAB Drive/fmcw_matlab_bundle.zip'); cd fmcw-radar-pipeline/matlab; run_all; copyfile('../matlab_results.zip', '/MATLAB Drive/')
   ```

   This unpacks and runs everything in MATLAB Online's local temporary folder (`tempdir`) and copies only the finished `matlab_results.zip` back to MATLAB Drive. Running directly inside MATLAB Drive can give empty files (figures of 0 bytes, `.mat` files that cannot be read), because the Drive folder syncs with a delay. `fmcw.saveFigure` and the import both check for empty files.
4. Download `matlab_results.zip` from MATLAB Drive and import it on your computer:

   ```bash
   uv run python scripts/import_matlab_results.py path/to/matlab_results.zip
   ```

   This unpacks the results into `reports/matlab/`, compares them with the Python numbers and prints PASS or FAIL (details in `reports/matlab/python_comparison.csv`).

To run one piece on its own: `addpath` the `matlab` folder, then call a study by name (for example `study_simulated_frame`) or `runtests('tests')`.
