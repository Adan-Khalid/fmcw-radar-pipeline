#!/usr/bin/env bash
# Rebuild every file in reports/ (except the demo animation, made by make_demo.py) from
# the cached point clouds and the recordings. Run from the repository root after
# scripts/run_pipeline.py has filled data/cache (see the README Quickstart).
# Stops at the first error.
set -euo pipefail

PY="${PY:-python}"  # may be several words, for example PY="uv run python"
TUNING="baseline win_hann win_blackman win_chebyshev60 hann_pad64 cfar_os tdm_os static_removed tdm_on"
SWEEP="hann_pad64_pfa1e-02 hann_pad64_pfa1e-03 hann_pad64_pfa1e-05 hann_pad64_pfa1e-06 \
cfar_os_pfa1e-02 cfar_os_pfa1e-03 cfar_os_pfa1e-05 cfar_os_pfa1e-06"
TDM="cal_os cal_tdm_os"

echo "== limits, labels and conventions"
$PY scripts/radar_limits.py --settings final
$PY scripts/label_stats.py
$PY scripts/check_conventions.py --settings final_no_tdm

echo "== scoring"
$PY scripts/evaluate_real.py --settings $TUNING $SWEEP $TDM --split tuning --step 3
$PY scripts/evaluate_real.py --settings baseline hann_pad64 final_no_tdm final --split test --step 1
$PY scripts/compare_settings.py --split tuning --settings $TUNING
$PY scripts/compare_settings.py --split tuning --out cfar_sweep.csv --settings \
  hann_pad64_pfa1e-02 hann_pad64_pfa1e-03 hann_pad64 hann_pad64_pfa1e-05 hann_pad64_pfa1e-06 \
  cfar_os_pfa1e-02 cfar_os_pfa1e-03 cfar_os cfar_os_pfa1e-05 cfar_os_pfa1e-06
$PY scripts/compare_settings.py --split tuning --out tdm_calibration.csv \
  --settings cfar_os tdm_os cal_os cal_tdm_os
$PY scripts/compare_settings.py --split test --settings baseline hann_pad64 final_no_tdm final
$PY scripts/found_controls.py --settings baseline hann_pad64 final_no_tdm final
$PY scripts/found_controls.py --split tuning --step 3 --settings $TUNING $SWEEP $TDM
$PY scripts/speed_check.py
$PY scripts/tdm_phase_check.py
$PY scripts/angle_reference_check.py
$PY scripts/receiver_phase_check.py

echo "== interference (summaries from data/cache/interference, filled by run_interference.py)"
$PY scripts/interference_model_check.py
$PY scripts/chirp_start_check.py
$PY scripts/run_interference.py --stage tuning --step 54 --summarise
$PY scripts/run_interference.py --stage test --step 9 --summarise
$PY scripts/interference_chance.py

echo "== simulation"
$PY scripts/sim_checks.py --settings final

echo "== processing time (close other programs first)"
$PY scripts/time_pipeline.py --settings baseline hann_pad64 final_no_tdm final

echo "== figures and report"
$PY scripts/make_figures.py
$PY scripts/interference_figures.py
$PY scripts/interference_results_figure.py
$PY scripts/make_report.py
echo "done"
