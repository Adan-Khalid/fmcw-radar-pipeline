function [U, C] = unitInterference(cfg, rx, its, phases)
%UNITINTERFERENCE Sum of all bursts in one frame at unit amplitude.
%   [U, C] = fmcw.unitInterference(cfg, rx, its, phases)
%     its     interferers (see fmcw.interferenceCrossings)
%     phases  one phase per crossing, in the order of C; default: drawn with rand
%   U is complex [samples loops rx tx]; C the crossings (fmcw.interferenceCrossings).
%   A burst reaches receiver r with the phase step of a plane wave from the
%   interferer's direction, exp(2i pi d r sin(azimuth)), d = cfg.rxSpacing wavelengths.
%   MATLAB and Python draw different random numbers, so the cross-check passes the
%   interferers and phases from Python (study_interference).

C = fmcw.interferenceCrossings(cfg, rx, its);
if nargin < 4 || isempty(phases)
    phases = 2 * pi * rand(size(C, 1), 1);
end
U = complex(zeros(cfg.frameShape));
r = 0:cfg.nRx - 1;
for c = 1:size(C, 1)
    [n0, s] = fmcw.interferenceBurst(rx, C(c, 3), C(c, 4), C(c, 5), C(c, 6), phases(c), ...
        cfg.adcSamples);
    if isempty(s)
        continue
    end
    slot = C(c, 1);
    loop = floor(slot / cfg.nTx) + 1;
    tx = mod(slot, cfg.nTx) + 1;
    steer = exp(2i * pi * cfg.rxSpacing * r * sind(its(C(c, 2) + 1).azimuthDeg));
    idx = n0 + (1:numel(s));
    U(idx, loop, :, tx) = U(idx, loop, :, tx) + reshape(s * steer, [numel(s), 1, cfg.nRx]);
end
end
