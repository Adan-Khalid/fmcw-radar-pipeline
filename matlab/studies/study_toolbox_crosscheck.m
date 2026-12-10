%STUDY_TOOLBOX_CROSSCHECK Compare fmcw.caCfar2d with the Phased Array System Toolbox CFAR.
%   NEEDS A LICENCE: phased.CFARDetector2D is part of the Phased Array System Toolbox,
%   which needs its own licence (for example a trial). Without it this
%   study prints a skip message and does nothing.
%
%   Uses the same power map as the Python cross-check (data/export/matlab_crosscheck.mat)
%   or, if that file is missing, a simulated frame. Only cells far enough from the edges
%   to have a full training window are compared, because the toolbox detector does not
%   pad the edges. Both use the same threshold factor (fmcw.caAlpha), so the detections
%   and thresholds should agree exactly. Saves reports/matlab/toolbox_crosscheck.csv and
%   prints PASS when every decision agrees and the thresholds differ by less than 1e-5.

hasToolbox = license('test', 'Phased_Array_System_Toolbox') && ...
    ~isempty(which('phased.CFARDetector2D'));
if ~hasToolbox
    fprintf('Skipped: needs the Phased Array System Toolbox.\n');
    fmcw.logResult('study_toolbox_crosscheck', 'SKIP', NaN, '', ...
        'the Phased Array System Toolbox was not installed or not licensed in this run');
else
    cfg = fmcw.radarConfig();
    file = fullfile(fmcw.repoRoot(), 'data', 'export', 'matlab_crosscheck.mat');
    if isfile(file)
        D = load(file, 'adcData');
        frame = single(D.adcData);
        source = 'recorded frame';
    else
        targets = struct('rangeM', {6, 14}, 'speedMps', {-2, 1.5}, 'azimuthDeg', {-25, 10}, ...
            'snrDb', {-10, -10});
        frame = fmcw.simulateFrame(cfg, targets, 1, 1, false);
        source = 'simulated frame';
    end
    s = fmcw.pipelineSettings();
    [~, power] = fmcw.processFrame(frame, cfg, s, 0);

    a = s.guard + s.train;
    n = prod(2 * a + 1) - prod(2 * s.guard + 1);
    alpha = fmcw.caAlpha(n, s.pfa, cfg.nVirtual);
    detector = phased.CFARDetector2D('Method', 'CA', 'GuardBandSize', s.guard, ...
        'TrainingBandSize', s.train, 'ThresholdFactor', 'Custom', ...
        'CustomThresholdFactor', alpha, 'ThresholdOutputPort', true);

    [nR, nD] = size(power);
    [rr, dd] = ndgrid(a(1) + 1:nR - a(1), a(2) + 1:nD - a(2));   % cells with a full window
    cut = [rr(:)'; dd(:)'];
    [detToolbox, thrToolbox] = detector(double(power), cut);

    [myMask, myThr] = fmcw.caCfar2d(power, s.guard, s.train, s.pfa, cfg.nVirtual);
    lin = sub2ind([nR nD], rr(:), dd(:));
    agree = mean(detToolbox(:) == myMask(lin));
    thrDiff = max(abs(thrToolbox(:) - double(myThr(lin))) ./ double(myThr(lin)));
    fprintf('CA-CFAR on the %s, %d cells compared\n', source, numel(lin));
    fprintf('Detections: toolbox %d, fmcw.caCfar2d %d, same decision in %.4f %% of cells\n', ...
        nnz(detToolbox), nnz(myMask(lin)), 100 * agree);
    fprintf('Largest relative threshold difference: %.2g\n', thrDiff);
    ok = agree == 1 && thrDiff < 1e-5;
    outDir = fullfile(fmcw.repoRoot(), 'reports', 'matlab');
    if ~isfolder(outDir)
        mkdir(outDir);
    end
    writetable(table(numel(lin), nnz(detToolbox), nnz(myMask(lin)), agree, thrDiff, ok, ...
        'VariableNames', {'cells', 'detections_toolbox', 'detections_fmcw', ...
        'same_decision_share', 'threshold_rel_diff', 'pass'}), ...
        fullfile(outDir, 'toolbox_crosscheck.csv'));
    if ok
        status = 'PASS';
    else
        status = 'FAIL';
    end
    fprintf('MATLAB toolbox CFAR cross-check: %s\n', status);
    fmcw.logResult('study_toolbox_crosscheck', status, agree, 'share of cells', sprintf([ ...
        'CA-CFAR on the %s against phased.CFARDetector2D: same decision in %.4f %% of ' ...
        '%d cells, largest relative threshold difference %.2g'], source, 100 * agree, ...
        numel(lin), thrDiff));
end
