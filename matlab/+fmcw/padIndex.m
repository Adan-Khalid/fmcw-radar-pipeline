function idx = padIndex(n, h, mode)
%PADINDEX Indices that pad an axis of length n by h cells on each side.
%   idx = fmcw.padIndex(n, h, 'mirror')  reflect about the edge cell without repeating
%                                        it: for a b c d -> c b | a b c d | c b
%                                        (numpy 'reflect', scipy.ndimage 'mirror').
%                                        Used on the range axis.
%   idx = fmcw.padIndex(n, h, 'wrap')    periodic: d | a b c d | a. Used on the Doppler
%                                        axis, which wraps around (+v_max meets -v_max).
%   Use as p(fmcw.padIndex(nR, hR, 'mirror'), fmcw.padIndex(nD, hD, 'wrap')).

switch mode
    case 'mirror'
        idx = [h + 1:-1:2, 1:n, n - 1:-1:n - h];
    case 'wrap'
        idx = [n - h + 1:n, 1:n, 1:h];
    otherwise
        error('fmcw:pad', 'Unknown padding mode ''%s''.', mode);
end
end
