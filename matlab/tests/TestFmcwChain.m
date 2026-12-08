classdef TestFmcwChain < matlab.unittest.TestCase
    %TESTFMCWCHAIN Simulated targets land where the theory says, through every stage.
    %   Run with runtests('tests') from the matlab folder (run_all does this).
    %   The same checks as the Python tests in tests/test_config_limits.py,
    %   tests/test_chain.py and tests/test_cfar.py.

    properties
        cfg
    end

    methods (TestClassSetup)
        function setup(tc)
            matlabDir = fileparts(fileparts(mfilename('fullpath')));
            tc.applyFixture(matlab.unittest.fixtures.PathFixture(matlabDir));
            tc.cfg = fmcw.radarConfig();
        end
    end

    methods (Test)
        function limitsMatchHandCalculation(tc)
            c = tc.cfg;
            tc.verifyEqual(c.samplingTime, 32e-6, 'RelTol', 1e-12);
            tc.verifyEqual(c.sampledBandwidth, 672e6, 'RelTol', 1e-12);
            tc.verifyEqual(c.chirpRepetition, 120e-6, 'RelTol', 1e-12);
            tc.verifyEqual(c.rangeResolution, 0.2231, 'AbsTol', 1e-4);
            tc.verifyEqual(c.maxRange, 28.55, 'AbsTol', 0.01);
            tc.verifyEqual(c.maxRange, c.adcSamples * c.rangeResolution, 'RelTol', 1e-12);
            tc.verifyEqual(c.usableRange, 25.70, 'AbsTol', 0.01);
            tc.verifyEqual(c.wavelength, 3.8765e-3, 'RelTol', 1e-4);
            tc.verifyEqual(c.maxSpeed, 8.076, 'AbsTol', 1e-3);
            tc.verifyEqual(c.speedResolution, 0.06334, 'AbsTol', 1e-5);
            tc.verifyEqual(c.angleResolutionDeg, 14.32, 'AbsTol', 0.01);
            tc.verifyEqual(c.dutyCycle, 0.918, 'AbsTol', 1e-3);
            tc.verifyEqual(c.frameBytes, 1044480);
        end

        function frameShapeAndType(tc)
            target = struct('rangeM', 10, 'speedMps', 0, 'azimuthDeg', 0, 'snrDb', -10);
            frame = fmcw.simulateFrame(tc.cfg, target);
            tc.verifySize(frame, [128 255 4 2]);
            tc.verifyClass(frame, 'single');
        end

        function targetLandsInRightCells(tc)
            c = tc.cfg;
            target = struct('rangeM', 10, 'speedMps', 3, 'azimuthDeg', 0, 'snrDb', 0);
            frame = fmcw.simulateFrame(c, target, 0, 0, false);
            p = fmcw.powerMap(fmcw.dopplerFft(fmcw.rangeFft(frame, 'hann'), 'hann'));
            [~, idx] = max(p(:));
            [ri, di] = ind2sub(size(p), idx);
            r = fmcw.rangeAxis(c);
            v = fmcw.speedAxis(c);
            tc.verifyLessThanOrEqual(abs(r(ri) - 10), c.rangeResolution);
            tc.verifyLessThanOrEqual(abs(v(di) - 3), c.speedResolution);
        end

        function windowKeepsToneAmplitude(tc)
            c = tc.cfg;
            target = struct('rangeM', 40 * c.rangeResolution, 'speedMps', 0, 'azimuthDeg', 0, ...
                'snrDb', 0);
            frame = fmcw.simulateFrame(c, target, 0);
            names = {'rect', 'hann', 'blackman'};
            for i = 1:numel(names)
                rc = fmcw.rangeFft(frame, names{i});
                tc.verifyEqual(double(abs(rc(41, 1, 1, 1))), 1, 'RelTol', 1e-3, names{i});
            end
        end

        function virtualArrayOrder(tc)
            x = zeros(1, 1, 4, 2);
            x(1, 1, :, 1) = 0:3;     % TX1 with RX1..RX4
            x(1, 1, :, 2) = 4:7;     % TX2 with RX1..RX4
            v = fmcw.virtualArray(x);
            tc.verifyEqual(reshape(v, 1, []), 0:7);
        end

        function angleSignAndValue(tc)
            c = tc.cfg;
            for az = [-40, -12, 0, 20, 45]
                target = struct('rangeM', 12, 'speedMps', 0, 'azimuthDeg', az, 'snrDb', 0);
                frame = fmcw.simulateFrame(c, target, 0);
                rdv = fmcw.virtualArray(fmcw.dopplerFft(fmcw.rangeFft(frame, 'hann'), 'hann'));
                p = sum(abs(rdv).^2, 3);
                [~, idx] = max(p(:));
                [ri, di] = ind2sub(size(p), idx);
                spec = abs(fmcw.angleFft(reshape(rdv(ri, di, :), 1, []), 1024)).^2;
                axisDeg = fmcw.angleAxisDeg(1024, c.rxSpacing);
                [~, k] = max(spec);
                tc.verifyEqual(axisDeg(k), az, 'AbsTol', 0.5, sprintf('azimuth %g', az));
            end
        end

        function caAlphaClosedForm(tc)
            n = 24;
            pfa = 1e-4;
            tc.verifyEqual(fmcw.caAlpha(n, pfa, 1), n * (pfa^(-1 / n) - 1), 'RelTol', 1e-8);
            tc.verifyLessThan(fmcw.caAlpha(248, 1e-4, 8), fmcw.caAlpha(248, 1e-4, 1));
        end

        function caFalseAlarmRateMonteCarlo(tc)
            stream = RandStream('mt19937ar', 'Seed', 3);
            k = 8;
            pfa = 1e-3;
            power = sum(-log(rand(stream, 256, 256, k)), 3);   % Gamma(8) noise: sum of 8 exponentials
            [mask, ~, noise] = fmcw.caCfar2d(power, [2 2], [8 4], pfa, k);
            measured = mean(mask(:));
            tc.verifyGreaterThan(measured, 0.5 * pfa);
            tc.verifyLessThan(measured, 2 * pfa);
            tc.verifyEqual(median(double(noise(:))), k, 'RelTol', 0.05);
        end

        function pipelineFindsSimulatedTargets(tc)
            c = tc.cfg;
            targets = struct('rangeM', {6, 14, 22}, 'speedMps', {-2, 1.5, 4}, ...
                'azimuthDeg', {-25, 10, 30}, 'snrDb', {-10, -10, -10});
            frame = fmcw.simulateFrame(c, targets, 1, 1, false);
            s = fmcw.defaultSettings('baseline');
            s.range_window = 'hann';
            s.doppler_window = 'hann';
            s.angle_nfft = 64;
            s.interpolate = true;
            s.pfa = 1e-6;
            pts = fmcw.processFrame(frame, c, s);
            for i = 1:numel(targets)
                t = targets(i);
                rMid = t.rangeM + t.speedMps * c.activeTime / 2;
                [~, j] = min(hypot(pts.rangeM - rMid, pts.speedMps - t.speedMps));
                tc.verifyLessThan(abs(pts.rangeM(j) - rMid), 0.05);
                tc.verifyLessThan(abs(pts.speedMps(j) - t.speedMps), 0.02);
                tc.verifyLessThan(abs(pts.azimuthDeg(j) - t.azimuthDeg), 1.5);
            end
        end

        function settingsFileMatchesDefaults(tc)
            file = fullfile(fileparts(fileparts(fileparts(mfilename('fullpath')))), ...
                'configs', 'pipeline_baseline.yaml');
            tc.assumeTrue(isfile(file), 'configs folder not uploaded');
            tc.verifyEqual(fmcw.readSettings(file), fmcw.defaultSettings('baseline'));
        end
    end
end
