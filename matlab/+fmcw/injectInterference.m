function [frame, mask] = injectInterference(clean, U, inrDb, noisePower)
%INJECTINTERFERENCE Add interference at one level and mark the hit samples.
%   [frame, mask] = fmcw.injectInterference(clean, U, inrDb, noisePower)
%     clean       recorded frame [samples loops rx tx]
%     U           unit-amplitude interference (fmcw.unitInterference)
%     inrDb       interference-to-noise ratio: A^2 / sigma^2 in dB
%     noisePower  sigma^2, noise power per complex sample (fmcw.noisePowerEstimate)
%   The interference is A * U with A^2 = 10^(inrDb/10) * noisePower. A sample is hit
%   (the true mask) when the interference power in it, averaged over the receivers,
%   exceeds the noise power; the mask is the same on every receiver of a chirp.

amp = sqrt(10 ^ (inrDb / 10) * noisePower);
interference = amp * U;
p = mean(abs(interference) .^ 2, 3);
mask = repmat(p > noisePower, [1, 1, size(clean, 3), 1]);
frame = single(double(clean) + interference);
end
