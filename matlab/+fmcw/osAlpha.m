function alpha = osAlpha(nTrain, kRank, pfa, nChannels)
%OSALPHA Threshold factor of OS-CFAR for a design false-alarm probability.
%   alpha = fmcw.osAlpha(nTrain, kRank, pfa, nChannels) solves fmcw.osPfa(alpha) = pfa
%   with fzero on the logarithm. Cached, like fmcw.caAlpha.

persistent cache
if isempty(cache)
    cache = containers.Map('KeyType', 'char', 'ValueType', 'double');
end
key = sprintf('%d_%d_%.10g_%d', nTrain, kRank, pfa, nChannels);
if isKey(cache, key)
    alpha = cache(key);
    return
end

f = @(a) log(max(fmcw.osPfa(a, nTrain, kRank, nChannels), 1e-300)) - log(pfa);
alpha = fzero(f, [1e-4, 1e4], optimset('TolX', 1e-10));
cache(key) = alpha;
end
