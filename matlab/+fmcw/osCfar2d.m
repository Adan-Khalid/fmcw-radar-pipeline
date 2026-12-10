function [mask, threshold, noise] = osCfar2d(power, guard, train, pfa, nChannels, rankFraction, candidates)
%OSCFAR2D Ordered-statistic CFAR: the noise level is the rank-th smallest training cell.
%   [mask, threshold, noise] = fmcw.osCfar2d(power, guard, train, pfa, nChannels, ...
%                                            rankFraction, candidates)
%     power, guard, train, pfa, nChannels   as in fmcw.caCfar2d
%     rankFraction  rank of the order statistic as a fraction of N (default 0.75)
%     candidates    optional logical [range doppler] map. The order statistic (a sort
%                   per cell, the slow part) is computed only there; other cells get an
%                   infinite threshold and a NaN noise level. Passing fmcw.localMaxima
%                   gives exactly the same points after peak grouping.
%   noise is the order statistic scaled to the mean level of Gamma(K) noise (for SNR).
%   One strong neighbour sits at the top of the sorted list and barely moves the
%   rank-th value, which is why OS-CFAR does not hide a weak target next to a strong one.

if nargin < 6 || isempty(rankFraction)
    rankFraction = 0.75;
end
if nargin < 7
    candidates = [];
end

a = guard(1) + train(1);
b = guard(2) + train(2);
[nR, nD] = size(power);
padded = single(power(fmcw.padIndex(nR, a, 'mirror'), fmcw.padIndex(nD, b, 'wrap')));

ring = true(2 * a + 1, 2 * b + 1);                 % training cells of one window
ring(a - guard(1) + 1:a + guard(1) + 1, b - guard(2) + 1:b + guard(2) + 1) = false;
n = nnz(ring);
kRank = max(1, min(n, round(rankFraction * n)));
alpha = fmcw.osAlpha(n, kRank, pfa, nChannels);
% Beta mean = kRank / (n + 1); gammaincinv(p, K) is the Gamma(K) inverse (gaminv) in base MATLAB
toMean = nChannels / gammaincinv(kRank / (n + 1), nChannels);

if isempty(candidates)
    candidates = true(nR, nD);
end
threshold = inf(nR, nD, 'single');
noise = nan(nR, nD, 'single');
[ri, di] = find(candidates);
for m = 1:numel(ri)
    % Cell (i, j) sits at (i + a, j + b) in the padded map, so its window starts at (i, j).
    win = padded(ri(m):ri(m) + 2 * a, di(m):di(m) + 2 * b);
    vals = sort(win(ring));
    threshold(ri(m), di(m)) = alpha * vals(kRank);
    noise(ri(m), di(m)) = vals(kRank) * toMean;
end
mask = single(power) > threshold;
end
