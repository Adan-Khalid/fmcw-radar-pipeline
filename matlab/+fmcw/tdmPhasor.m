function p = tdmPhasor(cycles, nTx, nRx)
%TDMPHASOR Correction factors that undo the motion phase between transmitters.
%   p = fmcw.tdmPhasor(cycles, nTx, nRx)
%     cycles  phase step per chirp loop of each detection, in cycles (column or row vector)
%   p is [numel(cycles) x nTx*nRx]; multiply it onto the virtual-array rows.
%   Transmitter t (0-based) fires t/nTx of a loop after TX1, so a target whose phase
%   advances by f cycles per loop has gained 2*pi*f*t/nTx more on TX t.

txOfK = repelem(0:nTx - 1, nRx);                       % 0 0 0 0 1 1 1 1
p = single(exp(-2j * pi * cycles(:) .* txOfK / nTx));
end
