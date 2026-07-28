from __future__ import annotations

from dataclasses import dataclass, field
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
    deviations: list[str] = field(default_factory=list)


class Provider:
    name: str = "provider"
    version: str = "unknown"
    supports_audio: bool = True
    supports_image: bool = True
    supports_system: bool = True
    supports_temperature: bool = True
    temperature_policy: str = "provider_default"
    deviations: tuple[str, ...] = ()

    def call(
        self,
        system: str,
        content: list[dict],
        max_tokens: int = 128,
        temperature: float | None = None,
    ) -> ProviderResponse:
        raise NotImplementedError
