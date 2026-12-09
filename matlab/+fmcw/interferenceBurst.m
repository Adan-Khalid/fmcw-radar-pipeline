function [n0, samples] = interferenceBurst(rx, uStart, uEnd, slopeDiff, uCross, phase0, nSamples)
%INTERFERENCEBURST Samples left by one crossing of another radar's chirp, at unit amplitude.
%   [n0, samples] = fmcw.interferenceBurst(rx, uStart, uEnd, slopeDiff, uCross, phase0, nSamples)
%     rx         from fmcw.interferenceReceiver
%     uStart, uEnd  time span (s, from our first sample) where the other radar's ramp
%                exists and its beat is within the anti-alias band
%     slopeDiff  our slope minus theirs (Hz/s); the beat is slopeDiff * (u - uCross)
%     phase0     phase of the beat at u = uCross (rad)
%   n0 is the 0-based index of the first sample the filtered burst reaches (as in
%   Python), samples the complex values from there on. Both are empty if it reaches none.
%
%   The beat is made on a 128 MHz grid, passed through rx.h (an FFT convolution) and
%   every 32nd output sample is kept, as in burst() of src/fmcwpipe/interference.py.

n0 = [];
samples = [];
kA = ceil(uStart * rx.fsHigh);
kB = floor(uEnd * rx.fsHigh) + 1;
if kB <= kA
    return
end
u = (kA:kB - 1).' / rx.fsHigh;
du = u - uCross;
af = abs(slopeDiff * du);
g = 0.5 + 0.5 * cos(pi * min(max((af - rx.aaStart) / (rx.aaStop - rx.aaStart), 0), 1));
g(af < rx.aaStart) = 1;
g(af > rx.aaStop) = 0;
x = g .* exp(1i * (phase0 + pi * slopeDiff * du .^ 2));

nOut = numel(x) + rx.taps - 1;   % full convolution, done with FFTs
nFft = 2 ^ nextpow2(nOut);
y = ifft(fft(x, nFft) .* fft(rx.h, nFft));
y = y(1:nOut);                   % y(i) is the output at grid index kA + i - 1 - half

half = (rx.taps - 1) / 2;
ov = rx.oversample;
nFirst = max(0, ceil((kA - half) / ov));
nLast = min(nSamples - 1, floor((kB - 1 + half) / ov));
if nLast < nFirst
    return
end
n = (nFirst:nLast).';
samples = y(n * ov - kA + half + 1);
n0 = nFirst;
end
