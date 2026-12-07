function v = virtualArray(x)
%VIRTUALARRAY [range doppler rx tx] -> [range doppler k], one line of nTx*nRx virtual antennas.
%   v = fmcw.virtualArray(x)
%   Virtual antenna k (1-based) = (tx - 1) * nRx + rx, so TX1 with RX1..RX4 come first
%   (k = 1..4) and TX2 with RX1..RX4 follow (k = 5..8). This is the Python order
%   k = tx * nRx + rx (0-based). MATLAB stores arrays column by column, so rx already
%   varies fastest and a plain reshape gives exactly this order.

sz = size(x);
v = reshape(x, sz(1), sz(2), []);
end
