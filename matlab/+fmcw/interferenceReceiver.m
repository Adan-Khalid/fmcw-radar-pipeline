function rx = interferenceReceiver(cfg, taps)
%INTERFERENCERECEIVER Receive band and the settings used to make interference bursts.
%   rx = fmcw.interferenceReceiver(cfg) uses the values of configs/interference.yaml:
%     band 175 kHz to 0.9 x fs, positive frequencies only (docs/DECISIONS.md D14);
%     bursts made at 32 x fs = 128 MHz through a band-pass filter of 1537 taps
%     (Kaiser window, beta 8), then every 32nd sample kept (D13);
%     an anti-alias edge from 30 to 40 MHz and 12 us of beat simulated on each side
%     of the sampling window.
%   rx = fmcw.interferenceReceiver(cfg, taps) uses another (odd) filter length.
%
%   rx.h is the complex filter, designed as band_filter in src/fmcwpipe/interference.py:
%   a windowed-sinc low-pass of half the band's width, scaled to unit gain at 0 Hz,
%   then shifted up to the band's centre. Only base MATLAB functions are used.

if nargin < 2 || isempty(taps)
    taps = 1537;
end
if mod(taps, 2) == 0
    error('fmcw:interferenceReceiver', 'the filter length must be odd');
end
rx = struct();
rx.fs = cfg.sampleRate;
rx.oversample = 32;
rx.fsHigh = rx.fs * rx.oversample;
rx.fLo = 175e3;
rx.fHi = cfg.ifBandFraction * cfg.sampleRate;
rx.taps = taps;
rx.beta = 8.0;
rx.aaStart = 30e6;
rx.aaStop = 40e6;
rx.padS = 12e-6;

halfWidth = 0.5 * (rx.fHi - rx.fLo);
centre = 0.5 * (rx.fHi + rx.fLo);
n = (0:taps - 1).' - (taps - 1) / 2;
x = 2 * halfWidth / rx.fsHigh * n;
s = ones(size(x));
nz = x ~= 0;
s(nz) = sin(pi * x(nz)) ./ (pi * x(nz));
proto = 2 * halfWidth / rx.fsHigh * s;
w = besseli(0, rx.beta * sqrt(1 - (2 * (0:taps - 1).' / (taps - 1) - 1) .^ 2)) / besseli(0, rx.beta);
proto = proto .* w;
proto = proto / sum(proto);
rx.h = proto .* exp(2i * pi * centre * n / rx.fsHigh);
end
