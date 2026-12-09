# Data card

## Source

| Item | Value |
| --- | --- |
| Name | Raw ADC Data of 77GHz MMWave radar for Automotive Object Detection |
| Authors | Gao, Luo, Xing, Roy, Liu (University of Washington) |
| Publisher, year | IEEE DataPort, 2022 |
| DOI | 10.21227/xm40-jx59 |
| Tools repository | https://github.com/Xiangyu-Gao/Raw_ADC_radar_dataset_for_automotive_object_detection |
| Version used | `Automotive.zip`, 15,798,165,115 bytes, from the Google Drive link in the repository README |
| Licence | Creative Commons Attribution 4.0 (CC BY 4.0), as shown on the IEEE DataPort record |
| Access | Google Drive link: no sign-in. IEEE DataPort: subscription. |

Citations requested by the authors:

- Gao, Luo, Xing, Roy, Liu, "Raw ADC Data of 77GHz MMWave radar for Automotive Object Detection", IEEE Dataport, 2022, doi 10.21227/xm40-jx59.
- X. Gao et al., "RAMP-CNN: A Novel Neural Network for Enhanced Automotive Radar Object Recognition", IEEE Sensors Journal, vol. 21, no. 4, pp. 5119-5132, 2021, doi 10.1109/JSEN.2020.3036047.

## Sensor and chirp settings

| Item | Value | Source |
| --- | --- | --- |
| Radar | TI AWR1843 board | dataset README |
| Antennas | 2 transmit, 4 receive, time-division MIMO (TX1 then TX2 in each chirp loop); TX1 and TX2 four receiver spacings apart on one horizontal line | dataset README, `docs/frame_structure.png` (timing) and `docs/mimo.png` (layout) |
| Chirp settings | see `configs/radar.yaml` | dataset `config.py` |
| Frame file | one MAT file per frame, variable `adcData`, 128 samples x 255 chirp loops x 4 RX x 2 TX | dataset README |
| Labels | one CSV per frame: uid (track ID), class, px (lateral, m), py (forward, m), wid, len | dataset README |
| Frame rate | 30 frames per second | dataset `config.py` |

Limits derived from these settings: `docs/REQUIREMENTS.md`.

## Content and use here

- 22 sequences recorded on four days in 2019 (campus, road, parking lot, daytime), about 900 frames (30 s) each.
- Sequences used for each result are listed in `EXPERIMENTS.md`.
- Labelled positions come from a camera-based detector with a depth estimate and manual correction (RAMP-CNN paper). They are reference positions with their own error, not survey-grade truth.

## Checked on the recordings

Two tuning-day recordings (2019_04_30_mlms000, 2019_04_09_pms1000), moving labelled objects, `scripts/check_conventions.py`, results in `reports/checks/conventions.csv`:

- Samples are complex (I/Q), stored as whole-number ADC counts in complex double.
- Range bin b is range b × 0.223 m (the flipped axis matches the labels far worse).
- Positive azimuth is towards +x (label px), with virtual antennas 0 to 3 from TX1 and 4 to 7 from TX2.
- Positive radial speed means moving away from the radar.
- Label frame offset: no offset within ±1 frame is clearly better than 0 (on the mixed recording 2019_04_30_mlms000 offset -1 is marginally better, on the pedestrian recording the range error keeps falling towards -3 while the angle error is best near 0), so radar frame k is matched to label file k.
- What the scene needs (`reports/data/label_stats.csv`, tuning days only): labelled road users up to 25.6 m away; radial speeds up to 11.4 m/s, so some cars are faster than the radar's ±8.08 m/s and wrap around in speed.
- The second transmitter's motion phase: against the labels, the textbook TDM correction adds an angle error that grows with speed (-0.5 degrees per m/s), while without it the error does not depend on speed (`reports/real/tuning/tdm_calibration.csv`). A direct phase check between the TX1 and TX2 halves of the array shows a fixed step of about -0.67 rad and a spread the simple models do not explain (`reports/checks/tdm_phase.csv`); the step comes mostly from a phase mismatch between receivers RX1 and RX4, not from TX2 (`reports/checks/receiver_phase.csv`). The authors do not describe the capture chain, so why the TDM correction hurts is not known.

## Known label issues

Issues found in the label files and how the code handles them (`fmcwpipe.io`, `fmcwpipe.evaluate`); counts per recording in `reports/data/label_issues.csv` (`scripts/label_stats.py`):

- Some files write whole numbers as "12.00"; every field is read as a number first.
- Empty label files mean no labelled object in that frame.
- An undocumented class code 1 (with the box size of a cyclist) appears in two recordings of 2019-05-09; it is not one of the three scored classes, so those objects are not scored.
- In six recordings some IDs appear twice in one frame; such IDs are left out of the speed fit for that frame.
- Labelled positions sometimes jump by metres between frames; speed fits above 20 m/s are treated as label jumps and dropped.
- Labels come from a camera detector with a depth estimate and manual correction, so they carry their own range and angle error, and they have no speed.

## Known limits

- Daytime, one campus area, 2019.
- Horizontal virtual array only: no elevation.
- Research and education use.
