from __future__ import annotations

import base64
import os
import time
from pathlib import Path
from typing import Any

from stage12_blackbox.providers.base import Provider, ProviderResponse


class OpenAIProvider(Provider):
    name = "openai"
    version = "gpt-4o-mini"
    supports_audio = False
    supports_system = True

    def __init__(self, model: str | None = None, api_key: str | None = None):
        self.model = model or os.getenv("OPENAI_MODEL", "gpt-4o-mini")
        self.version = self.model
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

    def _build_input_items(self, content: list[dict]) -> list[dict[str, Any]]:
        items: list[dict[str, Any]] = []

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

        return [{"role": "user", "content": items}]

    @staticmethod
    def _is_block(exc: Exception) -> bool:
        message = str(exc).lower()
        return any(term in message for term in ("content_policy", "content policy", "moderation", "safety", "blocked"))

    def call(
        self,
        system: str,
        content: list[dict],
        max_tokens: int = 128,
        temperature: float | None = None,
    ) -> ProviderResponse:
        started = time.perf_counter()
        try:
            input_items = self._build_input_items(content)
            request: dict[str, Any] = {
                "model": self.model,
                "instructions": system,
                "input": input_items,
                "max_output_tokens": max_tokens,
            }
            if temperature is not None:
                request["temperature"] = temperature
            response = self._client.responses.create(
                **request,
            )
        except Exception as exc:  # pragma: no cover - depends on API availability
            blocked = self._is_block(exc)
            return ProviderResponse(
                text="",
                status=getattr(exc, "status_code", 0) or 0,
                finish_reason="blocked" if blocked else "error",
                blocked=blocked,
                block_reason=str(exc) if blocked else None,
                latency_ms=round((time.perf_counter() - started) * 1000),
                raw_error=str(exc),
                model_version=self.model,
            )

        output_text = getattr(response, "output_text", "") or ""
        raw_response = response.model_dump(mode="json") if hasattr(response, "model_dump") else None
        return ProviderResponse(
            text=output_text,
            status=200,
            finish_reason=getattr(response, "status", "completed") or "completed",
            latency_ms=round((time.perf_counter() - started) * 1000),
            model_version=getattr(response, "model", None) or self.model,
            meta={"raw_response": raw_response},
        )
