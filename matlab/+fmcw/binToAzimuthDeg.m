function az = binToAzimuthDeg(bin0, nfft, spacing)
%BINTOAZIMUTHDEG Fractional shifted angle bin -> azimuth in degrees.
%   az = fmcw.binToAzimuthDeg(bin0, nfft, spacing)
%   bin0 counts from 0 (the Python convention): MATLAB bin a is bin0 = a - 1.
%   The phase step between antennas is (bin0 - floor(nfft/2)) / nfft cycles, which
%   equals spacing * sin(azimuth).

if nargin < 3 || isempty(spacing)
    spacing = 0.5;
end
u = (bin0 - floor(nfft / 2)) / nfft / spacing;
az = asind(max(-1, min(1, u)));
end
