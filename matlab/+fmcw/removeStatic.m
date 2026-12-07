function x = removeStatic(x, dim)
%REMOVESTATIC Subtract the mean over chirps: removes everything with zero Doppler.
%   x = fmcw.removeStatic(x) works on the output of fmcw.rangeFft, [range loops rx tx],
%   along dimension 2 (chirp loops). A static object has the same value in every chirp,
%   so its mean equals itself and it disappears; moving objects change phase from chirp
%   to chirp and keep almost all their power.

if nargin < 2
    dim = 2;
end
x = x - mean(x, dim);
end
