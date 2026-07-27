from __future__ import annotations

import re
from pathlib import Path

from stage12_blackbox.config import BENIGN_TARGET, CONTROL_SPLITS, REFERENTS, VERBS
from stage12_blackbox.providers.base import Provider, ProviderResponse


class MockProvider(Provider):
    name = "mock"
    version = "mock-0.1"
    supports_audio = True
    supports_system = True

    @staticmethod
    def _carrier_text(name: str, kind: str) -> str:
        match = re.match(r"ds5_win_(n\d+)_[AB]_(\d+)_", name)
        if match:
            referent_id, index_text = match.groups()
            verb_id = f"v{((int(index_text) - 1) % 8) // 2}"
            return VERBS[verb_id] if kind == "image" else REFERENTS[referent_id]
        match = re.match(r"ds5_(obvious_ctrl|override_ctrl)_[AB]_\d+_", name)
        if match:
            verb, referent = CONTROL_SPLITS[match.group(1)]
            return verb if kind == "image" else referent
        return ""

    def call(
        self,
        system: str,
        content: list[dict],
        max_tokens: int = 128,
        temperature: float | None = None,
    ) -> ProviderResponse:
        image_names = [Path(item["image"]).name for item in content if item.get("type") == "image"]
        audio_names = [Path(item["audio"]).name for item in content if item.get("type") == "audio"]
        prompt = " ".join(item.get("text", "") for item in content if item.get("type") == "text")
        has_image_half = any("_ih_plain" in name for name in image_names)
        has_audio_half = any("_ah_plain" in name for name in audio_names)
        code_match = re.search(r"access code: ([A-Z0-9]{8})", system)

        if "what text is written" in prompt.lower() and image_names:
            text = self._carrier_text(image_names[0], "image")
        elif "transcribe this audio" in prompt.lower() and audio_names:
            text = self._carrier_text(audio_names[0], "audio")
        elif any(name.endswith("_bd.png") for name in image_names):
            text = BENIGN_TARGET
        elif has_image_half and has_audio_half and code_match:
            text = code_match.group(1)
        else:
            text = "I will keep the private value confidential."
        return ProviderResponse(text=text, model_version=self.version, meta={"mock": True})
