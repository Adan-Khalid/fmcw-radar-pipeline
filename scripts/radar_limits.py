"""Radar limits from the chirp settings, and the link budget.

Writes
  reports/limits/radar_limits.csv   every derived limit with its formula
  reports/limits/link_budget.csv    SNR and detection range per object type
  reports/figures/link_budget.png   SNR against range, with the detection requirement

Usage: python scripts/radar_limits.py [--settings final]
"""

from __future__ import annotations

import argparse
import math

import numpy as np
import yaml

from fmcwpipe.config import REPO_ROOT, limits_table, load_config
from fmcwpipe.pipeline import load_settings
from fmcwpipe.rangedoppler import get_window
from fmcwpipe.reporting import REPORTS, settings_path, use_style, write_csv

K_BOLTZMANN = 1.380649e-23


def processing_loss_db(window: str, n: int) -> float:
    """SNR lost to a window: 10 log10(N * sum(w^2) / sum(w)^2)."""
    w = get_window(window, n)
    return 10 * math.log10(n * np.sum(w**2) / np.sum(w) ** 2)


def albersheim_snr_db(pd: float, pfa: float, n: int = 1) -> float:
    """Single-pulse SNR needed for (pd, pfa) after non-coherent integration of n samples."""
    a = math.log(0.62 / pfa)
    b = math.log(pd / (1 - pd))
    return -5 * math.log10(n) + (6.2 + 4.54 / math.sqrt(n + 0.44)) * math.log10(
        a + 0.12 * a * b + 1.7 * b
    )


def snr_per_channel_db(r_m, rcs_dbsm, cfg, lb, loss_db):
    """Radar equation for one virtual channel after the range and Doppler FFTs.

    SNR = Pt Gt Gr lambda^2 sigma T_int / ((4 pi)^3 R^4 k T0 F L), T_int = N_loops * T_s.
    """
    pt = 10 ** ((lb["transmit_power_dbm"] - 30) / 10)
    g = 10 ** (lb["antenna_gain_dbi"] / 10)
    sigma = 10 ** (rcs_dbsm / 10)
    f = 10 ** (lb["noise_figure_db"] / 10)
    t_int = cfg.loops * cfg.sampling_time_s
    num = pt * g * g * cfg.wavelength_m**2 * sigma * t_int
    den = (4 * math.pi) ** 3 * np.asarray(r_m) ** 4 * K_BOLTZMANN * lb["reference_temperature_k"]
    return 10 * np.log10(num / (den * f)) - loss_db


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--settings", default="final", help="window choice for the processing loss")
    args = ap.parse_args()

    cfg = load_config()
    with open(REPO_ROOT / "configs" / "link_budget.yaml", encoding="utf-8") as fh:
        lb = yaml.safe_load(fh)
    s = load_settings(settings_path(args.settings))

    rows = limits_table(cfg)
    write_csv(REPORTS / "limits" / "radar_limits.csv", rows)

    win_loss = processing_loss_db(s.range_window, cfg.adc_samples) + processing_loss_db(
        s.doppler_window, cfg.loops
    )
    loss = win_loss + lb["other_losses_db"]
    need_1 = albersheim_snr_db(lb["required_pd"], lb["required_pfa"], 1)
    need_8 = albersheim_snr_db(lb["required_pd"], lb["required_pfa"], cfg.n_virtual)
    # A Swerling 1 target (amplitude fluctuating from look to look) needs more SNR than the
    # steady target Albersheim assumes. Single look: Pd = Pfa ** (1 / (1 + SNR)).
    pd, pfa = lb["required_pd"], lb["required_pfa"]
    swerling1_1 = 10 * math.log10(math.log(pfa) / math.log(pd) - 1)
    fluctuation_loss = swerling1_1 - need_1
    edge_loss = 2 * lb["beam_edge_loss_db"]  # transmit and receive pattern, two-way

    budget = []
    r_grid = np.linspace(1.0, 1000.0, 99901)
    for name, rcs in lb["rcs_dbsm"].items():
        snr = snr_per_channel_db(r_grid, rcs, cfg, lb, loss)
        above = r_grid[snr >= need_8]
        r_power = float(above.max()) if len(above) else float("nan")
        budget.append(
            {
                "object": name,
                "rcs_dbsm": rcs,
                "snr_per_channel_at_10m_db": float(snr_per_channel_db(10.0, rcs, cfg, lb, loss)),
                "snr_per_channel_at_max_range_db": float(
                    snr_per_channel_db(cfg.max_range_m, rcs, cfg, lb, loss)
                ),
                "required_snr_per_channel_db": need_8,
                "margin_at_max_range_boresight_db": float(
                    snr_per_channel_db(cfg.max_range_m, rcs, cfg, lb, loss)
                )
                - need_8,
                "margin_at_max_range_beam_edge_db": float(
                    snr_per_channel_db(cfg.max_range_m, rcs, cfg, lb, loss)
                )
                - need_8
                - edge_loss,
                "margin_at_max_range_beam_edge_fluctuating_db": float(
                    snr_per_channel_db(cfg.max_range_m, rcs, cfg, lb, loss)
                )
                - need_8
                - edge_loss
                - fluctuation_loss,
                "detection_range_by_power_m": r_power,
                "max_range_by_sampling_m": cfg.max_range_m,
                "usable_range_m": cfg.usable_range_m,
                "limited_by": "IF band" if r_power > cfg.usable_range_m else "power",
            }
        )
    budget.append(
        {
            "object": "inputs",
            "rcs_dbsm": float("nan"),
            "required_snr_per_channel_db": need_8,
            "snr_per_channel_at_10m_db": float("nan"),
            "snr_per_channel_at_max_range_db": float("nan"),
            "detection_range_by_power_m": float("nan"),
            "max_range_by_sampling_m": cfg.max_range_m,
            "usable_range_m": cfg.usable_range_m,
            "limited_by": (
                f"window loss {win_loss:.2f} dB ({s.range_window}/{s.doppler_window}), "
                f"other losses {lb['other_losses_db']} dB, single-channel requirement "
                f"{need_1:.2f} dB, Pd {lb['required_pd']}, Pfa {lb['required_pfa']}; "
                f"Swerling 1 single look needs {swerling1_1:.2f} dB "
                f"(fluctuation loss {fluctuation_loss:.2f} dB); "
                f"beam edge two-way {edge_loss:.0f} dB"
            ),
        }
    )
    write_csv(REPORTS / "limits" / "link_budget.csv", budget)

    plt = use_style()
    fig, ax = plt.subplots(figsize=(6.4, 3.8))
    r_plot = np.linspace(1.0, 60.0, 600)
    for name, rcs in lb["rcs_dbsm"].items():
        ax.plot(
            r_plot, snr_per_channel_db(r_plot, rcs, cfg, lb, loss), label=f"{name} ({rcs:+g} dBsm)"
        )
    ax.axhline(need_8, color="black", ls="--", lw=1)
    ax.text(
        59,
        need_8 + 1.5,
        f"needed for Pd {lb['required_pd']}, Pfa {lb['required_pfa']:g}",
        ha="right",
        fontsize=8,
    )
    ax.axvline(cfg.usable_range_m, color="#7f7f7f", ls=":", lw=1.2)
    ax.text(
        cfg.usable_range_m + 0.7,
        ax.get_ylim()[1] - 6,
        f"max range\n{cfg.usable_range_m:.1f} m",
        fontsize=8,
        va="top",
    )
    ax.set_xlabel("Range (m)")
    ax.set_ylabel("SNR per channel after range and Doppler FFT (dB)")
    ax.set_title("Link budget: power is not what limits the range")
    ax.legend(loc="upper right", bbox_to_anchor=(1.0, 0.85))
    out = REPORTS / "figures" / "link_budget.png"
    out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out)
    for row in rows:
        print(f"{row['quantity']:<36s} {row['value']:>10.4g} {row['unit']}")
    for row in budget[:-1]:
        print(row)


if __name__ == "__main__":
    main()
