function mask = peakGrouping(power, mask)
%PEAKGROUPING Keep only detections that are the largest cell of their 3 x 3 neighbourhood.
%   mask = fmcw.peakGrouping(power, mask). One target spreads over a few neighbouring
%   cells; keeping the local maximum turns that blob into one point.

mask = mask & fmcw.localMaxima(power);
end
