function x = dopplerFft(rangeCube, windowName, nfft)
%DOPPLERFFT FFT over chirp loops (dimension 2), with zero speed moved to the centre bin.
%   x = fmcw.dopplerFft(rangeCube, windowName, nfft)
%     rangeCube   [range loops rx tx] output of fmcw.rangeFft
%     windowName  see fmcw.windowFor (default 'hann')
%     nfft        FFT size (default: number of loops)
%   x is [range nfft rx tx]. After fftshift, bin d (1-based) has a phase step of
%   (d - 1 - floor(nfft/2)) / nfft cycles per loop, see fmcw.speedAxis.

if nargin < 2 || isempty(windowName)
    windowName = 'hann';
end
if nargin < 3 || isempty(nfft)
    nfft = size(rangeCube, 2);
end
w = fmcw.windowFor(windowName, size(rangeCube, 2));
x = fft(rangeCube .* single(reshape(w, 1, [])), nfft, 2);   % window runs along dimension 2
x = fftshift(x, 2) / sum(w);
end
