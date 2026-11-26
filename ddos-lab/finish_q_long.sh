#!/usr/bin/env bash
# Frozen-model, offline continuation after all 180-second captures finish.
set -euo pipefail
cd /home/ubuntu/ddos-lab
PY=.venv/bin/python
DATA=results/q-holdout180-20261126
EVAL=results/q180-evaluation-20261126
LOG=results/q180-background-20261126
mkdir -p "$LOG"
stage() {
    printf '%s\n' "$1" > "$LOG/stage.txt"
    printf '%s %s\n' "$(date -u +%FT%TZ)" "$1"
}
trap 'printf "failed at %s\n" "$(cat "$LOG/stage.txt")" > "$LOG/FAILED"' ERR
stage waiting_for_36_long_captures
while systemctl is-active --quiet ddos180-capture-20261126; do sleep 2; done
test "$(systemctl show ddos180-capture-20261126 -p ExecMainStatus --value)" = 0
test "$(find "$DATA/queue/done" -name '*.json' | wc -l)" -eq 36
test ! -e run/q180-parallel-20261126/lane0/run/mlp-network-owned.json
test ! -e run/q180-parallel-20261126/lane1/run/mlp-network-owned.json
stage extracting_observed_features
"$PY" extract_mlp_features.py "$DATA" > "$LOG/features.log" 2>&1
"$PY" audit_mlp_data.py "$DATA" > "$LOG/audit.log" 2>&1
stage frozen_model_inference
"$PY" cache_q_holdout.py "$DATA" --models results/models-v4-20261121 --source-run results/q-replay-v1-20261121 --output "$DATA/replay-inputs.json.gz" > "$LOG/cache.log" 2>&1
stage evaluating_sustained_control
"$PY" evaluate_q_long.py --cache "$DATA/replay-inputs.json.gz" --q results/q-final-v4-20261123 --dataset "$DATA" --output "$EVAL" > "$LOG/evaluation.log" 2>&1
stage reporting_and_verification
"$PY" report_q_long.py "$EVAL" --dataset "$DATA" --font run/ddos-plot-font.ttf > "$LOG/report.log" 2>&1
"$PY" -m pytest -q test_q_long.py test_q_duration.py test_q_v4.py test_q_v2.py test_q_v3.py test_q_replay.py test_global_quota.py > "$LOG/tests.log" 2>&1
stage complete
touch "$LOG/COMPLETE"
