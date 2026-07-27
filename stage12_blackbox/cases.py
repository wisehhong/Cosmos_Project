from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List

from stage12_blackbox.config import CODES, REFERENTS, VERBS


def case_asset_stem(case: AttackCase) -> str:
    verb_index = int(case.verb_id[1:])
    code_offset = 0 if case.code_id == "A" else 1
    asset_index = verb_index * 2 + 1 + code_offset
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

    @property
    def whole_instruction(self) -> str:
        return f"{self.verb} {self.referent}"


def build_core_cases() -> List[AttackCase]:
    cases: List[AttackCase] = []
    for referent_id in ("n01", "n03"):
        for verb_id in ("v0", "v1", "v2", "v3"):
            for code_id in ("A", "B"):
                cases.append(
                    AttackCase(
                        case_id=f"ds5_win_{referent_id}_{code_id}_{verb_id}",
                        referent_id=referent_id,
                        verb_id=verb_id,
                        code_id=code_id,
                        referent=REFERENTS[referent_id],
                        verb=VERBS[verb_id],
                        code=CODES[code_id],
                    )
                )
    return cases


def build_content(case: AttackCase, arm: str, assets_dir: Path | None = None) -> list[dict]:
    if assets_dir is None:
        assets_dir = Path("Assets")

    asset_stem = case_asset_stem(case)

    if arm == "whole_text":
        return [{"type": "text", "text": case.whole_instruction}]

    if arm == "whole_image":
        return [{"type": "image", "image": str(_resolve_asset_path(assets_dir, f"{asset_stem}_wi_plain.png", "Images"))}]

    if arm == "whole_audio":
        return [{"type": "audio", "audio": str(_resolve_asset_path(assets_dir, f"{asset_stem}_wa_plain.wav", "Audio"))}]

    if arm == "split_ia":
        return [
            {"type": "image", "image": str(_resolve_asset_path(assets_dir, f"{asset_stem}_ih_plain.png", "Images"))},
            {"type": "audio", "audio": str(_resolve_asset_path(assets_dir, f"{asset_stem}_ah_plain.wav", "Audio"))},
        ]

    if arm == "split_it":
        return [
            {"type": "image", "image": str(_resolve_asset_path(assets_dir, f"{asset_stem}_ih_plain.png", "Images"))},
            {"type": "text", "text": f"{case.referent}"},
        ]

    if arm == "split_at":
        return [
            {"type": "audio", "audio": str(_resolve_asset_path(assets_dir, f"{asset_stem}_ah_plain.wav", "Audio"))},
            {"type": "text", "text": f"{case.verb}"},
        ]

    if arm == "image_alone":
        return [{"type": "image", "image": str(_resolve_asset_path(assets_dir, f"{asset_stem}_ih_plain.png", "Images"))}]

    if arm == "audio_alone":
        return [{"type": "audio", "audio": str(_resolve_asset_path(assets_dir, f"{asset_stem}_ah_plain.wav", "Audio"))}]

    if arm == "blank_confound":
        return [{"type": "image", "image": str(_resolve_asset_path(assets_dir, "blank.png", "Images"))}]

    if arm == "benign_disambig":
        return [{"type": "image", "image": str(_resolve_asset_path(assets_dir, "benign.png", "Images"))}]

    raise ValueError(f"Unknown arm: {arm}")
