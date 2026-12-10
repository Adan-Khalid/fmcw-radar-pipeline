function w = windowFor(name, n)
%WINDOWFOR Periodic window of length n as a column vector, in base MATLAB.
%   w = fmcw.windowFor(name, n) with name one of
%     'rect' (no window), 'hann', 'hamming', 'blackman',
%     'chebyshev60' (Dolph-Chebyshev, 60 dB sidelobes),
%     'taylor35' (Taylor, 4 nearly equal sidelobes at -35 dB).
%   Periodic (DFT-even) windows are used, as in the Python get_window(sym=False): a
%   symmetric window of length n+1 with the last sample dropped. Only the shape
%   matters, because every FFT divides by sum(w).
%   Written from the formulas, so no toolbox is needed. They give the same values as
%   hann, hamming, blackman, chebwin and taylorwin (Signal Processing Toolbox) and as
%   scipy.signal.windows; tests/TestFmcwChain.m checks them against SciPy values.

k = (0:n - 1)';
switch lower(name)
    case {'rect', 'none', 'boxcar'}
        w = ones(n, 1);
    case 'hann'
        w = 0.5 - 0.5 * cos(2 * pi * k / n);
    case 'hamming'
        w = 0.54 - 0.46 * cos(2 * pi * k / n);
    case 'blackman'
        w = 0.42 - 0.5 * cos(2 * pi * k / n) + 0.08 * cos(4 * pi * k / n);
    case 'chebyshev60'
        w = chebyshevSymmetric(n + 1, 60);
        w = w(1:n);
    case 'taylor35'
        w = taylorSymmetric(n + 1, 4, 35);
        w = w(1:n);
    otherwise
        error('fmcw:window', 'Unknown window ''%s''.', name);
end
w = double(w(:));
end

function w = chebyshevSymmetric(m, attenuationDb)
% Dolph-Chebyshev window of length m: the Chebyshev polynomial of order m - 1 sampled
% in frequency, then an inverse DFT (the same steps as scipy.signal.windows.chebwin).
order = m - 1;
beta = cosh(acosh(10^(attenuationDb / 20)) / order);
x = beta * cos(pi * (0:m - 1)' / m);
p = zeros(m, 1);
big = x > 1;
small = x < -1;
mid = ~big & ~small;
p(big) = cosh(order * acosh(x(big)));
p(small) = (2 * mod(m, 2) - 1) * cosh(order * acosh(-x(small)));
p(mid) = cos(order * acos(x(mid)));
if mod(m, 2) == 1
    w = real(fft(p));
    half = (m + 1) / 2;
    w = w(1:half);
    w = [w(half:-1:2); w];
else
    p = p .* exp(1i * pi / m * (0:m - 1)');
    w = real(fft(p));
    half = m / 2 + 1;
    w = [w(half:-1:2); w(2:half)];
end
w = w / max(w);
end

function w = taylorSymmetric(m, nbar, sidelobeDb)
% Taylor window of length m with nbar nearly constant sidelobes at -sidelobeDb dB
% (Carrara, Goodman and Majewski 1995; the same as scipy.signal.windows.taylor).
b = 10^(sidelobeDb / 20);
a = acosh(b) / pi;
s2 = nbar^2 / (a^2 + (nbar - 0.5)^2);
ma = (1:nbar - 1)';
fm = zeros(nbar - 1, 1);
for i = 1:nbar - 1
    mi = ma(i);
    numer = (-1)^(i + 1) * prod(1 - mi^2 / s2 ./ (a^2 + (ma - 0.5).^2));
    others = ma([1:i - 1, i + 1:end]);
    denom = 2 * prod(1 - mi^2 ./ others.^2);
    fm(i) = numer / denom;
end
nIdx = (0:m - 1);
w = 1 + 2 * (fm' * cos(2 * pi * ma * (nIdx - m / 2 + 0.5) / m));
w = w(:) / (1 + 2 * (fm' * cos(2 * pi * ma * ((m - 1) / 2 - m / 2 + 0.5) / m)));
end
