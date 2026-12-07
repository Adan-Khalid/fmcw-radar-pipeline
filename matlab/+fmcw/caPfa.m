function pfa = caPfa(alpha, nTrain, nChannels)
%CAPFA False-alarm probability of CA-CFAR with threshold alpha * mean(training cells).
%   pfa = fmcw.caPfa(alpha, nTrain, nChannels)
%   Noise-only cells of a power map summed over K channels follow a Gamma(K)
%   distribution. With N training cells and t = alpha / N:
%     Pfa = sum over i = 0..K-1 of Gamma(NK+i) / (Gamma(NK) i!) * t^i / (1+t)^(NK+i)
%   For K = 1 this is the textbook (1 + alpha/N)^(-N). Computed with logarithms
%   (gammaln) because the Gamma functions are huge.

nk = nTrain * nChannels;
t = alpha / nTrain;
i = 0:nChannels - 1;
logTerms = gammaln(nk + i) - gammaln(nk) - gammaln(i + 1) + i * log(t) - (nk + i) * log1p(t);
pfa = sum(exp(logTerms));
end
