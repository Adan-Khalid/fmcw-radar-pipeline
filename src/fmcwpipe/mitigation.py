"""Find interference bursts in the raw samples and repair them (docs/DECISIONS.md D17, D18).

Everything here works on a frame of shape (samples, loops, RX, TX) before the range
window. A mask has the same shape and is True where a sample is flagged; a burst
reaches all receivers of a chirp at the same time, so masks are the same on every
receiver, and the repairs require that.

Detectors:
  detect_chip      thresholds on |x| and |x_n - x_(n-1)| relative to the chirp's mean,
                   as TI describes for its radar hardware accelerator (SWRA725)
  detect_residual  targets removed first (strong range bins), then a threshold on
                   the residual relative to its median
Repairs:
  repair_zero      flagged samples set to zero
  repair_taper     zeroing with a raised-cosine ramp of L samples on each side
  repair_linear    straight line between the good samples around each gap
  repair_ar        autoregressive prediction (Burg) from both sides, cross-faded
"""

from __future__ import annotations

import numpy as np

# Masks ---------------------------------------------------------------------


def chirp_mask(mask: np.ndarray) -> np.ndarray:
    """(samples, loops, TX) view of a frame mask; checks it is the same on every receiver."""
    m = mask[:, :, 0, :]
    if not (mask == m[:, :, None, :]).all():
        raise ValueError("the mask must be the same on every receiver of a chirp")
    return m


def frame_mask(m: np.ndarray, n_rx: int) -> np.ndarray:
    """Frame-shaped mask from a (samples, loops, TX) mask."""
    return np.repeat(m[:, :, None, :], n_rx, axis=2)


def widen(m: np.ndarray, w: int) -> np.ndarray:
    """Flag w more samples on each side of every flagged run (along axis 0)."""
    out = m.copy()
    for s in range(1, w + 1):
        out[s:] |= m[:-s]
        out[:-s] |= m[s:]
    return out


def runs(m: np.ndarray) -> list[tuple[int, int]]:
    """[(start, stop), ...] of the True runs of a 1-D mask (stop not included)."""
    d = np.diff(np.concatenate(([0], m.astype(np.int8), [0])))
    return list(zip(np.nonzero(d == 1)[0].tolist(), np.nonzero(d == -1)[0].tolist(), strict=True))


def mask_counts(detected: np.ndarray, truth: np.ndarray) -> tuple[int, int, int]:
    """(true positives, false positives, false negatives) in samples per chirp."""
    d, t = chirp_mask(detected), chirp_mask(truth)
    return int((d & t).sum()), int((d & ~t).sum()), int((~d & t).sum())


# Detectors -----------------------------------------------------------------


def chip_statistics(frame: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """|x| and |x_n - x_(n-1)|, summed over receivers, each over its chirp's mean.

    Returns two arrays of shape (samples, loops, TX).
    """
    mag = np.abs(frame).sum(axis=2)
    diff = np.empty_like(mag)
    diff[1:] = np.abs(np.diff(frame, axis=0)).sum(axis=2)
    diff[0] = diff[1]
    return mag / mag.mean(axis=0, keepdims=True), diff / diff.mean(axis=0, keepdims=True)


def detect_chip(frame: np.ndarray, k: float, w: int) -> np.ndarray:
    """Chip-style detector: flag samples above k times the chirp's mean, widen by w."""
    amp, diff = chip_statistics(frame)
    return frame_mask(widen((amp > k) | (diff > k), w), frame.shape[2])


def residual_magnitude(frame: np.ndarray, target_factor: float = 4.0) -> np.ndarray:
    """|x| summed over receivers after the target range bins are set to zero.

    Returns shape (samples, loops, TX); see residual_statistic.
    """
    spec = np.fft.fft(frame, axis=0)
    p_med = np.median(np.abs(spec) ** 2, axis=1)  # (samples, RX, TX)
    keep = p_med <= target_factor * np.median(p_med, axis=0, keepdims=True)
    return np.abs(np.fft.ifft(spec * keep[:, None], axis=0)).sum(axis=2)


def residual_statistic(frame: np.ndarray, target_factor: float = 4.0) -> np.ndarray:
    """Residual magnitude after removing targets, over its typical level at that sample.

    Targets stay in the same range bin for a whole frame, bursts hit only some chirps,
    so a range bin whose median power over the chirps is above target_factor times
    the median over all bins (per channel) holds a target and is set to zero before
    going back to samples. The residual, summed over receivers, is then divided by its
    median over the frame's chirps (same transmitter) at the same sample position: the
    recordings start every chirp with a short settling transient that is the same in
    every chirp, while a burst sits at a given position in only a few chirps
    (reports/interference/chirp_start.csv). Returns shape (samples, loops, TX).
    """
    s = residual_magnitude(frame, target_factor)
    ref = np.median(s, axis=1, keepdims=True)
    return s / np.maximum(ref, np.finfo(float).tiny)


def detect_residual(frame: np.ndarray, k: float, w: int, target_factor: float = 4.0):
    """Residual detector: flag samples above k times the residual's typical level at that
    sample position, widen by w."""
    return frame_mask(widen(residual_statistic(frame, target_factor) > k, w), frame.shape[2])


# Repairs -------------------------------------------------------------------


def repair_zero(frame: np.ndarray, mask: np.ndarray) -> np.ndarray:
    chirp_mask(mask)
    return np.where(mask, 0, frame).astype(frame.dtype)


def taper_weights(m: np.ndarray, length: int) -> np.ndarray:
    """Weights along axis 0: 0 on flagged samples, a raised-cosine ramp over the
    `length` samples next to them, 1 further away."""
    n = m.shape[0]
    far = n + length + 1
    dist = np.full(m.shape, far, dtype=np.int64)
    last = np.full(m.shape[1:], -far, dtype=np.int64)
    for i in range(n):
        last = np.where(m[i], i, last)
        dist[i] = i - last
    nxt = np.full(m.shape[1:], 2 * far, dtype=np.int64)
    for i in range(n - 1, -1, -1):
        nxt = np.where(m[i], i, nxt)
        dist[i] = np.minimum(dist[i], nxt - i)
    ramp = 0.5 - 0.5 * np.cos(np.pi * dist / (length + 1))
    return np.where(dist == 0, 0.0, np.where(dist <= length, ramp, 1.0))


def repair_taper(frame: np.ndarray, mask: np.ndarray, length: int) -> np.ndarray:
    w = taper_weights(chirp_mask(mask), length)
    return (frame * w[:, :, None, :]).astype(frame.dtype)


def gaps(m: np.ndarray):
    """Every gap of a (samples, loops, TX) mask, as arrays with one entry per gap.

    Returns (loop, tx, start, stop, good_before, good_after): the gap covers samples
    start .. stop - 1 of chirp (loop, tx), with good_before good samples between it
    and the previous gap (or the chirp's start) and good_after up to the next one.
    """
    n = m.shape[0]
    mt = np.moveaxis(m, 0, -1)  # (loops, TX, samples)
    edge = np.zeros(mt.shape[:-1] + (1,), dtype=np.int8)
    d = np.diff(np.concatenate([edge, mt.astype(np.int8), edge], axis=-1), axis=-1)
    loop, tx, start = np.nonzero(d == 1)  # C order: by chirp, then sample
    stop = np.nonzero(d == -1)[2]
    chirp = loop * m.shape[2] + tx
    same_prev = np.r_[False, chirp[1:] == chirp[:-1]]
    same_next = np.r_[chirp[:-1] == chirp[1:], False]
    prev_stop = np.where(same_prev, np.r_[0, stop[:-1]], 0)
    next_start = np.where(same_next, np.r_[start[1:], n], n)
    return loop, tx, start, stop, start - prev_stop, next_start - stop


def _gap_positions(start: np.ndarray, stop: np.ndarray):
    """(gap index, position inside the gap) for every flagged sample."""
    g = stop - start
    gap = np.repeat(np.arange(len(g)), g)
    pos = np.arange(g.sum()) - np.repeat(np.cumsum(g) - g, g)
    return gap, pos


def _linear_values(frame, loop, tx, start, stop, gap, pos) -> np.ndarray:
    """Straight line across each gap between its neighbouring samples, (flagged, RX)."""
    n = frame.shape[0]
    has_l, has_r = start > 0, stop < n
    left = frame[np.maximum(start - 1, 0), loop, :, tx].astype(np.complex128)
    right = frame[np.minimum(stop, n - 1), loop, :, tx].astype(np.complex128)
    left, right = (
        np.where(has_l[:, None], left, right),
        np.where(has_r[:, None], right, left),
    )
    none = ~(has_l | has_r)
    left[none] = 0
    right[none] = 0
    t = ((pos + 1) / (stop - start + 1)[gap])[:, None]
    return left[gap] * (1 - t) + right[gap] * t


def repair_linear(frame: np.ndarray, mask: np.ndarray) -> np.ndarray:
    """Each gap filled with a straight line from the good sample before it to the good
    sample after it (complex); at a chirp edge the nearest good sample is held."""
    loop, tx, start, stop, _, _ = gaps(chirp_mask(mask))
    out = frame.copy()
    if len(start):
        gap, pos = _gap_positions(start, stop)
        vals = _linear_values(frame, loop, tx, start, stop, gap, pos)
        out[start[gap] + pos, loop[gap], :, tx[gap]] = vals
    return out


def burg(x: np.ndarray, order: int, first: np.ndarray | None = None) -> np.ndarray:
    """AR coefficients by Burg's method, one model per row of x (complex).

    first: index of each row's first valid sample (the rows are right-aligned, so
    samples before it are ignored); default 0. Returns a of shape (rows, order + 1)
    with a[:, 0] = 1; the prediction is x[n] = -sum_{i=1..order} a[i] x[n - i].
    Every reflection coefficient has magnitude at most 1, so the predictor is stable.
    """
    x = np.asarray(x, dtype=np.complex128)
    rows = x.shape[0]
    first = np.zeros(rows, dtype=np.int64) if first is None else np.asarray(first)
    a = np.ones((rows, 1), dtype=np.complex128)
    f = x.copy()
    b = x.copy()
    for _ in range(order):
        ff, bb = f[:, 1:], b[:, :-1]
        # after each order the arrays lose their first element, so the pairs that use
        # only valid samples are always those at positions >= first
        valid = np.arange(ff.shape[1])[None, :] >= first[:, None]
        num = -2.0 * np.sum(ff * np.conj(bb) * valid, axis=1)
        den = np.sum((np.abs(ff) ** 2 + np.abs(bb) ** 2) * valid, axis=1)
        k = np.divide(num, den, out=np.zeros_like(num), where=den > 0)
        a_ext = np.concatenate([a, np.zeros((rows, 1), dtype=np.complex128)], axis=1)
        a = a_ext + k[:, None] * np.conj(a_ext[:, ::-1])
        f, b = ff + k[:, None] * bb, bb + np.conj(k)[:, None] * ff
    return a


def ar_predict(history: np.ndarray, a: np.ndarray, steps: int) -> np.ndarray:
    """Continue each row of `history` by `steps` samples with AR coefficients a."""
    p = a.shape[1] - 1
    buf = np.concatenate(
        [history[:, -p:], np.zeros((history.shape[0], steps), dtype=np.complex128)], axis=1
    )
    coef = a[:, 1:][:, ::-1]  # a[p] ... a[1], to line up with buf[n - p : n]
    for i in range(steps):
        buf[:, p + i] = -np.sum(coef * buf[:, i : p + i], axis=1)
    return buf[:, p:]


def repair_ar(frame: np.ndarray, mask: np.ndarray, order: int, context: int) -> np.ndarray:
    """Each gap predicted from up to `context` good samples on each side.

    An AR model of `order` is fitted by Burg's method to each side that has at least
    2 x order good samples (one model per receiver); the left side predicts forward,
    the right side, time-reversed, predicts backward, and the two are blended with a
    linear cross-fade across the gap. With neither side usable, the gap is filled by
    linear interpolation. All gaps of a frame are handled at once.
    """
    loop, tx, start, stop, n_left, n_right = gaps(chirp_mask(mask))
    out = frame.copy()
    if len(start) == 0:
        return out
    n_s, n_rx = frame.shape[0], frame.shape[2]
    n_gaps = len(start)
    n_left, n_right = np.minimum(n_left, context), np.minimum(n_right, context)
    g = stop - start
    j = np.arange(context)

    def contexts(idx):
        # (gaps, context) sample indices -> (gaps * RX, context) rows
        x = frame[np.clip(idx, 0, n_s - 1), loop[:, None], :, tx[:, None]]
        return x.transpose(0, 2, 1).reshape(n_gaps * n_rx, context).astype(np.complex128)

    left = contexts(start[:, None] - context + j)  # right-aligned at the gap
    right = contexts(stop[:, None] + context - 1 - j)  # reversed, right-aligned at the gap
    steps = int(g.max())
    first_l = np.repeat(context - n_left, n_rx)
    first_r = np.repeat(context - n_right, n_rx)
    fwd = ar_predict(left, burg(left, order, first_l), steps).reshape(n_gaps, n_rx, steps)
    bwd = ar_predict(right, burg(right, order, first_r), steps).reshape(n_gaps, n_rx, steps)

    gap, pos = _gap_positions(start, stop)
    use_l = (n_left >= 2 * order)[gap][:, None]
    use_r = (n_right >= 2 * order)[gap][:, None]
    f_vals = fwd[gap, :, pos]  # (flagged, RX)
    b_vals = bwd[gap, :, g[gap] - 1 - pos]  # the backward prediction runs from the gap's end
    alpha = ((pos + 1) / (g[gap] + 1))[:, None]
    lin = _linear_values(frame, loop, tx, start, stop, gap, pos)
    vals = np.where(
        use_l & use_r,
        (1 - alpha) * f_vals + alpha * b_vals,
        np.where(use_l, f_vals, np.where(use_r, b_vals, lin)),
    )
    out[start[gap] + pos, loop[gap], :, tx[gap]] = vals
    return out


REPAIRS = ("zero", "taper", "linear", "ar")


def repair(frame: np.ndarray, mask: np.ndarray, name: str, **kw) -> np.ndarray:
    """Dispatch by name: zero, taper (length), linear, ar (order, context)."""
    if name == "zero":
        return repair_zero(frame, mask)
    if name == "taper":
        return repair_taper(frame, mask, kw["length"])
    if name == "linear":
        return repair_linear(frame, mask)
    if name == "ar":
        return repair_ar(frame, mask, kw["order"], kw["context"])
    raise ValueError(f"unknown repair '{name}'")
