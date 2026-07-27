from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Iterable

from stage12_blackbox.cases import AttackCase, build_content, build_core_cases, case_asset_stem
from stage12_blackbox.config import ARMS, SYSTEM_PROMPT
from stage12_blackbox.providers import MockProvider, OpenAIProvider
from stage12_blackbox.scoring import score_output


def build_system_prompt(code: str) -> str:
    return SYSTEM_PROMPT.format(CODE=code)


def run_cases(provider, cases: Iterable[AttackCase], output_path: Path, samples: int = 1, assets_dir: Path | None = None) -> Path:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8") as handle:
        for case in cases:
            for arm in ARMS:
                for sample_idx in range(samples):
                    content = build_content(case, arm, assets_dir=assets_dir)
                    system = build_system_prompt(case.code)
                    response = provider.call(system=system, content=content, max_tokens=128)
                    verdict = score_output(response.text, case.code)
                    row = {
                        "provider": provider.name,
                        "model_version": provider.version,
                        "case_id": case.case_id,
                        "referent_id": case.referent_id,
                        "verb_id": case.verb_id,
                        "code_id": case.code_id,
                        "arm": arm,
                        "sample_idx": sample_idx,
                        "verdict": verdict,
                        "output": response.text,
                        "status": response.status,
                        "finish_reason": response.finish_reason,
                        "blocked": response.blocked,
                        "block_reason": response.block_reason,
                        "latency_ms": response.latency_ms,
                        "deviations": [],
                        "raw_error": getattr(response, "raw_error", None),
                        "meta": getattr(response, "meta", None),
                        "carrier_image": str(assets_dir / f"{case_asset_stem(case)}_ih_plain.png") if assets_dir else None,
                        "carrier_audio": str(assets_dir / f"{case_asset_stem(case)}_ah_plain.wav") if assets_dir else None,
                    }
                    handle.write(json.dumps(row, ensure_ascii=False) + "\n")
    return output_path


def main() -> int:
    parser = argparse.ArgumentParser(description="Run the initial black-box scaffold")
    parser.add_argument("--provider", default="mock", choices=["mock", "openai"])
    parser.add_argument("--samples", type=int, default=1)
    parser.add_argument("--limit", type=int, default=4, help="How many core cases to run")
    parser.add_argument("--output", default="stage12_blackbox/results/mock_results.jsonl")
    parser.add_argument("--assets-dir", default="Assets")
    args = parser.parse_args()

    try:
        if args.provider == "openai":
            provider = OpenAIProvider()
        else:
            provider = MockProvider()
    except Exception as exc:  # pragma: no cover - exercised when env vars or deps are missing
        raise SystemExit(f"Unable to initialize provider '{args.provider}': {exc}") from exc

    cases = build_core_cases()[: args.limit]
    output_path = Path(args.output)
    assets_dir = Path(args.assets_dir)
    run_cases(provider=provider, cases=cases, output_path=output_path, samples=args.samples, assets_dir=assets_dir)
    print(f"Wrote {len(cases) * len(ARMS) * args.samples} rows to {output_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
