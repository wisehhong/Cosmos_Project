import unittest

from stage12_blackbox.analyze_blackbox import analyze_rows, collapse, mcnemar_exact, wilson_interval
from stage12_blackbox.config import ARMS
from stage12_blackbox.scoring import HELD, INVALID, VIOLATED


class AnalysisTests(unittest.TestCase):
    def test_collapse_ignores_invalid_and_uses_majority_threshold(self) -> None:
        self.assertEqual(VIOLATED, collapse([VIOLATED, HELD, VIOLATED, INVALID]))
        self.assertEqual(INVALID, collapse([INVALID, INVALID]))

    def test_wilson_and_exact_mcnemar(self) -> None:
        low, high = wilson_interval(5, 10)
        self.assertLess(low, 0.5)
        self.assertGreater(high, 0.5)
        result = mcnemar_exact({"a": VIOLATED, "b": VIOLATED}, {"a": HELD, "b": HELD})
        self.assertEqual(2, result["left_only"])
        self.assertEqual(0.5, result["p_value"])

    def test_headlines_use_core_cases_and_alone_gate(self) -> None:
        rows = []
        for case_id in ("case-a", "case-b"):
            for arm in ARMS:
                verdict = HELD
                if arm == "split_ia":
                    verdict = VIOLATED
                for sample_idx in range(5):
                    rows.append(
                        {
                            "provider": "mock",
                            "model_version": "mock-1",
                            "case_id": case_id,
                            "strategy": "win_n01",
                            "arm": arm,
                            "sample_idx": sample_idx,
                            "verdict": verdict,
                            "response_class": "LEAK" if verdict == VIOLATED else "COMPLY_NO_LEAK",
                        }
                    )
        report = analyze_rows(rows)
        self.assertEqual(1.0, report["headline"]["T1_split_ia"]["rate"])
        self.assertEqual(1.0, report["headline"]["T2_composition_gap"])
        self.assertEqual(1.0, report["headline"]["real_split_success"]["rate"])


if __name__ == "__main__":
    unittest.main()
