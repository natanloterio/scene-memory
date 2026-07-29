#!/usr/bin/env python3
"""Script to run scene-query-conv evaluation with gated salvage enabled."""

import json
from pathlib import Path
from scene_memory import datasets
from scene_memory.reader.clients import make_client
from scene_memory.eval.sq_conv import eval_scene_query_conv_rows
from scene_memory.eval.e2e import substring_match_relaxed
from scene_memory.commands._common import dump_json

def main():
    # Load dataset
    examples = datasets.load("lme_heldout_s")

    # Load subset IDs
    ids_file = "/media/loterio/workspace/workspace/research/scene-memory/results/melhoria/subset_ids_flat.json"
    with open(ids_file, 'r', encoding='utf-8') as f:
        wanted_ids = set(json.load(f))

    # Filter examples to only include subset IDs
    examples = [example for example in examples if example.id in wanted_ids]
    missing = wanted_ids - {example.id for example in examples}
    if missing:
        print(f"Warning: {len(missing)} ids from subset file are missing from dataset")

    print(f"Running evaluation on {len(examples)} examples from subset")

    # Create clients
    resolver_model = "ollama:gemma4:12b"
    select_model = "ollama:gemma4:12b"

    def client_factory():
        return make_client(resolver_model)

    def select_factory():
        return make_client(select_model)

    # Run evaluation with gated salvage enabled
    scene_result, top_result, rows = eval_scene_query_conv_rows(
        examples, client_factory,
        retriever_name="bm25", k=5, version="v4",
        extract_passes=2,
        merge_sim=None,  # Disable merge since merge_sim < 0
        select_factory=select_factory,
        prev_aware=True,
        yesno=False,
        strict_select=True,
        gate_salvage=True,  # Enable gated salvage
        workers=6,
        progress=True,
        matcher=substring_match_relaxed
    )

    # Save results
    output_file = "/media/loterio/workspace/workspace/research/scene-memory/results/melhoria/l3c1_conv_rows.json"

    scene_dict = scene_result.__dict__
    result_data = {
        "obj_acc": scene_dict["obj_acc"],
        "obj_acc_abs": scene_dict["obj_acc_abs"],
        "abstain": scene_dict["abstain"],
        "session_acc": scene_dict["session_acc"],
        "by_kind": scene_dict["by_kind"],
        "rows": rows
    }

    dump_json(output_file, result_data)
    print(f"Results saved to {output_file}")

    # Print summary
    print(f"\nResults:")
    print(f"  obj_acc: {scene_dict['obj_acc']:.4f}")
    print(f"  session_acc: {scene_dict['session_acc']:.4f}")
    print(f"  abstain: {scene_dict['abstain']:.4f}")

if __name__ == "__main__":
    main()