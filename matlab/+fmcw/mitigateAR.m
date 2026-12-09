function out = mitigateAR(frame, mask, order, context)
%MITIGATEAR Fill each gap by AR prediction from both sides (Burg), cross-faded.
%   out = fmcw.mitigateAR(frame, mask, order, context)
%   For each gap, up to `context` good samples on each side are taken (stopping at
%   another gap or the chirp's edge). A side with at least 2 * order good samples gets
%   an AR model of `order` (fmcw.burgAr, one per receiver): the left side predicts
%   forward into the gap, the right side, time-reversed, predicts backward. With both,
%   they are blended linearly across the gap (weight of the backward prediction
%   (i / (g + 1)) at the gap's i-th sample); with neither, the gap is filled by a
%   straight line as in fmcw.mitigateLinear. Neemat, Krasnov and Yarovoy (2019) use the
%   same forward and backward Burg prediction.

out = frame;
m = squeeze(mask(:, :, 1, :));
[n, loops, txs] = size(m);
need = 2 * order;
for tx = 1:txs
    for loop = 1:loops
        bad = m(:, loop, tx);
        if ~any(bad)
            continue
        end
        good = ~bad;
        d = diff([0; bad; 0]);
        starts = find(d == 1);           % first flagged sample of each gap
        stops = find(d == -1);           % first good sample after it
        for gIdx = 1:numel(starts)
            a0 = starts(gIdx);
            b0 = stops(gIdx);
            g = b0 - a0;
            nLeft = countGood(good, a0 - 1, -1, context);
            nRight = countGood(good, b0, 1, context);
            for r = 1:size(frame, 3)
                x = double(frame(:, loop, r, tx));
                fwd = [];
                bwd = [];
                if nLeft >= need
                    left = x(a0 - nLeft:a0 - 1);
                    fwd = predict(left, fmcw.burgAr(left, order), g);
                end
                if nRight >= need
                    right = flipud(x(b0:b0 + nRight - 1));
                    bwd = flipud(predict(right, fmcw.burgAr(right, order), g));
                end
                if ~isempty(fwd) && ~isempty(bwd)
                    alpha = (1:g).' / (g + 1);
                    fill = (1 - alpha) .* fwd + alpha .* bwd;
                elseif ~isempty(fwd)
                    fill = fwd;
                elseif ~isempty(bwd)
                    fill = bwd;
                else
                    fill = lineFill(x, a0, b0, n);
                end
                out(a0:b0 - 1, loop, r, tx) = fill;
            end
        end
    end
end
end

function c = countGood(good, start, step, limit)
% Good samples next to a gap, walking from `start` by `step`, at most `limit`.
c = 0;
i = start;
while i >= 1 && i <= numel(good) && good(i) && c < limit
    c = c + 1;
    i = i + step;
end
end

function y = predict(history, a, steps)
% Continue a column `history` by `steps` samples with AR coefficients a = [1 a1 .. ap].
p = numel(a) - 1;
buf = [history(end - p + 1:end); zeros(steps, 1)];
coef = fliplr(a(2:end));          % a_p ... a_1, lined up with buf(n - p : n - 1)
for i = 1:steps
    buf(p + i) = -(coef * buf(i:p + i - 1));
end
y = buf(p + 1:end);
end

function y = lineFill(x, a0, b0, n)
% Straight line across samples a0 .. b0 - 1 from its neighbours (held at an edge).
if a0 > 1
    left = x(a0 - 1);
else
    left = [];
end
if b0 <= n
    right = x(b0);
else
    right = [];
end
if isempty(left) && isempty(right)
    y = zeros(b0 - a0, 1);
    return
end
if isempty(left)
    left = right;
end
if isempty(right)
    right = left;
end
t = (1:b0 - a0).' / (b0 - a0 + 1);
y = left * (1 - t) + right * t;
end
