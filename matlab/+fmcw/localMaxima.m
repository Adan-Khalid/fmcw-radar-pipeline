function lm = localMaxima(power)
%LOCALMAXIMA Cells that are the largest of their 3 x 3 neighbourhood.
%   lm = fmcw.localMaxima(power) for a [range doppler] map. Range is mirrored at the
%   edges and Doppler wraps around, as in the CFAR functions.

[nR, nD] = size(power);
padded = power(fmcw.padIndex(nR, 1, 'mirror'), fmcw.padIndex(nD, 1, 'wrap'));
m = -inf(nR, nD, 'like', power);
for dr = 0:2
    for dd = 0:2
        m = max(m, padded(1 + dr:nR + dr, 1 + dd:nD + dd));
    end
end
lm = power >= m;
end
