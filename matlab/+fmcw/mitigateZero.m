function out = mitigateZero(frame, mask)
%MITIGATEZERO Set the flagged samples to zero (what radar chips start from).
%   out = fmcw.mitigateZero(frame, mask), mask the same size as frame.

out = frame;
out(mask) = 0;
end
