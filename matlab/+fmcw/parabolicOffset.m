function off = parabolicOffset(left, centre, right)
%PARABOLICOFFSET Peak offset in bins (-0.5 to 0.5) of a parabola through three values.
%   off = fmcw.parabolicOffset(left, centre, right), all the same size (values in dB).
%   For a peak at the centre bin, the parabola's top is at
%     0.5 * (left - right) / (left - 2*centre + right)
%   bins from the centre. Cells that are not a peak (curvature >= 0) get 0.

denom = left - 2 * centre + right;
off = zeros(size(denom));
ok = denom < 0;
off(ok) = 0.5 * (left(ok) - right(ok)) ./ denom(ok);
off(~isfinite(off)) = 0;
off = max(-0.5, min(0.5, off));
end
