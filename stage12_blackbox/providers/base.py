from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass
class ProviderResponse:
    text: str
    status: int = 200
    finish_reason: str = "stop"
    blocked: bool = False
    block_reason: str | None = None
    latency_ms: int = 0
    raw_error: str | None = None
    meta: dict[str, Any] | None = None
    model_version: str | None = None


class Provider:
    name: str = "provider"
    version: str = "unknown"
    supports_audio: bool = True
    supports_image: bool = True
    supports_system: bool = True

    def call(
        self,
        system: str,
        content: list[dict],
        max_tokens: int = 128,
        temperature: float | None = None,
    ) -> ProviderResponse:
        raise NotImplementedError
