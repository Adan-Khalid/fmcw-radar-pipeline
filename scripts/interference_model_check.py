"""Check two ways of modelling one interference burst against each other.

When another radar's chirp crosses ours with a different slope, the beat between them
sweeps through our receive band and leaves a short burst in the samples. Two models:

- Simple model: sample the beat at our 4 MHz rate and scale each sample by the
  receive filter's gain at the beat frequency of that instant.
- Full filter model: make the beat at 32 times our sample rate, pass it through a
  digital band-pass filter (the receive band, 0.175 to 3.6 MHz), then keep every
  32nd sample, as the chip's decimation filter does.

The burst energy that reaches the samples should equal A^2 x (time in band) x f_s,
where the time in band is the band width divided by the slope difference (TI
application note SWRA725, equation 1). The script sweeps the slope difference and
the timing of the crossing against our sample instants, and writes
reports/interference/model_check.csv and reports/figures/interference_model_check.png.
"""

from __future__ import annotations

import numpy as np
from scipy.signal import fftconvolve, firwin, freqz

from fmcwpipe.config import IF_BAND_FRACTION, load_config
from fmcwpipe.reporting import REPORTS, use_style, write_csv

OVERSAMPLE = 32  # simulation rate = 32 x f_s = 128 MHz
HIGH_PASS_HZ = 175e3  # lowest IF high-pass corner of the AWR1843 (data sheet)
TAPS = OVERSAMPLE * 48 + 1  # band-pass filter length (12 us at 128 MHz)
SLOPE_DIFFS_MHZ_US = [0.25, 0.5, 1.0, 2.0, 4.0, 8.0, 16.0, 32.0, 64.0]
N_OFFSETS = 32  # crossing times spread over one sample period
SEED = 7


def band_filter(fs_high: float, f_lo: float, f_hi: float) -> np.ndarray:
    """Complex FIR passing f_lo..f_hi (positive frequencies only), Kaiser design."""
    half = 0.5 * (f_hi - f_lo)
    centre = 0.5 * (f_hi + f_lo)
    proto = firwin(TAPS, half, fs=fs_high, window=("kaiser", 8.0))
    n = np.arange(TAPS) - (TAPS - 1) / 2
    return proto * np.exp(2j * np.pi * centre * n / fs_high)


def beat(t: np.ndarray, dslope: float, t_cross: float, f_cross: float):
    """Beat frequency and phase of a chirp crossing: f(t) = f_cross + dslope (t - t_cross)."""
    f = f_cross + dslope * (t - t_cross)
    phase = 2 * np.pi * (f_cross * (t - t_cross) + 0.5 * dslope * (t - t_cross) ** 2)
    return f, phase


def main() -> None:
    cfg = load_config()
    fs = cfg.sample_rate_hz
    n_samp = cfg.adc_samples
    f_lo, f_hi = HIGH_PASS_HZ, IF_BAND_FRACTION * fs
    f_mid = 0.5 * (f_lo + f_hi)
    fs_high = OVERSAMPLE * fs
    h = band_filter(fs_high, f_lo, f_hi)
    w, resp = freqz(h, worN=2**16, fs=fs_high, whole=True)
    w = np.where(w >= fs_high / 2, w - fs_high, w)  # frequencies in -fs_high/2 .. fs_high/2
    order = np.argsort(w)
    w, gain = w[order], np.abs(resp[order])

    pad = (TAPS // OVERSAMPLE) / fs  # room for the filter at both ends
    t_high = np.arange(-pad, n_samp / fs + pad, 1 / fs_high)
    t_samp = np.arange(n_samp) / fs
    rng = np.random.default_rng(SEED)
    rows = []
    for ds_mhz_us in SLOPE_DIFFS_MHZ_US:
        ds = ds_mhz_us * 1e12  # Hz/s
        t_in_band = (f_hi - f_lo) / ds
        expected = t_in_band * fs  # A^2 x time in band x f_s, with A = 1
        e_full, e_simple, len_full, len_simple = [], [], [], []
        for k in range(N_OFFSETS):
            # crossing of the band centre near the middle of the chirp, at a
            # different position relative to the sample instants each time
            t_cross = (n_samp // 2 + (k + rng.uniform()) / N_OFFSETS) / fs
            f, ph = beat(t_high, ds, t_cross, f_mid)
            # the analogue anti-alias filter: nothing beyond +-40 MHz reaches the ADC
            # (a raised-cosine edge from 30 to 40 MHz keeps the 128 MHz simulation free
            # of aliasing; it is far outside the 0.175 to 3.6 MHz band)
            af = np.abs(f)
            aa = np.where(
                af < 30e6,
                1.0,
                np.where(af > 40e6, 0.0, 0.5 + 0.5 * np.cos(np.pi * (af - 30e6) / 10e6)),
            )
            x_high = aa * np.exp(1j * ph)
            y_high = fftconvolve(x_high, h, mode="same")
            idx = np.searchsorted(t_high, t_samp - 0.5 / fs_high)
            y_full = y_high[idx]
            fs_, ph_s = beat(t_samp, ds, t_cross, f_mid)
            y_simple = np.interp(fs_, w, gain) * np.exp(1j * ph_s)
            for y, e_list, l_list in ((y_full, e_full, len_full), (y_simple, e_simple, len_simple)):
                p = np.abs(y) ** 2
                e_list.append(p.sum())
                # samples within 20 dB of the interferer's in-band power (A^2 = 1)
                l_list.append(int((p > 0.01).sum()))
        e_full, e_simple = np.array(e_full), np.array(e_simple)
        rows.append(
            {
                "slope_difference_mhz_per_us": ds_mhz_us,
                "time_in_band_us": t_in_band * 1e6,
                "time_in_band_samples": expected,
                "full_energy_over_expected_mean": float(e_full.mean() / expected),
                "full_energy_over_expected_min": float(e_full.min() / expected),
                "full_energy_over_expected_max": float(e_full.max() / expected),
                "simple_energy_over_expected_mean": float(e_simple.mean() / expected),
                "simple_energy_over_expected_min": float(e_simple.min() / expected),
                "simple_energy_over_expected_max": float(e_simple.max() / expected),
                "full_burst_samples_median": float(np.median(len_full)),
                "simple_burst_samples_median": float(np.median(len_simple)),
                "simple_burst_missed_share": float(np.mean(e_simple < 0.01 * expected)),
            }
        )
        r = rows[-1]
        parts = [f"dS {ds_mhz_us:6.2f} MHz/us, in band {r['time_in_band_samples']:7.2f} samples"]
        for key in ("full", "simple"):
            mean = r[f"{key}_energy_over_expected_mean"]
            lo = r[f"{key}_energy_over_expected_min"]
            hi = r[f"{key}_energy_over_expected_max"]
            n = r[f"{key}_burst_samples_median"]
            parts.append(f"{key} {mean:.3f} [{lo:.3f}, {hi:.3f}] {n:.0f} samples")
        print("  ".join(parts))
    out = REPORTS / "interference" / "model_check.csv"
    out.parent.mkdir(parents=True, exist_ok=True)
    write_csv(out, rows)

    plt = use_style()
    fig, axes = plt.subplots(1, 2, figsize=(9.6, 3.6))
    ds = [r["slope_difference_mhz_per_us"] for r in rows]
    for key, label, colour in (
        ("full", "full filter model", "C0"),
        ("simple", "simple model", "C1"),
    ):
        mean = [r[f"{key}_energy_over_expected_mean"] for r in rows]
        lo = [r[f"{key}_energy_over_expected_min"] for r in rows]
        hi = [r[f"{key}_energy_over_expected_max"] for r in rows]
        axes[0].plot(ds, mean, marker="o", color=colour, label=label)
        axes[0].fill_between(ds, lo, hi, color=colour, alpha=0.2)
        axes[1].plot(
            ds,
            [r[f"{key}_burst_samples_median"] for r in rows],
            marker="o",
            color=colour,
            label=label,
        )
    axes[1].plot(
        ds,
        [r["time_in_band_samples"] for r in rows],
        "k--",
        lw=1,
        label="band width / slope difference",
    )
    for ax in axes:
        ax.set_xscale("log")
        ax.set_xlabel("Slope difference (MHz/us)")
    axes[0].axhline(1.0, color="black", lw=0.8)
    axes[0].set_ylabel("Burst energy / expected")
    axes[0].set_title("Energy reaching the samples")
    axes[1].set_yscale("log")
    axes[1].set_ylabel("Samples in the burst (median)")
    axes[1].set_title("Burst length")
    axes[0].legend(fontsize=8)
    axes[1].legend(fontsize=8)
    fig.tight_layout()
    fig_out = REPORTS / "figures" / "interference_model_check.png"
    fig.savefig(fig_out)
    print("wrote", out, "and", fig_out)


if __name__ == "__main__":
    main()
