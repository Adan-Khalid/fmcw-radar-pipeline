function sigma2 = noisePowerEstimate(frames, rx)
%NOISEPOWERESTIMATE Noise power per complex sample from frames processed without windows.
%   sigma2 = fmcw.noisePowerEstimate(frames, rx)
%     frames  cell array of frames [samples loops rx tx]
%   For white noise of power sigma^2 each range-Doppler cell has mean power
%   Ns * Nl * sigma^2 with an exponential spread (median = mean * log(2)), so
%   sigma^2 = median(|X|^2) / (Ns * Nl * log(2)), the median over all channels and
%   the range bins inside the band. Returns the median over the frames (D15).

values = zeros(numel(frames), 1);
for i = 1:numel(frames)
    f = double(frames{i});
    [ns, nl] = size(f, [1 2]);
    spec = fft(fft(f, [], 1), [], 2);
    df = rx.fs / ns;
    band = (ceil(rx.fLo / df):floor(rx.fHi / df)) + 1;   % bin b (0-based) is at b * df
    p = abs(spec(band, :, :, :)) .^ 2;
    values(i) = median(p(:)) / (ns * nl * log(2));
end
sigma2 = median(values);
end
