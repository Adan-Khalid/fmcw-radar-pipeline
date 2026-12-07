function [mask, threshold, noise] = caCfar2d(power, guard, train, pfa, nChannels)
%CACFAR2D Cell-averaging CFAR on a [range doppler] power map.
%   [mask, threshold, noise] = fmcw.caCfar2d(power, guard, train, pfa, nChannels)
%     power      [range doppler] power map, summed over nChannels channels
%     guard      [range doppler] guard cells on each side of the cell under test
%     train      [range doppler] training cells beyond the guard cells
%     pfa        design false-alarm probability per cell
%     nChannels  channels summed in the power map (8 virtual antennas)
%   The noise level of each cell is the mean of the training ring: the
%   (2(g+t)+1) x (2(g+t)+1) box minus the (2g+1) x (2g+1) box around the cell.
%   threshold = fmcw.caAlpha(N, pfa, nChannels) * noise; mask = power > threshold.
%   Edges: range is mirrored, Doppler wraps around (fmcw.padIndex).

p = double(power);
outer = 2 * (guard + train) + 1;    % [range doppler] size of the outer box
inner = 2 * guard + 1;              % size of the guard box (with the cell under test)
n = prod(outer) - prod(inner);      % number of training cells
noise = (boxSum(p, outer) - boxSum(p, inner)) / n;
threshold = fmcw.caAlpha(n, pfa, nChannels) * noise;
mask = p > threshold;
threshold = single(threshold);
noise = single(noise);
end

function s = boxSum(p, sz)
% Sum of p over an sz(1) x sz(2) box centred on every cell (odd sizes).
h = (sz - 1) / 2;
[nR, nD] = size(p);
padded = p(fmcw.padIndex(nR, h(1), 'mirror'), fmcw.padIndex(nD, h(2), 'wrap'));
s = conv2(ones(sz(1), 1), ones(sz(2), 1), padded, 'valid');
end
