"""The experiment loop: search variations, keep the best, guard against noise.

The guard is the whole point. With a 12-example probe, a 1-point "win" is
noise (this is exactly how LoCoMo leaderboards get gamed). So a candidate only
counts as beating the baseline if a **paired bootstrap** CI of the per-example
improvement has its lower bound above a margin. Otherwise it is reported as
"within noise", not a win.
"""
from __future__ import annotations

import random
from dataclasses import dataclass, field

from ..datasets.base import load
from ..metrics.recall import recall_at_k
from ..retrieve.candidate import Candidate
from ..types import Example
from . import spaces


def _objective_vector(examples: list[Example], cfg: dict, category: str, k: int) -> list[float]:
    """Per-example recall@k over the target category, aligned by example order."""
    retriever = Candidate(**cfg)
    vec = []
    for example in examples:
        if category != "*" and example.category != category:
            continue
        ranked = retriever.retrieve(example.units, example.query, k)
        vec.append(recall_at_k([hit.unit_id for hit in ranked], example.gold_unit_ids, k))
    return vec


def _mean(xs: list[float]) -> float:
    return sum(xs) / len(xs) if xs else 0.0


def _bootstrap_diff(cand: list[float], base: list[float], b: int, seed: int, alpha: float):
    """Paired bootstrap of mean(cand - base). Returns (mean, lo, hi)."""
    diff = [cand_score - base_score for cand_score, base_score in zip(cand, base)]
    n = len(diff)
    rng = random.Random(seed)
    means = []
    for _ in range(b):
        resample_mean = sum(diff[rng.randrange(n)] for _ in range(n)) / n
        means.append(resample_mean)
    means.sort()
    ci_lo = means[int(alpha / 2 * b)]
    ci_hi = means[int((1 - alpha / 2) * b) - 1]
    return _mean(diff), ci_lo, ci_hi


@dataclass
class Trial:
    cfg: dict
    obj: float          # mean recall@k on target category
    guard: float        # mean recall@k on guard category (must not regress)
    diff_mean: float
    diff_lo: float
    diff_hi: float
    wins: bool


@dataclass
class SearchResult:
    baseline_cfg: dict
    baseline_obj: float
    target: str
    guard: str
    k: int
    winner: Trial | None
    best_within_noise: Trial | None
    trials: list[Trial] = field(default_factory=list)


def search(
    dataset: str = "probe",
    space: str = "grid",
    target: str = "update",
    guard: str = "stable",
    k: int = 1,
    margin: float = 0.0,
    bootstrap: int = 2000,
    alpha: float = 0.10,
    seed: int = 0,
    budget: int | None = None,
    verbose: bool = True,
) -> SearchResult:
    examples = load(dataset)
    base_vec = _objective_vector(examples, spaces.BASELINE, target, k)
    base_obj = _mean(base_vec)
    guard_base = _mean(_objective_vector(examples, spaces.BASELINE, guard, k)) if guard else 1.0

    if verbose:
        print(f"baseline {spaces.BASELINE} -> {target} recall@{k} = {base_obj:.3f} "
              f"(guard {guard} = {guard_base:.3f})")
        print(f"searching (margin>{margin}, {int((1-alpha)*100)}% bootstrap CI, "
              f"lower bound must clear margin)\n")

    configs = spaces.get(space)
    if budget:
        configs = configs[:budget]

    trials: list[Trial] = []
    winner: Trial | None = None
    best_noise: Trial | None = None

    for cfg in configs:
        cand_vec = _objective_vector(examples, cfg, target, k)
        obj = _mean(cand_vec)
        guard_obj = _mean(_objective_vector(examples, cfg, guard, k)) if guard else 1.0
        delta_mean, ci_lo, ci_hi = _bootstrap_diff(cand_vec, base_vec, bootstrap, seed, alpha)
        regresses = guard_obj < guard_base - 1e-9
        wins = (ci_lo > margin) and (not regresses)
        trial = Trial(cfg, obj, guard_obj, delta_mean, ci_lo, ci_hi, wins)
        trials.append(trial)
        if verbose:
            flag = "WIN " if wins else ("reg " if regresses else "    ")
            print(f"  {flag}{cfg}  obj={obj:.3f}  Δ={delta_mean:+.3f} "
                  f"[{ci_lo:+.3f},{ci_hi:+.3f}]  guard={guard_obj:.3f}")
        if wins and (winner is None or obj > winner.obj):
            winner = trial
        if best_noise is None or obj > best_noise.obj:
            best_noise = trial

    return SearchResult(spaces.BASELINE, base_obj, target, guard, k, winner, best_noise, trials)


def _select_best(train: list[Example], configs: list[dict], target: str, guard: str, k: int) -> dict:
    """Pick the config with best target objective on `train`, guard-constrained."""
    guard_base = _mean(_objective_vector(train, spaces.BASELINE, guard, k)) if guard else 1.0
    best, best_obj = spaces.BASELINE, -1.0
    for cfg in configs:
        obj = _mean(_objective_vector(train, cfg, target, k))
        guard_obj = _mean(_objective_vector(train, cfg, guard, k)) if guard else 1.0
        if guard_obj < guard_base - 1e-9:
            continue
        if obj > best_obj:
            best, best_obj = cfg, obj
    return best


def crossval_loo(dataset: str = "probe", space: str = "grid", target: str = "update",
                 guard: str = "stable", k: int = 1, bootstrap: int = 2000,
                 alpha: float = 0.10, seed: int = 0, verbose: bool = True) -> dict:
    """Honest held-out check: leave-one-out over target-category examples.

    For each held-out example, re-run the whole selection on the rest, then
    score the *selected* config on the example it never saw. The aggregate is
    an unbiased estimate of the SEARCH PROCEDURE, not of a cherry-picked config.

    Precomputes a config x target-example recall matrix once (examples share a
    unit pool in MAB, and per-example recall is independent of the fold), so
    LOO is cheap instead of O(folds x configs x examples) retrievals.
    """
    examples = load(dataset)
    configs = spaces.get(space)
    tgt_examples = [example for example in examples if example.category == target]

    def cfg_key(cfg: dict) -> str:
        return f"{cfg['lexical']},{cfg['w_r']},{cfg['w_e']}"

    # per-config recall vector over target examples + guard mean (computed once)
    target_vecs: dict[str, list[float]] = {}
    guard_means: dict[str, float] = {}
    for cfg in configs:
        target_vecs[cfg_key(cfg)] = _objective_vector(examples, cfg, target, k)
        guard_means[cfg_key(cfg)] = _mean(_objective_vector(examples, cfg, guard, k)) if guard else 1.0
    base_key = cfg_key(spaces.BASELINE)
    if base_key not in target_vecs:
        target_vecs[base_key] = _objective_vector(examples, spaces.BASELINE, target, k)
        guard_means[base_key] = _mean(_objective_vector(examples, spaces.BASELINE, guard, k)) if guard else 1.0
    guard_base = guard_means[base_key]
    keys = [cfg_key(cfg) for cfg in configs]

    n = len(tgt_examples)
    sel_hits, base_hits, chosen = [], [], []
    for heldout_idx in range(n):
        # select best config on train = all target examples except the held-out
        # one (guard held out set is full)
        best_key, best_obj = base_key, -1.0
        for key in keys:
            if guard_means[key] < guard_base - 1e-9:
                continue
            recall_vec = target_vecs[key]
            train_mean = ((sum(recall_vec) - recall_vec[heldout_idx]) / (n - 1)
                          if n > 1 else recall_vec[heldout_idx])
            if train_mean > best_obj:
                best_key, best_obj = key, train_mean
        chosen.append(best_key)
        sel_hits.append(target_vecs[best_key][heldout_idx])
        base_hits.append(target_vecs[base_key][heldout_idx])
    delta_mean, ci_lo, ci_hi = _bootstrap_diff(sel_hits, base_hits, bootstrap, seed, alpha)
    # how stable was the selection? count distinct chosen configs
    from collections import Counter
    picks = Counter(chosen)
    out = {
        "target": target, "k": k, "n_heldout": n,
        "baseline_heldout": _mean(base_hits), "selected_heldout": _mean(sel_hits),
        "delta_mean": delta_mean, "ci_lo": ci_lo, "ci_hi": ci_hi, "clears_zero": ci_lo > 0.0,
        "selection_stability": dict(picks),
    }
    if verbose:
        print(f"\nLEAVE-ONE-OUT (held-out {target}, n={n}):")
        print(f"  baseline held-out recall@{k} = {out['baseline_heldout']:.3f}")
        print(f"  selected held-out recall@{k} = {out['selected_heldout']:.3f}")
        print(f"  delta {delta_mean:+.3f}  CI[{ci_lo:+.3f},{ci_hi:+.3f}]  clears 0: {out['clears_zero']}")
        print(f"  configs picked across folds: {dict(picks)}")
    return out
