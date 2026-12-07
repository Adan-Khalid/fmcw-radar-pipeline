function [pts, power, noise, mask, times] = processFrame(frame, cfg, s, frameNo)
%PROCESSFRAME The whole chain for one frame: raw ADC samples in, point cloud out.
%   [pts, power, noise, mask, times] = fmcw.processFrame(frame, cfg, s, frameNo)
%     frame    [samples loops rx tx] complex (fmcw.loadFrame or fmcw.simulateFrame)
%     cfg      fmcw.radarConfig()
%     s        settings struct (fmcw.pipelineSettings or fmcw.defaultSettings)
%     frameNo  frame number written into the points table (default 0)
%   pts      point table (see fmcw.detectionsToPoints)
%   power    [range doppler] power map summed over the 8 virtual antennas
%   noise    [range doppler] CFAR noise level
%   mask     [range doppler] detections after the minimum range and peak grouping
%   times    struct of seconds per stage: rangeFft, dopplerFft, cfar, points
%
%   Stages, in the same order as src/fmcwpipe/pipeline.py:
%   range FFT -> (static clutter removal) -> Doppler FFT -> virtual array -> power map
%   -> CA or OS CFAR -> drop cells closer than min_range_m -> peak grouping -> points.

if nargin < 4
    frameNo = 0;
end

t0 = tic;
rc = fmcw.rangeFft(frame, s.range_window, s.range_nfft);
if s.remove_static
    rc = fmcw.removeStatic(rc, 2);
end
times.rangeFft = toc(t0);

t0 = tic;
rdv = fmcw.virtualArray(fmcw.dopplerFft(rc, s.doppler_window, s.doppler_nfft));
power = single(sum(abs(rdv).^2, 3));
times.dopplerFft = toc(t0);

t0 = tic;
switch lower(s.cfar)
    case 'ca'
        [mask, ~, noise] = fmcw.caCfar2d(power, s.guard, s.train, s.pfa, cfg.nVirtual);
    case 'os'
        % Peak grouping keeps only local maxima, so the slow order statistic is needed only there.
        if s.peak_grouping
            cand = fmcw.localMaxima(power);
        else
            cand = [];
        end
        [mask, ~, noise] = fmcw.osCfar2d(power, s.guard, s.train, s.pfa, cfg.nVirtual, ...
            s.os_rank_fraction, cand);
    otherwise
        error('fmcw:cfar', 'Unknown CFAR ''%s''.', s.cfar);
end
r = fmcw.rangeAxis(cfg, size(power, 1));
mask(r < s.min_range_m, :) = false;
if s.peak_grouping
    mask = fmcw.peakGrouping(power, mask);
end
times.cfar = toc(t0);

t0 = tic;
pts = fmcw.detectionsToPoints(rdv, power, noise, mask, cfg, s.angle_nfft, s.angle_window, ...
    s.tdm_correction, s.interpolate, frameNo, s.coupling_correction, s.tx2_phase_offset_rad);
times.points = toc(t0);
end
