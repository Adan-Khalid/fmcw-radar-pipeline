function C = interferenceCrossings(cfg, rx, its)
%INTERFERENCECROSSINGS Every (our chirp, their ramp) pair whose beat is within the anti-alias band.
%   C = fmcw.interferenceCrossings(cfg, rx, its)
%     its  struct array of interferers with fields slope (Hz/s), ramp (s), period (s),
%          startTime (s, one of its ramp starts from our frame start), startOffset (Hz,
%          its ramp start frequency minus ours) and azimuthDeg
%   C has one row per crossing, in the same order as crossings() in
%   src/fmcwpipe/interference.py:
%     [slot interferer uStart uEnd slopeDiff uCross]
%   slot (j = loop * nTx + tx) and interferer count from 0, as in Python; u is the time
%   from our chirp's first sample. Our slot j starts at j * chirpDuration, and sample n
%   is at n / fs with frequency f0 + S n / fs. The beat is
%     fb(u) = (f0 + S u) - (f0 + startOffset + S_i (u - tau)) = (S - S_i) (u - uCross).

nSlots = cfg.loops * cfg.nTx;
tSlot = (0:nSlots - 1).' * cfg.chirpDuration;
window = cfg.adcSamples / cfg.sampleRate;
loW = -rx.padS;
hiW = window + rx.padS;
C = zeros(0, 6);
for i = 1:numel(its)
    it = its(i);
    ds = cfg.slope - it.slope;
    mLo = ceil((tSlot + loW - it.ramp - it.startTime) / it.period);
    mHi = floor((tSlot + hiW - it.startTime) / it.period);
    for q = 0:max(mHi - mLo)
        m = mLo + q;
        ok = m <= mHi;
        tau = it.startTime + m * it.period - tSlot;   % their ramp start, in u
        uCross = (it.startOffset - it.slope * tau) / ds;
        halfSpan = rx.aaStop / abs(ds);
        u0 = max(max(loW, tau), uCross - halfSpan);
        u1 = min(min(hiW, tau + it.ramp), uCross + halfSpan);
        j = find(ok & (u1 > u0));
        k = numel(j);
        C = [C; [j - 1, repmat(i - 1, k, 1), u0(j), u1(j), repmat(ds, k, 1), uCross(j)]]; %#ok<AGROW>
    end
end
end
