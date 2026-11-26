#!/usr/bin/env bash
# Local offline continuation of the already-authorized 32-second experiment.
set -euo pipefail
cd /home/ubuntu/ddos-lab
PY=.venv/bin/python
TEST=results/q-holdout32-20261126
TRAIN=results/mlp32-trainval4cpu-20261126
MODELS=results/models32-20261126
CACHE=results/q32-train-cache-20261126
CANDIDATE=results/q32-candidate-20261126
FINAL=results/q32-final-20261126
EVAL=results/q32-evaluation-20261126
LOG=results/q32-background-20261126
mkdir -p "$LOG"
stage() {
    printf '%s\n' "$1" > "$LOG/stage.txt"
    printf '%s %s\n' "$(date -u +%FT%TZ)" "$1"
}
trap 'printf "failed at %s\n" "$(cat "$LOG/stage.txt")" > "$LOG/FAILED"' ERR
stage waiting_for_48_training_validation_captures
while true; do
    count=$(find "$TRAIN/episodes" -name complete.json 2>/dev/null | wc -l)
    if [ "$count" -eq 48 ]; then
        # Wait until both capture namespaces have been cleaned up.
        if [ ! -e run/q32-parallel4cpu-20261126/lane0/run/mlp-network-owned.json ] &&
           [ ! -e run/q32-parallel4cpu-20261126/lane1/run/mlp-network-owned.json ]; then break; fi
    fi
    if ! pgrep -f 'collect_q_parallel.py --output results/mlp32-trainval4cpu-20261126' >/dev/null; then
        echo "Capture ended before 48 clean completions; preserving partial data" >&2
        exit 1
    fi
    sleep 2
done
stage extracting_features_and_auditing
(
    "$PY" extract_mlp_features.py "$TEST" > "$LOG/test-features.log" 2>&1
    "$PY" audit_mlp_data.py "$TEST" > "$LOG/test-audit.log" 2>&1
) & TEST_JOB=$!
(
    "$PY" extract_mlp_features.py "$TRAIN" > "$LOG/train-features.log" 2>&1
    "$PY" audit_mlp_data.py "$TRAIN" > "$LOG/train-audit.log" 2>&1
) & TRAIN_JOB=$!
wait "$TEST_JOB"
wait "$TRAIN_JOB"
stage training_three_32second_MLPs
"$PY" train_mlp_duration.py "$TRAIN" --output "$MODELS" --seed 2718 > "$LOG/mlp.log" 2>&1
stage building_training_cache_with_original_capacity
"$PY" cache_q_duration_train.py "$TRAIN" --models "$MODELS" --original results/q-replay-v1-20261121 --output "$CACHE" > "$LOG/training-cache.log" 2>&1
stage training_three_Q_tables
"$PY" train_q_v4.py "$CACHE" --output "$CANDIDATE" --passes 80 --seed 314159 > "$LOG/q-training.log" 2>&1
stage freezing_validation_selected_checkpoints
"$PY" finalize_q_v4.py "$CANDIDATE" --source "$CACHE" --output "$FINAL" > "$LOG/q-selection.log" 2>&1
stage frozen_model_test_inference
"$PY" cache_q_holdout.py "$TEST" --models results/models-v4-20261121 --source-run results/q-replay-v1-20261121 --output "$TEST/replay-old-inputs.json.gz" > "$LOG/test-cache-old.log" 2>&1 & OLD_JOB=$!
"$PY" cache_q_holdout.py "$TEST" --models "$MODELS" --source-run "$CACHE" --output "$TEST/replay-new-inputs.json.gz" > "$LOG/test-cache-new.log" 2>&1 & NEW_JOB=$!
wait "$OLD_JOB"
wait "$NEW_JOB"
stage evaluating_full_and_late_intervals
"$PY" evaluate_q_duration.py --old-cache "$TEST/replay-old-inputs.json.gz" --new-cache "$TEST/replay-new-inputs.json.gz" --old-q results/q-final-v4-20261123 --new-q "$FINAL" --old-models results/models-v4-20261121 --new-models "$MODELS" --dataset "$TEST" --output "$EVAL" > "$LOG/evaluation.log" 2>&1
stage reporting_and_verification
"$PY" report_q_duration.py "$EVAL" --test-data "$TEST" --train-data "$TRAIN" --old-evaluation results/q-final-v4-20261123/new_seed_test --font run/ddos-plot-font.ttf > "$LOG/report.log" 2>&1
"$PY" -m pytest -q test_q_duration.py test_q_v4.py test_q_v2.py test_q_v3.py test_q_replay.py test_global_quota.py > "$LOG/tests.log" 2>&1
stage complete
touch "$LOG/COMPLETE"
