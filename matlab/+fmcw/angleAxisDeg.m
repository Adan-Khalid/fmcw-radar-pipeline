function az = angleAxisDeg(nfft, spacing)
%ANGLEAXISDEG Azimuth in degrees of each (shifted) angle bin; positive is towards +x.
%   az = fmcw.angleAxisDeg(nfft, spacing) returns a 1 x nfft row.
%   spacing is the antenna spacing in wavelengths (default 0.5).

if nargin < 2 || isempty(spacing)
    spacing = 0.5;
end
az = fmcw.binToAzimuthDeg(0:nfft - 1, nfft, spacing);
end
