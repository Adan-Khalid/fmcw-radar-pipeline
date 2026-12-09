# FMCW Radar Pipeline from Raw ADC to 3D Point Cloud, Evaluated on Measured Automotive Data

From the raw samples of a 77 GHz automotive radar chip to a point cloud of range, angle and speed, with every step checked against simulated targets and labelled road users.

[![Python](https://img.shields.io/badge/python-3.11%2B-blue)](pyproject.toml)
[![License](https://img.shields.io/badge/license-MIT-green)](LICENSE)
[![CI](https://github.com/Adan-Khalid/fmcw-radar-pipeline/actions/workflows/ci.yml/badge.svg)](https://github.com/Adan-Khalid/fmcw-radar-pipeline/actions/workflows/ci.yml)

<p align="center">
  <img src="assets/demo.gif" alt="Ten seconds of a test-day recording: camera view on the left, the radar's range-Doppler map in the middle, and the radar points on a bird's-eye map with the labelled pedestrian, cyclists and car on the right; moving points are coloured by speed, static points are grey" width="900">
</p>
<p align="center"><em>Ten seconds of a test-day recording. Left: camera, for reference only. Middle: range-Doppler map. Right: radar points (coloured if moving) and the labelled road users.</em></p>

The radar is a Texas Instruments AWR1843 with 2 transmit and 4 receive antennas, recorded on a university campus. Every 33 ms it stores one frame of about 1 MB of raw samples. The pipeline turns each frame into about 50 points. Each point has a distance (range), a direction to the left or right (azimuth) and a speed towards or away from the radar (radial speed). These three measured coordinates are what "3D" means for automotive radar; radars that also measure height are called 4D.

## Results at a glance

Scored on the recordings of two days that played no part in choosing any setting: 7,560 moving pedestrians, cyclists and cars in 9 recordings. The *minimal chain* is the bare FFT chain (no windows, 8-point angle FFT, cell-averaging CFAR); the *standard chain* adds Hann windows, an angle FFT zero-padded to 64 points with peak interpolation, and a small range correction for moving targets; *this pipeline* is the standard chain with an ordered-statistic CFAR instead of cell-averaging.

| | Minimal chain | Standard chain | This pipeline | By chance (this pipeline's points) |
| --- | --- | --- | --- | --- |
| Moving road users with a radar point within 0.5 m of the labelled position | 37.2 % | 75.7 % | **79.8 %** | 13.9 % |
| ... within 1 m | 69.3 % | 94.1 % | **96.0 %** | 30.7 % |
| Stray moving points per frame (near no labelled object) | 23.7 | 13.6 | **9.2** | |
| Median angle error, objects all three chains find | 2.91° | **1.87°** | 1.94° | |
| Processing time per frame, one CPU thread (plus about 5 ms to read the file) | 29.0 ms | 29.4 ms | 37.2 ms | |

"By chance" moves every labelled object to a random angle at its own range and asks the same question of this pipeline's points (the other chains' chance levels are similar, 12 to 13 % and 27 to 30 %): static points (walls, poles, parked cars) are everywhere, so a loose gate is easy to meet. The 95 % interval of this pipeline's 0.5 m figure, from resampling whole recordings, is 68.9 to 89.4 %. Source: `reports/real/test/found_controls.csv`, `comparison.csv`, `reports/runtime/runtime.csv`.

<details>
<summary>Terms used above</summary>

- **ADC**: analogue-to-digital converter; the radar's raw output is its samples.
- **FFT**: fast Fourier transform, which turns a run of samples into frequencies.
- **Range-Doppler map**: a picture of echo power against distance and radial speed, made by two FFTs.
- **CFAR** (constant false alarm rate): a detector that compares each cell with its neighbours. *Cell-averaging* uses their mean, *ordered-statistic* uses a high-ranked value, which a strong neighbour cannot inflate.
- **Window** (Hann): a taper applied before an FFT so that a strong echo does not leak into its neighbours.
- **Zero padding**: computing the FFT on more points than there are samples, which finds a peak's position more finely.
- **MIMO** (multiple-input multiple-output): several transmitters and receivers that together act as a longer antenna row.
- **dBsm**: radar cross-section in decibels relative to one square metre; how strongly an object reflects.

</details>

## Why this project

Radar chips such as the AWR1843 come with demo software that prints a point cloud, and public toolkits provide the processing blocks. I wanted to see how well each step works on real recordings, so I built the chain from the equations, worked out what this chirp can and cannot measure, and scored each design choice against simulated targets with known positions and against labelled road users, keeping two recording days aside for the final score.

## How it works

```mermaid
flowchart LR
    A["Raw ADC frame<br/>128 samples x 255 chirps<br/>x 4 RX x 2 TX"] --> B["Range FFT<br/>(Hann window)"]
    B --> C["Doppler FFT<br/>(Hann window)"]
    C --> D["8 virtual antennas<br/>(2 TX x 4 RX)"]
    D --> E["Power map<br/>summed over antennas"]
    E --> F["OS-CFAR<br/>threshold for 8 channels"]
    F --> G["Peak grouping<br/>and refinement"]
    G --> H["Angle FFT<br/>zero padded to 64"]
    H --> I["Point cloud<br/>range, angle, speed, x, y"]
    I --> J["Checks: simulated truth<br/>and labelled road users"]
```

1. **Range.** The radar sends chirps, tones whose frequency rises in a straight line. Mixing the echo with the chirp being sent gives a tone whose frequency grows with the distance of the object. An FFT over the 128 samples of each chirp sorts the echoes by range: one bin is 0.223 m, and the chip's filters pass echoes out to 25.7 m.
2. **Speed.** A moving object shifts the phase of its echo a little from one chirp to the next. An FFT over 255 chirps turns that phase step into radial speed: one bin is 0.0633 m/s, up to ±8.08 m/s.
3. **Angle.** Two transmitters taking turns (time-division MIMO) and four receivers act like a row of eight antennas. An FFT across them, padded to 64 points, gives the direction of each detection.
4. **Detection (CFAR).** Each cell of the range-Doppler map is compared with the cells around it, so the threshold rises where the background is strong. The threshold is set for the sum of eight antennas; for one antenna the formulas reduce to the textbook ones (derivation in [docs/LEARNING.md](docs/LEARNING.md), section 5). On simulated noise it gives a false-alarm rate of 0.00013 per cell where it was set for 0.0001, and 0.00011 with no windows: the small excess comes from the windows making neighbouring cells correlated.
5. **Windows.** A window tapers the samples before each FFT. It costs a little sensitivity but stops a strong object's sidelobes from appearing as extra points.

The maths of each step, with questions and short answers, is in [docs/LEARNING.md](docs/LEARNING.md); the full design report is [docs/report.pdf](docs/report.pdf).

## Results

<p align="center">
  <img src="reports/figures/pipeline_stages.png" alt="Six panels following one recorded frame: raw I and Q samples of one chirp, its range spectrum, the range-Doppler map, the CFAR detections on it, the angle spectrum of the strongest moving point, and the bird's-eye point cloud with labelled objects" width="900">
</p>
<p align="center"><em>One test-day frame through every stage.</em></p>

### What this chirp can measure

| Quantity | Formula | Value | The scene needs | |
| --- | --- | --- | --- | --- |
| Range resolution (bin spacing) | c / (2 B_s), B_s = 672 MHz sampled | 0.223 m | ≤ 0.5 m | pass |
| Maximum range | 0.9 c f_s / (2 S): the chip's filters pass 90 % of the complex band | 25.7 m | ≥ 26 m (farthest label 25.6 m) | fail, narrowly: every label still lies inside |
| Speed resolution | λ / (2 N T_c) | 0.0633 m/s | ≤ 0.2 m/s | pass |
| Maximum speed | λ / (4 T_c), T_c = 120 us | ±8.08 m/s | ≥ 11.4 m/s (fastest label) | fail: 3.7 % of car labels wrap around |
| Angle resolution | λ / (N d), 8 antennas | 14.3° | ≤ 10° | fail: side-by-side objects merge |

A link budget with the chip's data-sheet values leaves a −5 dBsm pedestrian 15.6 dB above the detection requirement even at 28.6 m (the end of the range axis) straight ahead, so there the range is set by the sample rate and the chip's filters, not by transmit power. At the ±50° edge of the antenna beam the margin is 3.6 dB, and a fluctuating target would fall short there. Details: [docs/REQUIREMENTS.md](docs/REQUIREMENTS.md).

### Design choices, one at a time

All choices were made on the two tuning days (every third frame of 12 recordings).

<p align="center">
  <img src="reports/figures/comparison.png" alt="Three bar charts for eight settings on the tuning days: share of moving road users with a point within 0.5 m (with the chance level marked), stray moving points per frame, and median angle error" width="900">
</p>
<p align="center"><em>Zero padding the angle FFT is the largest gain; Hann windows and OS-CFAR cut stray points.</em></p>

<p align="center">
  <img src="reports/figures/cfar_operating_curve.png" alt="Found within 0.5 m against stray moving points per frame for cell-averaging and ordered-statistic CFAR, for design false-alarm rates from 1e-2 to 1e-6; the ordered-statistic curve lies above and to the left" width="560">
</p>
<p align="center"><em>Over a sweep of the false-alarm setting, OS-CFAR finds more for the same number of stray points.</em></p>

**The two-transmitter correction.** TX2 fires 60 us after TX1, so in theory a moving object's TX2 echo carries an extra phase, and the textbook TDM-MIMO correction removes it. On these recordings the correction makes angles worse: measured against the labels, the angle error without it does not depend on speed (+0.09° per m/s), and with it the error changes by -0.50° per m/s. A direct look at the phase between the two transmitter halves is less clear. It shows a fixed step, which comes mostly from a phase mismatch between receivers RX1 and RX4 rather than from the second transmitter (`reports/checks/receiver_phase.csv`). So I leave the correction off and the cause open ([docs/DECISIONS.md](docs/DECISIONS.md) D12).

<p align="center">
  <img src="reports/figures/tdm_real.png" alt="Median angle error against labelled radial speed on the tuning days for four variants: no correction is flat, the TDM correction slopes downward, removing the phase step between the halves shifts all angles by about 2 degrees" width="560">
</p>
<p align="center"><em>Angle error against speed for four ways of treating the second transmitter.</em></p>

### Test days

Recording days 2019-05-09 and 2019-05-29, every frame, never used for any choice. Settings: `configs/pipeline_baseline.yaml`, `pipeline_hann_pad64.yaml` and `pipeline_final.yaml`. Scored area: 1 m to 27.6 m and within ±50° (the antenna's 6 dB beamwidth). Brackets: 95 % intervals from resampling recordings.

| Moving road users | Minimal chain | Standard chain | This pipeline | By chance (this pipeline's points) |
| --- | --- | --- | --- | --- |
| With a point within 0.5 m | 37.2 % (26.2 to 45.7 %) | 75.7 % (63.5 to 86.6 %) | 79.8 % (68.9 to 89.4 %) | 13.9 % |
| With a point within 1 m | 69.3 % (53.6 to 80.4 %) | 94.1 % (90.0 to 97.6 %) | 96.0 % (93.3 to 98.3 %) | 30.7 % |
| pedestrians (3,241), within 1 m | 75.1 % | 96.9 % | 97.8 % | 32.5 % |
| cyclists (3,313), within 1 m | 68.4 % | 94.8 % | 95.8 % | 29.5 % |
| cars (1,006), within 1 m | 53.3 % | 82.9 % | 90.9 % | 28.7 % |
| Median angle error, objects all three find (6,442) | 2.91° | 1.87° | 1.94° | |
| Median range error | 0.22 m | 0.21 m | 0.21 m | |
| Strongest moving point within 0.5 m/s of the labelled speed | 44.0 % | 51.8 % | 54.5 % | |
| Stray moving points per frame | 23.7 | 13.6 | 9.2 | |
| Points per frame | 77.4 | 47.4 | 50.5 | |
| Processing time per frame, median | 29.0 ms | 29.4 ms | 37.2 ms | |

Per recording, this pipeline's 1 m figure ranges from 86.5 % to 100.0 % (minimal chain 10.9 % to 91.9 %). Range errors of about one range bin and speed errors of about 0.4 m/s are far larger than the pipeline's own error in simulation, so they come largely from the labels (a camera depth estimate) and from objects being larger than a point. Radar and labelled speeds follow each other: the orthogonal-fit slope is 0.97 for cyclists and 1.16 for cars; for pedestrians it is 0.71 (arms and legs move at other speeds than the body, which may explain part of it; not tested). Sources: `reports/real/test/`, `reports/real/tuning/speed_agreement.csv`, `reports/runtime/runtime.csv` (Intel(R) Core(TM) i7-10610U CPU @ 1.80GHz).

<p align="center">
  <img src="reports/figures/errors_test.png" alt="Histograms of range, angle and speed errors of moving pedestrians, cyclists and cars on the test days" width="900">
</p>
<p align="center"><em>Car range errors lean negative because the radar sees the near side of a car, not the centre of its label box.</em></p>

### Checks against simulated truth

<p align="center">
  <img src="reports/figures/sim_accuracy.png" alt="Four panels against SNR per raw sample: detection rate, and RMS range, speed and angle errors of the pipeline with the Cramer-Rao bound drawn as a dashed line" width="900">
</p>
<p align="center"><em>Simulated targets: detection and RMS error against SNR, with the Cramér-Rao bound.</em></p>

At −20 dB per raw sample, which in the range-Doppler map is −20 + 10·log10(128 × 255) − 3.5 dB window loss ≈ 22 dB (moving road users in the recordings have a median of 20 dB against the cell-averaging noise estimate and 28 dB against the ordered-statistic one), the pipeline's own RMS error is 4.8 mm in range, 1.19 mm/s in speed and 0.21° in angle. At high SNR the range error levels off at about 2.6 mm, about 1 % of a range bin, for moving and stationary targets alike, so this floor comes from the peak fit itself: a parabola through three points of a Hann main lobe in dB is close to its shape, but not exact. These simulations leave out the second transmitter's motion phase, as the comparison with the labels suggests; the angle check with that phase is in `reports/sim/tdm_correction.csv`. Other checks (windows, zero padding, CFAR false alarms) are in `reports/sim/`.

## Quickstart

Needs Python 3.11 or newer and [uv](https://docs.astral.sh/uv/).

```bash
git clone https://github.com/Adan-Khalid/fmcw-radar-pipeline
cd fmcw-radar-pipeline
uv sync --group dev
uv run pytest
```

The tests use simulated frames only and take under a minute. To run the chain on real data, download one test-day recording, for example `2019_05_09_mlms003` (about 1.2 GB unpacked; the full archive is 15.8 GB, but single recordings can be extracted, see [data/README.md](data/README.md)), and point the code at the folder that holds it:

```bash
export FMCW_DATA_ROOT=/path/to/folder/with/recordings   # PowerShell: $env:FMCW_DATA_ROOT="..."
uv run python scripts/run_pipeline.py --settings baseline hann_pad64 final --split test
uv run python scripts/evaluate_real.py --settings baseline hann_pad64 final --split test
uv run python scripts/found_controls.py --settings baseline hann_pad64 final
```

These process and score whichever test-day recordings are present (one to two minutes per recording and setting on a laptop). They overwrite the files in `reports/real/test/` with results for those recordings only; `git checkout -- reports` restores the published ones.

To rebuild every result, download all 22 recordings, run the pipeline for the tuning-day settings and the test days, then the script that writes everything else (about one and a half hours on a laptop):

```bash
uv run python scripts/run_pipeline.py --split tuning --step 3 --settings baseline win_hann win_blackman win_chebyshev60 hann_pad64 cfar_os static_removed tdm_on tdm_os cal_os cal_tdm_os hann_pad64_pfa1e-02 hann_pad64_pfa1e-03 hann_pad64_pfa1e-05 hann_pad64_pfa1e-06 cfar_os_pfa1e-02 cfar_os_pfa1e-03 cfar_os_pfa1e-05 cfar_os_pfa1e-06
uv run python scripts/run_pipeline.py --split test --settings baseline hann_pad64 final
PY="uv run python" bash scripts/reproduce_reports.sh   # on Windows, run it in Git Bash
```

| Result | Script | Output |
| --- | --- | --- |
| Radar limits, link budget | `radar_limits.py` | `reports/limits/` |
| What the scene needs | `label_stats.py` | `reports/data/label_stats.csv` |
| Sign and timing conventions | `check_conventions.py` | `reports/checks/conventions.csv` |
| Simulated checks | `sim_checks.py` | `reports/sim/`, `sim_*.png` |
| Point clouds | `run_pipeline.py` | `data/cache/` (not in git) |
| Scores, comparisons | `evaluate_real.py`, `compare_settings.py` | `reports/real/` |
| Found rates, chance level, intervals | `found_controls.py` | `reports/real/*/found_controls.csv` |
| Speed agreement with labels | `speed_check.py` | `reports/real/tuning/speed_agreement.csv` |
| Phase between transmitters | `tdm_phase_check.py` | `reports/checks/tdm_phase.csv` |
| Receiver phases against a TX2 offset | `receiver_phase_check.py` | `reports/checks/receiver_phase.csv` |
| Processing time | `time_pipeline.py` | `reports/runtime/runtime.csv` |
| Figures, demo, report | `make_figures.py`, `make_demo.py`, `make_report.py` | `reports/figures/`, `assets/`, `docs/report.pdf` |

**MATLAB.** The same chain is in [matlab/](matlab/) (base MATLAB with the Signal Processing and Statistics toolboxes): functions in `+fmcw`, studies, unit tests and a cross-check against the Python results (`scripts/export_for_matlab.py` writes the frame it uses). It has not been run yet; every number above comes from the Python code. Running it: [matlab/README.md](matlab/README.md).

## Data

"Raw ADC Data of 77GHz MMWave radar for Automotive Object Detection", University of Washington, IEEE DataPort 2022, doi [10.21227/xm40-jx59](https://doi.org/10.21227/xm40-jx59), licence CC BY 4.0. 22 recordings of about 30 s from a TI AWR1843 board on a university campus (2019), raw ADC frames at 30 per second, camera images, and per-frame labels of pedestrians, cyclists and cars from a camera detector. Download steps: [data/README.md](data/README.md). Checks and known label issues: [docs/DATA_CARD.md](docs/DATA_CARD.md).

## Limitations

- **Labels are not survey truth.** They come from a camera detector with a depth estimate, so errors against them include the labels' own error; the simulated checks show the pipeline's accuracy on its own.
- **"Found" is a distance test.** A point near a labelled object may come from something next to it; the chance level and the stray-point count show how much that matters. Some road users are unlabelled, so the stray-point count is an upper bound on false points.
- **Speed wraps around above ±8.08 m/s**, which some cars exceed.
- **No height and coarse angle.** One horizontal row of virtual antennas measures azimuth only, at 14.3° resolution; side-by-side objects at the same range and speed merge.
- **No antenna calibration.** Channel gain and phase mismatches are not corrected: the phase step between the two transmitter halves comes mostly from receivers RX1 and RX4 being out of phase, and why the TDM correction hurts on these recordings is open.
- **Not real time in Python.** 37.2 ms per frame on one thread against a 33.3 ms frame period; the FFTs take most of it.
- **Recorded data only.** Daytime, one campus, a parked radar, 2019; no hardware of my own. Research and education use.

Next steps: resolve speed wrap-around with a second chirp setting, measure and correct the antenna channel phases, and drop the leakage bins near 28 m.

## Tools used

| Tool | Where |
| --- | --- |
| Python, NumPy, SciPy | the chain: [src/fmcwpipe](src/fmcwpipe) |
| MATLAB (Signal Processing, Statistics) | the same chain, studies and tests, not yet run: [matlab/](matlab/) |
| pytest | tests on simulated frames, CFAR theory and label handling: [tests/](tests/) |
| ruff, GitHub Actions | lint and tests on every push: [.github/workflows/ci.yml](.github/workflows/ci.yml) |
| uv | locked environment: [pyproject.toml](pyproject.toml), [uv.lock](uv.lock) |
| Matplotlib, FFmpeg | figures and the demo animation: [scripts/make_figures.py](scripts/make_figures.py), [scripts/make_demo.py](scripts/make_demo.py) |

## References

- H. Rohling, "Radar CFAR Thresholding in Clutter and Multiple Target Situations", IEEE Transactions on Aerospace and Electronic Systems, 19(4), 1983.
- W. J. Albersheim, "A Closed-Form Approximation to Robertson's Detection Characteristics", Proceedings of the IEEE, 69(7), 1981.
- D. C. Rife and R. R. Boorstyn, "Single-Tone Parameter Estimation from Discrete-Time Observations", IEEE Transactions on Information Theory, 20(5), 1974.
- Texas Instruments, AWR1843 data sheet (SWRS222D) and AWR1843BOOST user's guide (SPRUIM4B).

## Citation and licence

Code: MIT ([LICENSE](LICENSE)). The dataset keeps its own licence (CC BY 4.0). If you use this code, please cite it ([CITATION.cff](CITATION.cff)) and the dataset:

```bibtex
@software{khalid_fmcw_radar_pipeline,
  author  = {Khalid, Adan},
  title   = {FMCW Radar Pipeline from Raw ADC to 3D Point Cloud, Evaluated on Measured Automotive Data},
  url     = {https://github.com/Adan-Khalid/fmcw-radar-pipeline},
  year    = {2026},
  license = {MIT}
}
@misc{gao_uw_raw_adc_2022,
  author    = {Gao and Luo and Xing and Roy and Liu},
  title     = {Raw ADC Data of 77GHz MMWave radar for Automotive Object Detection},
  publisher = {IEEE DataPort},
  year      = {2022},
  doi       = {10.21227/xm40-jx59}
}
```

The dataset's authors also ask that this paper be cited: X. Gao et al., "RAMP-CNN: A Novel Neural Network for Enhanced Automotive Radar Object Recognition", IEEE Sensors Journal, vol. 21, no. 4, pp. 5119-5132, 2021.
