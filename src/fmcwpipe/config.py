"""Radar settings and the limits that follow from them.

All formulas are derived in docs/LEARNING.md, section 1.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from pathlib import Path

import yaml

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_RADAR_CONFIG = REPO_ROOT / "configs" / "radar.yaml"

# Share of the sampled band that the receiver's filters pass: TI gives the IF bandwidth
# as 0.9 x f_s in complex 1x mode and 0.9 x f_s / 2 for real samples (application
# report SWRA553A, section 2.1.1).
IF_BAND_FRACTION = 0.9


@dataclass(frozen=True)
class RadarConfig:
    """Chirp, frame and antenna settings of one radar recording (SI units)."""

    start_frequency_hz: float
    bandwidth_hz: float
    slope_hz_per_s: float
    chirp_duration_s: float
    adc_samples: int
    sample_rate_hz: float
    complex_samples: bool
    loops: int
    frame_period_s: float
    n_tx: int
    n_rx: int
    rx_spacing_wavelengths: float
    c: float = 299_792_458.0

    # Sampling and sweep -------------------------------------------------
    @property
    def sampling_time_s(self) -> float:
        """Time the ADC samples one chirp: N_s / f_s."""
        return self.adc_samples / self.sample_rate_hz

    @property
    def sampled_bandwidth_hz(self) -> float:
        """Bandwidth swept while the ADC samples: S * T_s. This sets range resolution."""
        return self.slope_hz_per_s * self.sampling_time_s

    @property
    def center_frequency_hz(self) -> float:
        """Centre of the sampled band, assuming sampling starts at the ramp start.

        The ADC start time is not published; a later start moves the centre up by
        at most a few hundred MHz, which changes speeds by under 0.6 %.
        """
        return self.start_frequency_hz + 0.5 * self.sampled_bandwidth_hz

    @property
    def wavelength_m(self) -> float:
        return self.c / self.center_frequency_hz

    @property
    def chirp_repetition_s(self) -> float:
        """Time between two chirps from the same transmitter (TDM-MIMO)."""
        return self.n_tx * self.chirp_duration_s

    @property
    def n_virtual(self) -> int:
        return self.n_tx * self.n_rx

    # Range --------------------------------------------------------------
    @property
    def range_resolution_m(self) -> float:
        """c / (2 B_s): two objects closer than this fall in one range bin."""
        return self.c / (2.0 * self.sampled_bandwidth_hz)

    @property
    def max_beat_frequency_hz(self) -> float:
        """Complex (I/Q) sampling keeps beat tones up to f_s, real sampling up to f_s / 2."""
        return self.sample_rate_hz if self.complex_samples else 0.5 * self.sample_rate_hz

    @property
    def max_range_m(self) -> float:
        """c f_b,max / (2 S): the end of the range axis (the sampling limit).

        The receiver's filters pass only the first 90 % of this band, so echoes
        beyond usable_range_m are attenuated.
        """
        return self.c * self.max_beat_frequency_hz / (2.0 * self.slope_hz_per_s)

    @property
    def usable_range_m(self) -> float:
        """0.9 c f_b,max / (2 S): the farthest range inside the receiver's IF band."""
        return IF_BAND_FRACTION * self.max_range_m

    # Speed --------------------------------------------------------------
    @property
    def speed_resolution_mps(self) -> float:
        """lambda / (2 N_loops T_c)."""
        return self.wavelength_m / (2.0 * self.loops * self.chirp_repetition_s)

    @property
    def max_speed_mps(self) -> float:
        """lambda / (4 T_c): the phase step between chirps stays within +-pi."""
        return self.wavelength_m / (4.0 * self.chirp_repetition_s)

    # Angle --------------------------------------------------------------
    @property
    def angle_resolution_deg(self) -> float:
        """lambda / (N_virtual d) at boresight, in degrees."""
        return math.degrees(1.0 / (self.n_virtual * self.rx_spacing_wavelengths))

    @property
    def max_angle_deg(self) -> float:
        """Widest angle without grating lobes: asin(lambda / (2 d))."""
        return math.degrees(math.asin(min(1.0, 0.5 / self.rx_spacing_wavelengths)))

    # Timing and data ----------------------------------------------------
    @property
    def active_time_s(self) -> float:
        """Time per frame spent sending chirps."""
        return self.loops * self.n_tx * self.chirp_duration_s

    @property
    def duty_cycle(self) -> float:
        return self.active_time_s / self.frame_period_s

    @property
    def frame_bytes(self) -> int:
        """Raw ADC data per frame with 16-bit I and Q words."""
        words = 2 if self.complex_samples else 1
        return self.adc_samples * self.loops * self.n_rx * self.n_tx * words * 2

    @property
    def frame_shape(self) -> tuple[int, int, int, int]:
        """(samples, chirp loops, RX, TX): the array order used everywhere."""
        return (self.adc_samples, self.loops, self.n_rx, self.n_tx)


def load_config(path: str | Path | None = None) -> RadarConfig:
    """Read configs/radar.yaml (or another file with the same keys)."""
    path = Path(path) if path is not None else DEFAULT_RADAR_CONFIG
    with open(path, encoding="utf-8") as f:
        d = yaml.safe_load(f)
    return RadarConfig(
        start_frequency_hz=float(d["carrier"]["start_frequency_hz"]),
        bandwidth_hz=float(d["carrier"]["bandwidth_hz"]),
        slope_hz_per_s=float(d["carrier"]["slope_hz_per_s"]),
        chirp_duration_s=float(d["chirp"]["duration_s"]),
        adc_samples=int(d["chirp"]["adc_samples"]),
        sample_rate_hz=float(d["chirp"]["sample_rate_hz"]),
        complex_samples=bool(d["chirp"]["complex_samples"]),
        loops=int(d["frame"]["loops"]),
        frame_period_s=float(d["frame"]["period_s"]),
        n_tx=int(d["antennas"]["n_tx"]),
        n_rx=int(d["antennas"]["n_rx"]),
        rx_spacing_wavelengths=float(d["antennas"]["rx_spacing_wavelengths"]),
        c=float(d["physics"]["speed_of_light_m_per_s"]),
    )


def limits_table(cfg: RadarConfig) -> list[dict]:
    """Every derived limit with its formula, for reports and the requirements table."""
    return [
        {
            "quantity": "ADC sampling time",
            "symbol": "T_s",
            "formula": "N_s / f_s",
            "value": cfg.sampling_time_s * 1e6,
            "unit": "us",
        },
        {
            "quantity": "Sampled bandwidth",
            "symbol": "B_s",
            "formula": "S * T_s",
            "value": cfg.sampled_bandwidth_hz / 1e6,
            "unit": "MHz",
        },
        {
            "quantity": "Centre of sampled band",
            "symbol": "f_c",
            "formula": "f0 + B_s / 2",
            "value": cfg.center_frequency_hz / 1e9,
            "unit": "GHz",
        },
        {
            "quantity": "Wavelength",
            "symbol": "lambda",
            "formula": "c / f_c",
            "value": cfg.wavelength_m * 1e3,
            "unit": "mm",
        },
        {
            "quantity": "Same-transmitter chirp interval",
            "symbol": "T_c",
            "formula": "N_tx * T_chirp",
            "value": cfg.chirp_repetition_s * 1e6,
            "unit": "us",
        },
        {
            "quantity": "Range resolution",
            "symbol": "dR",
            "formula": "c / (2 B_s)",
            "value": cfg.range_resolution_m,
            "unit": "m",
        },
        {
            "quantity": "Range axis end (sampling limit)",
            "symbol": "R_s",
            "formula": "c f_s / (2 S) (complex)",
            "value": cfg.max_range_m,
            "unit": "m",
        },
        {
            "quantity": "Maximum range",
            "symbol": "R_max",
            "formula": "0.9 c f_s / (2 S) (IF band, complex 1x)",
            "value": cfg.usable_range_m,
            "unit": "m",
        },
        {
            "quantity": "Speed resolution",
            "symbol": "dv",
            "formula": "lambda / (2 N_loops T_c)",
            "value": cfg.speed_resolution_mps,
            "unit": "m/s",
        },
        {
            "quantity": "Maximum unambiguous speed",
            "symbol": "v_max",
            "formula": "lambda / (4 T_c)",
            "value": cfg.max_speed_mps,
            "unit": "m/s",
        },
        {
            "quantity": "Angle resolution at boresight",
            "symbol": "dtheta",
            "formula": "1 / (N_virtual * d / lambda) rad",
            "value": cfg.angle_resolution_deg,
            "unit": "degrees",
        },
        {
            "quantity": "Unambiguous field of view (half)",
            "symbol": "theta_max",
            "formula": "asin(lambda / (2 d))",
            "value": cfg.max_angle_deg,
            "unit": "degrees",
        },
        {
            "quantity": "Active chirp time per frame",
            "symbol": "T_active",
            "formula": "N_loops * N_tx * T_chirp",
            "value": cfg.active_time_s * 1e3,
            "unit": "ms",
        },
        {
            "quantity": "Duty cycle",
            "symbol": "",
            "formula": "T_active / T_frame",
            "value": cfg.duty_cycle * 100,
            "unit": "%",
        },
        {
            "quantity": "Raw data per frame",
            "symbol": "",
            "formula": "N_s N_loops N_rx N_tx * 4 B",
            "value": cfg.frame_bytes / 1e6,
            "unit": "MB",
        },
        {
            "quantity": "Raw data rate",
            "symbol": "",
            "formula": "frame bytes / T_frame",
            "value": cfg.frame_bytes / cfg.frame_period_s / 1e6,
            "unit": "MB/s",
        },
    ]
