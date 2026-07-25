"""Download + cache one MemoryAgentBench Conflict_Resolution row (offline after).

Uses the HuggingFace datasets-server /rows API (JSON), so no parquet lib / no
`datasets` package needed. Caches to data/mab_raw/<variant>.json.

    python3 eval/fetch_mab.py sh_6k
"""
from __future__ import annotations

import json
import sys
import urllib.request
from pathlib import Path

ROW_INDEX = {  # split row order (see eval notes)
    "mh_6k": 0, "mh_32k": 1, "mh_64k": 2, "mh_262k": 3,
    "sh_6k": 4, "sh_32k": 5, "sh_64k": 6, "sh_262k": 7,
}
BASE = ("https://datasets-server.huggingface.co/rows"
        "?dataset=ai-hyz/MemoryAgentBench&config=default&split=Conflict_Resolution")


def fetch(variant: str) -> Path:
    if variant not in ROW_INDEX:
        raise SystemExit(f"unknown variant {variant!r}; have {sorted(ROW_INDEX)}")
    off = ROW_INDEX[variant]
    url = f"{BASE}&offset={off}&length=1"
    req = urllib.request.Request(url, headers={"User-Agent": "scene-memory"})
    data = json.load(urllib.request.urlopen(req, timeout=60))
    row = data["rows"][0]["row"]
    out_dir = Path(__file__).resolve().parents[1] / "data" / "mab_raw"
    out_dir.mkdir(parents=True, exist_ok=True)
    out = out_dir / f"conflict_{variant}.json"
    with open(out, "w", encoding="utf-8") as f:
        json.dump({"context": row["context"], "questions": row["questions"],
                   "answers": row["answers"], "metadata": row["metadata"]},
                  f, ensure_ascii=False)
    print(f"cached {out}  ({len(row['questions'])} questions, {len(row['context'])} ctx chars)")
    return out


if __name__ == "__main__":
    fetch(sys.argv[1] if len(sys.argv) > 1 else "sh_6k")
