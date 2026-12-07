function root = repoRoot()
%REPOROOT Folder that holds matlab/, configs/, data/ and reports/.
%   This file is <root>/matlab/+fmcw/repoRoot.m, so the root is three levels up.
%   In MATLAB Online, upload matlab/ and configs/ into one folder; that folder is the root.

here = fileparts(mfilename('fullpath'));   % <root>/matlab/+fmcw
root = fileparts(fileparts(here));         % <root>
end
