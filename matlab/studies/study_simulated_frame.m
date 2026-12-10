%STUDY_SIMULATED_FRAME Three known targets through the whole chain.
%   Simulates one frame with three point targets, runs fmcw.processFrame, and checks
%   that each target comes out at the right range, speed and angle, with the same
%   tolerances as the Python test (tests/test_chain.py): 0.05 m, 0.02 m/s, 1.5 degrees.
%   Saves reports/matlab/sim_range_doppler.png and sim_targets.csv (truth, estimate and
%   pass for each target).

cfg = fmcw.radarConfig();
s = fmcw.pipelineSettings('hann_pad64');
s.pfa = 1e-6;
outDir = fullfile(fmcw.repoRoot(), 'reports', 'matlab');
if ~isfolder(outDir)
    mkdir(outDir);
end

targets = struct('rangeM', {6, 14, 22}, 'speedMps', {-2, 1.5, 4}, ...
    'azimuthDeg', {-25, 10, 30}, 'snrDb', {-10, -10, -10});
frame = fmcw.simulateFrame(cfg, targets, 1, 1, false);
[pts, power] = fmcw.processFrame(frame, cfg, s, 0);
fprintf('%d points in the simulated frame\n', height(pts));

fprintf('%-7s %22s %22s %22s\n', 'Target', 'range true/est (m)', 'speed true/est (m/s)', ...
    'angle true/est (deg)');
allPass = true;
rMid = zeros(1, numel(targets));
rows = zeros(numel(targets), 7);
for i = 1:numel(targets)
    t = targets(i);
    rMid(i) = t.rangeM + t.speedMps * cfg.activeTime / 2;   % the target moves during the frame
    [~, j] = min(hypot(pts.rangeM - rMid(i), pts.speedMps - t.speedMps));
    eR = pts.rangeM(j) - rMid(i);
    eV = pts.speedMps(j) - t.speedMps;
    eA = pts.azimuthDeg(j) - t.azimuthDeg;
    fprintf('%-7d %10.3f /%9.3f %10.3f /%9.3f %10.2f /%9.2f\n', i, rMid(i), pts.rangeM(j), ...
        t.speedMps, pts.speedMps(j), t.azimuthDeg, pts.azimuthDeg(j));
    ok = abs(eR) < 0.05 && abs(eV) < 0.02 && abs(eA) < 1.5;
    allPass = allPass && ok;
    rows(i, :) = [rMid(i), pts.rangeM(j), t.speedMps, pts.speedMps(j), t.azimuthDeg, ...
        pts.azimuthDeg(j), ok];
    fprintf('        errors: range %+.4f m, speed %+.4f m/s, angle %+.3f deg  %s\n', eR, eV, eA, ...
        passText(ok));
end
fprintf('Simulated frame check: %s\n', passText(allPass));
writetable(array2table(rows, 'VariableNames', {'range_true_m', 'range_est_m', ...
    'speed_true_mps', 'speed_est_mps', 'angle_true_deg', 'angle_est_deg', 'pass'}), ...
    fullfile(outDir, 'sim_targets.csv'));

r = fmcw.rangeAxis(cfg, size(power, 1));
v = fmcw.speedAxis(cfg, size(power, 2));
fig = figure('Color', 'w', 'Position', [100 100 760 480]);
imagesc(v, r, 10 * log10(double(power)));
axis xy
colormap(parula)
cb = colorbar;
cb.Label.String = 'Power (dB)';
hold on
plot([targets.speedMps], rMid, 'wo', 'MarkerSize', 12, 'LineWidth', 1.5, 'DisplayName', 'truth');
plot(pts.speedMps, pts.rangeM, 'r+', 'MarkerSize', 7, 'LineWidth', 1.2, 'DisplayName', 'points');
hold off
xlabel('Radial speed (m/s), positive = moving away')
ylabel('Range (m)')
title('Simulated frame: range-Doppler map with true targets')
legend('Location', 'northeast')
exportgraphics(fig, fullfile(outDir, 'sim_range_doppler.png'), 'Resolution', 150);

errRange = max(abs(rows(:, 2) - rows(:, 1)));
errSpeed = max(abs(rows(:, 4) - rows(:, 3)));
errAngle = max(abs(rows(:, 6) - rows(:, 5)));
fmcw.logResult('study_simulated_frame', passText(allPass), errRange, 'm', sprintf([ ...
    '%d targets, %d points; largest errors %.3g m, %.3g m/s, %.3g deg ' ...
    '(limits 0.05 m, 0.02 m/s, 1.5 deg)'], numel(targets), height(pts), errRange, ...
    errSpeed, errAngle));

function txt = passText(ok)
if ok
    txt = 'PASS';
else
    txt = 'FAIL';
end
end
