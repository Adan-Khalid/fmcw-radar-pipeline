function v = speedAxis(cfg, nfft)
%SPEEDAXIS Radial speed in m/s of each (shifted) Doppler bin, as a row (Doppler is dimension 2).
%   v = fmcw.speedAxis(cfg, nfft), nfft defaults to cfg.loops. Positive means moving away.
%   Bin d (1-based) has a phase step of f = (d - 1 - floor(nfft/2)) / nfft cycles per
%   loop, and speed = f * wavelength / (2 * chirpRepetition).

if nargin < 2 || isempty(nfft)
    nfft = cfg.loops;
end
cycles = ((0:nfft - 1) - floor(nfft / 2)) / nfft;
v = cycles * cfg.wavelength / (2 * cfg.chirpRepetition);
end
