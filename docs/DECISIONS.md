# Decisions

One entry per design decision: what was chosen, the alternatives, and why. Numbers come from the files named in each entry.

## D1. Read the recordings in place

The recordings are about 26 GB unpacked, so the code reads them from wherever they are, through `data_root` in `configs/paths.yaml`, a local `configs/paths.local.yaml` (not in git) or the `FMCW_DATA_ROOT` environment variable. Nothing is copied.

## D2. Own implementations, toolbox cross-checks when available

The range, Doppler and angle FFTs and CFAR are written from the equations in Python and in MATLAB, so every step can be explained and tested. A cross-check against the Phased Array System Toolbox CFAR detector (`phased.CFARDetector2D`) is set up in `matlab/studies/study_toolbox_crosscheck.m`; it needs a licence for that toolbox and has not been run yet.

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

An 8-point angle FFT puts every point on one of eight angles, up to about 9 degrees from the true one inside ±50 degrees, which at 10 to 20 m moves the point well outside a tight gate. Padding to 64 points and fitting a parabola through the peak is the largest single gain on the tuning days (`docs/EXPERIMENTS.md` E5). Padding beyond 64 changes nothing measurable once the peak is interpolated (`reports/sim/angle_padding.csv`). The range-Doppler coupling correction is added with it; it moves points by up to about 3 cm at 8 m/s, which only the simulation can show.

## D10. OS-CFAR

At the same design false-alarm rate, OS-CFAR finds more moving objects than CA-CFAR on the tuning days and leaves about a third fewer stray moving points, because a strong neighbour or a clutter edge does not raise its threshold (`docs/EXPERIMENTS.md` E6). The false-alarm sweep (`reports/real/tuning/cfar_sweep.csv`, `reports/figures/cfar_operating_curve.png`) shows the whole trade-off for both detectors. OS-CFAR costs more time per frame; computing the order statistic only at local maxima gives the same points much faster (tested in `tests/test_cfar.py`).

## D11. No static clutter removal

Subtracting the mean over chirps deletes parked cars and standing people without helping moving road users on the tuning days (`docs/EXPERIMENTS.md` E7). The point cloud is meant to show the whole scene; a later stage such as tracking can drop static points.

## D12. No TDM motion correction, no TX2 phase calibration

TX2 fires 60 us after TX1 in each loop, so in theory a moving target's TX2 echo carries an extra phase, and the textbook correction removes it. In simulation the correction is required. On the recordings, measured against the labels with each object's strongest moving point (`reports/real/tuning/tdm_calibration.csv`, `reports/figures/tdm_real.png`):

- without the correction the angle error does not depend on speed (slope +0.09 degrees per m/s) and its median is 1.12 degrees;
- with the correction it gains a slope of -0.50 degrees per m/s and the median rises to 1.48 degrees. In simulation, applying the correction to data without the motion phase gives the same sign and a somewhat larger slope (about -0.7 degrees per m/s, `reports/sim/tdm_correction.csv`); the slope measured against labelled speeds is expected to come out smaller, because those speeds are noisy.

A direct look at the phase between the TX1 and TX2 halves of the array (`scripts/tdm_phase_check.py`, `reports/checks/tdm_phase.csv`) is not as clean: the recorded jump has a fixed offset of about -0.67 rad and a spread that the simple models do not explain. That offset is a phase step between the two transmitter halves of the virtual array, and it comes mostly from a phase mismatch between the receivers, not from the second transmitter. The jump is measured from antenna 4 (TX1 with RX4) to antenna 5 (TX2 with RX1), so any phase difference between RX1 and RX4 shows up there. Measured against the labelled angles on the tuning days (`scripts/receiver_phase_check.py`, `reports/checks/receiver_phase.csv`, EXPERIMENTS E16), the TX2-minus-TX1 phase is the same on all four receivers (spread 0.004 rad), RX1 minus RX4 is -0.40 rad, removing the receiver phases takes the jump offset from -0.63 to -0.11 rad, and the TX2 offset itself is -0.11 rad, with an interval (-0.21 to 0.05) that includes zero. Removing the whole step from the TX2 half, as if it were a transmitter offset (`configs/pipeline_cal_os.yaml`), shifts every angle by about 2 degrees against the labels (median error 2.40 degrees), so it is not applied either. The chosen chain uses neither, because both measurably hurt. The receiver phases are not corrected, and why the TDM correction hurts on these recordings (capture settings or the camera labels' own angle error) is not settled.
