function alpha = caAlpha(nTrain, pfa, nChannels)
%CAALPHA Threshold factor of CA-CFAR for a design false-alarm probability.
%   alpha = fmcw.caAlpha(nTrain, pfa, nChannels) solves fmcw.caPfa(alpha) = pfa with
%   fzero (on the logarithm, which is smooth). Results are kept in a small cache, so
%   calling it for every frame costs nothing after the first call.

persistent cache
if isempty(cache)
    cache = containers.Map('KeyType', 'char', 'ValueType', 'double');
end
key = sprintf('%d_%.10g_%d', nTrain, pfa, nChannels);
if isKey(cache, key)
    alpha = cache(key);
    return
end

f = @(a) log(max(fmcw.caPfa(a, nTrain, nChannels), 1e-300)) - log(pfa);
alpha = fzero(f, [1e-6, 1e6], optimset('TolX', 1e-12));
cache(key) = alpha;
end
