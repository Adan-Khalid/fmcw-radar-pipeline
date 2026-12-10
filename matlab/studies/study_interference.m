%STUDY_INTERFERENCE Does the MATLAB interference code give the same answer as Python?
%   Loads data/export/interference_crosscheck.mat (written by
%   scripts/export_interference_for_matlab.py: one recorded frame, the interferers and
%   crossing phases drawn in Python, and every Python result), recomputes each step in
%   MATLAB and prints PASS or FAIL for:
%     1. crossings: the same list (count, and times within 1 ps)
%     2. unit interference cube: largest difference below 1e-6 of the strongest sample
%     3. interfered frame and true mask: frame within 1e-5 of the strongest sample, masks equal
%     4. detector masks (chip-style and residual): at most 0.1 % of samples differ
%        (thresholds on single against double precision can flip a borderline sample)
%     5. repairs with the true mask (zero, taper, linear, AR): within 1e-4 of the
%        strongest sample
%   For information only (Signal Processing Toolbox): fmcw.burgAr against arburg on one
%   gap's context, and fmcw.mitigateAR against fillgaps on one chirp.
%   Writes reports/matlab/interference_crosscheck.csv and interference_chirp_matlab.png.

root = fmcw.repoRoot();
file = fullfile(root, 'data', 'export', 'interference_crosscheck.mat');
assert(isfile(file), 'fmcw:data', ['%s is missing: upload the zip made by ' ...
    'scripts/make_matlab_bundle.py'], file);
D = load(file);
cfg = fmcw.radarConfig();
rx = fmcw.interferenceReceiver(cfg);
fprintf('Frame %d of %s, INR %.0f dB\n', D.frame_number, strtrim(char(D.sequence)), D.inr_db);

I = D.interferers;
its = struct('slope', num2cell(I.slope(:)), 'ramp', num2cell(I.ramp(:)), ...
    'period', num2cell(I.period(:)), 'startTime', num2cell(I.startTime(:)), ...
    'startOffset', num2cell(I.startOffset(:)), 'azimuthDeg', num2cell(I.azimuthDeg(:)));
names = {};
values = [];
ok = [];

% 1. crossings
C = fmcw.interferenceCrossings(cfg, rx, its);
pyC = D.crossings;
sameCount = size(C, 1) == size(pyC, 1);
if sameCount
    dT = max(abs([C(:, 3:4) - pyC(:, 3:4), C(:, 6) - pyC(:, 6)]), [], 'all');
    sameRows = isequal(C(:, 1:2), pyC(:, 1:2));
else
    dT = inf;
    sameRows = false;
end
[names, values, ok] = record(names, values, ok, 'crossings, largest time difference (s)', ...
    dT, sameCount && sameRows && dT < 1e-12);

% 2. unit interference with Python's phases
U = fmcw.unitInterference(cfg, rx, its, D.phases);
dU = max(abs(U(:) - D.unit(:))) / max(abs(D.unit(:)));
[names, values, ok] = record(names, values, ok, 'unit interference, relative difference', ...
    dU, dU < 1e-6);

% 3. injection
[frame, mask] = fmcw.injectInterference(D.adcData, D.unit, D.inr_db, D.noise_power);
scale = max(abs(double(D.interfered(:))));
dF = max(abs(double(frame(:)) - double(D.interfered(:)))) / scale;
[names, values, ok] = record(names, values, ok, 'interfered frame, relative difference', ...
    dF, dF < 1e-5 && isequal(mask, logical(D.true_mask)));

% 4. detectors, on Python's interfered frame
det = D.detectors;
mChip = fmcw.detectBursts(D.interfered, 'chip', det.chip_k, det.chip_widen);
mRes = fmcw.detectBursts(D.interfered, 'residual', det.residual_k, det.residual_widen, ...
    det.residual_target_factor);
diffChip = mean(mChip(:) ~= logical(D.chip_mask(:)));
diffRes = mean(mRes(:) ~= logical(D.residual_mask(:)));
[names, values, ok] = record(names, values, ok, 'chip-style mask, share of samples that differ', ...
    diffChip, diffChip <= 1e-3);
[names, values, ok] = record(names, values, ok, 'residual mask, share of samples that differ', ...
    diffRes, diffRes <= 1e-3);

% 5. repairs with the true mask
truth = logical(D.true_mask);
repairs = {
    'zero', fmcw.mitigateZero(D.interfered, truth), D.repaired_zero
    'taper', fmcw.mitigateTaper(D.interfered, truth, D.taper_length), D.repaired_taper
    'linear', fmcw.mitigateLinear(D.interfered, truth), D.repaired_linear
    'AR', fmcw.mitigateAR(D.interfered, truth, D.ar_order, D.ar_context), D.repaired_ar
    };
for i = 1:size(repairs, 1)
    mine = double(repairs{i, 2});
    theirs = double(repairs{i, 3});
    d = max(abs(mine(:) - theirs(:))) / scale;
    [names, values, ok] = record(names, values, ok, ...
        sprintf('%s repair, relative difference', repairs{i, 1}), d, d < 1e-4);
end

% Toolbox comparisons (information only)
hit = squeeze(any(truth(:, :, 1, :), 1));
[loop, tx] = find(hit, 1);
chirp = double(D.interfered(:, loop, 1, tx));
bad = truth(:, loop, 1, tx);
a0 = find(bad, 1);
left = chirp(max(1, a0 - D.ar_context):a0 - 1);
try
    if numel(left) > 2 * D.ar_order && exist('arburg', 'file') == 2
        aMine = fmcw.burgAr(left, D.ar_order);
        aToolbox = arburg(left, D.ar_order);
        fprintf('burgAr against arburg (%d samples, order %d): largest difference %.2g\n', ...
            numel(left), D.ar_order, max(abs(aMine(:) - aToolbox(:))));
    else
        fprintf('arburg comparison skipped: no toolbox or context too short\n');
    end
catch err
    fprintf('arburg comparison skipped: %s\n', err.message);
end
try
    if exist('fillgaps', 'file') == 2
        withGaps = chirp;
        withGaps(bad) = NaN;
        tb = fillgaps(withGaps, D.ar_context, D.ar_order);
        mineChirp = double(repairs{4, 2}(:, loop, 1, tx));
        fprintf(['mitigateAR against fillgaps on one chirp: largest difference %.2g of ' ...
            'the strongest sample (different blending, so not expected to be zero)\n'], ...
            max(abs(tb(bad) - mineChirp(bad))) / max(abs(chirp)));
    else
        fprintf('fillgaps comparison skipped: no toolbox\n');
    end
catch err
    fprintf('fillgaps comparison skipped: %s\n', err.message);
end

outDir = fullfile(root, 'reports', 'matlab');
if ~exist(outDir, 'dir')
    mkdir(outDir);
end
T = table(string(names(:)), values(:), logical(ok(:)), 'VariableNames', {'check', 'value', 'pass'});
writetable(T, fullfile(outDir, 'interference_crosscheck.csv'));
disp(T);

fig = figure('Visible', 'off', 'Position', [100 100 900 320]);
n = 0:cfg.adcSamples - 1;
plot(n, abs(double(D.adcData(:, loop, 1, tx))), 'k', 'DisplayName', 'clean'); hold on
plot(n, abs(chirp), 'Color', [0.85 0.33 0.1], 'DisplayName', 'interfered');
plot(n, abs(double(repairs{4, 2}(:, loop, 1, tx))), '--', 'Color', [0 0.45 0.74], ...
    'DisplayName', 'AR repair');
xlabel('Sample'); ylabel('|x| (ADC counts)'); legend('Location', 'best'); grid on
title('One chirp, receiver 1 (MATLAB)');
exportgraphics(fig, fullfile(outDir, 'interference_chirp_matlab.png'), 'Resolution', 150);
close(fig);

if all(ok)
    status = 'PASS';
    detail = 'every step within its limit';
else
    status = 'FAIL';
    detail = ['differ: ' strjoin(names(~logical(ok)), '; ')];
end
fprintf('MATLAB and Python interference cross-check: %s\n', status);
fmcw.logResult('study_interference', status, sum(ok), sprintf('of %d steps', numel(ok)), ...
    sprintf('frame %d, INR %.0f dB, %d of %d steps agree with Python; %s', ...
    double(D.frame_number), double(D.inr_db), sum(ok), numel(ok), detail));

function [names, values, ok] = record(names, values, ok, name, value, pass)
names{end + 1} = name;
values(end + 1) = value;
ok(end + 1) = pass;
if pass
    word = 'PASS';
else
    word = 'FAIL';
end
fprintf('%-50s %10.3g  %s\n', name, value, word);
end
