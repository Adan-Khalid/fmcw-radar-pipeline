function w = windowFor(name, n)
%WINDOWFOR Periodic window of length n as a column vector.
%   w = fmcw.windowFor(name, n) with name one of
%     'rect' (no window), 'hann', 'hamming', 'blackman',
%     'chebyshev60' (Dolph-Chebyshev, 60 dB sidelobes),
%     'taylor35' (Taylor, 4 nearly equal sidelobes at -35 dB).
%   Periodic (DFT-even) windows are used, as in the Python get_window(sym=False): a
%   symmetric window of length n+1 with the last sample dropped. Only the shape
%   matters, because every FFT divides by sum(w).
%   Uses hann, hamming, blackman, chebwin and taylorwin (Signal Processing Toolbox).

switch lower(name)
    case {'rect', 'none', 'boxcar'}
        w = ones(n, 1);
    case 'hann'
        w = hann(n, 'periodic');
    case 'hamming'
        w = hamming(n, 'periodic');
    case 'blackman'
        w = blackman(n, 'periodic');
    case 'chebyshev60'
        w = chebwin(n + 1, 60);
        w = w(1:n);
    case 'taylor35'
        w = taylorwin(n + 1, 4, -35);
        w = w(1:n);
    otherwise
        error('fmcw:window', 'Unknown window ''%s''.', name);
end
w = double(w(:));
end
