function x = rangeFft(frame, windowName, nfft)
%RANGEFFT FFT over the samples of each chirp (dimension 1), scaled so a tone keeps its amplitude.
%   x = fmcw.rangeFft(frame, windowName, nfft)
%     frame       [samples loops rx tx] complex
%     windowName  see fmcw.windowFor (default 'hann')
%     nfft        FFT size (default: number of samples; larger means zero padding)
%   x is [nfft loops rx tx]. With complex samples every bin is a positive range:
%   bin b (1-based) is at (b - 1) * c * fs / (2 * S * nfft), see fmcw.rangeAxis.

if nargin < 2 || isempty(windowName)
    windowName = 'hann';
end
if nargin < 3 || isempty(nfft)
    nfft = size(frame, 1);
end
w = fmcw.windowFor(windowName, size(frame, 1));   % column: runs along dimension 1
x = fft(frame .* single(w), nfft, 1) / sum(w);
end
