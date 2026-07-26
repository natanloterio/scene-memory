"""Tests: loader mab_fact_mh_6k — gold de CADEIA, exclusões contadas.

Run with `python3 tests/test_mab_mh.py` or pytest (skip offline).
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scene_memory import datasets  # noqa: E402
from scene_memory.datasets import mab  # noqa: E402

_MH_PATH = Path(__file__).resolve().parents[1] / "data" / "mab_raw" / "conflict_mh_6k.json"


def test_loader_registered_and_chain_gold():
    if not _MH_PATH.exists():
        print("  (skip: sem conflict_mh_6k.json)")
        return
    examples = datasets.load("mab_fact_mh_6k")
    assert len(examples) == 96
    stats = mab.LAST_STATS
    assert stats["excluded_ids"] == [44, 67, 86, 98]
    assert stats["excluded_cause"] == "gold exige valor superseded (edit-interference)"
    depths = {}
    for example in examples:
        assert len(example.gold_unit_ids) >= 2          # cadeia, não single-hop
        assert example.gold_unit_ids[-1] == f"f{example.meta['chain'][-1][3]}"
        depths[example.category] = depths.get(example.category, 0) + 1
    assert depths == {"depth2": 61, "depth3": 24, "depth4": 11}


def test_loader_units_shared_pool():
    if not _MH_PATH.exists():
        print("  (skip: sem conflict_mh_6k.json)")
        return
    examples = datasets.load("mab_fact_mh_6k")
    assert len(examples[0].units) == 455
    assert examples[0].units is examples[1].units       # pool compartilhado


def _run_all():
    passed = 0
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            print(f"  PASS {name}")
            passed += 1
    print(f"\n{passed} tests passed")


if __name__ == "__main__":
    _run_all()
