function mask = detectBursts(frame, method, k, widen, targetFactor)
%DETECTBURSTS Flag interference bursts in the raw samples (docs/DECISIONS.md D17).
%   mask = fmcw.detectBursts(frame, 'chip', k, widen)
%   mask = fmcw.detectBursts(frame, 'residual', k, widen, targetFactor)
%     frame  [samples loops rx tx]; mask is logical, the same size, and the same on
%            every receiver of a chirp (a burst reaches all receivers at once)
%   'chip'      as TI describes for its radar hardware accelerator (SWRA725): |x| and
%               |x(n) - x(n-1)|, summed over the receivers, each divided by its chirp's
%               mean; samples above k in either are flagged
%   'residual'  targets removed first: range FFT of each chirp, range bins whose
%               median power over the chirps exceeds targetFactor (default 4) times the
%               median over the bins are set to zero (per channel), inverse FFT; then
%               the residual magnitude, summed over receivers, over its median across
%               the frame's chirps at the same sample position (the recordings start
%               every chirp with the same short transient; a burst sits at one position
%               in only a few chirps), flagged above k
%   Flagged runs are then widened by `widen` samples on each side.

x = double(frame);
switch method
    case 'chip'
        mag = squeeze(sum(abs(x), 3));                       % [samples loops tx]
        d = squeeze(sum(abs(diff(x, 1, 1)), 3));
        d = [d(1, :, :); d];                                 % first sample takes the second's value
        stat = (mag ./ mean(mag, 1) > k) | (d ./ mean(d, 1) > k);
    case 'residual'
        if nargin < 5 || isempty(targetFactor)
            targetFactor = 4;
        end
        spec = fft(x, [], 1);
        pMed = median(abs(spec) .^ 2, 2);                    % [samples 1 rx tx]
        keep = pMed <= targetFactor * median(pMed, 1);
        resid = ifft(spec .* keep, [], 1);
        s = squeeze(sum(abs(resid), 3));
        stat = s ./ max(median(s, 2), realmin) > k;
    otherwise
        error('fmcw:detectBursts', 'unknown method "%s"', method);
end
flagged = stat;
for step = 1:widen
    flagged(1 + step:end, :, :) = flagged(1 + step:end, :, :) | stat(1:end - step, :, :);
    flagged(1:end - step, :, :) = flagged(1:end - step, :, :) | stat(1 + step:end, :, :);
end
mask = repmat(reshape(flagged, size(x, 1), size(x, 2), 1, size(x, 4)), [1, 1, size(x, 3), 1]);
end
