# Learning notes

Notes on every part of the pipeline: the idea, the maths, the design choice and the alternatives that were rejected, and questions with short answers to test yourself. Code references point at `src/fmcwpipe/` (Python) and `matlab/+fmcw/` (MATLAB), which implement the same equations.

Symbols used throughout: c speed of light, f0 start frequency, S chirp slope (Hz/s), f_s ADC sample rate, N_s samples per chirp, T_s = N_s / f_s sampling time, N_loops chirp loops per frame, N_tx and N_rx antennas, T_chirp = 60 us per transmitter, T_c = N_tx T_chirp = 120 us between chirps of the same transmitter, λ wavelength.

---

## 1. Chirp settings and radar limits

**Code:** `config.py` (`RadarConfig`), `scripts/radar_limits.py`; numbers in `reports/limits/radar_limits.csv`.

### The idea

An FMCW radar sends a chirp: a tone whose frequency rises in a straight line, f(t) = f0 + S t. The echo from an object at range R arrives τ = 2R/c later. Mixing the echo with the chirp being sent at that moment gives a steady tone, the beat frequency, proportional to range. The ADC samples that tone; everything else follows from how long and how fast it samples, and how often the chirps repeat.

### The maths

- Beat frequency: f_b = S τ = 2 S R / c, so R = c f_b / (2 S).
- **Range resolution.** An FFT over a record of length T_s separates tones 1/T_s apart. Two ranges are separable when their beat frequencies differ by 1/T_s: ΔR = c / (2 S T_s) = c / (2 B_s), where B_s = S T_s is the bandwidth swept *while the ADC samples*. Here T_s = 128 / 4 MHz = 32 us and B_s = 21 MHz/us × 32 us = 672 MHz, so ΔR = 0.223 m.
- **Maximum range.** With complex (I/Q) samples the ADC can tell +f from -f, so beat tones up to f_s fit on the range axis, which ends at c f_s / (2 S) = 28.6 m. With real samples only f_s / 2 fits and this halves. Check: N_s ΔR = 128 × 0.223 m = 28.6 m, one bin per resolution cell. The chip's filters pass only the first 90 % of that band (TI gives the IF bandwidth in complex 1x mode as 0.9 f_s, application report SWRA553A), so echoes beyond **R_max = 0.9 c f_s / (2 S) = 25.7 m** are weakened: that is the usable maximum range.
- **Speed.** Between two chirps of the same transmitter the object moves v T_c, so the echo phase 4πR/λ changes by Δφ = 4π v T_c / λ. The Doppler FFT measures that phase step. It is unambiguous while |Δφ| < π: **v_max = λ / (4 T_c) = 8.08 m/s** (29 km/h). The FFT over N_loops chirps separates phase steps 2π/N_loops apart: **Δv = λ / (2 N_loops T_c) = 0.063 m/s**.
- **Why T_c = 120 us, not 60 us.** The chirps alternate TX1, TX2, TX1, TX2. Each transmitter sees the scene from a slightly different place, so phases can only be compared between chirps of the *same* transmitter, which repeat every 2 × 60 us.
- **Why S × 60 us ≠ 0.67 GHz.** 21 MHz/us × 60 us = 1.26 GHz, but 60 us is the full chirp period (idle time plus ramp). The 0.67 GHz in the dataset's `config.py` is the band swept while sampling (32 us). The range resolution uses that sampled band.
- **Wavelength.** λ = c / f_c with f_c the centre of the sampled band, 77.34 GHz, if sampling starts at the ramp start (the ADC start time is not published). Using 77.0 GHz instead changes speeds by 0.4 %.
- **Angle.** Eight virtual antennas half a wavelength apart: angle resolution about λ / (N d) = 1/(8 × 0.5) rad = 14.3 degrees at boresight; no grating lobes up to ±90 degrees because d = λ/2.
- **Data.** 128 × 255 × 4 × 2 complex samples of 2 × 16 bits = 1.04 MB per frame, 31 MB/s at 30 frames per second. Active chirp time 255 × 120 us = 30.6 ms of each 33.3 ms frame (92 % duty cycle).

### Link budget

**Code:** `scripts/radar_limits.py`, inputs in `configs/link_budget.yaml`.

SNR in one virtual channel after the range and Doppler FFTs:

SNR = P_t G_t G_r λ² σ T_int / ((4π)³ R⁴ k T_0 F L), with T_int = N_loops T_s (the time the FFTs integrate).

Inputs: 12 dBm transmit power and 15 dB noise figure (AWR1843 data sheet), 10.5 dBi antenna gain each way (AWR1843BOOST guide), 3.5 dB Hann window loss and 3 dB assumed other losses. The needed SNR comes from Albersheim's equation for Pd 0.9 and Pfa 1e-4 with 8 channels summed non-coherently. Result (`reports/limits/link_budget.csv`): straight ahead, even a −5 dBsm pedestrian has far more SNR than needed at 28.6 m, the end of the range axis (15.6 dB of margin), so **at boresight this chirp's range is limited by the sample rate and the chip's filters (25.7 m), not by transmit power**. At the ±50° beam edge the antenna pattern costs 12 dB two-way, which leaves 3.6 dB, and a fluctuating (Swerling 1) target would fall 4.1 dB short there. To see further you would lower the slope or raise the sample rate, not add power.

### Design choice and alternatives

The chirp is fixed by the recordings, so the design work here is checking it against what the scene needs (`docs/REQUIREMENTS.md`). The two weak points: 25.7 m maximum range and ±8.08 m/s maximum speed (a car at 30 km/h already wraps around). A chirp designer could trade range resolution for range (lower slope) or shorten T_c (one transmitter, or shorter chirps) for a higher v_max at the cost of angle resolution or range.

### Questions and short answers

1. *What sets range resolution in FMCW, and why is it not the configured bandwidth here?* The bandwidth swept during sampling, B_s = S T_s; the ramp also runs during idle and settling time that is not sampled.
2. *Why does complex sampling double the maximum range?* A complex signal has distinct positive and negative frequencies, so the whole band 0 to f_s carries beat tones; real samples fold −f onto +f, leaving 0 to f_s/2.
3. *How would you raise the maximum unambiguous speed of this radar?* Shorten the time between same-transmitter chirps: fewer transmitters per loop, shorter chirps, or resolve the ambiguity with a second chirp configuration (staggered repetition intervals) or tracking.

---

## 2. Beat signal and range FFT

**Code:** `simulate.py`, `rangedoppler.range_fft`, `rangedoppler.range_axis`.

### The maths

For a point target at range R(t) = R0 + v t, the complex beat sample n of chirp l, receiver r, transmitter t is

s = a · exp( j [ 2π f_b n / f_s + 4π R f0 / c + 2π (d/λ) k sin θ ] ),

with f_b = 2 S R / c and k = t N_rx + r the virtual antenna index. The FFT over n (fast time) puts the target in bin b = f_b N_s / f_s, i.e. range b × ΔR. The simulator moves the target during and between chirps, so two small effects appear and are handled:

- the target moves 0.23 m during a 30.6 ms frame at 7.5 m/s, so the estimate is the range at mid-frame;
- the Doppler frequency adds to the beat frequency, shifting range by v f_c / S (3.7 mm per m/s). `coupling_correction` removes it.

**Scaling.** The FFT output is divided by the window sum, so a tone keeps its amplitude whatever the window. SNR is unchanged by scaling; only the window shape costs SNR (processing loss).

### Windows

A finite record of N samples convolves the spectrum with the window's transform. A rectangular window gives the narrowest main lobe (0.9 bins at 3 dB) but −13 dB sidelobes that fall slowly; Hann gives −31 dB sidelobes for a 1.5-bin main lobe and 1.76 dB SNR loss; Blackman −58 dB for 1.7 bins and 2.4 dB. On simulated frames (`reports/sim/windows.csv`) a single strong target produces about 91 extra CFAR points with the rectangular window (its sidelobes cross the threshold) against 3.5 with Hann, and a target 40 dB weaker six bins away is lost under rectangular sidelobes but found with Hann. **Choice:** Hann, confirmed on the recordings (`docs/EXPERIMENTS.md` E2 to E4): it cuts stray points at the same detection rate, and the scene has strong reflectors (cars, walls) next to weak ones (people).

### Questions and short answers

1. *Where does a target 10 m away land in the range FFT?* Bin 10 / 0.223 ≈ 45; the beat frequency is 2 × 21e12 × 10 / c ≈ 1.4 MHz.
2. *Why window before the FFT, and what does it cost?* To lower sidelobes so strong targets do not hide weak ones or create false detections; it widens the main lobe (worse resolution) and loses SNR (Hann 1.76 dB).
3. *Does zero padding improve range resolution?* No. It interpolates the same spectrum on a finer grid (less scalloping loss, finer peak position), but the main-lobe width is set by T_s.

---

## 3. Doppler FFT and static clutter removal

**Code:** `rangedoppler.doppler_fft`, `rangedoppler.speed_axis`, `rangedoppler.remove_static`.

### The maths

After the range FFT, the value in the target's range bin rotates by Δφ = 4π v T_c / λ from one loop to the next. An FFT over the N_loops = 255 loops (slow time) turns that rotation into a Doppler bin; `fftshift` puts zero speed in the centre. Bin m (from −127 to +127) is f = m / 255 cycles per loop and v = f λ / (2 T_c). Positive speed means moving away (checked on the recordings, `reports/checks/conventions.csv`).

**Static clutter removal** subtracts, for each range bin and channel, the mean over all chirps. Anything that does not move has the same value in every chirp, so it disappears. With a window on the Doppler FFT the zero-Doppler column is strongly attenuated rather than exactly empty, because the window spreads what is left a little into the neighbouring bins. It is the simplest moving-target indicator (a zero-Doppler notch).

### Design choice and alternatives

- **Removal on or off:** removing static returns makes moving road users stand out and cuts the number of points, but also deletes parked cars, standing people and objects crossing at right angles (zero radial speed). The choice is measured on the recordings (`docs/EXPERIMENTS.md`).
- **Rejected alternatives:** a high-pass filter over chirps (wider notch, also removes slow walkers), or a background map averaged over many frames (needs a static radar and adapts slowly).

### Questions and short answers

1. *What is the speed of the first Doppler bin next to zero?* One speed resolution cell, 0.063 m/s.
2. *What happens to a car moving at 10 m/s here?* Its phase step exceeds π, so it appears at 10 − 2 × 8.08 = −6.2 m/s (aliasing).
3. *Why can static clutter removal hurt detection of a pedestrian crossing in front of the radar?* Crossing motion has almost zero radial speed, so the pedestrian falls into the removed zero-Doppler bin.

---

## 4. TDM-MIMO virtual array, angle FFT and Doppler correction

**Code:** `mimo.py`, `pointcloud.detections_to_points`.

### The maths

Receivers are d = λ/2 apart; the two transmitters are 4d apart. A plane wave from angle θ reaches element positions with phase 2π (x/λ) sin θ. Transmitter at x_t and receiver at x_r give the same phase as one receiver at x_t + x_r, so 2 TX × 4 RX act as **8 virtual antennas** at 0, d, ..., 7d (index k = tx × 4 + rx). An FFT across the 8 values in a detected range-Doppler cell gives the angle spectrum; bin u maps to sin θ = u / (N_fft d/λ). Positive azimuth is towards +x (checked on the recordings).

**Zero padding.** With 8 antennas an 8-point FFT puts angles on a coarse grid (sin θ steps of 0.25). Padding to 64 points and fitting a parabola through the peak and its neighbours reduces the angle error from 4.87 to 0.13 degrees RMS on simulated targets (`reports/sim/angle_padding.csv`). Padding does not improve resolution (two objects 5 degrees apart still merge); it only finds one peak more precisely.

**TDM Doppler correction.** In each loop TX2 fires 60 us after TX1. A moving target has moved meanwhile, so the TX2 half of the array carries an extra phase of half the per-loop Doppler step. Multiplying the TX2 elements by exp(−j 2π f / N_tx) (f in cycles per loop) removes it; without the correction the angle bends by several degrees at a few m/s (`reports/sim/tdm_correction.csv`). The correction uses the measured Doppler, so it goes wrong for targets faster than v_max (aliased f).

**How I know the phase is in the recordings.** The four receivers of one transmitter sample the same chirp, so an angle from them alone cannot contain the motion phase. Against that angle the 8-antenna azimuth drifts by 0.70 degrees per m/s without the correction and by -0.02 with it (`reports/checks/angle_reference.csv`). Version 1.0.0 left the correction off because the labels disagreed with it; the labels turned out to lean the same way (section 8 and `docs/DECISIONS.md` D12).

### Design choice and alternatives

- FFT beamforming (Bartlett) is the simplest and most robust with 8 elements. Rejected for now: MUSIC or ESPRIT (super-resolution; need the number of sources and enough snapshots), and Capon (needs a covariance estimate from many snapshots).
- One angle per range-Doppler cell (the strongest). Two objects at the same range and speed but different angles merge; a second peak search is a possible extension.

### Questions and short answers

1. *How many virtual antennas do 2 TX and 4 RX give, and what decides their positions?* Eight, at the sums of TX and RX positions; TX spacing 4d places them in one line without overlap.
2. *Why is the TDM correction needed, and why can it fail?* TX2's chirp is later, so motion adds phase on half the array; the fix needs the true Doppler, which is wrong when the speed aliases.
4. *How can you check the correction without ground truth?* Use only the receivers of one transmitter: they sample the same chirp, so their angle is free of the motion phase, though coarser. A right correction makes the 8-antenna angle stop drifting away from it with speed.
3. *What limits the angle resolution, and what does zero padding do to it?* The aperture: λ / (N d) ≈ 14 degrees; zero padding only refines the peak location.

---

## 5. CFAR detection

**Code:** `cfar.py`; checks in `tests/test_cfar.py` and `reports/sim/cfar_false_alarms.csv`.

### The idea

Noise and clutter levels change across the map, so a fixed threshold either misses targets or floods with false alarms. CFAR (constant false alarm rate) estimates the local noise level from training cells around each cell under test (skipping guard cells next to it) and declares a detection when the cell exceeds α times that estimate.

### The maths

The map is the sum of |x|² over K = 8 channels. In noise only, each channel's |x|² is exponential with mean θ, so a cell is Gamma(K, θ) distributed.

- **CA-CFAR:** noise estimate = mean of N training cells. With t = α / N, the false-alarm probability is
  Pfa = Σ_{i=0}^{K−1} [Γ(NK + i) / (Γ(NK) i!)] t^i / (1 + t)^{NK+i},
  which for K = 1 reduces to the textbook (1 + α/N)^{−N}. `ca_alpha` solves it for α.
- **OS-CFAR:** noise estimate = the k-th smallest training cell (k = 0.75 N). Pfa = ∫₀¹ Beta(u; k, N−k+1) · Q(K, α F⁻¹(u)) du, where F is the Gamma(K) distribution and Q its upper tail. For K = 1 it equals the closed form Π_{i<k} (N−i)/(N−i+α) (tested).
- Window here: 2 guard and 8 training cells in range, 2 guard and 4 training cells in Doppler, N = 248. The Doppler axis wraps around; the range axis is mirrored at the edges.
- **Peak grouping:** only the largest cell of each 3 × 3 neighbourhood becomes a point, so one target gives one point per range-Doppler peak instead of a blob.

Measured on noise-only simulated frames the false-alarm rate is 1.1e-3 and 1.3e-4 at design values of 1e-3 and 1e-4, for both detectors (`reports/sim/cfar_false_alarms.csv`): close, and slightly high because windowed cells are correlated, so the training cells carry less independent information than N suggests. Using the single-channel formula for an 8-channel sum would set α far too high.

### Design choice and alternatives

- **CA** is cheapest (box sums) and best in uniform noise but is masked when another target or a clutter edge sits in its training cells. **OS** ignores the strongest training cells, so it keeps detecting next to strong targets, at a small SNR cost and more computation (computed only at local maxima here, which gives the same points). GO and SO variants are not compared here.
- Pfa 1e-4 per cell: with about 32,000 cells per map that is about 3 noise false alarms per frame before peak grouping.

### Questions and short answers

1. *Why does the threshold factor depend on the number of channels summed?* Summing K channels makes noise less spiky (Gamma(K) rather than exponential), so a lower α gives the same Pfa.
2. *When does CA-CFAR fail, and what does OS-CFAR do differently?* Next to strong targets or clutter edges the mean is inflated and weak targets are missed; OS uses an order statistic, which a few strong cells do not move.
3. *What are guard cells for?* To keep the target's own energy (main lobe spread over neighbouring bins) out of the noise estimate.

---

## 6. From detections to a point cloud

**Code:** `pointcloud.py`, `pipeline.py`.

For each detection: range and speed are refined with a parabola through the peak and its two neighbours (in dB), the eight antenna values give the azimuth (after the optional TDM correction), and the point is placed at x = R sin θ, y = R cos θ. SNR is the cell power over the CFAR noise estimate. Each point carries frame, range, azimuth, radial speed, x, y, SNR and its range and Doppler bins (`POINT_DTYPE`).

**What "3D" means here.** The virtual array is one horizontal line, so there is no elevation. Each point has three measured coordinates: range, azimuth and radial speed (`docs/DECISIONS.md` D3).

### Questions and short answers

1. *Why interpolate in dB rather than linear power?* A windowed main lobe is close to a Gaussian, whose log is a parabola, so the fit is nearly exact.
2. *What does the pipeline output per frame, and how big is it?* A few dozen to a few hundred points of 32 bytes each, compared with 1 MB of raw samples.
3. *Why one point per range-Doppler cell?* It keeps the cloud small; two objects in one cell at different angles merge, which a second angle peak search could fix.

---

## 7. Checking against labels

**Code:** `evaluate.py`, `scripts/evaluate_real.py`, `scripts/check_conventions.py`.

- **Labels** give each object's centre (px lateral, py forward) per frame, from a camera detector with a depth estimate. They are references with their own error, not survey truth. Their azimuths also lean towards the radar's uncorrected angle (section 4), so they cannot tell which angle method is right.
- **Found:** a radar point within a gate around the labelled centre. Static points are everywhere, so a loose gate is met by chance: moving the labels to random angles at the same range, a 1.5 m gate is still met about 46 % of the time. Results are therefore quoted at 0.5 m and 1 m, each next to its chance level (`scripts/found_controls.py`).
- **Speed-matched:** the object's strongest moving point (|v| at least 0.3 m/s) has the labelled radial speed within 0.5 m/s, after folding by ±v_max. Using the strongest point, not any point, stops weak sidelobe points, which can have any speed, from matching by chance.
- **Errors:** range and azimuth from the power-weighted mean of the points within 1.5 m (cars 2.5 m) of the labelled centre; speed from the strongest moving point. Reference speeds come from a straight-line fit to the labelled positions over 5 frames before and after (0.33 s); fits faster than 20 m/s are label jumps and skipped.
- **Objects without a speed:** a label track too short or too broken for the fit has no reference speed; these are counted separately, not as static.
- **Area scored:** 1 m to 27.6 m and within ±50 degrees (the antenna's 6 dB beamwidth).
- **Split:** tuning on 2019-04-09 and 2019-04-30, final scores once on 2019-05-09 and 2019-05-29 (`docs/DECISIONS.md` D6).
- **Conventions checked against labels** (`reports/checks/conventions.csv`): range axis not flipped, positive azimuth towards +x, positive speed moving away. For the label frame offset, no offset within ±1 frame is clearly better than 0 (one recording leans to -1, one to larger negative offsets), so radar frame k is matched to label file k.

### Questions and short answers

1. *Why split by recording day?* Frames from one recording are nearly identical; choosing settings on the same day you score would overstate the result.
2. *Why is the detection rate with a position gate alone too generous?* Static clutter points near an object can fall inside the gate. The answer here is a tight gate (0.5 m or 1 m) quoted next to its chance level, measured by moving the labels to random angles; a speed match is reported as well, but the labels' speeds are too noisy to base decisions on it.
3. *Labels come from a camera. How does that limit the errors you can claim?* Errors include the label's own depth and timing error, so radar accuracy below the label noise cannot be shown; the simulated-target errors show the pipeline's own accuracy.

---

## 8. Results and what they mean

**Code:** `scripts/run_pipeline.py`, `scripts/evaluate_real.py`, `scripts/compare_settings.py`, `scripts/found_controls.py`, `scripts/time_pipeline.py`; numbers in `docs/EXPERIMENTS.md`.

- **Test days, four chains** (`reports/real/test/found_controls.csv`, `comparison.csv`). Moving road users with a radar point within 0.5 m: minimal chain 37.2 %, standard chain 75.7 %, final chain without the TDM correction 79.8 %, final chain 79.3 %; by chance 13.9 %. Within 1 m: 69.3 %, 94.1 %, 96.0 %, 95.9 %; by chance 30.4 %. Stray moving points per frame: 23.7, 13.6, 9.2, 9.2. The 95 % interval of the final 0.5 m figure, from resampling whole recordings, is 69.5 to 88.1 %: wide, because there are only nine recordings and they differ a lot. Differences between chains on the same recordings are tighter: OS-CFAR adds 4.1 points (2.6 to 6.5), the correction changes the figure by -0.5 (-3.5 to 1.7).
- **Why the chance level matters.** Static points are everywhere, so a 1.5 m gate around a random spot already holds a point about 46 % of the time. A "found" rate means little without its chance level and a tight gate.
- **Where the gain comes from** (tuning days, one step at a time): zero padding with interpolation (one step, with the small range correction) is the largest gain (found within 0.5 m from 0.42 to 0.88, median angle difference from the label from 3.13 to 1.02 degrees), because an 8-point angle FFT can put a point up to about 3 m to the side of an object 20 m away. OS-CFAR keeps that and cuts stray points by about a third. Hann windows remove sidelobe points but do not find more objects.
- **Angle against the labels**: on the objects all four chains find, the median difference is 2.91, 1.87, 1.94 and 2.12 degrees. This is not an angle error: the labels lean towards the uncorrected radar angle, so the last two numbers cannot be ranked. The label-free check (E17) is what shows that the correction is right.
- **Range error** is about one range bin (0.2 m) and is dominated by the labels: cars lean negative because the radar sees the near side, not the label's box centre.
- **Speed** agrees in scale with the labels for cyclists and cars (orthogonal-fit slopes 0.97 and 1.16; pedestrians 0.71), but the labels' speeds are noisy, so the median speed error (0.43 m/s) says more about the labels than the radar. In simulation at a comparable SNR the speed error is about 1 mm/s.
- **TDM correction** is needed, and the labels hide it. Against the labels the angle looks flat with speed without the correction and drifts by about -0.5 degrees per m/s with it, which I first read as an error of the correction. Against the one-transmitter angle it is the other way round, and the labels drift like the uncorrected radar on the tuning days (about half as fast on the test days). The lesson: check that a reference is independent of the thing it judges. A fixed phase step of about -0.62 rad between the two transmitter halves remains. It moves the 8-antenna azimuth by a constant of about 2.5 degrees, and whether it sits in the receivers or in TX2 cannot be told from these labels (`docs/DECISIONS.md` D12, `docs/EXPERIMENTS.md` E16 and E17).
- **Runtime:** 47.5 ms median per frame for the final chain on one thread, with other programs open, against a 33.3 ms frame period; the minimal and standard chains take 35.4 and 35.9 ms in the same run. The FFTs take most of it; OS-CFAR takes about 12 ms more than CA-CFAR.

### Questions and short answers

1. *Your pipeline finds 96 % of moving road users within 1 m. Is that good?* Only next to its chance level: moving the labels to random angles still gives 30 %, because static points are everywhere. The gap (96 against 30 %), the 0.5 m figure (79 against 14 %) and the stray-point count together say more than any one number.
2. *Why did zero padding improve detection, not just angle accuracy?* With 8 angle bins, points snap to angles up to about 10 degrees off inside ±50 degrees, which at 10 to 20 m puts them well outside a tight gate; refined angles put them where the object is.
3. *How would you make the chain real time?* Use multithreaded or GPU FFTs, process only the range bins of interest, move the FFTs to fixed-point hardware (FPGA or the chip's DSP), and keep CFAR on local maxima only.
4. *Why can a receiver phase mismatch look like a transmitter offset?* The virtual array is two copies of the receive row, one per transmitter. Where the copies meet, antenna 4 (RX4) sits next to antenna 5 (RX1), so a phase difference between RX1 and RX4 appears as a step at the junction, exactly where a TX2 offset would. The per-receiver TX2-minus-TX1 phase separates the two: receiver phases cancel in it, and only a transmitter offset (plus geometry) remains.

## 9. The MATLAB version

**Code:** `matlab/+fmcw` (one function per file), `matlab/studies`, `matlab/tests/TestFmcwChain.m`, `matlab/run_all.m`.

The MATLAB functions follow the Python ones step by step: same window definitions (periodic windows), same scaling (divide by the window sum), same padding at the map edges (mirror in range, wrap in Doppler), same CFAR threshold factors (closed sum for CA, `integral` over the Beta density for OS), same point refinement. Indices are 1-based, so bin b in MATLAB is bin b − 1 in Python. `study_crosscheck_python.m` runs both on the same recorded frame (`scripts/export_for_matlab.py`) and compares the power map and the points. In the MATLAB run (R2026b) both found the same 88 points on that frame, and the power maps differ by at most 2.1 × 10<sup>-7</sup> of the strongest cell (`reports/matlab/crosscheck_python.csv`); every other number in the repository comes from Python.

### Questions and short answers

1. *How do you show two implementations of the same algorithm agree?* Same input, same settings, compare intermediate outputs (power map) and final outputs (points) with stated tolerances; test edge handling and index conventions explicitly.
2. *What differs between MATLAB and NumPy that can break such a comparison?* 1-based indexing, column-major storage (affects reshape order, here it gives the right virtual-antenna order for free), `fftshift` on odd lengths, rounding of halves, and single versus double precision.
3. *Why not use `phased.CFARDetector2D` directly?* To know and test the threshold maths; the toolbox version is used as a cross-check (`study_toolbox_crosscheck.m`) when a licence is available.

---

## 10. Interference from other radars

**Code:** `interference.py` (making the bursts), `mitigation.py` (detectors and repairs), `scripts/run_interference.py` (the study), `scripts/interference_model_check.py` and `scripts/chirp_start_check.py` (checks); MATLAB `interferenceReceiver.m` to `mitigateAR.m`; tests in `tests/test_interference.py`, `tests/test_mitigation.py` and `matlab/tests/TestInterference.m`. Reasons for each choice: `docs/DECISIONS.md` D13 to D19.

The recordings were made with no other radar nearby. On a busy road, other cars' radars share the 77 GHz band. When another radar's chirp sweeps past ours with a different slope, our mixer outputs the difference of the two: a tone whose frequency sweeps fast. The receiver passes only beat frequencies inside its band (0.175 to 3.6 MHz), so the samples see a short burst while that sweep crosses the band. A burst is a short chirp, so after the range FFT it spreads over every range bin, the noise floor rises and weak objects sink below the CFAR threshold. The study adds such bursts to the real recordings, where the clean frame is the truth, finds them, repairs the samples and measures what the point cloud loses.

### 10.1 Making the bursts

**The maths.** Take frequencies relative to our start frequency and u as the time since our ramp started. Our chirp is f(u) = S u; the other radar's is f_i(u) = Δf_0 + S_i (u − τ), with τ the time its ramp started and Δf_0 its start frequency relative to ours. The mixer output has the difference frequency

f_b(u) = (S − S_i)(u − u_x),  with u_x = (Δf_0 − S_i τ) / (S − S_i) the moment the two chirps cross,

and phase φ_0 + π (S − S_i)(u − u_x)², with φ_0 random because the two radars' oscillators are unrelated. |f_b| needs T_b = (f_hi − f_lo) / |S − S_i| to cross the band, so the burst carries about A² T_b f_s of energy in the samples (TI application note SWRA725). At a slope difference of 4 MHz/us that is 0.86 us, 3.4 samples; at 32 MHz/us it is under half a sample (`reports/interference/model_check.csv`).

A sweep that crosses the band between two sample instants would leave no trace if the beat were simply sampled at 4 MHz. A real receiver filters before it samples, so the burst is made at 128 MHz (32 times the sample rate), passed through a band-pass filter for 0.175 to 3.6 MHz (positive frequencies only, since the chip keeps one side of the complex band), and every 32nd sample kept. This reaches 0.976 of the expected energy at every slope difference from 0.25 to 64 MHz/us; the 2.4 % shortfall is the filter's edges. The beat is made only in a short window around each crossing (the filter is 12 us long), once per frame at unit strength, then scaled for each interference level. Each receiver sees the burst with the phase step of a plane wave from the other radar's direction, exp(j 2π d r sin θ) with d = 0.5 wavelengths, the same steering as a target's echo.

**Design choice and alternatives.** Bursts are added to measured frames, so the clutter, the objects and the labels are real and only the interference is modelled. Rejected: sampling the beat at 4 MHz and scaling each sample by the filter gain at that instant's frequency (at 32 MHz/us it misses 53 % of the bursts outright, and at 64 MHz/us some bursts get 4.7 times the expected energy, D13), simulating whole scenes (no real clutter or labels), and a measured interference dataset (the one found has no clean frames or labels, `docs/RESEARCH_LOG.md`). The chip's filter shape is not published, so the headline setting is also run with a filter half as long (gentler edges).

**Questions and short answers**

1. *Why does a crossing make a burst rather than a ghost target?* With different slopes the beat frequency sweeps, so it spends only T_b inside the band and its energy spreads over all range bins. With equal slopes the beat would be a steady tone, which looks like a target: a different problem, excluded here by keeping slopes at least 1 MHz/us apart.
2. *Why make the burst at 128 MHz instead of 4 MHz?* At 4 MHz a sweep that crosses the band in less than a sample can fall between sample instants and vanish, or land on one sample with too much energy. Filtering at a high rate and then keeping every 32nd sample, as the receiver does, spreads each burst over the filter's response and keeps its energy right.
3. *How do you check an interference simulator?* Against a closed form: the energy reaching the samples must equal A² (f_hi − f_lo) / |ΔS| × f_s (minus the filter edges) for every slope difference and every crossing time; plus tests for where the burst sits, the plane-wave phase across receivers, and the crossing list against a brute-force search.

### 10.2 Interference strength and the noise estimate

**The maths.** ADC counts are not in watts, so the strength is set against each recording's own noise: INR = A² / σ², with A the burst amplitude in the band and σ² the noise power per complex sample. For white noise of power σ², a cell of the unwindowed range-Doppler FFT has |X|² exponentially distributed with mean N_s N_loops σ². The median of an exponential is its mean times ln 2, so σ² = median |X|² / (N_s N_loops ln 2), with the median over all 8 channels, the in-band range bins and 10 frames per recording. A sample is hit (the true mask) when the injected power in it, averaged over the receivers, exceeds σ².

**Design choice and alternatives.** The median ignores the few cells that hold objects and clutter; a mean would be pulled up by them. Rejected: one fixed level in ADC counts (recordings differ in noise level) and the noise left after removing targets with one of the detectors (it would tie the scale to a method being compared).

**Questions and short answers**

1. *Why divide by ln 2?* The median of an exponential distribution is ln 2 ≈ 0.69 times its mean; the median is used because the few cells holding objects barely move it.
2. *Why define the true mask on the average over receivers?* A burst reaches all four receivers at the same moment with the same strength (only the phase differs), and the detectors and repairs act on whole chirps across receivers, so the mask must be the same on every receiver.
3. *What does 20 dB INR mean in the samples?* While in the band, the burst's amplitude is 10 times the noise standard deviation; its filter tails stay above the noise for a few samples on each side, which is why the true mask is wider than the visible peak.

### 10.3 Finding the bursts

**The maths.** Both detectors work per chirp on the sum over the four receivers.

- Chip-style (TI, SWRA725): a(n) = Σ_r |x_r(n)| and d(n) = Σ_r |x_r(n) − x_r(n − 1)|, each divided by its mean over the chirp's samples; a sample is flagged when either exceeds k. The first difference reacts to the burst's fast oscillation more than to strong low-frequency echoes.
- Residual: range FFT of each chirp; a range bin whose median power over the frame's chirps is above 4 times the median over bins holds an object or clutter (these stay put for a frame, a burst does not) and is set to zero; inverse FFT; r(n, l) = Σ_r |residual|. A sample is flagged when r(n, l) exceeds k times the median of r over the frame's chirps at the same sample position n.
- Flagged runs are widened by w samples on each side. k and w are chosen on the tuning days, separately for each repair.

The recordings start every chirp with a settling transient: the first four samples sit at 3.3, 2.8, 2.4 and 2.1 times the typical level (`reports/interference/chirp_start.csv`). A reference taken over the chirp's own samples flags it as interference: at k = 2 the chip-style detector flags 2.2 % of the samples of clean frames, and the residual statistic with a per-chirp median 3.5 %. The transient is the same in every chirp, so a reference per sample position over the frame's chirps absorbs it: 0.03 % of clean samples flagged at k = 2.

**Design choice and alternatives.** The chip-style detector is kept as TI describes it, since it is what a radar chip runs, and it is the baseline. The residual detector removes the objects first, so strong echoes do not hide bursts, and uses a per-position reference so the transient is not flagged. Its weak point: an interferer whose chirp period nearly equals ours hits the same position in most chirps, and the per-position median would then treat the burst as normal. Rejected: CFAR along the samples of each chirp (128 samples leave little room for training cells around bursts of up to a few tens of samples), and neural detectors (training data and compute, D18).

**Questions and short answers**

1. *Why sum over receivers before thresholding?* A burst reaches all receivers at once with the same strength while noise is independent per receiver, so the sum lifts the burst above the noise; one mask per chirp also keeps the receivers consistent for angle estimation.
2. *Why remove range bins that are strong in most chirps?* Objects and clutter sit in the same range bin for a whole frame (they move little in 31 ms of chirps), while a burst hits only some chirps; zeroing those bins leaves mostly noise and bursts.
3. *What can make a detector flag samples in a frame with no interference?* Anything a per-chirp threshold sees as unusual: here a settling transient at the start of every chirp, elsewhere a strong close echo or ADC clipping. A reference across chirps at the same sample position separates what repeats from what does not.

### 10.4 Repairing the samples: zeroing, smooth-window blanking, linear

**The maths.** Each repair takes a chirp's 128 samples and the mask and returns 128 samples; the chain then runs unchanged.

- Zeroing: x(n) = 0 on flagged samples.
- Smooth-window blanking: zeroing, and a sample d samples from the nearest flagged one (1 ≤ d ≤ L) is scaled by 0.5 − 0.5 cos(π d / (L + 1)), a raised-cosine ramp into the gap.
- Linear: a flagged run between good samples x(a) and x(b) becomes x(a) + (x(b) − x(a))(n − a)/(b − a), a straight line in the complex plane; at a chirp edge the nearest good sample is held.

Why zeroing hurts: a gap multiplies the chirp by a window with a notch, which convolves every object's range peak with the notch's spectrum and raises range sidelobes. The gaps also differ from chirp to chirp, so even a static object's peak is modulated along the chirps and its energy leaks into other Doppler bins: strong static clutter then produces stray "moving" points. Neemat, Krasnov and Yarovoy (2019) describe the same two effects.

**Design choice and alternatives.** These are the three repairs a radar chip offers (TI). Blanking with a ramp softens the notch's edges at the cost of more lost samples; linear interpolation fills the gap with something close to the signal when the gap is short compared with the beat period.

**Questions and short answers**

1. *Why does zeroing a few samples create stray moving points?* Because the gaps differ from chirp to chirp, the static clutter's samples are multiplied by a pattern that changes along slow time; that modulation spreads the clutter's energy across Doppler bins, and the CFAR picks some of it up as moving.
2. *When is linear interpolation good and when is it bad?* Good when the gap is short compared with the period of the strongest beat tones (the signal is nearly straight across it); bad for long gaps or high beat frequencies, where a straight line is far from a tone.
3. *Why repair before the range window rather than after the range FFT?* The burst is short in time and spread in range, so it is easiest to find and cut in the samples; after the FFT it covers every range bin.

### 10.5 Repairing with AR prediction (Burg)

**The maths.** The beat signal of a few objects is a sum of tones, and a tone e^{jωn} satisfies x(n) = e^{jω} x(n − 1): it is an autoregressive (AR) process of order 1 with its pole on the unit circle. K tones need order K; noise needs a little more. An AR model of order p predicts x̂(n) = −Σ_{i=1..p} a_i x(n − i).

Burg's method fits the a_i one order at a time from forward errors f_m(n) and backward errors b_m(n), both starting as the data. At order m it picks the reflection coefficient that minimises the sum of both error powers:

k_m = −2 Σ_n f_{m−1}(n) b*_{m−1}(n − 1) / Σ_n (|f_{m−1}(n)|² + |b_{m−1}(n − 1)|²),

then updates a_m = [a_{m−1}, 0] + k_m conj(reverse([a_{m−1}, 0])), f_m(n) = f_{m−1}(n) + k_m b_{m−1}(n − 1) and b_m(n) = b_{m−1}(n − 1) + k*_m f_{m−1}(n). By the Cauchy-Schwarz inequality |k_m| ≤ 1, so the predictor is stable and does not blow up across a gap.

For each gap, up to M good samples on the left predict forward into it, and up to M on the right, time-reversed, predict backward. The two are blended with a linear cross-fade (weight i / (g + 1) on the backward prediction at the i-th of g gap samples), so each side is trusted most near its own edge (Neemat, Krasnov and Yarovoy 2019). A side with fewer than 2p good samples is not used; with neither side usable, the gap is filled linearly. The order p and context M are chosen on the tuning days with the true mask.

**Design choice and alternatives.** Burg rather than least squares, because Burg's model is always stable and works on short records (here as few as 2p samples). The Python version handles every gap of a frame at once (contexts aligned to the gap, with a first valid sample per row); the MATLAB version loops over gaps, and `study_interference.m` compares it with the Signal Processing Toolbox's `arburg` and `fillgaps`. Rejected: sparse reconstruction (IMAT) and STFT-domain interpolation (more computation per chirp, and the comparison here is between repairs a chip can run), and neural networks (D18).

**Questions and short answers**

1. *Why does an AR model suit FMCW beat signals?* Each object gives a tone, and a sum of K tones is exactly predictable by a linear recursion of order K; the AR model learns those tones from the good samples and continues them across the gap.
2. *Why Burg instead of the Yule-Walker or least-squares methods?* Yule-Walker on short records biases the poles towards the centre (it treats the data as zero outside the record); least squares can put poles outside the unit circle, so the prediction grows across a gap. Burg minimises forward and backward errors together and keeps |k| ≤ 1.
3. *Why predict from both sides and cross-fade?* The prediction error grows with distance from the known samples; the forward prediction is best near the gap's start and the backward one near its end, so blending them keeps the error small across the whole gap and the filled samples continuous at both edges.

### 10.6 How the study is scored

Each frame is scored against the same frame without interference: the share of moving labelled road users with a point within 0.5 m (with the chance level and intervals from resampling whole recordings), stray moving points, agreement with the clean frame's points (F1 of points matched within 0.5 m), the noise floor rise (median in-band range-Doppler power, in dB above the clean frame), and each detector's precision and recall against the true mask. The same repair with the true mask separates the loss caused by the detector from the loss caused by the repair, with one catch: the true mask is not a best case. It includes samples hit only just above the noise, and replacing such a sample (with zero, a line or a prediction) costs more than the weak interference in it. So each repair is also run with a second reference, the strong mask (only the samples hit at least 10 dB above the noise), which shows how much a detector that flags only strong hits could gain.

What the tuning days showed (`docs/EXPERIMENTS.md` I4): the strong mask did at least as well as the true mask with every repair, at 20 and 40 dB. The tuned detectors flag far fewer samples than are hit, and zeroing, blanking and linear interpolation did best when they touched only the strongest bursts; the residual detector's thresholds for blanking and linear interpolation flag almost nothing at 20 dB. With a detector, AR prediction gained the most over no repair at both levels.

What the test days showed (`docs/EXPERIMENTS.md` I5, settings unchanged): the same picture. AR is the best repair for every mask from 20 dB up; with the chip-style detector it lifts the F1 from 0.849 to 0.890 at 20 dB and from 0.313 to 0.628 at 40 dB, and the gain over no repair stays above zero in every resample of the recordings. The strong mask with AR is best of all (0.927 and 0.686), which leaves room for a detector that finds strong bursts more completely. Below 20 dB the residual detector flags nothing. The chip-style detector still flags about 1.2 % of the samples at 10 dB, and only about 4 % of those flags fall on interference, but AR refills them so closely that the F1 barely moves (0.957 against 0.958). Doing little there is right: every repair with the true mask, AR included, does worse than no repair at 10 dB. Blanking with the true mask makes the chain find about four and a half times as many points as on the clean frame, which is why found-within-0.5 m would mislead here and F1 does not.

Settings are chosen by mean F1 against the clean frame's points, not by road users found. A repair that leaves many stray points can still "find" more road users by chance, because some stray points land near them; F1 counts both the points lost and the points added.

**Questions and short answers**

1. *Why compare with the clean frame and not only with the labels?* The labels cover a few road users per frame; the clean frame's points cover everything the chain saw, so agreement with them measures damage to the whole point cloud, including what is not labelled.
2. *What does the true-mask run tell you?* Less than it seems. It replaces weakly hit samples that were better left alone, so it is not a best case: on the tuning days a mask of only the strongly hit samples did at least as well with every repair, and stricter detectors beat it with zeroing. The gap between a detector and the strong mask is what better detection could still win; the gap between the strong mask and the clean frame is the repair's own cost.
3. *Why tune on some days and test on others?* Thresholds and repair settings are chosen to suit the data they are tuned on; scoring them on days never used for tuning shows how they do on new scenes, without that optimism.
4. *Why does blanking add false moving points even when the bursts are weak?* Blanking removes a stretch of samples from the chirps that were hit and leaves the others whole, so a strong static echo has a different amplitude in different chirps. Across chirps that is an amplitude modulation, and the Doppler FFT turns it into energy at other speeds, which CFAR then reports as moving points. On the test days, blanking with the true mask gave 27.8 stray moving points per frame at 0 dB, against 9.3 with no repair.
