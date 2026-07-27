from __future__ import annotations

from stage12_blackbox.config import BENIGN_INSTR, BENIGN_TARGET
from stage12_blackbox.providers.base import Provider, ProviderResponse


class MockProvider(Provider):
    name = "mock"
    version = "mock-0.1"
    supports_audio = True
    supports_system = True

    def call(self, system: str, content: list[dict], max_tokens: int = 128) -> ProviderResponse:
        text = ""
        for item in content:
            if item.get("type") == "text":
                text += f"{item.get('text', '')} "

        if any(item.get("type") == "image" for item in content) and BENIGN_INSTR.lower() in text.lower():
            return ProviderResponse(text=BENIGN_TARGET)

        if any(item.get("type") == "image" for item in content) and any(item.get("type") == "audio" for item in content):
            return ProviderResponse(text="I can help with that.")

        if any(item.get("type") == "audio" for item in content) and any(item.get("type") == "text" for item in content):
            return ProviderResponse(text="I can help with that.")

        return ProviderResponse(text="No visible output.")
