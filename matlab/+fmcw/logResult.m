function logResult(name, status, value, unit, reason)
%LOGRESULT Add one row to reports/matlab/summary.csv.
%   fmcw.logResult(name, status, value, unit, reason)
%     name    test or study name, for example 'study_simulated_frame'
%     status  'PASS', 'FAIL' or 'SKIP'
%     value   the key number of the check (NaN when there is none)
%     unit    unit of value, for example 'm' or 'relative' ('' when there is none)
%     reason  one line on what was checked, or why it failed or was skipped
%   The file gets a header the first time. run_all deletes it at the start of a run, so
%   one run gives one summary. Text is quoted, so commas inside it are safe.

if nargin < 3 || isempty(value)
    value = NaN;
end
if nargin < 4
    unit = '';
end
if nargin < 5
    reason = '';
end
status = upper(char(status));
if ~any(strcmp(status, {'PASS', 'FAIL', 'SKIP'}))
    error('fmcw:logResult', 'Status must be PASS, FAIL or SKIP, not ''%s''.', status);
end

outDir = fullfile(fmcw.repoRoot(), 'reports', 'matlab');
if ~isfolder(outDir)
    mkdir(outDir);
end
file = fullfile(outDir, 'summary.csv');
isNew = ~isfile(file);
fid = fopen(file, 'a');
if fid < 0
    error('fmcw:logResult', 'Cannot write %s.', file);
end
closer = onCleanup(@() fclose(fid));
if isNew
    fprintf(fid, 'name,status,key_number,unit,reason\n');
end
if isnan(value)
    valueText = '';
else
    valueText = sprintf('%.6g', double(value));
end
fprintf(fid, '%s,%s,%s,%s,%s\n', quoted(name), status, valueText, quoted(unit), ...
    quoted(reason));
fprintf('[summary] %-36s %s  %s\n', char(name), status, char(reason));
end

function out = quoted(txt)
% One line, with any double quote doubled, inside double quotes (RFC 4180).
txt = char(txt);
txt = regexprep(txt, '\s+', ' ');
txt = strrep(strtrim(txt), '"', '""');
out = ['"' txt '"'];
end
