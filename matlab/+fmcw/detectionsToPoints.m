function pts = detectionsToPoints(rdv, power, noise, mask, cfg, angleNfft, angleWindow, ...
    tdmCorrection, interpolate, frameNo, couplingCorrection, tx2PhaseOffset)
%DETECTIONSTOPOINTS Turn CFAR detections into points with range, speed, azimuth and position.
%   pts = fmcw.detectionsToPoints(rdv, power, noise, mask, cfg, angleNfft, angleWindow, ...
%                                 tdmCorrection, interpolate, frameNo, couplingCorrection, ...
%                                 tx2PhaseOffset)
%     rdv     [range doppler k] range-Doppler cube on the virtual array (Doppler shifted)
%     power, noise, mask   [range doppler] power map, noise level and detections
%   pts is a table with one row per detection:
%     frame, rangeM, azimuthDeg, speedMps, xM, yM, snrDb, rangeBin, dopplerBin
%   rangeBin and dopplerBin are MATLAB (1-based) indices: Python range_bin = rangeBin - 1.
%   Rows are sorted by range bin, then Doppler bin, the same order as the Python code.
%
%   For each detection: a parabola through the neighbouring cells (in dB) refines range
%   and speed (range edges are not refined; Doppler wraps around), the 8 antenna values
%   go through the zero-padded angle FFT (after the TDM correction if asked), and a
%   parabola refines the angle peak. couplingCorrection removes the range shift
%   speed * fc / S caused by the target's own Doppler frequency. tx2PhaseOffset (rad,
%   optional) removes a fixed phase of the TX2 half of the array (channel calibration).

names = {'frame', 'rangeM', 'azimuthDeg', 'speedMps', 'xM', 'yM', 'snrDb', 'rangeBin', 'dopplerBin'};
[nR, nD, nV] = size(rdv);
[ri, di] = find(mask);
[~, order] = sortrows([ri, di]);
ri = ri(order);
di = di(order);
nDet = numel(ri);
if nDet == 0
    pts = table('Size', [0 numel(names)], 'VariableTypes', repmat({'double'}, 1, numel(names)), ...
        'VariableNames', names);
    return
end

logp = 10 * log10(double(power) + 1e-12);
lin = sub2ind([nR nD], ri, di);
if interpolate
    up = sub2ind([nR nD], max(ri - 1, 1), di);
    down = sub2ind([nR nD], min(ri + 1, nR), di);
    dr = fmcw.parabolicOffset(logp(up), logp(lin), logp(down));
    dr(ri == 1 | ri == nR) = 0;
    left = sub2ind([nR nD], ri, mod(di - 2, nD) + 1);     % Doppler neighbours wrap around
    right = sub2ind([nR nD], ri, mod(di, nD) + 1);
    dd = fmcw.parabolicOffset(logp(left), logp(lin), logp(right));
else
    dr = zeros(nDet, 1);
    dd = zeros(nDet, 1);
end

rangeBinM = cfg.c * cfg.sampleRate / (2 * cfg.slope * nR);
rangeM = (ri - 1 + dr) * rangeBinM;
cycles = (di - 1 + dd - floor(nD / 2)) / nD;               % phase step per loop, in cycles
speed = cycles * cfg.wavelength / (2 * cfg.chirpRepetition);
if couplingCorrection
    rangeM = rangeM - speed * cfg.centerFrequency / cfg.slope;
end

cube = reshape(rdv, nR * nD, nV);
vec = cube(lin, :);                                         % nDet x 8 antenna values
if tdmCorrection
    vec = vec .* fmcw.tdmPhasor(cycles, cfg.nTx, cfg.nRx);
end
if nargin >= 12 && ~isempty(tx2PhaseOffset) && tx2PhaseOffset ~= 0
    vec(:, cfg.nRx + 1:end) = vec(:, cfg.nRx + 1:end) * exp(-1j * tx2PhaseOffset);
end
spec = 10 * log10(abs(fmcw.angleFft(vec, angleNfft, angleWindow)).^2 + 1e-12);
[~, ai] = max(spec, [], 2);
if interpolate
    rows = (1:nDet)';
    sl = spec(sub2ind(size(spec), rows, mod(ai - 2, angleNfft) + 1));
    sc = spec(sub2ind(size(spec), rows, ai));
    sr = spec(sub2ind(size(spec), rows, mod(ai, angleNfft) + 1));
    da = fmcw.parabolicOffset(double(sl), double(sc), double(sr));
else
    da = zeros(nDet, 1);
end
az = fmcw.binToAzimuthDeg(ai - 1 + da, angleNfft, cfg.rxSpacing);

snr = 10 * log10(double(power(lin)) ./ max(double(noise(lin)), 1e-12));
pts = table(repmat(frameNo, nDet, 1), rangeM, az, speed, rangeM .* sind(az), ...
    rangeM .* cosd(az), snr, ri, di, 'VariableNames', names);
end
