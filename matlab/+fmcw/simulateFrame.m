function frame = simulateFrame(cfg, targets, noiseStd, seed, tdmMotion)
%SIMULATEFRAME Raw ADC frame with known point targets, size [samples loops rx tx].
%   frame = fmcw.simulateFrame(cfg, targets) with targets a struct array with fields
%     rangeM, speedMps, azimuthDeg, snrDb   (snrDb: per raw sample, per channel)
%   frame = fmcw.simulateFrame(cfg, targets, noiseStd, seed, tdmMotion)
%     noiseStd   complex noise standard deviation per sample (default 1; 0 = no noise,
%                then the target amplitude is relative to unit noise)
%     seed       random seed for the noise (default 0)
%     tdmMotion  true (default): TX2 fires 60 us after TX1, so a moving target has
%                moved a little more by then, as on real TDM-MIMO hardware
%
%   Signal model (same as src/fmcwpipe/simulate.py):
%     s = a * exp(j * (2*pi*fb*tFast + k0*R + 2*pi*d*k*sin(theta)))
%   with R = R0 + v * (tChirp + tFast), fb = 2*S*R/c, k0 = 4*pi*f0/c, and
%   k = tx*nRx + rx the virtual antenna index (0 to 7). Positive speed is moving away,
%   positive azimuth is towards +x. Returns single precision complex.

if nargin < 3 || isempty(noiseStd)
    noiseStd = 1;
end
if nargin < 4 || isempty(seed)
    seed = 0;
end
if nargin < 5 || isempty(tdmMotion)
    tdmMotion = true;
end

ns = cfg.adcSamples;
nl = cfg.loops;
nrx = cfg.nRx;
ntx = cfg.nTx;

% Index grids along each dimension; implicit expansion builds the full 4-D arrays.
n = (0:ns - 1)';                          % fast-time sample, ns x 1
tFast = n / cfg.sampleRate;               % time inside the chirp
loop = reshape(0:nl - 1, 1, nl);          % chirp loop, 1 x nl
rx = reshape(0:nrx - 1, 1, 1, nrx);       % receiver, 1 x 1 x nrx
tx = reshape(0:ntx - 1, 1, 1, 1, ntx);    % transmitter, 1 x 1 x 1 x ntx
slot = loop * ntx + tx * double(tdmMotion);   % chirp slot in time order
tChirp = slot * cfg.chirpDuration;        % start time of each chirp
k = tx * nrx + rx;                        % virtual antenna index

k0 = 4 * pi * cfg.startFrequency / cfg.c; % carrier phase per metre of range
if noiseStd > 0
    ref = noiseStd;
else
    ref = 1;
end

frame = zeros(ns, nl, nrx, ntx);
for t = 1:numel(targets)
    tg = targets(t);
    amp = ref * 10^(tg.snrDb / 20);
    r = tg.rangeM + tg.speedMps * (tChirp + tFast);   % moves during and between chirps
    fb = 2 * cfg.slope * r / cfg.c;
    phase = 2 * pi * fb .* tFast + k0 * r ...
        + 2 * pi * cfg.rxSpacing * k * sind(tg.azimuthDeg);
    frame = frame + amp * exp(1j * phase);
end

if noiseStd > 0
    stream = RandStream('mt19937ar', 'Seed', seed);
    noise = randn(stream, size(frame)) + 1j * randn(stream, size(frame));
    frame = frame + noise * (noiseStd / sqrt(2));
end
frame = single(frame);
end
