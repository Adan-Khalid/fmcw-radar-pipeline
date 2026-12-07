function T = loadLabels(file)
%LOADLABELS Labelled objects of one frame as a table: uid, cls, px, py, wid, len.
%   T = fmcw.loadLabels(file) reads one text_labels CSV (no header row). A missing or
%   empty file means no labelled object and gives an empty table. Some files write
%   whole numbers as 12.00, so uid and cls are rounded.
%   px is lateral (+x to the right), py is forward, wid and len are the box size, in metres.
%   Class codes: 0 pedestrian, 2 car, 3 motorbike, 5 bus, 7 truck, 80 cyclist.

names = {'uid', 'cls', 'px', 'py', 'wid', 'len'};
M = zeros(0, 6);
if isfile(file)
    info = dir(file);
    if info.bytes > 0
        M = readmatrix(file, 'FileType', 'text', 'Delimiter', ',', 'NumHeaderLines', 0);
        if isempty(M)
            M = zeros(0, 6);
        else
            M = M(:, 1:6);
        end
    end
end
T = array2table(M, 'VariableNames', names);
T.uid = round(T.uid);
T.cls = round(T.cls);
end
