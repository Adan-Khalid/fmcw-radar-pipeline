function run_all()
%RUN_ALL Run the MATLAB tests, then every study, one after another.
%   How to run it in MATLAB Online:
%   1. On your computer, run "uv run python scripts/export_for_matlab.py" and
%      "uv run python scripts/export_interference_for_matlab.py". They write the folder
%      data/export/ with matlab_crosscheck.mat, interference_crosscheck.mat and one
%      recorded frame plus its label file.
%   2. In MATLAB Drive, make a folder (for example fmcw-radar-pipeline) and upload into it,
%      keeping the folder names: matlab/, configs/, data/export/ and reports/limits/.
%   3. In MATLAB Online, open fmcw-radar-pipeline/matlab and type:  run_all
%   4. Figures and tables are written to fmcw-radar-pipeline/reports/matlab/. Download
%      that folder into the repository's reports/matlab/ and keep the printed output.
%   One study that fails prints its error and the others still run. The whole run
%   takes well under MATLAB Online's 15-minute limit.

here = fileparts(mfilename('fullpath'));
addpath(here);   % makes the +fmcw package visible

fprintf('\n=== Tests ===\n');
try
    results = runtests(fullfile(here, 'tests'));
    disp(table(results));
    fprintf('%d passed, %d failed, %d incomplete\n', sum([results.Passed]), ...
        sum([results.Failed]), sum([results.Incomplete]));
catch err
    fprintf('Tests could not run: %s\n', err.message);
end

studies = {'study_requirements', 'study_simulated_frame', 'study_real_frame', ...
    'study_crosscheck_python', 'study_toolbox_crosscheck', 'study_interference'};
for i = 1:numel(studies)
    fprintf('\n=== %s ===\n', studies{i});
    try
        runOne(fullfile(here, 'studies', [studies{i} '.m']));
    catch err
        fprintf('FAILED: %s\n', err.message);
        if ~isempty(err.stack)
            fprintf('  at %s, line %d\n', err.stack(1).name, err.stack(1).line);
        end
    end
end
end

function runOne(scriptFile)
% Each study runs in its own workspace, so the studies cannot disturb each other.
run(scriptFile);
end
