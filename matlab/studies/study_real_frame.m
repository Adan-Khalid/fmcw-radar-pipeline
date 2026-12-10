%STUDY_REAL_FRAME One recorded frame through the chain, drawn with the labelled objects.
%   Reads one radar_raw_frame MAT file and its label CSV (made by
%   scripts/export_for_matlab.py and uploaded with the data/export folder), runs
%   fmcw.processFrame and saves:
%     reports/matlab/real_range_doppler.png   range-Doppler map with the detections
%     reports/matlab/real_point_cloud.png     bird's-eye point cloud with labelled positions
%     reports/matlab/real_frame_points.csv    the points
%   Change frameFile to look at another frame.

root = fmcw.repoRoot();
frameFile = fullfile(root, 'data', 'export', '2019_04_30_mlms000', 'radar_raw_frame', '000100.mat');

[frameDir, frameName] = fileparts(frameFile);
frameNo = str2double(frameName);
labelFile = fullfile(fileparts(frameDir), 'text_labels', sprintf('%010d.csv', frameNo));
outDir = fullfile(root, 'reports', 'matlab');
if ~isfolder(outDir)
    mkdir(outDir);
end
assert(isfile(frameFile) && isfile(labelFile), 'fmcw:data', ['%s or its label file is ' ...
    'missing: upload the zip made by scripts/make_matlab_bundle.py'], frameFile);

cfg = fmcw.radarConfig();
s = fmcw.pipelineSettings();
frame = fmcw.loadFrame(frameFile);
labels = fmcw.loadLabels(labelFile);
[pts, power, ~, ~, times] = fmcw.processFrame(frame, cfg, s, frameNo);
writetable(pts, fullfile(outDir, 'real_frame_points.csv'));

fprintf('Frame %d, settings %s: %d points, %d labelled objects\n', frameNo, s.name, ...
    height(pts), height(labels));
fprintf('Time per stage (ms): range FFT %.1f, Doppler FFT %.1f, CFAR %.1f, points %.1f\n', ...
    1e3 * times.rangeFft, 1e3 * times.dopplerFft, 1e3 * times.cfar, 1e3 * times.points);
for i = 1:height(labels)
    d = hypot(pts.xM - labels.px(i), pts.yM - labels.py(i));
    [dMin, j] = min(d);
    if isempty(dMin)
        fprintf('  %-10s at (%.1f, %.1f) m: no points\n', className(labels.cls(i)), ...
            labels.px(i), labels.py(i));
    else
        fprintf('  %-10s at (%5.1f, %5.1f) m: nearest point %.2f m away, speed %+.2f m/s\n', ...
            className(labels.cls(i)), labels.px(i), labels.py(i), dMin, pts.speedMps(j));
    end
end

% Range-Doppler map with the detections
r = fmcw.rangeAxis(cfg, size(power, 1));
v = fmcw.speedAxis(cfg, size(power, 2));
fig1 = figure('Color', 'w', 'Position', [100 100 760 480]);
imagesc(v, r, 10 * log10(double(power)));
axis xy
colormap(parula)
cb = colorbar;
cb.Label.String = 'Power (dB)';
hold on
plot(pts.speedMps, pts.rangeM, 'r+', 'MarkerSize', 6, 'LineWidth', 1.0);
hold off
xlabel('Radial speed (m/s), positive = moving away')
ylabel('Range (m)')
title(sprintf('Recorded frame %d: range-Doppler map and CFAR detections', frameNo))
exportgraphics(fig1, fullfile(outDir, 'real_range_doppler.png'), 'Resolution', 150);

% Bird's-eye point cloud with the labelled boxes (box orientation is not labelled,
% so they are drawn axis-aligned)
fig2 = figure('Color', 'w', 'Position', [100 100 620 620]);
scatter(pts.xM, pts.yM, 14, pts.speedMps, 'filled');
colormap(gca, turbo)
caxis([-cfg.maxSpeed cfg.maxSpeed])
cb = colorbar;
cb.Label.String = 'Radial speed (m/s)';
hold on
for i = 1:height(labels)
    rectangle('Position', [labels.px(i) - labels.wid(i) / 2, labels.py(i) - labels.len(i) / 2, ...
        labels.wid(i), labels.len(i)], 'EdgeColor', 'k', 'LineWidth', 1.2);
    text(labels.px(i), labels.py(i) + labels.len(i) / 2 + 0.4, className(labels.cls(i)), ...
        'HorizontalAlignment', 'center', 'FontSize', 8);
end
plot(0, 0, 'k^', 'MarkerFaceColor', 'k');
hold off
axis equal
xlim([-15 15])
ylim([0 cfg.maxRange])
grid on
xlabel('x (m), lateral')
ylabel('y (m), forward')
title(sprintf('Recorded frame %d: point cloud and labelled objects', frameNo))
exportgraphics(fig2, fullfile(outDir, 'real_point_cloud.png'), 'Resolution', 150);
fprintf('Saved the two figures to %s\n', outDir);
if height(pts) > 0
    realStatus = 'PASS';
else
    realStatus = 'FAIL';
end
fmcw.logResult('study_real_frame', realStatus, height(pts), 'points', sprintf([ ...
    'frame %d of 2019_04_30_mlms000, settings %s: %d points, %d labelled objects, ' ...
    'figures saved; the points are compared with Python by import_matlab_results.py'], ...
    frameNo, s.name, height(pts), height(labels)));

function name = className(code)
switch code
    case 0
        name = 'pedestrian';
    case 2
        name = 'car';
    case 3
        name = 'motorbike';
    case 5
        name = 'bus';
    case 7
        name = 'truck';
    case 80
        name = 'cyclist';
    otherwise
        name = sprintf('class %d', code);
end
end
