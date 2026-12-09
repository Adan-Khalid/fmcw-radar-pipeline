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

**TDM Doppler correction.** In each loop TX2 fires 60 us after TX1. A moving target has moved meanwhile, so the TX2 half of the array carries an extra phase of half the per-loop Doppler step. Multiplying the TX2 elements by exp(−j 2π f / N_tx) (f in cycles per loop) removes it; without the correction the angle bends by several degrees at a few m/s (`reports/sim/tdm_correction.csv`). The correction uses the measured Doppler, so it goes wrong for targets faster than v_max (aliased f). On the recordings it makes the angles worse (section 8 and `docs/DECISIONS.md` D12).

### Design choice and alternatives

- FFT beamforming (Bartlett) is the simplest and most robust with 8 elements. Rejected for now: MUSIC or ESPRIT (super-resolution; need the number of sources and enough snapshots), and Capon (needs a covariance estimate from many snapshots).
- One angle per range-Doppler cell (the strongest). Two objects at the same range and speed but different angles merge; a second peak search is a possible extension.

### Questions and short answers

1. *How many virtual antennas do 2 TX and 4 RX give, and what decides their positions?* Eight, at the sums of TX and RX positions; TX spacing 4d places them in one line without overlap.
2. *Why is the TDM correction needed, and why can it fail?* TX2's chirp is later, so motion adds phase on half the array; the fix needs the true Doppler, which is wrong when the speed aliases.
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

- **Labels** give each object's centre (px lateral, py forward) per frame, from a camera detector with a depth estimate. They are references with their own error, not survey truth.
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

- **Test days, three chains** (`reports/real/test/found_controls.csv`, `comparison.csv`). Moving road users with a radar point within 0.5 m: minimal chain 37.2 %, standard chain 75.7 %, final chain 79.8 %; by chance 13.9 %. Within 1 m: 69.3 %, 94.1 %, 96.0 %; by chance 30.7 %. Stray moving points per frame: 23.7, 13.6, 9.2. The 95 % interval of the final 0.5 m figure, from resampling whole recordings, is 68.9 to 89.4 %: wide, because there are only nine recordings and they differ a lot.
- **Why the chance level matters.** Static points are everywhere, so a 1.5 m gate around a random spot already holds a point about 46 % of the time. A "found" rate means little without its chance level and a tight gate.
- **Where the gain comes from** (tuning days, one change at a time): zero padding with interpolation is the largest step (found within 0.5 m from 0.42 to 0.88, angle error from 3.13 to 1.02 degrees), because an 8-point angle FFT can put a point up to about 3 m to the side of an object 20 m away. OS-CFAR keeps that and cuts stray points by about a third. Hann windows remove sidelobe points but do not find more objects.
- **Angle**: on the objects all three chains find, the median angle error is 2.91, 1.87 and 1.94 degrees. OS-CFAR does not improve the angle; the standard chain is marginally better there.
- **Range error** is about one range bin (0.2 m) and is dominated by the labels: cars lean negative because the radar sees the near side, not the label's box centre.
- **Speed** agrees in scale with the labels for cyclists and cars (orthogonal-fit slopes 0.97 and 1.16; pedestrians 0.71), but the labels' speeds are noisy, so the median speed error (0.43 m/s) says more about the labels than the radar. In simulation at a comparable SNR the speed error is about 1 mm/s.
- **TDM correction** helps in simulation and hurts on the recordings: against the labels, the angle error stays flat with speed without it and gains a slope of about -0.5 degrees per m/s with it. A direct look at the phase between the two transmitter halves is less clean: a fixed step of about -0.67 rad and a large spread. That step comes mostly from receiver phase mismatch, not from TX2. The jump runs from antenna 4 (TX1 with RX4) to antenna 5 (TX2 with RX1), so with receiver phases e_r and a TX2 offset τ it equals -(4/3)(e_RX4 - e_RX1) + τ once the mean step inside the halves is removed. Against the labelled angles, RX1 minus RX4 is -0.40 rad and τ is -0.11 rad with an interval that includes zero (`docs/EXPERIMENTS.md` E16). Removing the whole step from the TX2 half shifts all angles by about 2 degrees; the chain uses neither (`docs/DECISIONS.md` D12).
- **Runtime:** 37.2 ms median per frame for the final chain on one thread, against a 33.3 ms frame period; the minimal and standard chains take 29.0 and 29.4 ms. The FFTs take most of it; OS-CFAR takes about 10 ms more than CA-CFAR.

### Questions and short answers

1. *Your pipeline finds 96 % of moving road users within 1 m. Is that good?* Only next to its chance level: moving the labels to random angles still gives 31 %, because static points are everywhere. The gap (96 against 31 %), the 0.5 m figure (80 against 14 %) and the stray-point count together say more than any one number.
2. *Why did zero padding improve detection, not just angle accuracy?* With 8 angle bins, points snap to angles up to about 9 degrees off inside ±50 degrees, which at 10 to 20 m puts them well outside a tight gate; refined angles put them where the object is.
3. *How would you make the chain real time?* Use multithreaded or GPU FFTs, process only the range bins of interest, move the FFTs to fixed-point hardware (FPGA or the chip's DSP), and keep CFAR on local maxima only.
4. *Why can a receiver phase mismatch look like a transmitter offset?* The virtual array is two copies of the receive row, one per transmitter. Where the copies meet, antenna 4 (RX4) sits next to antenna 5 (RX1), so a phase difference between RX1 and RX4 appears as a step at the junction, exactly where a TX2 offset would. The per-receiver TX2-minus-TX1 phase separates the two: receiver phases cancel in it, and only a transmitter offset (plus geometry) remains.

## 9. The MATLAB version

**Code:** `matlab/+fmcw` (one function per file), `matlab/studies`, `matlab/tests/TestFmcwChain.m`, `matlab/run_all.m`.

The MATLAB functions follow the Python ones step by step: same window definitions (periodic windows), same scaling (divide by the window sum), same padding at the map edges (mirror in range, wrap in Doppler), same CFAR threshold factors (closed sum for CA, `integral` over the Beta density for OS), same point refinement. Indices are 1-based, so bin b in MATLAB is bin b − 1 in Python. `study_crosscheck_python.m` runs both on the same recorded frame (`scripts/export_for_matlab.py`) and compares the power map and the points. The MATLAB code has not been run yet, so this comparison is still to be done; every number in the repository comes from Python.

### Questions and short answers

1. *How do you show two implementations of the same algorithm agree?* Same input, same settings, compare intermediate outputs (power map) and final outputs (points) with stated tolerances; test edge handling and index conventions explicitly.
2. *What differs between MATLAB and NumPy that can break such a comparison?* 1-based indexing, column-major storage (affects reshape order, here it gives the right virtual-antenna order for free), `fftshift` on odd lengths, rounding of halves, and single versus double precision.
3. *Why not use `phased.CFARDetector2D` directly?* To know and test the threshold maths; the toolbox version is used as a cross-check (`study_toolbox_crosscheck.m`) when a licence is available.
