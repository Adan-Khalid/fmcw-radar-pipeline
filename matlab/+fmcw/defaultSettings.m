function s = defaultSettings(name)
%DEFAULTSETTINGS Processing choices, with the same field names as the Python Settings.
%   s = fmcw.defaultSettings()             the textbook baseline (configs/pipeline_baseline.yaml)
%   s = fmcw.defaultSettings('hann_pad64') Hann windows, 64-point angle FFT, interpolation
%                                          and range-Doppler coupling correction
%
%   Normally use fmcw.pipelineSettings, which reads the same configs/pipeline_*.yaml
%   files as the Python code. These built-in values are the fallback when the configs
%   folder is not available.
%
%   Fields (YAML names, so MATLAB and Python read the same files):
%     name, range_window, doppler_window, angle_window   window names (see fmcw.windowFor)
%     range_nfft, doppler_nfft   FFT sizes, [] means no zero padding
%     angle_nfft                 angle FFT size (8 antennas, zero padded)
%     interpolate                parabolic peak interpolation in range, Doppler and angle
%     coupling_correction        remove the range shift v * fc / S
%     remove_static              subtract the mean over chirps (static clutter)
%     cfar                       'ca' or 'os'
%     guard, train               [range doppler] guard and training cells on each side
%     pfa                        design false-alarm probability per cell
%     os_rank_fraction           rank of the OS-CFAR order statistic, as a fraction of N
%     peak_grouping              keep only 3 x 3 local maxima
%     tdm_correction             undo the motion phase of TX2 before the angle FFT
%     tx2_phase_offset_rad       fixed phase of the TX2 half removed before the angle FFT
%     min_range_m                ignore detections closer than this

if nargin < 1 || isempty(name)
    name = 'baseline';
end

s = struct();
s.name = 'baseline';
s.range_window = 'rect';
s.doppler_window = 'rect';
s.angle_window = 'rect';
s.range_nfft = [];
s.doppler_nfft = [];
s.angle_nfft = 8;
s.interpolate = false;
s.coupling_correction = false;
s.remove_static = false;
s.cfar = 'ca';
s.guard = [2 2];
s.train = [8 4];
s.pfa = 1e-4;
s.os_rank_fraction = 0.75;
s.peak_grouping = true;
s.tdm_correction = false;
s.tx2_phase_offset_rad = 0;
s.min_range_m = 1.0;

switch lower(name)
    case 'baseline'
        % nothing to change
    case 'hann_pad64'
        s.name = 'hann_pad64';
        s.range_window = 'hann';
        s.doppler_window = 'hann';
        s.angle_nfft = 64;
        s.interpolate = true;
        s.coupling_correction = true;
    otherwise
        error('fmcw:settings', 'No built-in settings called ''%s''; use fmcw.readSettings.', name);
end
end
