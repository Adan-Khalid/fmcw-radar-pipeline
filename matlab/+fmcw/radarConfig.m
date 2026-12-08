function cfg = radarConfig()
%RADARCONFIG Chirp, frame and antenna settings of the recordings, and the limits they give.
%   cfg = fmcw.radarConfig() returns a struct in SI units (Hz, s, m, m/s).
%
%   Raw settings, copied from config.py in the dataset repository
%   (github.com/Xiangyu-Gao/Raw_ADC_radar_dataset_for_automotive_object_detection),
%   the same values as configs/radar.yaml:
%     startFrequency  77 GHz         bandwidth   0.67 GHz      slope  21 MHz/us
%     chirpDuration   60 us per TX   adcSamples  128           sampleRate  4 Msps
%     loops           255            framePeriod 33.33 ms      complexSamples true
%     nTx 2, nRx 4, rxSpacing 0.5 wavelengths (dataset antenna diagram)
%
%   Derived limits (same formulas as src/fmcwpipe/config.py):
%     samplingTime       = adcSamples / sampleRate
%     sampledBandwidth   = slope * samplingTime        (sets the range resolution)
%     centerFrequency    = startFrequency + sampledBandwidth / 2
%     wavelength         = c / centerFrequency
%     chirpRepetition    = nTx * chirpDuration         (same-transmitter interval)
%     rangeResolution    = c / (2 * sampledBandwidth)
%     maxRange           = c * maxBeatFrequency / (2 * slope)   (end of the range axis)
%     usableRange        = ifBandFraction * maxRange            (inside the IF band)
%     speedResolution    = wavelength / (2 * loops * chirpRepetition)
%     maxSpeed           = wavelength / (4 * chirpRepetition)
%     angleResolutionDeg = 1 / (nVirtual * rxSpacing) radians, in degrees
%     dutyCycle          = loops * nTx * chirpDuration / framePeriod
%     frameBytes         = samples * loops * nRx * nTx * 2 words * 2 bytes
%
%   One frame is a complex array of size cfg.frameShape = [samples loops rx tx].

cfg = struct();

% Raw settings (dataset config.py)
cfg.startFrequency = 77.0e9;     % startFreqConst_GHz
cfg.bandwidth = 0.67e9;          % bandwidth_GHz
cfg.slope = 21.0e12;             % freqSlopeConst_MHz_usec, in Hz/s
cfg.chirpDuration = 60.0e-6;     % chirpDuration_usec, one transmitter
cfg.adcSamples = 128;            % numAdcSamples
cfg.sampleRate = 4.0e6;          % digOutSampleRate = 4000 ksps
cfg.complexSamples = true;       % the stored samples are complex I/Q
cfg.loops = 255;                 % numLoops, each loop is TX1 then TX2
cfg.framePeriod = 0.03333333;    % framePeriodicity_msec
cfg.nTx = 2;                     % dataset README and antenna diagram
cfg.nRx = 4;
cfg.rxSpacing = 0.5;             % receiver spacing in wavelengths
cfg.c = 299792458;

% Sampling and sweep
cfg.samplingTime = cfg.adcSamples / cfg.sampleRate;
cfg.sampledBandwidth = cfg.slope * cfg.samplingTime;
cfg.centerFrequency = cfg.startFrequency + 0.5 * cfg.sampledBandwidth;
cfg.wavelength = cfg.c / cfg.centerFrequency;
cfg.chirpRepetition = cfg.nTx * cfg.chirpDuration;
cfg.nVirtual = cfg.nTx * cfg.nRx;

% Range
cfg.rangeResolution = cfg.c / (2 * cfg.sampledBandwidth);
if cfg.complexSamples
    cfg.maxBeatFrequency = cfg.sampleRate;        % complex: 0 to fs
else
    cfg.maxBeatFrequency = 0.5 * cfg.sampleRate;  % real: 0 to fs/2
end
cfg.maxRange = cfg.c * cfg.maxBeatFrequency / (2 * cfg.slope);
% TI gives the IF bandwidth as 0.9 x fs in complex 1x mode (SWRA553A, section 2.1.1),
% so echoes beyond 90 % of the range axis fall on the filter edge.
cfg.ifBandFraction = 0.9;
cfg.usableRange = cfg.ifBandFraction * cfg.maxRange;

% Speed
cfg.speedResolution = cfg.wavelength / (2 * cfg.loops * cfg.chirpRepetition);
cfg.maxSpeed = cfg.wavelength / (4 * cfg.chirpRepetition);

% Angle
cfg.angleResolutionDeg = (180 / pi) / (cfg.nVirtual * cfg.rxSpacing);
cfg.maxAngleDeg = asind(min(1, 0.5 / cfg.rxSpacing));

% Timing and data
cfg.activeTime = cfg.loops * cfg.nTx * cfg.chirpDuration;
cfg.dutyCycle = cfg.activeTime / cfg.framePeriod;
if cfg.complexSamples
    words = 2;
else
    words = 1;
end
cfg.frameBytes = cfg.adcSamples * cfg.loops * cfg.nRx * cfg.nTx * words * 2;
cfg.frameShape = [cfg.adcSamples, cfg.loops, cfg.nRx, cfg.nTx];
end
