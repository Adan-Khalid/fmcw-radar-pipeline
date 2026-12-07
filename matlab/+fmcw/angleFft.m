function spec = angleFft(xv, nfft, windowName)
%ANGLEFFT Zero-padded FFT across the virtual array, zero angle at the centre bin.
%   spec = fmcw.angleFft(xv, nfft, windowName)
%     xv          [nDetections x nVirtual], one row of 8 antenna values per detection
%     nfft        FFT size (default 64)
%     windowName  window across the antennas (default 'rect')
%   spec is [nDetections x nfft]. Bin a (1-based) is at azimuth
%   asind((a - 1 - floor(nfft/2)) / nfft / d), see fmcw.angleAxisDeg.

if nargin < 2 || isempty(nfft)
    nfft = 64;
end
if nargin < 3 || isempty(windowName)
    windowName = 'rect';
end
w = fmcw.windowFor(windowName, size(xv, 2));
spec = fft(xv .* single(w.'), nfft, 2);
spec = fftshift(spec, 2) / sum(w);
end
