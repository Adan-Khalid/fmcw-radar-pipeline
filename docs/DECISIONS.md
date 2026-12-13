# Decisions

One entry per design decision: what was chosen, the alternatives, and why. Numbers come from the files named in each entry.

## D1. Read the recordings in place

The recordings are about 26 GB unpacked, so the code reads them from wherever they are, through `data_root` in `configs/paths.yaml`, a local `configs/paths.local.yaml` (not in git) or the `FMCW_DATA_ROOT` environment variable. Nothing is copied.

## D2. Own implementations, toolbox cross-checks when available

The range, Doppler and angle FFTs and CFAR are written from the equations in Python and in MATLAB, so every step can be explained and tested. A cross-check against the Phased Array System Toolbox CFAR detector (`phased.CFARDetector2D`) is set up in `matlab/studies/study_toolbox_crosscheck.m`; it is optional and did not run in the R2026b run (`reports/matlab/summary.csv`).

## D3. What "3D" means here

The dataset's antenna diagram shows TX1 and TX2 four receiver spacings apart on one horizontal line, so the 8 virtual antennas form a horizontal line: azimuth, no elevation. Each point carries three measured coordinates: range, azimuth and radial speed. This is the usual sense of "3D" for automotive radar; radars that also measure elevation are called 4D. The README says so in its first lines.

## D4. One array order everywhere

A frame is `(samples, chirp loops, RX, TX)` in both MATLAB and Python, the order the files store. Functions say in their help text which axis they work on and what they return, so they can be reused without reading the code.

## D5. CFAR threshold for the sum of 8 channels

The detector runs on the power summed over the 8 virtual antennas. Noise in that sum follows a Gamma(8) distribution, so the threshold factors are computed for Gamma(K) noise (a closed sum for CA-CFAR, an integral over the order statistic for OS-CFAR), not with the single-channel formula, which would set the threshold far too high. This is classical theory (CFAR with non-coherent integration; for one channel the formulas reduce to the textbook ones, which the tests check); the work here is applying it and checking it. On noise-only simulated frames the measured false-alarm rate is 1.1e-3 and 1.3e-4 at design values of 1e-3 and 1e-4 with Hann windows, and closer to the design with no windows (`reports/sim/cfar_false_alarms.csv`): windows make neighbouring cells correlated, so the training cells are less independent than the theory assumes.

## D6. Split by recording day

Settings are chosen on 2019-04-09 and 2019-04-30 (12 recordings) and scored on 2019-05-09 and 2019-05-29 (10 recordings). Frames of one recording are nearly identical, so a split by frame would let the same moments appear on both sides; a split by day keeps whole recordings apart. Design choices use every third frame of the tuning days; the held-out days use every frame. Because frames are not independent, uncertainty is estimated by resampling whole recordings.

## D7. How "found" is measured

A labelled road user counts as found when a radar point lies within a gate around its labelled centre. Static points (walls, poles, parked cars) are everywhere, so a loose gate is met by chance: with the labels moved to random angles at the same range, a 1.5 m gate is met 46 % of the time on the held-out days. Results are therefore quoted at 0.5 m and 1 m, next to the chance level measured the same way (`scripts/found_controls.py`, `reports/real/<split>/found_controls.csv`). The class-dependent gates (1.5 m, cars 2.5 m) are still used to collect the points from which range and angle errors are measured.

Two further measures guard against points that are not the object: moving points away from every labelled object (per frame; an upper bound on false points, since some road users are unlabelled), and a speed match (the object's strongest moving point has the labelled radial speed within 0.5 m/s). The speed match is reported but not used for decisions: the labelled positions come from a camera depth estimate, and speeds fitted to them are noisy (`reports/real/tuning/speed_agreement.csv`).

## D8. Hann windows in range and Doppler

On simulated frames a single strong target leaves about 91 sidelobe points with no window and 3.5 with Hann, and a target 40 dB weaker six range bins away is lost under rectangular sidelobes but found with Hann (`reports/sim/windows.csv`). On the tuning days Hann does not find more objects, but it cuts the stray moving points per frame from 21.6 to 15.0 and the points per frame from 80 to 48. Blackman lowers the stray points a little more but widens the main lobe and loses 0.6 dB more SNR; Chebyshev 60 dB behaves like Hann. Numbers: `docs/EXPERIMENTS.md` E2 to E4.

## D9. Zero-padded angle FFT with interpolation

An 8-point angle FFT puts every point on one of eight angles, up to about 10 degrees from the true one inside ±50 degrees, which at 10 to 20 m moves the point well outside a tight gate. Padding to 64 points and fitting a parabola through the peak is the largest single gain on the tuning days (`docs/EXPERIMENTS.md` E5). Padding beyond 64 changes nothing measurable once the peak is interpolated (`reports/sim/angle_padding.csv`). The range-Doppler coupling correction is added with it; it moves points by up to about 3 cm at 8 m/s, which only the simulation can show.

## D10. OS-CFAR

At the same design false-alarm rate, OS-CFAR finds more moving objects than CA-CFAR on the tuning days and leaves about a third fewer stray moving points, because a strong neighbour or a clutter edge does not raise its threshold (`docs/EXPERIMENTS.md` E6). The false-alarm sweep (`reports/real/tuning/cfar_sweep.csv`, `reports/figures/cfar_operating_curve.png`) shows the whole trade-off for both detectors. OS-CFAR costs more time per frame; computing the order statistic only at local maxima gives the same points much faster (tested in `tests/test_cfar.py`).

## D11. No static clutter removal

Subtracting the mean over chirps deletes parked cars and standing people without helping moving road users on the tuning days (`docs/EXPERIMENTS.md` E7). The point cloud is meant to show the whole scene; a later stage such as tracking can drop static points.

## D12. No TDM motion correction, no TX2 phase calibration

TX2 fires 60 us after TX1 in each loop, so in theory a moving target's TX2 echo carries an extra phase, and the textbook correction removes it. In simulation the correction is required. On the recordings, measured against the labels with each object's strongest moving point (`reports/real/tuning/tdm_calibration.csv`, `reports/figures/tdm_real.png`):

- without the correction the angle error does not depend on speed (slope +0.09 degrees per m/s) and its median is 1.12 degrees;
- with the correction it gains a slope of -0.50 degrees per m/s and the median rises to 1.48 degrees. In simulation, applying the correction to data without the motion phase gives the same sign and a somewhat larger slope (about -0.7 degrees per m/s, `reports/sim/tdm_correction.csv`); the slope measured against labelled speeds is expected to come out smaller, because those speeds are noisy.

A direct look at the phase between the TX1 and TX2 halves of the array (`scripts/tdm_phase_check.py`, `reports/checks/tdm_phase.csv`) is not as clean: the recorded jump has a fixed offset of about -0.67 rad and a spread that the simple models do not explain. That offset is a phase step between the two transmitter halves of the virtual array, and it comes mostly from a phase mismatch between the receivers, not from the second transmitter. The jump is measured from antenna 4 (TX1 with RX4) to antenna 5 (TX2 with RX1), so any phase difference between RX1 and RX4 shows up there. Measured against the labelled angles on the tuning days (`scripts/receiver_phase_check.py`, `reports/checks/receiver_phase.csv`, EXPERIMENTS E16), the TX2-minus-TX1 phase is the same on all four receivers (spread 0.004 rad), RX1 minus RX4 is -0.40 rad, removing the receiver phases takes the jump offset from -0.63 to -0.11 rad, and the TX2 offset itself is -0.11 rad, with an interval (-0.21 to 0.05) that includes zero. Removing the whole step from the TX2 half, as if it were a transmitter offset (`configs/pipeline_cal_os.yaml`), shifts every angle by about 2 degrees against the labels (median error 2.40 degrees), so it is not applied either. The chosen chain uses neither, because both measurably hurt. The receiver phases are not corrected, and why the TDM correction hurts on these recordings (capture settings or the camera labels' own angle error) is not settled.

## D13. Interference bursts made with a full receive-filter model

When another radar's chirp crosses ours with a different slope, the beat between the two sweeps through our receive band, and the samples see only the part inside the band. Two ways of making that burst were compared over slope differences from 0.25 to 64 MHz/us, each with 32 crossing times spread over one sample period (`scripts/interference_model_check.py`, `reports/interference/model_check.csv`, `reports/figures/interference_model_check.png`):

- simple model: the beat sampled at 4 MHz, each sample scaled by the receive filter's gain at that instant's beat frequency;
- full model: the beat made at 128 MHz, passed through a band-pass filter for the receive band, then every 32nd sample kept, as a receiver filters before it samples.

The energy that reaches the samples should be A² x (time in band) x f_s, where the time in band is the band width divided by the slope difference (TI application note SWRA725). The full model gives 0.976 of that at every slope difference and every crossing time; the 2.4 % shortfall is the filter's edges. The simple model matches on average but not burst by burst once a burst lasts less than about two samples: at 8 MHz/us one burst gets between 0.58 and 1.17 times the expected energy, from 16 MHz/us on anywhere from nothing up to 1.17, 2.3 and 4.7 times (at 16, 32 and 64 MHz/us), and at 32 and 64 MHz/us it misses 53 % and 75 % of the bursts outright, because a sweep that crosses the band between two sample instants leaves no trace. The full model spreads every burst over the filter's response instead: the median burst covers 6 samples within 20 dB of its in-band level at 8 MHz/us and still 2 samples at 64 MHz/us, where the simple model shows none.

Chosen: the full model, because the detectors and repairs have to deal with the bursts a real receiver produces, and the simple model gets their number and size wrong for fast sweeps. To keep it cheap, the 128 MHz signal is made only in a short window around each crossing (the filter spans 12 us), not for the whole chirp, and the burst shape is made once per frame at unit strength, then scaled for each interference level.

Limit: TI publishes the band edges of the chip's filters (D14) but not their shape. A designed filter with those edges stands in for them (Kaiser window, 1,537 taps at 128 MHz). How far a burst spreads in time depends on how sharp the edges are, so the headline setting is also run on the test days with a filter half as long (769 taps, 6 us), whose edges are about twice as wide (`receiver.gentle_filter_taps` in `configs/interference.yaml`).

## D14. Receive band: 175 kHz to 3.6 MHz, positive frequencies only

The upper edge is TI's IF bandwidth for complex 1x sampling, 0.9 x f_s = 3.6 MHz (SWRA553A, the same rule that sets the 25.7 m maximum range in `docs/REQUIREMENTS.md`). The lower edge is the chip's IF high-pass filter, whose lowest corner is 175 kHz (AWR1843 data sheet); the dataset's settings do not say which corner was used, so the lowest is assumed. Only positive beat frequencies pass: in complex 1x mode the chip keeps one side of the band and rejects the image side, which is why the range axis reads 0 to f_s. How much of an interferer's sweep through the image side still leaks in is not published and is not modelled, and neither is clipping in the ADC at strong interference.

## D15. Interference strength relative to each recording's own noise

ADC counts are not calibrated in watts, so the interference is set against the noise already in each recording: INR = A² / sigma², where A is an interferer's beat amplitude while it is inside the band and sigma² the noise power per complex sample. Every interferer in a frame gets the same INR.

sigma² is measured per recording on frames processed without windows. For white noise each range-Doppler cell then has mean power N_s N_l sigma² with an exponential spread, so sigma² = median |X|² / (N_s N_l ln 2), the median taken over all 8 channels and over the range bins inside the band, on 10 frames spread evenly through the recording. Targets and parked cars fill only a small share of the cells, so the median stays a noise estimate; a test checks the estimator on simulated noise. Rejected: one fixed level in ADC counts (the recordings differ in noise level), and the noise of the target-suppressed residual (it would tie the scale to one of the detectors being compared).

## D16. Interferers: what is drawn, and the seeds

Each frame gets its own interferers from a random generator seeded by a fixed seed, the recording and the frame, so every detector and repair sees the same interfered frame and a rerun reproduces it. Per interferer:

- slope uniform from 5 to 60 MHz/us, drawn again if it lies within 1 MHz/us of ours (21 MHz/us): chirps with nearly equal slopes make ghost targets rather than short bursts, a different problem not studied here;
- ramp 20 to 60 us and idle time 5 to 40 us, so chirp periods of 25 to 100 us, with a start time uniform within one period;
- start frequency uniform over the values for which its sweep overlaps the sampled part of our sweep (taken as 77.0 to 77.672 GHz; only frequencies relative to ours matter);
- direction uniform within ±60 degrees: the burst reaches the 4 receivers with the phase steps of a plane wave from that direction (half-wavelength spacing), and TX1 and TX2 chirps each at their own time;
- a random phase per crossing, since the two radars' oscillators are unrelated.

Which chirps are hit, and where, then follows from the timing: a crossing reaches our samples only if the other radar's ramp passes through our 32 us sampling window. The share of hit chirps varies from frame to frame and is recorded with every run.

Grid: INR of 0, 10, 20, 30 and 40 dB with 1 to 3 interferers drawn per frame, plus a sweep with exactly 1, 2 and 3 interferers at 20 dB. The headline setting, fixed before any test-day run, is INR 20 dB with 1 to 3 interferers. These ranges are a design choice that spans chirps well on both sides of ours, not a survey of the radars on the road.

## D17. Three burst detectors, scored against the true mask

A sample counts as hit (the true mask) when the injected interference power in it, averaged over the 4 receivers, exceeds the noise power sigma² (D15), so the mask is the same on every receiver of a chirp. The detectors work per chirp on the 4 receivers together, since a burst reaches all four at the same time; magnitudes are summed over the receivers before any threshold.

- Oracle: the true mask. A radar does not have it. It is a reference rather than a best case, because replacing a weakly hit sample costs more than the interference in it (D19), so a second oracle is also run: the strong mask, the samples hit at least 10 dB above the noise.
- Chip-style, as TI describes for its radar hardware accelerator (SWRA725): the chirp's mean |x| and mean |x_n - x_(n-1)| set two thresholds, k times each mean; samples above either are flagged, and flagged runs are widened by w samples on each side.
- Residual: targets removed first (range FFT of each chirp, range bins that are strong in most chirps of the frame set to zero, since targets stay put over one frame and bursts do not, inverse FFT), then the residual magnitude summed over the receivers is divided by its median over the frame's chirps (same transmitter) at the same sample position, and samples above k are flagged and widened by w.

Why the residual reference is taken per sample position: the recordings start every chirp with a settling transient, the first four samples at 3.3, 2.8, 2.4 and 2.1 times the typical level (`scripts/chirp_start_check.py`, `reports/interference/chirp_start.csv`, 10 frames from each tuning-day recording). A reference over the chirp's own samples flags that transient as interference: on clean frames at k = 2 the chip-style detector flags 2.2 % of the samples and the residual statistic with a per-chirp median 3.5 %, against 0.03 % with the per-position median. The chip-style detector is kept as TI describes it, as the baseline. The per-position reference fails for an interferer whose chirp period nearly equals ours, since its bursts then sit at the same position in most chirps; with the drawn periods (D16) that is rare.

k and w are chosen per detector and per repair on the tuning days (D19). Each detector is scored by the precision and recall of its flagged samples against the true mask at each INR.

## D18. Four repairs on the raw samples, before the range window

Each repair takes a chirp's 128 samples and a mask and returns 128 samples; the chain then runs unchanged with the final settings.

- Zeroing: flagged samples set to zero, what radar chips start from. The gap's sharp edges spread every target into range sidelobes.
- Smooth-window blanking: zeroing plus a raised-cosine ramp of L samples on each side of the gap, as in TI's smoothing window: softer edges, more samples lost.
- Linear interpolation: each flagged run replaced by a straight line from the last good sample before it to the first good sample after it (TI). At a chirp edge the nearest good sample is held.
- AR prediction: an autoregressive model of order p fitted by Burg's method to up to M good samples on each side of the gap, predicting forward from the left and backward from the right, the two blended with a linear cross-fade (Neemat, Krasnov and Yarovoy 2019). The beat signal of a few targets is a sum of tones, which a low-order AR model describes well. A side with fewer than 2p good samples is not used; with neither side usable, linear interpolation is used.

L, p and M are chosen on the tuning days with the true mask (D19). Rejected: wavelet thresholding (needs a further package), neural networks (they need training data and compute beyond this dataset, and the point here is what a radar chip can run), and repairs after the range FFT.

## D19. Protocol and measures for the interference study

Same day split as the rest of the work (D6). On the tuning days, every 54th frame (204 frames), at INR 20 and 40 dB with 1 to 3 interferers drawn per frame: the blanking length and the AR order and context are chosen with the true mask, then each detector's k and w are chosen separately for each repair, with the repair at those settings. In each family the setting with the best agreement with the clean frame's points (F1, below), averaged over the two levels, is chosen (`reports/interference/tuning/choices.csv`). Per repair, because how much a detector should flag depends on what the repair does with a flagged sample: zeroing loses the signal in every wrongly flagged sample and adds Doppler sidelobes, while AR prediction refills it. By F1 rather than by road users found, because a repair that leaves many stray points can still find more road users by chance, as some stray points land near them. Two levels rather than one, so the choice does not suit only the headline level; every 54th frame keeps the sweep of 278 chain runs per frame to about two hours. The grid was widened twice because best settings sat at its edge (EXPERIMENTS I3); the rule for the last sweep, fixed before it ran, was to use its choices as they come.

The true mask is not a best case for any of the four repairs. It includes samples hit only just above the noise, where replacing the sample (with zero, a line or a prediction) costs more than the weak interference in it. So each repair is also run with a second reference, the strong mask: the samples hit at least 10 dB above the noise (`strong_mask_db`). It is not chosen from; it shows how much a detector that flags only strong hits could gain. On the tuning days the strong mask did at least as well as the true mask with every repair at both levels, and the tuned detectors, which flag far fewer samples than are hit, beat the true mask with zeroing, blanking and linear interpolation at both levels and with AR prediction at 40 dB (EXPERIMENTS I4).

On the test days, every ninth frame (1,000 of 8,980, 100 per recording) is scored once with those settings, for every detector and repair at every INR (with the strong mask too on the INR sweep), plus the interfered frame with no repair and the clean frame. Every ninth rather than every third: each frame needs 138 chain runs (about 26 s on one process on this laptop), so every third frame would take about 11 hours with two processes, against about 4 for every ninth. Neighbouring frames are 33 ms apart and nearly the same, and the intervals come from resampling whole recordings, so the frames left out would add little. Intervals for F1 and stray points come from 2,000 resamples of whole recordings; a repair's gain over no repair is taken on the same resamples, so the two are compared on the same recordings (`gain_over_none.csv`).

Measures, each against the same frame without interference:

- moving road users found within 0.5 m (D7), with the chance level and 95 % intervals from resampling whole recordings; differences between repairs are paired, on the same frames;
- agreement with the clean frame's points (F1 of points matched within 0.5 m), the measure the closest published work reports;
- noise floor rise: median range-Doppler power inside the band, in dB above the clean frame;
- stray moving points per frame (D7);
- burst detection precision and recall against the true mask;
- extra processing time per frame.

How much of a repair's loss comes from the detector is read from the same repair with the detector's mask against the true mask and the strong mask.
