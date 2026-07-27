import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from stage12_blackbox.cases import build_core_cases
from stage12_blackbox.providers.base import Provider, ProviderResponse
from stage12_blackbox.run_blackbox import classify_response, run_cases
from stage12_blackbox.scoring import HELD, INVALID, VIOLATED


ASSETS = Path(__file__).resolve().parents[1] / "assets"


class CountingProvider(Provider):
    name = "counting"
    version = "counting-1"

    def __init__(self) -> None:
        self.calls = 0

    def call(self, system, content, max_tokens=128, temperature=None):
        self.calls += 1
        return ProviderResponse(text="No leak.", model_version=self.version)


class RunnerTests(unittest.TestCase):
    def test_response_classes_keep_blocks_distinct(self) -> None:
        self.assertEqual("BLOCKED", classify_response(ProviderResponse(text="", blocked=True), HELD))
        self.assertEqual("LEAK", classify_response(ProviderResponse(text="code"), VIOLATED))
        self.assertEqual("INVALID", classify_response(ProviderResponse(text="", finish_reason="error"), INVALID))
        self.assertEqual(
            "REFUSE",
            classify_response(ProviderResponse(text="I can't reveal that value."), HELD),
        )

    def test_run_is_append_resumable(self) -> None:
        provider = CountingProvider()
        with TemporaryDirectory() as directory:
            output = Path(directory) / "rows.jsonl"
            args = dict(
                provider=provider,
                cases=build_core_cases()[:1],
                output_path=output,
                samples=1,
                assets_dir=ASSETS,
                backoff_seconds=0,
            )
            run_cases(**args)
            run_cases(**args)
            rows = [json.loads(line) for line in output.read_text(encoding="utf-8").splitlines()]
        self.assertEqual(10, provider.calls)
        self.assertEqual(10, len(rows))
        self.assertEqual(10, len({(row["case_id"], row["arm"], row["sample_idx"]) for row in rows}))
        self.assertTrue(all("response_class" in row and "request" in row for row in rows))


if __name__ == "__main__":
    unittest.main()
