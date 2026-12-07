function r = rangeAxis(cfg, nfft)
%RANGEAXIS Range in metres of each range bin, as a column (range is dimension 1).
%   r = fmcw.rangeAxis(cfg, nfft), nfft defaults to cfg.adcSamples.
%   Bin b (1-based) holds beat frequency (b - 1) * fs / nfft, which is range
%   (b - 1) * fs / nfft * c / (2 * S).

if nargin < 2 || isempty(nfft)
    nfft = cfg.adcSamples;
end
beat = (0:nfft - 1)' * cfg.sampleRate / nfft;
r = beat * cfg.c / (2 * cfg.slope);
end
