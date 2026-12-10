%STUDY_REQUIREMENTS Radar limits from the chirp settings, and the link budget.
%   Prints the same limits as reports/limits/radar_limits.csv (Python) and compares
%   them when that file is present. Saves:
%     reports/matlab/radar_limits_matlab.csv
%     reports/matlab/link_budget_matlab.png
%   and prints PASS when every limit is within 1e-5 of the Python value (the Python CSV
%   keeps six significant digits).

cfg = fmcw.radarConfig();
s = fmcw.pipelineSettings();
root = fmcw.repoRoot();
outDir = fullfile(root, 'reports', 'matlab');
if ~isfolder(outDir)
    mkdir(outDir);
end

% ---- Limits table -------------------------------------------------------------
limits = {
    'ADC sampling time',                cfg.samplingTime * 1e6,                 'us'
    'Sampled bandwidth',                cfg.sampledBandwidth / 1e6,             'MHz'
    'Centre of sampled band',           cfg.centerFrequency / 1e9,              'GHz'
    'Wavelength',                       cfg.wavelength * 1e3,                   'mm'
    'Same-transmitter chirp interval',  cfg.chirpRepetition * 1e6,              'us'
    'Range resolution',                 cfg.rangeResolution,                    'm'
    'Range axis end (sampling limit)',  cfg.maxRange,                           'm'
    'Maximum range',                    cfg.usableRange,                        'm'
    'Speed resolution',                 cfg.speedResolution,                    'm/s'
    'Maximum unambiguous speed',        cfg.maxSpeed,                           'm/s'
    'Angle resolution at boresight',    cfg.angleResolutionDeg,                 'degrees'
    'Unambiguous field of view (half)', cfg.maxAngleDeg,                        'degrees'
    'Active chirp time per frame',      cfg.activeTime * 1e3,                   'ms'
    'Duty cycle',                       cfg.dutyCycle * 100,                    '%'
    'Raw data per frame',               cfg.frameBytes / 1e6,                   'MB'
    'Raw data rate',                    cfg.frameBytes / cfg.framePeriod / 1e6, 'MB/s'
    };
fprintf('%-36s %12s  %s\n', 'Quantity', 'Value', 'Unit');
for i = 1:size(limits, 1)
    fprintf('%-36s %12.5g  %s\n', limits{i, 1}, limits{i, 2}, limits{i, 3});
end
T = cell2table(limits, 'VariableNames', {'quantity', 'value', 'unit'});
writetable(T, fullfile(outDir, 'radar_limits_matlab.csv'));

% Compare with the Python numbers, if the reports folder was uploaded too.
pyFile = fullfile(root, 'reports', 'limits', 'radar_limits.csv');
if isfile(pyFile)
    P = readtable(pyFile, 'TextType', 'char');
    worst = 0;
    nCompared = 0;
    for i = 1:height(T)
        j = find(strcmp(P.quantity, T.quantity{i}), 1);
        if ~isempty(j)
            worst = max(worst, abs(T.value(i) - P.value(j)) / max(abs(P.value(j)), eps));
            nCompared = nCompared + 1;
        end
    end
    fprintf('Largest relative difference to the Python limits: %.2g (%d limits)\n', worst, ...
        nCompared);
    limitsStatus = passText(nCompared > 0 && worst < 1e-5);
    fprintf('MATLAB and Python limits cross-check: %s\n', limitsStatus);
    limitsReason = sprintf(['%d limits compared with reports/limits/radar_limits.csv, ' ...
        'largest relative difference %.2g (limit 1e-5)'], nCompared, worst);
else
    fprintf('(reports/limits/radar_limits.csv not found, Python comparison skipped)\n');
    worst = NaN;
    limitsStatus = 'SKIP';
    limitsReason = 'reports/limits/radar_limits.csv was not uploaded, nothing to compare with';
end

% ---- Link budget --------------------------------------------------------------
% Inputs, the same as configs/link_budget.yaml:
ptDbm = 12.0;        % AWR1843 data sheet SWRS222D, 7.7 RF Specification, "Output power 12 dBm"
nfDb = 15.0;         % same table: 15 dB for 77 to 81 GHz (the sampled band starts at 77.0 GHz)
gainDbi = 10.5;      % AWR1843BOOST user's guide SPRUIM4B, 2.7 Antenna: "peak gain is > 10.5 dBi"
t0K = 290;           % standard noise reference temperature
otherLossDb = 3.0;   % assumed: radome, feed lines, implementation; not published for this board
pd = 0.9;            % detection requirement for Albersheim's equation
pfaReq = 1e-4;
objects = {'pedestrian', -5; 'cyclist', 0; 'car', 10};   % assumed round RCS values, dBsm

winLossDb = processingLossDb(s.range_window, cfg.adcSamples) ...
    + processingLossDb(s.doppler_window, cfg.loops);
lossDb = winLossDb + otherLossDb;
need1 = albersheimDb(pd, pfaReq, 1);
need8 = albersheimDb(pd, pfaReq, cfg.nVirtual);
fprintf('\nWindow loss %.2f dB (%s / %s), other losses %.1f dB\n', winLossDb, ...
    s.range_window, s.doppler_window, otherLossDb);
fprintf('SNR needed per channel: %.2f dB (8 channels summed), %.2f dB (one channel)\n', ...
    need8, need1);
fprintf('%-12s %8s %16s %20s %22s\n', 'Object', 'RCS', 'SNR at 10 m', 'SNR at max range', ...
    'Range set by power');
for i = 1:size(objects, 1)
    rcs = objects{i, 2};
    snr10 = snrPerChannelDb(10, rcs, cfg, ptDbm, gainDbi, nfDb, t0K, lossDb);
    snrMax = snrPerChannelDb(cfg.maxRange, rcs, cfg, ptDbm, gainDbi, nfDb, t0K, lossDb);
    % SNR falls 40 dB per decade of range, so solve SNR(R) = need8 directly.
    rPower = 10 * 10^((snr10 - need8) / 40);
    fprintf('%-12s %5.0f dBsm %10.2f dB %16.2f dB %18.1f m\n', objects{i, 1}, rcs, snr10, ...
        snrMax, rPower);
end
fprintf('Range axis ends at %.2f m; the IF band passes echoes out to %.2f m\n', ...
    cfg.maxRange, cfg.usableRange);

fig = figure('Color', 'w', 'Position', [100 100 760 440]);
rPlot = linspace(1, 60, 600);
hold on
for i = 1:size(objects, 1)
    plot(rPlot, snrPerChannelDb(rPlot, objects{i, 2}, cfg, ptDbm, gainDbi, nfDb, t0K, lossDb), ...
        'LineWidth', 1.5, 'DisplayName', sprintf('%s (%+g dBsm)', objects{i, 1}, objects{i, 2}));
end
yline(need8, 'k--', sprintf('needed for Pd %.1f, Pfa %g', pd, pfaReq), 'HandleVisibility', 'off');
xline(cfg.usableRange, ':', sprintf('max range %.1f m', cfg.usableRange), 'HandleVisibility', 'off');
hold off
grid on
xlabel('Range (m)')
ylabel('SNR per channel after range and Doppler FFT (dB)')
title('Link budget: power is not what limits the range')
legend('Location', 'northeast')
exportgraphics(fig, fullfile(outDir, 'link_budget_matlab.png'), 'Resolution', 150);
fprintf('Saved %s\n', fullfile(outDir, 'link_budget_matlab.png'));
fmcw.logResult('study_requirements', limitsStatus, worst, 'relative', limitsReason);

% ---- Local functions ------------------------------------------------------------
function txt = passText(ok)
if ok
    txt = 'PASS';
else
    txt = 'FAIL';
end
end

function lossDb = processingLossDb(windowName, n)
% SNR lost to a window: 10 log10(N * sum(w^2) / sum(w)^2).
w = fmcw.windowFor(windowName, n);
lossDb = 10 * log10(n * sum(w.^2) / sum(w)^2);
end

function snrDb = albersheimDb(pd, pfa, n)
% Single-sample SNR needed for (pd, pfa) after non-coherent integration of n samples.
a = log(0.62 / pfa);
b = log(pd / (1 - pd));
snrDb = -5 * log10(n) + (6.2 + 4.54 / sqrt(n + 0.44)) * log10(a + 0.12 * a * b + 1.7 * b);
end

function snrDb = snrPerChannelDb(r, rcsDbsm, cfg, ptDbm, gainDbi, nfDb, t0K, lossDb)
% Radar equation for one virtual channel after the range and Doppler FFTs:
% SNR = Pt Gt Gr lambda^2 sigma T_int / ((4 pi)^3 R^4 k T0 F L), T_int = loops * T_s.
k = 1.380649e-23;
pt = 10^((ptDbm - 30) / 10);
g = 10^(gainDbi / 10);
sigma = 10^(rcsDbsm / 10);
f = 10^(nfDb / 10);
tInt = cfg.loops * cfg.samplingTime;
num = pt * g * g * cfg.wavelength^2 * sigma * tInt;
den = (4 * pi)^3 * r.^4 * k * t0K * f;
snrDb = 10 * log10(num ./ den) - lossDb;
end
