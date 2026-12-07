function s = pipelineSettings(name)
%PIPELINESETTINGS Settings from configs/pipeline_<name>.yaml, shared with the Python code.
%   s = fmcw.pipelineSettings('hann_pad64') reads configs/pipeline_hann_pad64.yaml.
%   s = fmcw.pipelineSettings() uses 'final' if configs/pipeline_final.yaml exists,
%   otherwise 'hann_pad64'.
%   If the configs folder was not uploaded next to the matlab folder, the built-in
%   values of fmcw.defaultSettings are used and a warning says so.

configDir = fullfile(fmcw.repoRoot(), 'configs');
if nargin < 1 || isempty(name)
    if isfile(fullfile(configDir, 'pipeline_final.yaml'))
        name = 'final';
    else
        name = 'hann_pad64';
    end
end

file = fullfile(configDir, ['pipeline_' name '.yaml']);
if isfile(file)
    s = fmcw.readSettings(file);
else
    warning('fmcw:noConfig', '%s not found; using the built-in settings ''%s''.', file, name);
    s = fmcw.defaultSettings(name);
end
end
