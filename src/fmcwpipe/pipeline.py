"""The whole chain for one frame: raw ADC samples in, point cloud out, with timing."""

from __future__ import annotations

import time
from dataclasses import dataclass, field, fields
from pathlib import Path

import numpy as np
import yaml

from .cfar import ca_cfar_2d, local_maxima, os_cfar_2d, peak_grouping
from .config import RadarConfig
from .io import frame_number, frame_paths, load_frame
from .mimo import virtual_array
from .pointcloud import POINT_DTYPE, detections_to_points
from .rangedoppler import doppler_fft, range_axis, range_fft, remove_static

STAGES = ("range_fft", "doppler_fft", "cfar", "points")


@dataclass(frozen=True)
class Settings:
    """Processing choices. configs/pipeline_*.yaml hold the named sets."""

    name: str = "baseline"
    range_window: str = "rect"
    doppler_window: str = "rect"
    angle_window: str = "rect"
    range_nfft: int | None = None
    doppler_nfft: int | None = None
    angle_nfft: int = 8
    interpolate: bool = False
    coupling_correction: bool = False
    remove_static: bool = False
    cfar: str = "ca"
    guard: tuple[int, int] = (2, 2)
    train: tuple[int, int] = (8, 4)
    pfa: float = 1e-4
    os_rank_fraction: float = 0.75
    peak_grouping: bool = True
    tdm_correction: bool = False
    tx2_phase_offset_rad: float = 0.0
    min_range_m: float = 1.0


def load_settings(path: str | Path) -> Settings:
    with open(path, encoding="utf-8") as f:
        d = yaml.safe_load(f) or {}
    known = {f.name for f in fields(Settings)}
    unknown = set(d) - known
    if unknown:
        raise ValueError(f"{path}: unknown settings {sorted(unknown)}")
    for key in ("guard", "train"):
        if key in d:
            d[key] = tuple(int(v) for v in d[key])
    for key in ("pfa", "tx2_phase_offset_rad"):
        if key in d:
            d[key] = float(d[key])
    return Settings(**d)


@dataclass
class FrameResult:
    points: np.ndarray
    power: np.ndarray
    noise: np.ndarray
    mask: np.ndarray
    timings_s: dict = field(default_factory=dict)


def process_frame(
    frame: np.ndarray, cfg: RadarConfig, s: Settings, frame_no: int = 0
) -> FrameResult:
    """Range FFT, (clutter removal), Doppler FFT, CFAR, peak grouping, angle FFT, points."""
    t = [time.perf_counter()]
    rc = range_fft(frame, s.range_window, s.range_nfft)
    if s.remove_static:
        rc = remove_static(rc, axis=1)
    t.append(time.perf_counter())

    rdv = virtual_array(doppler_fft(rc, s.doppler_window, s.doppler_nfft))
    power = (np.abs(rdv) ** 2).sum(axis=-1).astype(np.float32)
    t.append(time.perf_counter())

    if s.cfar == "ca":
        mask, _, noise = ca_cfar_2d(power, s.guard, s.train, s.pfa, cfg.n_virtual)
    elif s.cfar == "os":
        # Peak grouping keeps only local maxima, so the slow order statistic is needed only there.
        cand = local_maxima(power) if s.peak_grouping else None
        mask, _, noise = os_cfar_2d(
            power, s.guard, s.train, s.pfa, cfg.n_virtual, s.os_rank_fraction, cand
        )
    else:
        raise ValueError(f"unknown CFAR '{s.cfar}'")
    mask[range_axis(cfg, power.shape[0]) < s.min_range_m, :] = False
    if s.peak_grouping:
        mask = peak_grouping(power, mask)
    t.append(time.perf_counter())

    points = detections_to_points(
        rdv,
        power,
        noise,
        mask,
        cfg,
        s.angle_nfft,
        s.angle_window,
        s.tdm_correction,
        s.interpolate,
        frame_no,
        s.coupling_correction,
        s.tx2_phase_offset_rad,
    )
    t.append(time.perf_counter())
    timings = {name: t[i + 1] - t[i] for i, name in enumerate(STAGES)}
    return FrameResult(points, power, noise, mask, timings)


def process_sequence(
    seq_dir: Path, cfg: RadarConfig, s: Settings, frame_step: int = 1, max_frames: int | None = None
):
    """Run every `frame_step`-th frame of a sequence.

    Returns (points of all frames with their frame number, timings table with one row
    per frame and columns load + STAGES, in seconds).
    """
    paths = frame_paths(seq_dir)[::frame_step]
    if max_frames is not None:
        paths = paths[:max_frames]
    all_points, rows = [], []
    for p in paths:
        t0 = time.perf_counter()
        frame = load_frame(p)
        t_load = time.perf_counter() - t0
        res = process_frame(frame, cfg, s, frame_number(p))
        all_points.append(res.points)
        rows.append([frame_number(p), t_load] + [res.timings_s[k] for k in STAGES])
    points = np.concatenate(all_points) if all_points else np.zeros(0, POINT_DTYPE)
    return points, np.array(rows, dtype=np.float64)
