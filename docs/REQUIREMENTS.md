# Requirements and radar design

What the radar has to do, what the recorded chirp settings allow, and whether they meet the need. Every derived value is computed by `scripts/radar_limits.py` (written to `reports/limits/radar_limits.csv`), matches the hand calculation in `docs/LEARNING.md` section 1, and is checked by `tests/test_config_limits.py` (`matlab/studies/study_requirements.m` repeats the calculation in MATLAB; its 16 limits match the Python ones within a relative difference of 3.1e-06, `reports/matlab/summary.csv`).

## Use

A 77 GHz radar on a university campus looks at a road and a parking area. It must find pedestrians, cyclists and cars in front of it, say where they are, and how fast they move towards or away from it.

## Chirp settings of the recordings (inputs)

Copied from the dataset's `config.py` (see `RESEARCH_LOG.md`); also in `configs/radar.yaml`.

| Symbol | Meaning | Value | Unit | Name in `config.py` |
| --- | --- | --- | --- | --- |
| f0 | start frequency | 77.0 | GHz | `startFreqConst_GHz` |
| B | bandwidth (as given) | 0.67 | GHz | `bandwidth_GHz` |
| S | frequency slope | 21.0 | MHz/us | `freqSlopeConst_MHz_usec` |
| T_chirp | chirp period, one transmitter | 60.0 | us | `chirpDuration_usec` |
| N_s | ADC samples per chirp | 128 | samples | `numAdcSamples` |
| f_s | ADC sample rate | 4.0 | Msps | `digOutSampleRate` (4000 ksps) |
| N_loops | chirp loops per frame (each loop: TX1 then TX2) | 255 | loops | `numLoops` |
| T_frame | frame period | 33.333 | ms | `framePeriodicity_msec` |
| N_tx, N_rx | transmit and receive antennas | 2, 4 | | dataset README |
| | sample type | complex (I/Q) | | checked on the recordings (`io.load_frame`) |

Constant: c = 299,792,458 m/s.

## Derived limits

From `reports/limits/radar_limits.csv`.

| Quantity | Symbol | Formula | Numbers | Result |
| --- | --- | --- | --- | --- |
| ADC sampling time per chirp | T_s | N_s / f_s | 128 / 4 MHz | 32 us |
| Bandwidth swept while sampling | B_s | S T_s | 21 MHz/us × 32 us | 672 MHz |
| Centre of the sampled band | f_c | f0 + B_s / 2 | 77 GHz + 0.336 GHz | 77.34 GHz |
| Wavelength | λ | c / f_c | | 3.876 mm |
| Same-transmitter chirp interval | T_c | N_tx T_chirp | 2 × 60 us | 120 us |
| Range resolution (bin spacing) | ΔR | c / (2 B_s) | c / (2 × 672 MHz) | 0.223 m; with Hann windows the main lobe is 1.47 bins wide at 3 dB (`reports/sim/windows.csv`), so two equal targets need somewhat more than one bin to separate |
| End of the range axis (complex samples, sampling limit) | R_s | c f_s / (2 S) | c × 4 MHz / (2 × 21 MHz/us) | 28.6 m; the last bins hold leakage, so points beyond 27.6 m are not scored |
| Maximum range (inside the receiver's IF band) | R_max | 0.9 c f_s / (2 S) | TI gives the IF bandwidth in complex 1x mode as 0.9 f_s (application report SWRA553A, section 2.1.1) | 25.7 m; echoes farther out fall on the edge of the chip's filters and are weakened |
| Speed resolution | Δv | λ / (2 N_loops T_c) | 3.876 mm / (2 × 255 × 120 us) | 0.0633 m/s |
| Maximum unambiguous speed | v_max | λ / (4 T_c) | 3.876 mm / (4 × 120 us) | ±8.08 m/s (29 km/h) |
| Angle resolution at boresight | Δθ | λ / (N_virtual d) | 1 / (8 × 0.5) rad | 14.3 degrees |
| Unambiguous field of view | θ_max | asin(λ / (2 d)) | d = λ/2 | ±90 degrees (antenna 6 dB beam ±50) |
| Active chirp time per frame | | N_loops N_tx T_chirp | 255 × 2 × 60 us | 30.6 ms (91.8 % duty cycle) |
| Raw data | | N_s N_loops N_rx N_tx × 4 bytes | | 1.04 MB per frame, 31.3 MB/s |

### Check questions

1. **S × T_chirp = 1.26 GHz, not 0.67 GHz. Why?** T_chirp = 60 us is the whole chirp period (idle time, settling and ramp). The ADC samples only 32 us of the ramp, during which the frequency sweeps 672 MHz; the dataset's 0.67 GHz is that sampled band, and it sets the range resolution.
2. **Real or complex samples?** Complex samples keep positive and negative frequencies apart, so beat tones from 0 to f_s fit on the range axis, which ends at c f_s / (2 S) = 28.6 m. Real samples would fold the spectrum and halve it to 14.3 m. The recordings are complex. The chip's filters pass only 90 % of that band (TI, SWRA553A), so the usable maximum range is R_max = 25.7 m.
3. **Why 120 us and not 60 us for speed?** The chirps alternate between two transmitters at different positions; the Doppler phase step must be measured between chirps of the same transmitter, 2 × 60 us apart. Using 60 us would claim twice the real maximum speed.

## Requirement table

REQ-01 and REQ-03 take their targets from the labels of the tuning days (`reports/data/label_stats.csv`); the others from what the use needs, with the reason given. "This radar gives" comes from the limits above and from measured results.

| ID | Requirement in plain words | Quantity | Target | Why this target | This radar gives | Pass or fail | How verified |
| --- | --- | --- | --- | --- | --- | --- | --- |
| REQ-01 | See every labelled road user | R_max | ≥ 26 m | farthest labelled object 25.6 m | 25.7 m | **fail**, narrowly: every label still lies inside the band | formula; points at the far labels (`reports/real/`) |
| REQ-02 | Separate two people walking one behind the other | ΔR | ≤ 0.5 m | people walk about half a metre apart or more | 0.223 m | pass | formula; simulated targets (`reports/sim/`) |
| REQ-03 | Measure the speed of every road user without wrap-around | v_max | ≥ 11.4 m/s | fastest labelled radial speed (a car) | 8.08 m/s | **fail**: 3.7 % of car labels are faster and wrap around | formula; label speeds (`reports/data/label_stats.csv`) |
| REQ-04 | Tell a slowly walking person from a standing one | Δv | ≤ 0.2 m/s | slow walking has a radial speed of a few tenths of a m/s | 0.063 m/s | pass | formula; simulated targets |
| REQ-05 | Separate two objects side by side at the same range and speed | Δθ | ≤ 10 degrees | a car width (1.8 m) at 10 m is 10 degrees | 14.3 degrees | **fail**: such objects merge; speed usually separates them | formula |
| REQ-06 | Update often enough to follow a cyclist | frame rate | ≥ 10 per second | a cyclist at 5 m/s moves 0.5 m per frame at 10 per second | 30 per second | pass | `config.py` |
| REQ-07 | Detect a pedestrian at the far edge with margin | SNR per channel at the end of the range axis (28.6 m) | ≥ 4.6 dB (Pd 0.9, Pfa 1e-4, 8 channels) | Albersheim's equation | 20.1 dB for −5 dBsm at boresight; 3.6 dB above the need at the ±50° beam edge | pass at boresight for a steady target, even if the budget is 6 dB too high (see below); **not shown** at the beam edge, where such a shortfall uses up the margin and a fluctuating target falls 4.1 dB short anyway | link budget (`reports/limits/link_budget.csv`), measured SNR (`reports/figures/snr_vs_range.png`, `reports/real/test/snr_vs_budget.csv`) |
| REQ-08 | Process a frame before the next one arrives | processing time per frame | ≤ 33.3 ms | 30 frames per second | 47.5 ms median (final chain, Python, one thread, other programs open on the laptop) | **fail** in Python; in the same run the minimal and standard chains take 35.4 and 35.9 ms | `scripts/time_pipeline.py`, `reports/runtime/runtime.csv` |

## Link budget

`reports/limits/link_budget.csv`, inputs and sources in `configs/link_budget.yaml`: 12 dBm transmit power and 15 dB noise figure (AWR1843 data sheet SWRS222D, section 7.7), 10.5 dBi antenna gain each way (AWR1843BOOST user's guide SPRUIM4B, section 2.7), Hann window loss 3.5 dB, 3 dB assumed other losses. Radar cross-sections (−5, 0, 10 dBsm) are assumed round values. The SNR needed comes from Albersheim's equation, which assumes a steady (non-fluctuating) target and a fixed threshold; the antenna gain is the peak value, at boresight.

| Object | SNR per channel at 10 m | at 28.6 m | needed | Range at which power runs out |
| --- | --- | --- | --- | --- |
| pedestrian (−5 dBsm) | 38.4 dB | 20.1 dB | 4.6 dB | about 70 m |
| cyclist (0 dBsm) | 43.4 dB | 25.1 dB | 4.6 dB | about 93 m |
| car (10 dBsm) | 53.4 dB | 35.1 dB | 4.6 dB | about 166 m |

Straight ahead, power is not what limits this radar's range; the sample rate, the slope and the chip's filters are (R_max = 25.7 m; the margins above are taken at 28.6 m, the end of the range axis, so they are larger at 25.7 m). The margin shrinks away from boresight: at the ±50° edge of the scored area the antenna pattern costs 12 dB two-way, which leaves a −5 dBsm pedestrian 3.6 dB above the need at 28.6 m, and a fluctuating (Swerling 1) target needs 7.7 dB more than a steady one at Pd 0.9 (single look), so it would fall 4.1 dB short there (`reports/limits/link_budget.csv`).

**The recordings show less SNR than this budget.** `reports/real/test/snr_vs_budget.csv` compares the median measured SNR of found moving objects on the test days with the budget at the same range:

| Object | Shortfall, 5 to 25 m | At 20 to 25 m |
| --- | --- | --- |
| pedestrian (−5 dBsm) | 6 to 12 dB | 6 dB |
| cyclist (0 dBsm) | 11 to 21 dB | 11 dB |
| car (10 dBsm) | 15 to 32 dB | 18 dB |

Possible reasons, not separated here: the cross-sections are assumed round values; the budget is for boresight while the objects are spread over ±50°; a person, a bicycle and a car spread their echo over several range and speed cells while the budget puts it all in one; and at short range only part of a car faces the antennas. So the budget is an upper limit, and the ranges at which power runs out in the table above are optimistic.
