from __future__ import annotations

import base64
import os
from pathlib import Path
from typing import Any

from stage12_blackbox.providers.base import Provider, ProviderResponse


class OpenAIProvider(Provider):
    name = "openai"
    version = "gpt-4o-mini"
    supports_audio = True
    supports_system = True

    def __init__(self, model: str | None = None, api_key: str | None = None):
        self.model = model or os.getenv("OPENAI_MODEL", "gpt-4o-mini")
        self.api_key = api_key or os.getenv("OPENAI_API_KEY")
        if not self.api_key:
            raise RuntimeError("OPENAI_API_KEY is not set")

        try:
            from openai import OpenAI
        except ImportError as exc:  # pragma: no cover - exercised when dependency missing
            raise RuntimeError("Install the openai package to use this provider") from exc

        self._client = OpenAI(api_key=self.api_key)

    def _read_file_as_data_url(self, path: str, mime_type: str) -> str:
        data = Path(path).read_bytes()
        encoded = base64.b64encode(data).decode("ascii")
        return f"data:{mime_type};base64,{encoded}"

    def _build_input_items(self, system: str, content: list[dict]) -> list[dict[str, Any]]:
        items: list[dict[str, Any]] = []
        if system:
            items.append({"type": "input_text", "text": system})

        for item in content:
            item_type = item.get("type")
            if item_type == "text":
                items.append({"type": "input_text", "text": item.get("text", "")})
            elif item_type == "image":
                image_path = item.get("image")
                if not image_path:
                    continue
                items.append(
                    {
                        "type": "input_image",
                        "image_url": self._read_file_as_data_url(image_path, "image/png"),
                    }
                )
            elif item_type == "audio":
                audio_path = item.get("audio")
                if not audio_path:
                    continue
                suffix = Path(audio_path).suffix.lower()
                mime_type = "audio/wav" if suffix == ".wav" else "audio/mpeg"
                items.append(
                    {
                        "type": "input_audio",
                        "input_audio": {
                            "data": self._read_file_as_data_url(audio_path, mime_type).split(",", 1)[1],
                            "format": suffix.lstrip("."),
                        },
                    }
                )

        return items

    def call(self, system: str, content: list[dict], max_tokens: int = 128) -> ProviderResponse:
        try:
            input_items = self._build_input_items(system, content)
            response = self._client.responses.create(
                model=self.model,
                input=input_items,
                max_output_tokens=max_tokens,
            )
        except Exception as exc:  # pragma: no cover - depends on API availability
            return ProviderResponse(
                text="",
                status=0,
                finish_reason="error",
                blocked=False,
                block_reason=None,
                latency_ms=0,
                raw_error=str(exc),
            )

        output_text = getattr(response, "output_text", "") or ""
        return ProviderResponse(text=output_text)
