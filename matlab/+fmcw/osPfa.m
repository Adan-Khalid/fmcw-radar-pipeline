function pfa = osPfa(alpha, nTrain, kRank, nChannels)
%OSPFA False-alarm probability of OS-CFAR with threshold alpha * (rank-th smallest cell).
%   pfa = fmcw.osPfa(alpha, nTrain, kRank, nChannels)
%   The rank-th smallest of N uniform values U follows Beta(rank, N - rank + 1). The
%   training value is y = F^-1(U), with F the Gamma(K) distribution, and a noise-only
%   cell under test exceeds alpha * y with probability Q(K, alpha * y). So
%     Pfa = integral over u in (0, 1) of beta_pdf(u) * Q(K, alpha * F^-1(u)).
%   Base MATLAB only: the Beta density is written out with betaln, and the inverse of
%   the Gamma(K) distribution is gammaincinv(u, K) (gaminv in the Statistics Toolbox).

a = kRank;
b = nTrain - kRank + 1;
f = @(u) betaDensity(u, a, b) .* gammainc(alpha .* gammaincinv(u, nChannels), ...
    nChannels, 'upper');
if a + b > 2
    uPeak = (a - 1) / (a + b - 2);   % where the Beta density peaks
else
    uPeak = 0.5;
end
pfa = integral(f, 0, 1, 'Waypoints', uPeak, 'RelTol', 1e-7, 'AbsTol', 1e-20);
end

function p = betaDensity(u, a, b)
% Beta(a, b) density in logarithms, so large a and b do not overflow; a or b equal to 1
% gives a zero exponent, kept out of the logarithm so u = 0 or 1 stays finite.
logP = -betaln(a, b) * ones(size(u));
if a ~= 1
    logP = logP + (a - 1) .* log(u);
end
if b ~= 1
    logP = logP + (b - 1) .* log1p(-u);
end
p = exp(logP);
end
