#!/usr/bin/env bash
# Pre-registered held-out protocol, docs/prereg-heldout.md.
# Run at fdd08fe = freeze f534352 + the sanctioned neutral enabler commit
# b7cedb4 (lme_heldout_s, mab_fact_sh_262k, --extract-passes). NOT at HEAD:
# 68 commits of pipeline development land after fdd08fe and the prereg states
# "qualquer desvio invalida o teste".
#
# Commands are verbatim from the prereg. The only addition is --out, which
# captures results to JSON and does not touch the pipeline.
set -u
WT="$1"   # worktree at fdd08fe
OUT="$2"  # output dir in the main repo

cd "$WT" || exit 1

echo "### 1/5 scene-query-conv (slot selection) ###"
time python3 -m scene_memory.cli scene-query-conv --dataset lme_heldout_s \
    --resolver-model ollama:gemma4:12b --select-model ollama:gemma4:12b \
    --version v4 --extract-passes 2 --prev-aware --strict-select \
    --out "$OUT/scene_query_conv_heldout.json"

echo; echo "### 2/5 scene-read (H1: compression) ###"
time python3 -m scene_memory.cli scene-read --dataset lme_heldout_s \
    --resolver-model ollama:gemma4:12b --reader-model ollama:gemma4:12b \
    --version v4 --extract-passes 2 \
    --out "$OUT/scene_read_heldout.json"

echo; echo "### 3/5 e2e (raw-reader baselines) ###"
time python3 -m scene_memory.cli e2e --dataset lme_heldout_s \
    --model ollama:gemma4:12b --conditions topk topk_rec --k 5 \
    --out "$OUT/e2e_heldout.json"

echo; echo "### 4/5 scene-query on MAB 262k (H2: scale) ###"
time python3 -m scene_memory.cli scene-query --dataset mab_fact_sh_262k \
    --resolver-model ollama:qwen2.5-coder:14b \
    --out "$OUT/scene_query_mab262k.json"

echo; echo "### 5/5 mab_bootstrap across scales ###"
time python3 eval/mab_bootstrap.py sh_6k sh_32k sh_64k sh_262k

echo; echo "### PROTOCOL COMPLETE ###"
