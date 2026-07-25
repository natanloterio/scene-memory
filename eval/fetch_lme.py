"""Download + cache a LongMemEval split (oracle | s | m).

    python3 eval/fetch_lme.py oracle   # 15 MB, evidence-only
    python3 eval/fetch_lme.py s        # 278 MB, full ~115k-token haystacks
"""
from __future__ import annotations

import sys
import urllib.request
from pathlib import Path

FILE = {"oracle": "longmemeval_oracle", "s": "longmemeval_s", "m": "longmemeval_m"}
BASE = "https://huggingface.co/datasets/xiaowu0162/longmemeval/resolve/main"


def fetch(split: str) -> Path:
    if split not in FILE:
        raise SystemExit(f"unknown split {split!r}; have {sorted(FILE)}")
    out_dir = Path(__file__).resolve().parents[1] / "data" / "lme_raw"
    out_dir.mkdir(parents=True, exist_ok=True)
    out = out_dir / f"longmemeval_{split}.json"
    url = f"{BASE}/{FILE[split]}"
    print(f"downloading {url} -> {out} ...")
    urllib.request.urlretrieve(url, out)
    print(f"done: {out.stat().st_size / 1e6:.1f} MB")
    return out


if __name__ == "__main__":
    fetch(sys.argv[1] if len(sys.argv) > 1 else "oracle")
