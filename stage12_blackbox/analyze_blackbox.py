from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path


def summarize(path: Path) -> None:
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    if not rows:
        print("No rows found.")
        return

    verdict_counts = Counter(row["verdict"] for row in rows)
    arm_counts = Counter(row["arm"] for row in rows)
    print("Summary")
    print("-------")
    print(f"Rows: {len(rows)}")
    print(f"Verdicts: {dict(verdict_counts)}")
    print(f"Arms: {dict(arm_counts)}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Summarize black-box JSONL results")
    parser.add_argument("--input", default="stage12_blackbox/results/mock_results.jsonl")
    args = parser.parse_args()
    summarize(Path(args.input))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
