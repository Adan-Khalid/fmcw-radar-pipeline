function out = mitigateTaper(frame, mask, len)
%MITIGATETAPER Zeroing with a raised-cosine ramp of len samples on each side of a gap.
%   out = fmcw.mitigateTaper(frame, mask, len)
%   Weight 0 on flagged samples; a sample d samples from the nearest flagged one
%   (1 <= d <= len) gets 0.5 - 0.5 cos(pi d / (len + 1)); all others keep weight 1.
%   This is TI's smoothing window around a blanked stretch (SWRA725).

m = squeeze(mask(:, :, 1, :));                 % [samples loops tx]
n = size(m, 1);
far = n + len + 1;
dist = far * ones(size(m));
last = -far * ones(size(m, 2), size(m, 3));
for i = 1:n
    last(squeeze(m(i, :, :))) = i;
    dist(i, :, :) = reshape(i - last, [1, size(m, 2), size(m, 3)]);
end
nxt = 2 * far * ones(size(m, 2), size(m, 3));
for i = n:-1:1
    nxt(squeeze(m(i, :, :))) = i;
    dist(i, :, :) = min(dist(i, :, :), reshape(nxt - i, [1, size(m, 2), size(m, 3)]));
end
w = ones(size(m));
ramp = dist >= 1 & dist <= len;
w(ramp) = 0.5 - 0.5 * cos(pi * dist(ramp) / (len + 1));
w(dist == 0) = 0;
out = single(double(frame) .* reshape(w, size(m, 1), size(m, 2), 1, size(m, 3)));
end
