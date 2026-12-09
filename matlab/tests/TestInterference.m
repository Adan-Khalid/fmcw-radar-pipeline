classdef TestInterference < matlab.unittest.TestCase
    %TESTINTERFERENCE Interference injection, detectors and repairs against closed forms.
    %   The same checks as tests/test_interference.py and tests/test_mitigation.py.

    properties
        cfg
        rx
    end

    methods (TestClassSetup)
        function setup(tc)
            matlabDir = fileparts(fileparts(mfilename('fullpath')));
            tc.applyFixture(matlab.unittest.fixtures.PathFixture(matlabDir));
            tc.cfg = fmcw.radarConfig();
            tc.rx = fmcw.interferenceReceiver(tc.cfg);
        end
    end

    methods (Test)
        function filterPassesOneSideOnly(tc)
            h = tc.rx.h;
            n = (0:numel(h) - 1).' - (numel(h) - 1) / 2;
            gainDb = @(f) 20 * log10(abs(sum(h .* exp(-2i * pi * f * n / tc.rx.fsHigh))));
            tc.verifyLessThan(abs(gainDb(1.9e6)), 0.01);
            for f = [-0.5e6, -1.9e6, -3.3e6, 5e6, 20e6]
                tc.verifyLessThan(gainDb(f), -60);
            end
        end

        function burstEnergyMatchesClosedForm(tc)
            for ds = [2e12, 10e12, 40e12]
                uCross = 16e-6;
                span = tc.rx.aaStop / ds;
                [~, s] = fmcw.interferenceBurst(tc.rx, uCross - span, uCross + span, ds, ...
                    uCross, 0.3, tc.cfg.adcSamples);
                expected = (tc.rx.fHi - tc.rx.fLo) / ds * tc.rx.fs;
                tc.verifyEqual(sum(abs(s) .^ 2) / expected, 0.976, 'AbsTol', 0.01);
            end
        end

        function receiversSeePlaneWavePhase(tc)
            it = struct('slope', 40e12, 'ramp', 30e-6, 'period', 47e-6, 'startTime', 3e-6, ...
                'startOffset', -200e6, 'azimuthDeg', 25);
            U = fmcw.unitInterference(tc.cfg, tc.rx, it, []);
            u0 = U(:, :, 1, :);
            u1 = U(:, :, 2, :);
            hit = abs(u0) > 0.1;
            tc.verifyGreaterThan(nnz(hit), 0);
            tc.verifyEqual(angle(u1(hit) ./ u0(hit)), ...
                pi * sind(25) * ones(nnz(hit), 1), 'AbsTol', 1e-9);
        end

        function injectScalesToInr(tc)
            rng(3);
            clean = single((randn(tc.cfg.frameShape) + 1i * randn(tc.cfg.frameShape)));
            it = struct('slope', 40e12, 'ramp', 30e-6, 'period', 47e-6, 'startTime', 3e-6, ...
                'startOffset', -200e6, 'azimuthDeg', 0);
            U = fmcw.unitInterference(tc.cfg, tc.rx, it, []);
            [frame, mask] = fmcw.injectInterference(clean, U, 20, 2);
            tc.verifyEqual(double(frame) - double(clean), sqrt(200) * U, 'AbsTol', 1e-4);
            tc.verifyEqual(mask(:, :, 1, :), mean(abs(sqrt(200) * U) .^ 2, 3) > 2);
        end

        function noiseEstimate(tc)
            rng(11);
            frames = cell(1, 3);
            for i = 1:3
                frames{i} = single((randn(tc.cfg.frameShape) + 1i * randn(tc.cfg.frameShape)) ...
                    * sqrt(3 / 2));
            end
            tc.verifyEqual(fmcw.noisePowerEstimate(frames, tc.rx), 3, 'RelTol', 0.02);
        end

        function burgPredictsATone(tc)
            n = (0:63).';
            x = exp(1i * 0.3 * n);
            a = fmcw.burgAr(x(1:48), 1);
            tc.verifyEqual(a, [1, -exp(1i * 0.3)], 'AbsTol', 1e-10);
        end

        function arFillsAGapInTwoTones(tc)
            n = (0:tc.cfg.adcSamples - 1).';
            x = exp(1i * 0.3 * n) + 0.5 * exp(-1i * 1.1 * n + 0.4i);
            frame = single(repmat(x, [1, 3, tc.cfg.nRx, tc.cfg.nTx]));
            mask = false(size(frame));
            mask(61:70, :, :, :) = true;
            out = fmcw.mitigateAR(frame, mask, 8, 32);
            tc.verifyEqual(double(out(61:70, :, :, :)), double(frame(61:70, :, :, :)), 'AbsTol', 1e-3);
            tc.verifyEqual(out(1:60, :, :, :), frame(1:60, :, :, :));
        end

        function linearIsExactOnALine(tc)
            n = (0:tc.cfg.adcSamples - 1).';
            frame = single(repmat((1 + 2i) * n + 3, [1, 2, tc.cfg.nRx, tc.cfg.nTx]));
            mask = false(size(frame));
            mask(41:52, :, :, :) = true;
            out = fmcw.mitigateLinear(frame, mask);
            tc.verifyEqual(double(out), double(frame), 'AbsTol', 1e-3);
        end

        function taperWeights(tc)
            frame = single(ones(20, 1, 1, 1));
            mask = false(size(frame));
            mask(11) = true;
            out = double(fmcw.mitigateTaper(frame, mask, 3));
            tc.verifyEqual(out(11), 0);
            tc.verifyEqual(out(10), 0.5 - 0.5 * cos(pi / 4), 'AbsTol', 1e-6);
            tc.verifyEqual(out(7), 1);
            tc.verifyEqual(out(10:-1:8), out(12:14), 'AbsTol', 1e-6);
        end

        function detectorsFindStrongBursts(tc)
            rng(4);
            target = struct('rangeM', 10, 'speedMps', 2, 'azimuthDeg', 5, 'snrDb', 10);
            clean = fmcw.simulateFrame(tc.cfg, target, 1);
            it = struct('slope', 40e12, 'ramp', 30e-6, 'period', 47e-6, 'startTime', 3e-6, ...
                'startOffset', -200e6, 'azimuthDeg', -20);
            U = fmcw.unitInterference(tc.cfg, tc.rx, it, []);
            frame = fmcw.injectInterference(clean, U, 30, 1);
            strong = mean(abs(sqrt(1000) * U) .^ 2, 3) > 100;
            for method = {'chip', 'residual'}
                if strcmp(method{1}, 'chip')
                    m = fmcw.detectBursts(frame, 'chip', 2, 1);
                else
                    m = fmcw.detectBursts(frame, 'residual', 3, 1);
                end
                m1 = m(:, :, 1, :);
                tc.verifyGreaterThanOrEqual(mean(m1(strong)), 0.9, method{1});
            end
        end
    end
end
