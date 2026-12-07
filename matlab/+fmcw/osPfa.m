function pfa = osPfa(alpha, nTrain, kRank, nChannels)
%OSPFA False-alarm probability of OS-CFAR with threshold alpha * (rank-th smallest cell).
%   pfa = fmcw.osPfa(alpha, nTrain, kRank, nChannels)
%   The rank-th smallest of N uniform values U follows Beta(rank, N - rank + 1). The
%   training value is y = F^-1(U), with F the Gamma(K) distribution, and a noise-only
%   cell under test exceeds alpha * y with probability Q(K, alpha * y). So
%     Pfa = integral over u in (0, 1) of betapdf(u) * Q(K, alpha * gaminv(u, K)).
%   betapdf and gaminv come from the Statistics and Machine Learning Toolbox.

a = kRank;
b = nTrain - kRank + 1;
f = @(u) betapdf(u, a, b) .* gammainc(alpha .* gaminv(u, nChannels), nChannels, 'upper');
if a + b > 2
    uPeak = (a - 1) / (a + b - 2);   % where the Beta density peaks
else
    uPeak = 0.5;
end
pfa = integral(f, 0, 1, 'Waypoints', uPeak, 'RelTol', 1e-7, 'AbsTol', 1e-20);
end
