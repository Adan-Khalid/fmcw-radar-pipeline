function frame = loadFrame(file)
%LOADFRAME One recorded frame as single precision complex, size [samples loops rx tx].
%   frame = fmcw.loadFrame(file) reads the variable adcData from one radar_raw_frame
%   MAT file (128 x 255 x 4 x 2 for these recordings).

data = load(file, 'adcData');
frame = single(data.adcData);
if ndims(frame) ~= 4
    error('fmcw:frame', '%s: expected a 4-D adcData array, got size %s.', file, ...
        mat2str(size(frame)));
end
end
