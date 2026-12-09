function out = mitigateLinear(frame, mask)
%MITIGATELINEAR Fill each gap with a straight line between the good samples around it.
%   out = fmcw.mitigateLinear(frame, mask)
%   Complex samples, so the line runs through the I/Q plane. At a chirp edge the
%   nearest good sample is held; a chirp with no good sample becomes zero. This is the
%   linear interpolation TI describes for its radar hardware accelerator (SWRA725).

out = frame;
m = squeeze(mask(:, :, 1, :));
idx = (1:size(frame, 1)).';
[~, loops, txs] = size(m);
for tx = 1:txs
    for loop = 1:loops
        bad = m(:, loop, tx);
        if ~any(bad)
            continue
        end
        good = ~bad;
        for r = 1:size(frame, 3)
            if ~any(good)
                out(:, loop, r, tx) = 0;
                continue
            end
            x = double(frame(:, loop, r, tx));
            first = find(good, 1, 'first');
            if nnz(good) == 1
                out(bad, loop, r, tx) = x(first);   % one good sample: hold it everywhere
                continue
            end
            % linear inside, and the nearest good sample held beyond the chirp's ends
            v = interp1(idx(good), x(good), idx(bad), 'linear');
            lastGood = find(good, 1, 'last');
            v(idx(bad) < first) = x(first);
            v(idx(bad) > lastGood) = x(lastGood);
            out(bad, loop, r, tx) = v;
        end
    end
end
end
