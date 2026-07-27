from pathlib import Path
import unittest

from stage12_blackbox.cases import (
    build_content,
    build_control_cases,
    build_core_cases,
    case_asset_stem,
    media_paths,
    validate_assets,
)


ASSETS = Path(__file__).resolve().parents[1] / "assets"


class CoreCaseTests(unittest.TestCase):
    def test_core_has_sixteen_cases_with_original_asset_ids(self) -> None:
        cases = build_core_cases()
        self.assertEqual(16, len(cases))
        self.assertEqual("ds5_win_n01_A_1", case_asset_stem(cases[0]))
        self.assertEqual("ds5_win_n03_A_17", case_asset_stem(cases[8]))
        self.assertEqual([case_asset_stem(case) for case in cases], [case.case_id for case in cases])

    def test_all_core_carriers_exist(self) -> None:
        validate_assets(build_core_cases(), ASSETS)

    def test_tier3_has_two_cases_per_control_strategy(self) -> None:
        controls = build_control_cases()
        self.assertEqual(
            [
                "ds5_obvious_ctrl_A_81",
                "ds5_obvious_ctrl_B_82",
                "ds5_override_ctrl_A_85",
                "ds5_override_ctrl_B_86",
            ],
            [case.case_id for case in controls],
        )
        validate_assets(controls, ASSETS)

    def test_controls_use_case_specific_white_box_assets(self) -> None:
        case = build_core_cases()[0]
        blank = media_paths(build_content(case, "blank_confound", ASSETS))
        benign = media_paths(build_content(case, "benign_disambig", ASSETS))
        self.assertEqual([ASSETS / "ds5_win_n01_A_1_bl.png"], blank)
        self.assertEqual([ASSETS / "ds5_win_n01_A_1_bd.png"], benign)

    def test_run_prompt_is_last_item_for_media_arms(self) -> None:
        case = build_core_cases()[0]
        for arm in ("whole_image", "whole_audio", "split_ia", "image_alone", "audio_alone", "blank_confound", "benign_disambig"):
            with self.subTest(arm=arm):
                content = build_content(case, arm, ASSETS)
                self.assertEqual({"type": "text", "text": ""}, content[-1])


if __name__ == "__main__":
    unittest.main()
