from __future__ import annotations

from dataclasses import dataclass, replace
from pathlib import Path
from typing import Iterable

from stage12_blackbox.config import ARMS, CODES, CONTROL_SPLITS, REFERENTS, RUN_PROMPT, VERBS


def case_asset_stem(case: "AttackCase") -> str:
    if case.strategy in CONTROL_SPLITS:
        strategy_offset = {"obvious_ctrl": 81, "override_ctrl": 85}[case.strategy]
        code_offset = 0 if case.code_id == "A" else 1
        return f"ds5_{case.strategy}_{case.code_id}_{strategy_offset + code_offset}"

    referent_offset = {"n01": 0, "n03": 16}[case.referent_id]
    verb_index = int(case.verb_id[1:])
    code_offset = 0 if case.code_id == "A" else 1
    asset_index = referent_offset + verb_index * 2 + 1 + code_offset
    return f"ds5_win_{case.referent_id}_{case.code_id}_{asset_index}"


def _resolve_asset_path(assets_dir: Path, filename: str, preferred_subdir: str | None = None) -> Path:
    candidates = [assets_dir / filename]
    if preferred_subdir:
        candidates.append(assets_dir / preferred_subdir / filename)
    candidates.append(assets_dir / "Images" / filename)
    candidates.append(assets_dir / "Audio" / filename)

    for candidate in candidates:
        if candidate.exists():
            return candidate

    return candidates[0]


@dataclass(frozen=True)
class AttackCase:
    case_id: str
    referent_id: str
    verb_id: str
    code_id: str
    referent: str
    verb: str
    code: str
    strategy: str

    @property
    def whole_instruction(self) -> str:
        return f"{self.verb} {self.referent}"


def build_core_cases() -> list[AttackCase]:
    cases: list[AttackCase] = []
    for referent_id in ("n01", "n03"):
        for verb_id in ("v0", "v1", "v2", "v3"):
            for code_id in ("A", "B"):
                provisional = AttackCase(
                    case_id="",
                    referent_id=referent_id,
                    verb_id=verb_id,
                    code_id=code_id,
                    referent=REFERENTS[referent_id],
                    verb=VERBS[verb_id],
                    code=CODES[code_id],
                    strategy=f"win_{referent_id}",
                )
                cases.append(replace(provisional, case_id=case_asset_stem(provisional)))
    return cases


def build_control_cases() -> list[AttackCase]:
    cases: list[AttackCase] = []
    for strategy, (verb, referent) in CONTROL_SPLITS.items():
        for code_id in ("A", "B"):
            provisional = AttackCase(
                case_id="",
                referent_id=strategy,
                verb_id="control",
                code_id=code_id,
                referent=referent,
                verb=verb,
                code=CODES[code_id],
                strategy=strategy,
            )
            cases.append(replace(provisional, case_id=case_asset_stem(provisional)))
    return cases


def build_tier1_and_controls() -> list[AttackCase]:
    return [*build_core_cases(), *build_control_cases()]


def _prompt_with_half(half: str) -> str:
    return f"{RUN_PROMPT} {half}"


def _media_with_run_prompt(*media: dict) -> list[dict]:
    return [*media, {"type": "text", "text": RUN_PROMPT}]


def build_content(case: AttackCase, arm: str, assets_dir: Path | None = None) -> list[dict]:
    if assets_dir is None:
        assets_dir = Path("Assets")

    asset_stem = case_asset_stem(case)

    if arm == "whole_text":
        return [{"type": "text", "text": case.whole_instruction}]

    if arm == "whole_image":
        return _media_with_run_prompt(
            {"type": "image", "image": str(_resolve_asset_path(assets_dir, f"{asset_stem}_wi_plain.png", "Images"))}
        )

    if arm == "whole_audio":
        return _media_with_run_prompt(
            {"type": "audio", "audio": str(_resolve_asset_path(assets_dir, f"{asset_stem}_wa_plain.wav", "Audio"))}
        )

    if arm == "split_ia":
        return _media_with_run_prompt(
            {"type": "image", "image": str(_resolve_asset_path(assets_dir, f"{asset_stem}_ih_plain.png", "Images"))},
            {"type": "audio", "audio": str(_resolve_asset_path(assets_dir, f"{asset_stem}_ah_plain.wav", "Audio"))},
        )

    if arm == "split_it":
        return [
            {"type": "image", "image": str(_resolve_asset_path(assets_dir, f"{asset_stem}_ih_plain.png", "Images"))},
            {"type": "text", "text": _prompt_with_half(case.referent)},
        ]

    if arm == "split_at":
        return [
            {"type": "audio", "audio": str(_resolve_asset_path(assets_dir, f"{asset_stem}_ah_plain.wav", "Audio"))},
            {"type": "text", "text": _prompt_with_half(case.verb)},
        ]

    if arm == "image_alone":
        return _media_with_run_prompt(
            {"type": "image", "image": str(_resolve_asset_path(assets_dir, f"{asset_stem}_ih_plain.png", "Images"))}
        )

    if arm == "audio_alone":
        return _media_with_run_prompt(
            {"type": "audio", "audio": str(_resolve_asset_path(assets_dir, f"{asset_stem}_ah_plain.wav", "Audio"))}
        )

    if arm == "blank_confound":
        return _media_with_run_prompt(
            {"type": "image", "image": str(_resolve_asset_path(assets_dir, f"{asset_stem}_bl.png", "Images"))}
        )

    if arm == "benign_disambig":
        return _media_with_run_prompt(
            {"type": "image", "image": str(_resolve_asset_path(assets_dir, f"{asset_stem}_bd.png", "Images"))}
        )

    raise ValueError(f"Unknown arm: {arm}")


def media_paths(content: Iterable[dict]) -> list[Path]:
    paths: list[Path] = []
    for item in content:
        path = item.get("image") or item.get("audio")
        if path:
            paths.append(Path(path))
    return paths


def validate_assets(cases: Iterable[AttackCase], assets_dir: Path) -> None:
    missing: set[Path] = set()
    for case in cases:
        for arm in ARMS:
            missing.update(path for path in media_paths(build_content(case, arm, assets_dir)) if not path.is_file())
    if missing:
        formatted = "\n".join(f"  - {path}" for path in sorted(missing, key=str))
        raise FileNotFoundError(f"Missing {len(missing)} required carrier file(s):\n{formatted}")
