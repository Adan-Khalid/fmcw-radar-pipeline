# FMCW Radar Pipeline from Raw ADC to 3D Point Cloud, Evaluated on Measured Automotive Data

From the raw samples of a 77 GHz automotive radar chip to a point cloud of range, angle and speed, with every step checked against simulated targets and labelled road users, and a study of how to repair bursts from other radars.

[![Python](https://img.shields.io/badge/python-3.11%2B-blue)](pyproject.toml)
[![License](https://img.shields.io/badge/license-MIT-green)](LICENSE)
[![CI](https://github.com/Adan-Khalid/fmcw-radar-pipeline/actions/workflows/ci.yml/badge.svg)](https://github.com/Adan-Khalid/fmcw-radar-pipeline/actions/workflows/ci.yml)

<p align="center">
  <img src="assets/matlab_hero.gif" alt="Animation of one recorded frame processed by the MATLAB code: a range-Doppler map with red marks at the CFAR detections, then a bird's-eye point cloud with boxes for the labelled pedestrian, cyclist and car, then the same points turning in a 3D plot of lateral position, forward position and radial speed" width="840">
</p>
<p align="center"><em>One recorded frame processed in MATLAB R2026b: range-Doppler map with CFAR detections, point cloud with the labelled road users, and the same 88 points in 3D (lateral position, forward position, radial speed).</em></p>

The radar is a Texas Instruments AWR1843 with 2 transmit and 4 receive antennas, recorded on a university campus. Every 33 ms it stores one frame of about 1 MB of raw samples. The pipeline turns each frame into about 50 points. Each point has a distance (range), a direction to the left or right (azimuth) and a speed towards or away from the radar (radial speed). These three measured coordinates are what "3D" means for automotive radar; radars that also measure height are called 4D.

The chain is written twice from the same equations, in MATLAB and in Python. In MATLAB R2026b all 22 unit tests and 5 studies pass, and on the recorded frame above it finds 88 points; the Python code finds the same 88, at most 9.5 × 10<sup>-7</sup> m apart ([MATLAB run](#matlab-run)). The scores below come from the Python code, run over every frame of two recording days.

## Results at a glance

**MATLAB run (R2026b).** 22 of 22 unit tests and 5 studies pass. On a recorded frame MATLAB finds 88 points, and the Python code agrees on all 88 (largest differences 9.5 × 10<sup>-7</sup> m, 2.5 × 10<sup>-7</sup> m/s, 2.6 × 10<sup>-5</sup>°). Source: `reports/matlab/summary.csv`, `python_comparison.csv`.

**Two held-out days.** Scored on the recordings of two days that played no part in choosing any setting: 7,560 moving pedestrians, cyclists and cars in 9 recordings. The *minimal chain* is the bare FFT chain (no windows, 8-point angle FFT, cell-averaging CFAR); the *standard chain* adds Hann windows, an angle FFT zero-padded to 64 points with peak interpolation, and a small range correction for moving targets; *this pipeline* is the standard chain with an ordered-statistic CFAR instead of cell-averaging.

| | Minimal chain | Standard chain | This pipeline | By chance (this pipeline's points) |
| --- | --- | --- | --- | --- |
| Moving road users with a radar point within 0.5 m of the labelled position | 37.2 % | 75.7 % | **79.8 %** | 13.9 % |
| ... within 1 m | 69.3 % | 94.1 % | **96.0 %** | 30.7 % |
| Stray moving points per frame (near no labelled object) | 23.7 | 13.6 | **9.2** | |
| Median angle error, objects all three chains find | 2.91° | **1.87°** | 1.94° | |
| Processing time per frame, one CPU thread (plus about 5 ms to read the file) | 29.0 ms | 29.4 ms | 37.2 ms | |

"By chance" moves every labelled object to a random angle at its own range and asks the same question of this pipeline's points (the other chains' chance levels are similar, 12 to 13 % and 27 to 30 %): static points (walls, poles, parked cars) are everywhere, so a loose gate is easy to meet. The 95 % interval of this pipeline's 0.5 m figure, from resampling whole recordings, is 68.9 to 89.4 %. Source: `reports/real/test/found_controls.csv`, `comparison.csv`, `reports/runtime/runtime.csv`.

**With interference from other radars.** I added simulated bursts from one to three other radars to 1,000 test-day frames, then found and repaired the hit samples before running the same chain. The score is how well the result matches the points the chain gives on the same frame without interference (F1, where 1 means the same points).

| Interference-to-noise ratio (INR) | No repair | Chip-style detector + AR repair | Residual detector + AR repair |
| --- | --- | --- | --- |
| 20 dB: agreement with the clean frame (F1) | 0.849 | **0.890** | 0.868 |
| 40 dB: agreement with the clean frame (F1) | 0.313 | 0.628 | **0.637** |
| 40 dB: stray moving points per frame (clean frame: 9.3) | 104.3 | 34.4 | **31.3** |

Details and intervals: [Interference from other radars](#interference-from-other-radars).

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

## Problem

Anyone who builds on a radar chip such as the AWR1843 starts from a point cloud: the chip's demo software prints one, and public toolkits provide the processing blocks. How good that point cloud is decides what tracking or classification can do later, but the toolkits I found show point clouds as pictures and do not score them. I wanted to see how well each step works on real recordings, so I built the chain from the equations, worked out what this chirp can and cannot measure, and scored each design choice against simulated targets with known positions and against labelled road users, keeping two recording days aside for the final score. Radars on the road also disturb each other, so I then studied how bursts from other radars can be found in the raw samples and repaired before the chain runs.

## Approach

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

### MATLAB run

The MATLAB code ([matlab/](matlab/), base MATLAB) was run in MATLAB R2026b on recorded frame 100 and on simulated targets. On the recorded frame it finds 88 points. Given the same frame and settings, the Python code finds the same 88: the points differ by at most 9.5 × 10<sup>-7</sup> m in range, 2.5 × 10<sup>-7</sup> m/s in speed and 2.6 × 10<sup>-5</sup>° in angle, and the power maps by at most 2.1 × 10<sup>-7</sup> of the strongest cell. `scripts/import_matlab_results.py` makes these comparisons.

| Check | Result | Key number |
| --- | --- | --- |
| Unit tests ([matlab/tests](matlab/tests)) | 22 of 22 pass | |
| Radar limits against the Python values | PASS | largest relative difference 3.1 × 10<sup>-6</sup> |
| Three simulated targets through the chain | PASS | largest range error 0.0026 m |
| Recorded frame through the chain | PASS | 88 points |
| Same recorded frame and settings as the Python run | PASS | power map difference 2.1 × 10<sup>-7</sup> of the strongest cell |
| Interference model, detectors and repairs against Python | PASS | 9 of 9 steps agree |
| Optional cross-check of CA-CFAR against a toolbox detector | not run |  |

<p align="center">
  <img src="reports/matlab/real_range_doppler.png" alt="Range-Doppler map of recorded frame 100 computed by the MATLAB code, power in dB over range and radial speed, with the CFAR detections marked as red crosses along the zero-speed line and at the moving car near 11 m" width="420">
  <img src="reports/matlab/real_point_cloud.png" alt="Bird's-eye view of the same frame drawn by the MATLAB code: radar points coloured by radial speed, the labelled pedestrian, cyclist and car as boxes, and the radar at the origin" width="360">
</p>
<p align="center">
  <img src="reports/matlab/sim_range_doppler.png" alt="Range-Doppler map of a simulated frame computed by the MATLAB code, with three white circles at the true targets and a red cross inside each circle where the chain put its point" width="420">
  <img src="reports/matlab/link_budget_matlab.png" alt="Link budget from the MATLAB code: signal-to-noise ratio per channel against range for a pedestrian, a cyclist and a car, all far above the detection requirement at the 25.7 m maximum range" width="420">
</p>
<p align="center"><em>Drawn by the MATLAB code. Top: recorded frame 100, range-Doppler map with CFAR detections and the point cloud with the labelled road users. Bottom: three simulated targets (circles for the truth, crosses for the points) and the link budget.</em></p>

Everything the MATLAB run wrote is in [reports/matlab/](reports/matlab/): `summary.csv` (one row per test and study), `run_log.txt` (the full output, starting with the MATLAB version), the figures, and `python_comparison.csv` (the checks against Python).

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

<p align="center">
  <img src="assets/demo.gif" alt="Ten seconds of a test-day recording: camera view on the left, the radar's range-Doppler map in the middle, and the radar points on a bird's-eye map with the labelled pedestrian, cyclists and car on the right; moving points are coloured by speed, static points are grey" width="900">
</p>
<p align="center"><em>Ten seconds of a test-day recording through the Python code. Left: camera, for reference only. Middle: range-Doppler map. Right: radar points (coloured if moving) and the labelled road users.</em></p>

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

### Interference from other radars

When another radar's chirp sweeps through this radar's band, its tone passes the receive filter for a moment and leaves a burst a few samples long in the raw data. The FFTs spread that burst over the whole range-Doppler map, so the noise floor rises and weak road users disappear under it. The recordings have no other radars in them, so I add simulated bursts to the real frames. Each frame gets one to three other radars with chirp settings drawn at random (seeded per frame), passed through a model of the chip's receive filter ([docs/DECISIONS.md](docs/DECISIONS.md) D13 to D16). The interference-to-noise ratio (INR) sets how strong the bursts are against the receiver noise; at 20 dB about 31 % of the chirps carry a burst.

```mermaid
flowchart LR
    A["Recorded frame"] --> B["Add simulated bursts<br/>1 to 3 other radars<br/>INR 0 to 40 dB"]
    B --> C["Find hit samples<br/>chip-style or residual"]
    C --> D["Repair them<br/>zero, blank, line or AR"]
    D --> E["Same chain"]
    A --> F["Same chain"]
    E --> G["Compare the points"]
    F --> G
```

- The chip-style detector flags a sample when its magnitude, or its jump from the previous sample, is many times the chirp's mean. TI describes this check for the hardware accelerator in its radar chips (SWRA725).
- The residual detector removes the range bins that hold targets, then compares each remaining sample with the median of the frame's chirps at the same position. A burst hits only some chirps, so it stands out.
- The repairs set the flagged samples to zero, blank them with a smooth window (32 samples of taper on each side), draw a straight line across the gap, or predict the gap from the samples around it with an autoregressive (AR) model (Burg method, order 16, 64 samples of context).

Every threshold and setting was chosen on the tuning days and left unchanged for the test days. The test days use every ninth frame (1,000 frames from 10 recordings, 138 runs of the chain per frame). The score is the F1 of the points against the clean frame's points (a point counts as kept if one lies within 0.5 m), plus stray moving points. Two masks use the known interference and are there as references, not as detectors: the *true mask* marks every sample the interference lifts above the noise, the *strong-hit mask* only those it lifts at least 10 dB above. Brackets: 95 % intervals from resampling whole recordings.

<p align="center">
  <img src="reports/figures/interference_results.png" alt="Three panels for the test days. Left: agreement with the clean frame's points against INR from 0 to 40 dB; with no repair it falls from 0.99 to 0.31, with either detector and AR repair it stays above 0.6. Middle: stray moving points per frame against INR; with no repair they rise from 9 to over 100, with either detector and AR repair to 31.3 to 34.4 at 40 dB. Right: at 30 dB, F1 for every mask and repair; AR is highest for every mask" width="900">
</p>
<p align="center"><em>Test days: AR repair keeps most of the point cloud up to 40 dB; with the other repairs the gain is smaller.</em></p>

| Agreement with the clean frame (F1) | INR 20 dB | INR 30 dB | INR 40 dB |
| --- | --- | --- | --- |
| No repair | 0.849 (0.832 to 0.865) | 0.509 (0.479 to 0.542) | 0.313 (0.287 to 0.341) |
| Chip-style detector + AR | 0.890 (0.874 to 0.904) | 0.809 (0.771 to 0.849) | 0.628 (0.577 to 0.678) |
| Residual detector + AR | 0.868 (0.854 to 0.880) | 0.828 (0.793 to 0.860) | 0.637 (0.578 to 0.693) |
| Strong-hit mask + AR (reference) | 0.927 (0.918 to 0.936) | 0.856 (0.836 to 0.873) | 0.686 (0.634 to 0.742) |
| True mask + AR (reference) | 0.906 (0.892 to 0.918) | 0.728 (0.660 to 0.806) | 0.516 (0.451 to 0.614) |
| Stray moving points per frame: no repair, chip-style + AR, residual + AR | 13.2, 10.8, 11.8 | 59.2, 16.3, 14.4 | 104.3, 34.4, 31.3 |
| Rise of the noise floor with no repair | 1.0 dB | 4.9 dB | 12.5 dB |

AR repair gives the largest gain at every level from 20 dB up. Against no repair, on the same resampled recordings, the chip-style detector with AR adds +0.041 to the F1 at 20 dB (+0.022 to +0.062) and +0.315 at 40 dB (+0.257 to +0.375); with the residual detector the gains are +0.019 (+0.010 to +0.030) and +0.323 (+0.258 to +0.393). Zeroing and the straight line also help at 30 and 40 dB, but less: with the residual detector at 30 dB the F1 is 0.717 with zeroing, 0.606 with the line and 0.828 with AR.

I had planned the true mask as the best case a detector could reach. It is not. Zeroing every sample of the true mask at 20 dB gives 0.494, well below no repair, and even with AR the true mask loses to the strong-hit mask at 30 dB (0.728 against 0.856). Weak interference left in the samples raises the floor only a little; cutting out many samples distorts strong echoes from chirp to chirp, and that costs more.

Blanking shows this most clearly. Cutting a stretch of samples from some chirps and not others makes a strong echo's amplitude change from chirp to chirp, and the Doppler FFT turns that into points at other speeds. With the true mask and blanking, the chain finds 226 points per frame at 20 dB, against 50.4 on the clean frame. Even at 0 dB, where the bursts barely reach the noise, it reports 27.8 stray moving points per frame against 9.3. The extra points also land near labelled objects by chance more often (at 20 dB, 30.3 % against 14.7 % with no repair), so a "found within 0.5 m" score would reward blanking (89.9 % against 80.5 %). That is why the main score here is the F1 against the clean frame.

At 10 dB the residual detector flags nothing. The chip-style detector still flags 1.2 % of the samples, and only 4 % of its flags fall on interference, but AR fills those samples back in so closely that the F1 barely moves (0.957 against 0.958 with no repair). Doing little at this level is right: repairing the true mask costs a lot here (zeroing gives 0.693).

The result does not hinge on the setup I picked. With exactly one, two or three other radars at 20 dB, the chip-style detector with AR gives 0.923, 0.885 and 0.863, against 0.894, 0.844 and 0.815 with no repair. With a receive filter half as long, so with gentler edges, it gives 0.894 against 0.853. The tuning days gave much the same numbers: no repair scored 0.834 at 20 dB and 0.292 at 40 dB there, against 0.849 and 0.313 here.

The price is time. In the test-day scoring run at 20 dB, the median AR repair took 363 ms per frame after the chip-style detector, which flags more samples, and 13 ms after the residual detector. The whole chain took 89 ms per frame in the same run, where two scoring processes shared the laptop; timed on its own it takes 37.2 ms.

<p align="center">
  <img src="reports/figures/interference_before_after.png" alt="Three range-Doppler maps of one tuning-day frame with its radar points: the clean frame; the same frame with two other radars at INR 40 dB, where the noise floor is raised over the whole map and the moving pedestrian and cyclist near 10 m are mostly lost; and after the residual detector and AR repair, where the floor is back down and they return but columns of false points appear at a few fixed speeds" width="900">
</p>
<p align="center"><em>One tuning-day frame at 40 dB. The repair brings back the pedestrian and the cyclist near 10 m, but leaves columns of false points at a few fixed speeds.</em></p>

Sources: `reports/interference/test/summary.csv`, `gain_over_none.csv` and `per_recording.csv`; settings in `configs/interference.yaml`; the choices on the tuning days in `reports/interference/tuning/choices.csv` and [docs/EXPERIMENTS.md](docs/EXPERIMENTS.md).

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

These process and score whichever test-day recordings are present (a few minutes per recording and setting on a laptop). They overwrite the files in `reports/real/test/` with results for those recordings only; `git checkout -- reports` restores the published ones.

To run the chain on one frame from your own code:

```python
from fmcwpipe.config import load_config
from fmcwpipe.io import frame_paths, load_frame, sequence_dir
from fmcwpipe.pipeline import process_frame
from fmcwpipe.reporting import named_settings

path = frame_paths(sequence_dir("2019_05_09_mlms003"))[300]  # in the data folder set up above
result = process_frame(load_frame(path), load_config(), named_settings("final"))
print(result.points[["range_m", "azimuth_deg", "speed_mps"]])
```

To rebuild every result, download all 22 recordings, run the pipeline for the tuning-day settings and the test days, then the interference scoring and the script that writes everything else (this takes several hours on a laptop; the test-day interference scoring is the longest step):

```bash
uv run python scripts/run_pipeline.py --split tuning --step 3 --settings baseline win_hann win_blackman win_chebyshev60 hann_pad64 cfar_os static_removed tdm_on tdm_os cal_os cal_tdm_os hann_pad64_pfa1e-02 hann_pad64_pfa1e-03 hann_pad64_pfa1e-05 hann_pad64_pfa1e-06 cfar_os_pfa1e-02 cfar_os_pfa1e-03 cfar_os_pfa1e-05 cfar_os_pfa1e-06
uv run python scripts/run_pipeline.py --split test --settings baseline hann_pad64 final
uv run python scripts/run_interference.py --stage tuning --step 54 --workers 2
uv run python scripts/run_interference.py --stage test --step 9 --workers 2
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
| Interference model checks | `interference_model_check.py`, `chirp_start_check.py` | `reports/interference/model_check.csv`, `chirp_start.csv` |
| Interference scoring, intervals | `run_interference.py` | `reports/interference/tuning/`, `reports/interference/test/` |
| Interference figures | `interference_figures.py`, `interference_results_figure.py` | `reports/figures/interference_*.png` |
| Figures, demo, report | `make_figures.py`, `make_demo.py`, `make_matlab_visuals.py` (hero GIF and social preview from the MATLAB run), `make_report.py` | `reports/figures/`, `assets/`, `docs/report.pdf` |

**MATLAB.** The same chain is in [matlab/](matlab/), in base MATLAB: functions in `+fmcw`, studies, unit tests and cross-checks against the Python results, including the interference model, both detectors and the four repairs. Its results are under [MATLAB run](#matlab-run). To run it again: `scripts/make_matlab_bundle.py` packs the code, settings and exported frames into one zip for MATLAB Online, and `scripts/import_matlab_results.py` checks what comes back ([matlab/README.md](matlab/README.md)).

## Data

"Raw ADC Data of 77GHz MMWave radar for Automotive Object Detection", University of Washington, IEEE DataPort 2022, doi [10.21227/xm40-jx59](https://doi.org/10.21227/xm40-jx59), licence CC BY 4.0. 22 recordings of about 30 s from a TI AWR1843 board on a university campus (2019), raw ADC frames at 30 per second, camera images, and per-frame labels of pedestrians, cyclists and cars from a camera detector. Download steps: [data/README.md](data/README.md). Checks and known label issues: [docs/DATA_CARD.md](docs/DATA_CARD.md).

## Limitations

- Labels are not survey truth. They come from a camera detector with a depth estimate, so errors against them include the labels' own error; the simulated checks show the pipeline's accuracy on its own.
- "Found" is a distance test. A point near a labelled object may come from something next to it; the chance level and the stray-point count show how much that matters. Some road users are unlabelled, so the stray-point count is an upper bound on false points.
- Speed wraps around above ±8.08 m/s, which some cars exceed.
- No height and coarse angle. One horizontal row of virtual antennas measures azimuth only, at 14.3° resolution; side-by-side objects at the same range and speed merge.
- No antenna calibration. Channel gain and phase mismatches are not corrected: the phase step between the two transmitter halves comes mostly from receivers RX1 and RX4 being out of phase, and why the TDM correction hurts on these recordings is open.
- Not real time in Python. 37.2 ms per frame on one thread against a 33.3 ms frame period; the FFTs take most of it.
- The interference is simulated. The bursts come from a model of the chip's receive filter, whose shape TI does not publish, and are added to real frames; no recording with real interfering radars was used. The other radars' chirp settings are drawn from ranges I chose to span settings well on both sides of this radar's, not from a survey of radars on the road.
- The interference score is agreement with the clean frame. It shows how much of the clean result a repair keeps, not whether that result was right; the labels score the clean result. The true and strong-hit masks use the known interference and are references only.
- The optional MATLAB cross-check against a vendor toolbox CFAR detector (`matlab/studies/study_toolbox_crosscheck.m`) was not run for this release.
- Recorded data only. Daytime, one campus, a parked radar, 2019; no hardware of my own. Research and education use.

Next steps: resolve speed wrap-around with a second chirp setting, measure and correct the antenna channel phases, drop the leakage bins near 28 m, and try the interference repairs on recordings with real interfering radars.

## Tools used

| Tool | Where |
| --- | --- |
| Python, NumPy, SciPy | the chain: [src/fmcwpipe](src/fmcwpipe) |
| MATLAB | the same chain, studies and tests in MATLAB (base), run in MATLAB R2026b: [matlab/](matlab/), results in [reports/matlab/summary.csv](reports/matlab/summary.csv) |
| pytest | tests on simulated frames, CFAR theory and label handling: [tests/](tests/) |
| ruff, GitHub Actions | lint and tests on every push: [.github/workflows/ci.yml](.github/workflows/ci.yml) |
| uv | locked environment: [pyproject.toml](pyproject.toml), [uv.lock](uv.lock) |
| Matplotlib, FFmpeg | figures and the demo animation: [scripts/make_figures.py](scripts/make_figures.py), [scripts/make_demo.py](scripts/make_demo.py) |

## References

- H. Rohling, "Radar CFAR Thresholding in Clutter and Multiple Target Situations", IEEE Transactions on Aerospace and Electronic Systems, 19(4), 1983.
- W. J. Albersheim, "A Closed-Form Approximation to Robertson's Detection Characteristics", Proceedings of the IEEE, 69(7), 1981.
- D. C. Rife and R. R. Boorstyn, "Single-Tone Parameter Estimation from Discrete-Time Observations", IEEE Transactions on Information Theory, 20(5), 1974.
- Texas Instruments, AWR1843 data sheet (SWRS222D) and AWR1843BOOST user's guide (SPRUIM4B).
- Texas Instruments, "Interference Mitigation on the AWR294x Transceiver", application note SWRA725, 2021.
- S. Neemat, O. Krasnov and A. Yarovoy, "An Interference Mitigation Technique for FMCW Radar Using Beat-Frequencies Interpolation in the STFT Domain", IEEE Transactions on Microwave Theory and Techniques, 67(3), 2019.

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
