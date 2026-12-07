function p = powerMap(rdCube)
%POWERMAP Non-coherent sum of |x|^2 over all channels: the [range doppler] power map.
%   p = fmcw.powerMap(rdCube) accepts [range doppler rx tx] or [range doppler k].

x = reshape(rdCube, size(rdCube, 1), size(rdCube, 2), []);
p = sum(abs(x).^2, 3);
end
