#!/usr/bin/env python3
"""H1 paired bootstrap: scene-reader vs the raw reader, CI90 on the DIFFERENCE.

The pre-registration's H1 criterion is not the point estimate:

    "Sucesso: limite inferior do CI90 de (scene-reader - topk) > -0.03"

The 2026-07-29 run could not evaluate it, because the CLI emitted only
aggregates. With per-example rows now present in both outputs, this computes
it. Paired = the same question id is scored under both arms and question ids
are resampled, so the comparison controls for per-question difficulty.

Usage:
    python3 results/real_benchmarks/h1_bootstrap.py \
        <scene_read.json> <e2e.json> [--condition topk] [--out result.json]

Both inputs must carry `per_example` rows (scene_memory >= the instrumentation
change). If either lacks them the script exits loudly rather than guessing.
"""
from __future__ import annotations

import argparse
import json
import random
import sys
from pathlib import Path

BOOTSTRAP_SAMPLES = 10_000
SEED = 42
ALPHA = 0.10          # -> CI90
H1_MARGIN = -0.03     # non-inferiority margin from docs/prereg-heldout.md


def _rows(payload, label: str) -> list[dict]:
    rows = payload.get("per_example")
    if not rows:
        sys.exit(f"{label}: no `per_example` rows. Re-run with the instrumented "
                 f"code (tests/test_eval_instrumentation.py covers it).")
    return rows


def _load_scene(path: Path) -> tuple[dict, dict]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    rows = _rows(payload, path.name)
    return ({row["id"]: bool(row["hit"]) for row in rows},
            {row["id"]: bool(row.get("unscoreable", False)) for row in rows})


def _load_e2e(path: Path, condition: str) -> dict:
    payload = json.loads(path.read_text(encoding="utf-8"))
    conditions = payload if isinstance(payload, list) else [payload]
    for entry in conditions:
        if entry.get("condition") == condition:
            return {row["id"]: bool(row["hit"]) for row in _rows(entry, path.name)}
    available = [entry.get("condition") for entry in conditions]
    sys.exit(f"condition {condition!r} not in {path.name}; found {available}")


def paired_ci(diffs: list[float]) -> tuple[float, float, float]:
    n = len(diffs)
    point = sum(diffs) / n
    rng = random.Random(SEED)
    means = []
    for _ in range(BOOTSTRAP_SAMPLES):
        total = 0.0
        for _ in range(n):
            total += diffs[rng.randrange(n)]
        means.append(total / n)
    means.sort()
    lo = means[int((ALPHA / 2) * BOOTSTRAP_SAMPLES)]
    hi = means[int((1 - ALPHA / 2) * BOOTSTRAP_SAMPLES) - 1]
    return point, lo, hi


def report(scene: dict, base: dict, ids: list[str], label: str) -> dict:
    diffs = [float(scene[i]) - float(base[i]) for i in ids]
    point, lo, hi = paired_ci(diffs)
    passes = lo > H1_MARGIN
    print(f"\n{label}  (n={len(ids)} paired)")
    print(f"  scene-reader {sum(scene[i] for i in ids) / len(ids):.4f}   "
          f"raw reader {sum(base[i] for i in ids) / len(ids):.4f}")
    print(f"  delta {point:+.4f}   CI90 [{lo:+.4f}, {hi:+.4f}]")
    print(f"  H1 (CI90 lower bound > {H1_MARGIN}): "
          f"{'PASS' if passes else 'FAIL'}  (lower bound {lo:+.4f})")
    return {"n": len(ids), "delta": point, "ci90_lo": lo, "ci90_hi": hi,
            "h1_margin": H1_MARGIN, "h1_pass": passes}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("scene_read_json", type=Path)
    parser.add_argument("e2e_json", type=Path)
    parser.add_argument("--condition", default="topk",
                        help="raw-reader arm to compare against (topk|topk_rec)")
    parser.add_argument("--out", type=Path, default=None)
    args = parser.parse_args()

    scene, unscoreable = _load_scene(args.scene_read_json)
    base = _load_e2e(args.e2e_json, args.condition)

    ids = sorted(set(scene) & set(base))
    if not ids:
        sys.exit("no shared question ids — were both arms run on the same dataset?")
    dropped = (len(scene) | len(base)) and (len(set(scene) ^ set(base)))
    if dropped:
        print(f"warning: {dropped} question id(s) present in only one arm; "
              f"excluded from the paired comparison")

    out = {"condition": args.condition,
           "all": report(scene, base, ids, f"ALL scoreable+unscoreable vs {args.condition}")}

    keep = [i for i in ids if not unscoreable.get(i, False)]
    if len(keep) != len(ids):
        out["scoreable_only"] = report(
            scene, base, keep,
            f"EXCLUDING {len(ids) - len(keep)} unscoreable (rubric or unsatisfiable) "
            f"question(s) vs {args.condition}")
    else:
        print("\n(no unscoreable rubric gold in this set)")

    if args.out:
        args.out.write_text(json.dumps(out, indent=2), encoding="utf-8")
        print(f"\nwrote {args.out}")


if __name__ == "__main__":
    main()
