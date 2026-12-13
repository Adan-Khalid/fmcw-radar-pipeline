function run_all()
%RUN_ALL Run the MATLAB tests and every study, and save everything they report.
%   How to run it in MATLAB Online (details in matlab/README.md):
%   1. On your computer: "uv run python scripts/make_matlab_bundle.py" writes
%      data/export/fmcw_matlab_bundle.zip (code, settings, the exported frames and the
%      Python limits, in their repository folders).
%   2. Upload that zip to MATLAB Drive and, in the MATLAB Online command window, type:
%        unzip('fmcw_matlab_bundle.zip'); cd fmcw-radar-pipeline/matlab; run_all
%   3. Download fmcw-radar-pipeline/matlab_results.zip, the one file this run writes at
%      the end, and import it with "uv run python scripts/import_matlab_results.py".
%   Everything the run prints goes to reports/matlab/run_log.txt, starting with the MATLAB
%   version. reports/matlab/summary.csv gets one row per test and per study: name, PASS,
%   FAIL or SKIP, the key number and the reason. A study that fails is recorded as FAIL
%   with its error, and the others still run.
%   The results are meant to be published, so the run never prints licence details or the
%   list of installed products (no plain "ver"). The two optional toolboxes are checked
%   quietly, and only whether each was available is written down.

here = fileparts(mfilename('fullpath'));
addpath(here);   % makes the +fmcw package visible
root = fileparts(here);
outDir = fullfile(root, 'reports', 'matlab');
if ~isfolder(outDir)
    mkdir(outDir);
end
% Start clean, so the results hold this run only.
old = [dir(fullfile(outDir, '*.csv')); dir(fullfile(outDir, '*.png')); ...
    dir(fullfile(outDir, '*.txt')); dir(fullfile(outDir, '*.json'))];
for i = 1:numel(old)
    delete(fullfile(outDir, old(i).name));
end
resultsZip = fullfile(root, 'matlab_results.zip');
if isfile(resultsZip)
    delete(resultsZip);
end

logFile = fullfile(outDir, 'run_log.txt');
diary(logFile);
diaryGuard = onCleanup(@() diary('off'));
oldVisible = get(groot, 'defaultFigureVisible');
set(groot, 'defaultFigureVisible', 'off');   % figures are saved to files, not shown
visibleGuard = onCleanup(@() set(groot, 'defaultFigureVisible', oldVisible));
runStart = tic;

fprintf('FMCW radar pipeline, MATLAB run, %s\n', char(datetime('now', ...
    'Format', 'yyyy-MM-dd HH:mm:ss')));
fprintf('MATLAB %s on %s\n', version, computer);
manifestFile = fullfile(root, 'bundle_manifest.json');
if isfile(manifestFile)
    copyfile(manifestFile, fullfile(outDir, 'bundle_manifest.json'));
    try
        m = jsondecode(fileread(manifestFile));
        fprintf('Bundle made from commit %s on %s\n', m.commit, m.created);
    catch err
        fprintf('Bundle manifest could not be read: %s\n', err.message);
    end
else
    fprintf('No bundle_manifest.json next to matlab/ (files were not uploaded as the bundle)\n');
end
fprintf('\n=== Optional toolboxes ===\n');
writeEnvironment(fullfile(outDir, 'environment.csv'));

fprintf('\n=== Tests ===\n');
try
    results = runtests(fullfile(here, 'tests'));
    disp(table(results));
    for i = 1:numel(results)
        logTest(results(i));
    end
    fprintf('%d passed, %d failed, %d incomplete\n', sum([results.Passed]), ...
        sum([results.Failed]), sum([results.Incomplete]));
catch err
    fprintf('Tests could not run: %s\n', err.message);
    fmcw.logResult('tests', 'FAIL', NaN, '', ['tests could not run: ' err.message]);
end

studies = {'study_requirements', 'study_simulated_frame', 'study_real_frame', ...
    'study_crosscheck_python', 'study_toolbox_crosscheck', 'study_interference'};
for i = 1:numel(studies)
    fprintf('\n=== %s ===\n', studies{i});
    rowsBefore = summaryRows(outDir);
    t0 = tic;
    try
        runOne(fullfile(here, 'studies', [studies{i} '.m']));
        if summaryRows(outDir) == rowsBefore
            fmcw.logResult(studies{i}, 'FAIL', NaN, '', 'finished without recording a result');
        end
    catch err
        where = '';
        if ~isempty(err.stack)
            where = sprintf(' (at %s, line %d)', err.stack(1).name, err.stack(1).line);
        end
        fprintf('FAILED: %s%s\n', err.message, where);
        fmcw.logResult(studies{i}, 'FAIL', NaN, '', ['error: ' err.message where]);
    end
    fprintf('%s took %.1f s\n', studies{i}, toc(t0));
    close all
end

fprintf('\n=== Summary ===\n');
try
    S = readtable(fullfile(outDir, 'summary.csv'), 'TextType', 'char', 'Delimiter', ',');
    disp(S(:, {'name', 'status', 'key_number', 'unit'}));
    fprintf('%d PASS, %d FAIL, %d SKIP; whole run %.1f s\n', sum(strcmp(S.status, 'PASS')), ...
        sum(strcmp(S.status, 'FAIL')), sum(strcmp(S.status, 'SKIP')), toc(runStart));
catch err
    fprintf('Summary could not be shown (%s); summary.csv is still saved.\n', err.message);
end

% Close the log before packing it, then pack reports/matlab into one zip to download.
clear diaryGuard
% Error messages can hold the folder the run used; keep only paths inside the bundle.
hideFolder(logFile, root);
hideFolder(fullfile(outDir, 'summary.csv'), root);
zip(resultsZip, {fullfile('reports', 'matlab')}, root);
fprintf('Results packed in %s\n', resultsZip);
fprintf('Download that one file (right-click it in the Files panel, Download).\n');
end

function runOne(scriptFile)
% Each study runs in its own workspace, so the studies cannot disturb each other.
run(scriptFile);
end

function n = summaryRows(outDir)
% Number of lines in summary.csv so far (0 when it does not exist yet).
file = fullfile(outDir, 'summary.csv');
if ~isfile(file)
    n = 0;
    return
end
n = numel(splitlines(strtrim(fileread(file))));
end

function logTest(r)
% One summary row per test method, with the first line of a failure report.
if r.Failed
    status = 'FAIL';
elseif r.Incomplete
    status = 'SKIP';
else
    status = 'PASS';
end
reason = '';
if ~strcmp(status, 'PASS')
    try
        rec = r.Details.DiagnosticRecord;
        if ~isempty(rec)
            reason = char(rec(1).Report);
            reason = regexprep(reason, '[=\-]{5,}', ' ');
            reason = strtrim(regexprep(reason, '\s+', ' '));
            reason = reason(1:min(end, 300));
        end
    catch
        reason = 'see run_log.txt';
    end
end
fmcw.logResult(['test ' r.Name], status, r.Duration, 's', reason);
end

function writeEnvironment(file)
% The MATLAB version, and for each optional toolbox only whether it was available.
% Quiet checks only: plain "ver" would print the licence number and every product.
release = ['R' version('-release')];
product = {'MATLAB'; 'Phased Array System Toolbox'; 'Signal Processing Toolbox'};
versions = {version; ''; ''};
rel = {release; ''; ''};
available = {'yes'; ...
    yesNo(license('test', 'Phased_Array_System_Toolbox') && ...
    ~isempty(which('phased.CFARDetector2D'))); ...
    yesNo(exist('arburg', 'file') == 2 && exist('fillgaps', 'file') == 2)};
usedBy = {'every test and study'; ...
    'study_toolbox_crosscheck (records SKIP without it)'; ...
    'study_interference, two information lines only (arburg, fillgaps)'};
for i = 2:numel(product)
    fprintf('%s: %s\n', product{i}, available{i});
end
writetable(table(product, versions, rel, available, usedBy, 'VariableNames', ...
    {'product', 'version', 'release', 'available', 'used_by'}), file);
end

function text = yesNo(flag)
if flag
    text = 'yes';
else
    text = 'no';
end
end

function hideFolder(file, root)
% Replace the folder the bundle was unpacked in by "<bundle>" (both slash styles).
if ~isfile(file)
    return
end
fid = fopen(file, 'r', 'n', 'UTF-8');
text = fread(fid, '*char')';
fclose(fid);
clean = strrep(strrep(text, root, '<bundle>'), strrep(root, '\', '/'), '<bundle>');
if ~strcmp(clean, text)
    fid = fopen(file, 'w', 'n', 'UTF-8');
    fwrite(fid, clean, 'char');
    fclose(fid);
end
end
