%STUDY_CROSSCHECK_PYTHON Does the MATLAB chain give the same answer as the Python package?
%   Loads data/export/matlab_crosscheck.mat (written by scripts/export_for_matlab.py:
%   one recorded frame, the settings used, and the Python power map and points), runs
%   fmcw.processFrame on the same frame with the same settings, and prints:
%     - the largest power-map difference, relative to the strongest cell
%     - the number of points in each, and points found by only one of them
%     - the largest range, speed and angle difference of the points found by both
%   PASS needs a relative power difference below 1e-4, the same points, and point
%   differences below 1e-3 m, 1e-3 m/s and 0.05 degrees. The numbers are saved to
%   reports/matlab/crosscheck_python.csv.

root = fmcw.repoRoot();
file = fullfile(root, 'data', 'export', 'matlab_crosscheck.mat');
assert(isfile(file), 'fmcw:data', ['%s is missing: upload the zip made by ' ...
    'scripts/make_matlab_bundle.py'], file);
D = load(file);
cfg = fmcw.radarConfig();
s = cleanSettings(D.settings);
frameNo = double(D.frame_number);
fprintf('Frame %d of %s, settings %s\n', frameNo, strtrim(char(D.sequence)), s.name);

[pts, power] = fmcw.processFrame(single(D.adcData), cfg, s, frameNo);

pyPower = double(D.python_power);
relPower = max(abs(double(power(:)) - pyPower(:))) / max(pyPower(:));
fprintf('Power map: largest difference %.2g of the strongest cell\n', relPower);

py = D.python_points;
pyKey = [double(py.range_bin(:)) + 1, double(py.doppler_bin(:)) + 1];   % Python bins count from 0
myKey = [pts.rangeBin, pts.dopplerBin];
[inBoth, loc] = ismember(myKey, pyKey, 'rows');
onlyMatlab = sum(~inBoth);
onlyPython = size(pyKey, 1) - sum(inBoth);
fprintf('Points: MATLAB %d, Python %d, only in MATLAB %d, only in Python %d\n', ...
    height(pts), size(pyKey, 1), onlyMatlab, onlyPython);

if any(inBoth)
    dR = max(abs(pts.rangeM(inBoth) - double(py.range_m(loc(inBoth)))));
    dV = max(abs(pts.speedMps(inBoth) - double(py.speed_mps(loc(inBoth)))));
    dA = max(abs(pts.azimuthDeg(inBoth) - double(py.azimuth_deg(loc(inBoth)))));
else
    dR = inf;
    dV = inf;
    dA = inf;
end
fprintf('Largest point differences: range %.2g m, speed %.2g m/s, angle %.2g deg\n', dR, dV, dA);

ok = relPower < 1e-4 && onlyMatlab == 0 && onlyPython == 0 && dR < 1e-3 && dV < 1e-3 && dA < 0.05;
outDir = fullfile(root, 'reports', 'matlab');
if ~isfolder(outDir)
    mkdir(outDir);
end
T = table(relPower, height(pts), size(pyKey, 1), onlyMatlab, onlyPython, dR, dV, dA, ok, ...
    'VariableNames', {'power_rel_diff', 'points_matlab', 'points_python', 'only_matlab', ...
    'only_python', 'range_diff_m', 'speed_diff_mps', 'angle_diff_deg', 'pass'});
writetable(T, fullfile(outDir, 'crosscheck_python.csv'));
if ok
    status = 'PASS';
else
    status = 'FAIL';
end
fprintf('MATLAB and Python cross-check: %s\n', status);
fmcw.logResult('study_crosscheck_python', status, relPower, 'relative', sprintf([ ...
    'power map difference %.2g of the strongest cell; points MATLAB %d, Python %d, ' ...
    'only MATLAB %d, only Python %d; largest differences %.2g m, %.2g m/s, %.2g deg'], ...
    relPower, height(pts), size(pyKey, 1), onlyMatlab, onlyPython, dR, dV, dA));

function s = cleanSettings(raw)
% The .mat file stores text as char arrays and true/false as numbers; turn them back.
s = fmcw.defaultSettings('baseline');
names = fieldnames(s);
for i = 1:numel(names)
    key = names{i};
    if ~isfield(raw, key)
        continue
    end
    value = raw.(key);
    if ischar(value) || isstring(value)
        s.(key) = strtrim(char(value));
    elseif islogical(s.(key))
        s.(key) = logical(value);
    else
        s.(key) = double(value(:)');
    end
end
end
