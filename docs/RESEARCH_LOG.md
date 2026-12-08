# Research log

Sources read, when, and what was taken from them.

## Dataset

- **Dataset repository `config.py`** (https://raw.githubusercontent.com/Xiangyu-Gao/Raw_ADC_radar_dataset_for_automotive_object_detection/main/config.py, read 2026-11-19): `startFreqConst_GHz` 77.0, `bandwidth_GHz` 0.67, `chirpDuration_usec` 60.0 ("single chirp per antenna"), `freqSlopeConst_MHz_usec` 21.0, `numAdcSamples` 128, `digOutSampleRate` 4000.0 ksps, `numLoops` 255, `framePeriodicity_msec` 33.33333. Copied into `configs/radar.yaml`.
- **Dataset repository README and `docs/` figures** (read 2026-11-16): TI AWR1843, 2 TX and 4 RX in time-division MIMO; each chirp loop is TX1 then TX2; virtual antennas 0 to 3 from TX1 and 4 to 7 from TX2; raw frames as MAT files of 128 x 255 x 4 x 2; labels uid, class, px, py, wid, len.
- **IEEE DataPort record** (https://ieee-dataport.org/documents/raw-adc-data-77ghz-mmwave-radar-automotive-object-detection, read 2026-11-16): licence Creative Commons Attribution 4.0; `Automotive.zip` listed as 14.71 GB (14.71 GiB, the same as the 15.8 GB of the Google Drive copy).

## Radar chip and board (read 2026-11-19)

- **AWR1843 data sheet, SWRS222D (revised September 2024)**, https://www.ti.com/lit/ds/symlink/awr1843.pdf, section 7.7 "RF Specification" (page 28): noise figure 14 dB (76 to 77 GHz) and 15 dB (77 to 81 GHz), specified for complex 1x mode; IF bandwidth 10 MHz; ADC sampling rate 25 Msps real or complex 2x, 12.5 Msps complex 1x; ADC resolution 12 bits; transmitter output power 12 dBm; IF high-pass corners from 175 kHz. Used in `configs/link_budget.yaml`. With this slope the 175 kHz high-pass corner corresponds to 1.25 m, so echoes closer than about that are attenuated; the chain ignores detections closer than 1 m.
- **AWR1843BOOST user's guide, SPRUIM4B (revised May 2020)**, https://www.ti.com/lit/ug/spruim4/spruim4.pdf, section 2.7 "Antenna": antenna peak gain above 10.5 dBi from 76 to 81 GHz; at 78 GHz the horizontal 3 dB beamwidth is about ±28 degrees and the 6 dB beamwidth about ±50 degrees (elevation ±14 and ±20 degrees). The ±50 degree beamwidth sets the scored area in `evaluate.py`.
- **TI application report SWRA553A, "Programming Chirp Parameters in TI Radar Devices"** (V. Dham, May 2017, revised February 2020), https://www.ti.com/lit/pdf/swra553, section 2.1.1 (read 2026-12-07): in complex 1x sampling mode the IF bandwidth is limited to 0.9 times the ADC sampling rate (0.9 times half of it in complex 2x and real modes). With complex samples at 4 Msps that is 3.6 MHz, so the usable maximum range is 0.9 x 28.6 m = 25.7 m (`reports/limits/radar_limits.csv`); the range axis itself still ends at 28.6 m.

## Methods

- H. Rohling, "Radar CFAR Thresholding in Clutter and Multiple Target Situations", IEEE Transactions on Aerospace and Electronic Systems, 19(4), 1983: ordered-statistic CFAR and its false-alarm formula for exponential noise, used as the K = 1 check of `cfar.os_pfa`.
- W. J. Albersheim, "A Closed-Form Approximation to Robertson's Detection Characteristics", Proceedings of the IEEE, 69(7), 1981: SNR needed for a given Pd and Pfa, used in the link budget.
- M. Shor and N. Levanon, "Performances of Order Statistics CFAR", IEEE Transactions on Aerospace and Electronic Systems, 27(2), 1991 (abstract read 2026-11-26): compares OS-CFAR with cell-averaging CFAR, including integration of several pulses; the summed-channel case used here is the same setting.
- C. W. Helstrom and J. A. Ritcey, "Evaluating Radar Detection Probabilities by Steepest Descent Integration", IEEE Transactions on Aerospace and Electronic Systems, 1984, doi 10.1109/TAES.1984.310530 (abstract read 2026-11-26): detection with non-coherent integration and CA-CFAR.
- D. C. Rife and R. R. Boorstyn, "Single-Tone Parameter Estimation from Discrete-Time Observations", IEEE Transactions on Information Theory, 20(5), 1974: the Cramer-Rao bound for the frequency of a tone in noise, used for the accuracy bounds in `scripts/sim_checks.py`.
- "4D Millimeter-Wave Radar in Autonomous Driving: A Survey", arXiv 2306.04242 (read 2026-11-26): conventional automotive radar measures range, azimuth and Doppler (often called 3D); 4D radar adds elevation. Used for the wording of the title.

## Related public code (checked 2026-11-26, from the repositories' READMEs and file lists)

- OpenRadar (https://github.com/PreSenseRadar/OpenRadar): Python processing blocks for TI radars (FFTs, CA and OS CFAR, angle estimation, tracking) with example captures; results are not scored against labels.
- The dataset authors' code (https://github.com/Xiangyu-Gao/mmWave-radar-signal-processing-and-microDoppler-classification): MATLAB processing of the same sensor into range-angle maps and point clouds, shown as figures.
- radarlab (https://github.com/EnesErdogans/radarlab): derives CFAR thresholds for summed channels and checks them on a few template frames of this dataset; no scoring against the labels.

No repository found in this search scores point clouds of this dataset against its labels with a split by recording day.
