function s = readSettings(file)
%READSETTINGS Read a configs/pipeline_*.yaml file into a settings struct.
%   s = fmcw.readSettings(file) starts from fmcw.defaultSettings('baseline') and
%   overwrites every key found in the file. Only the simple "key: value" lines these
%   files use are understood: numbers, true/false, null, text, and short lists such as
%   [2, 2]. Text after # is a comment. A key that is not a known setting is an error,
%   as in the Python loader, so a typo cannot pass silently.

s = fmcw.defaultSettings('baseline');
text = fileread(file);
lines = regexp(text, '\r?\n', 'split');
for i = 1:numel(lines)
    line = lines{i};
    hash = strfind(line, '#');
    if ~isempty(hash)
        line = line(1:hash(1) - 1);
    end
    line = strtrim(line);
    if isempty(line)
        continue
    end
    tok = regexp(line, '^([A-Za-z_]\w*)\s*:\s*(.*)$', 'tokens', 'once');
    if isempty(tok)
        continue
    end
    key = tok{1};
    if ~isfield(s, key)
        error('fmcw:settings', '%s: unknown setting ''%s''.', file, key);
    end
    s.(key) = parseValue(strtrim(tok{2}));
end
end

function v = parseValue(text)
% Turn the text after "key:" into a MATLAB value.
if startsWith(text, '[') && endsWith(text, ']')
    inner = strtrim(text(2:end - 1));
    if isempty(inner)
        v = [];
    else
        v = str2double(strtrim(strsplit(inner, ',')));
    end
elseif any(strcmpi(text, {'true', 'false'}))
    v = strcmpi(text, 'true');
elseif any(strcmpi(text, {'null', '~', ''}))
    v = [];
else
    num = str2double(text);
    if ~isnan(num)
        v = num;
    else
        v = regexprep(text, '^["'']|["'']$', '');  % drop surrounding quotes
    end
end
end
