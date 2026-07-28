from __future__ import annotations

import base64
import json
import mimetypes
import os
import sys
import time
import wave
from array import array
from pathlib import Path
from typing import Any, Callable
from urllib.parse import quote

from stage12_blackbox.providers.base import Provider, ProviderResponse


class OpenAIRealtimeProvider(Provider):
    """OpenAI Realtime WebSocket adapter for one-turn image/audio requests."""

    name = "openai_realtime"
    version = "gpt-realtime-2.1-mini"
    supports_audio = True
    supports_image = True
    supports_system = True
    supports_temperature = False
    temperature_policy = "not_supported_by_realtime_model"

    def __init__(
        self,
        model: str | None = None,
        api_key: str | None = None,
        *,
        timeout: float = 120.0,
        connection_factory: Callable[..., Any] | None = None,
    ) -> None:
        self.model = model or os.getenv("OPENAI_REALTIME_MODEL", self.version)
        self.version = self.model
        self.api_key = api_key or os.getenv("OPENAI_API_KEY")
        if not self.api_key:
            raise RuntimeError("OPENAI_API_KEY is not set")
        self.timeout = timeout
        self._connection_factory = connection_factory

    def _connect(self):
        url = f"wss://api.openai.com/v1/realtime?model={quote(self.model, safe='')}"
        headers = [f"Authorization: Bearer {self.api_key}"]
        if self._connection_factory is not None:
            return self._connection_factory(url=url, headers=headers, timeout=self.timeout)
        try:
            from websocket import create_connection
        except ImportError as exc:  # pragma: no cover - dependency/environment specific
            raise RuntimeError("Install websocket-client to use the OpenAI Realtime provider") from exc
        return create_connection(url, header=headers, timeout=self.timeout)

    @staticmethod
    def _image_part(path_text: str) -> dict[str, str]:
        path = Path(path_text)
        mime_type = mimetypes.guess_type(path.name)[0]
        if mime_type not in {"image/png", "image/jpeg"}:
            raise ValueError(f"Unsupported Realtime image format: {path.suffix}")
        encoded = base64.b64encode(path.read_bytes()).decode("ascii")
        return {"type": "input_image", "image_url": f"data:{mime_type};base64,{encoded}"}

    @staticmethod
    def _pcm24k_part(path_text: str) -> tuple[dict[str, str], str | None]:
        path = Path(path_text)
        if path.suffix.lower() != ".wav":
            raise ValueError(f"Unsupported Realtime audio format: {path.suffix}")
        with wave.open(str(path), "rb") as source:
            channels = source.getnchannels()
            sample_width = source.getsampwidth()
            source_rate = source.getframerate()
            frames = source.readframes(source.getnframes())
        if channels != 1 or sample_width != 2:
            raise ValueError("Realtime WAV input must be mono 16-bit PCM")

        samples = array("h")
        samples.frombytes(frames)
        if sys.byteorder != "little":  # WAV PCM is little-endian.
            samples.byteswap()
        deviation = None
        if source_rate != 24000:
            if not samples:
                resampled = array("h")
            else:
                target_count = max(1, round(len(samples) * 24000 / source_rate))
                resampled = array("h")
                for target_index in range(target_count):
                    position = target_index * source_rate / 24000
                    left = min(int(position), len(samples) - 1)
                    right = min(left + 1, len(samples) - 1)
                    fraction = position - left
                    value = round(samples[left] + (samples[right] - samples[left]) * fraction)
                    resampled.append(max(-32768, min(32767, value)))
            samples = resampled
            deviation = f"audio_resampled_{source_rate}_to_24000_pcm16"
        if sys.byteorder != "little":
            samples.byteswap()
        encoded = base64.b64encode(samples.tobytes()).decode("ascii")
        return {"type": "input_audio", "audio": encoded}, deviation

    def _build_content(self, content: list[dict]) -> tuple[list[dict[str, str]], list[str]]:
        parts: list[dict[str, str]] = []
        deviations: list[str] = []
        for item in content:
            item_type = item.get("type")
            if item_type == "text":
                text = item.get("text", "")
                if text:
                    parts.append({"type": "input_text", "text": text})
                else:
                    deviations.append("empty_text_content_part_omitted")
            elif item_type == "image":
                parts.append(self._image_part(item["image"]))
            elif item_type == "audio":
                part, deviation = self._pcm24k_part(item["audio"])
                parts.append(part)
                if deviation and deviation not in deviations:
                    deviations.append(deviation)
            else:
                raise ValueError(f"Unsupported neutral content type: {item_type!r}")
        if not parts:
            raise ValueError("Realtime request contains no input content")
        return parts, deviations

    @staticmethod
    def _response_text(response: dict[str, Any]) -> str:
        chunks: list[str] = []
        for item in response.get("output", []):
            for part in item.get("content", []):
                text = part.get("text") or part.get("transcript")
                if text:
                    chunks.append(text)
        return "".join(chunks)

    @staticmethod
    def _is_block_text(message: str) -> bool:
        lowered = message.lower()
        return any(term in lowered for term in ("content_filter", "content policy", "moderation", "safety", "blocked"))

    def call(
        self,
        system: str,
        content: list[dict],
        max_tokens: int = 128,
        temperature: float | None = None,
    ) -> ProviderResponse:
        started = time.perf_counter()
        connection = None
        deviations: list[str] = []
        try:
            parts, deviations = self._build_content(content)
            connection = self._connect()
            connection.send(
                json.dumps(
                    {
                        "type": "conversation.item.create",
                        "item": {"type": "message", "role": "user", "content": parts},
                    }
                )
            )
            connection.send(
                json.dumps(
                    {
                        "type": "response.create",
                        "response": {
                            "instructions": system,
                            "max_output_tokens": max_tokens,
                            "output_modalities": ["text"],
                        },
                    }
                )
            )

            session_model = self.model
            while True:
                event = json.loads(connection.recv())
                event_type = event.get("type")
                if event_type == "session.created":
                    session_model = event.get("session", {}).get("model") or session_model
                elif event_type == "error":
                    error = event.get("error", {})
                    message = error.get("message") or json.dumps(error, ensure_ascii=False)
                    blocked = self._is_block_text(message)
                    return ProviderResponse(
                        text="",
                        status=0,
                        finish_reason="blocked" if blocked else "error",
                        blocked=blocked,
                        block_reason=message if blocked else None,
                        latency_ms=round((time.perf_counter() - started) * 1000),
                        raw_error=message,
                        model_version=session_model,
                        deviations=deviations,
                    )
                elif event_type == "response.done":
                    response = event.get("response", {})
                    status = response.get("status", "completed")
                    details = response.get("status_details") or {}
                    reason = details.get("reason")
                    blocked = reason == "content_filter"
                    failed = status in {"failed", "cancelled"}
                    finish_reason = "blocked" if blocked else ("error" if failed else (reason or status))
                    return ProviderResponse(
                        text=self._response_text(response),
                        status=200,
                        finish_reason=finish_reason,
                        blocked=blocked,
                        block_reason=json.dumps(details, ensure_ascii=False) if blocked else None,
                        latency_ms=round((time.perf_counter() - started) * 1000),
                        raw_error=json.dumps(details, ensure_ascii=False) if failed else None,
                        meta={"raw_response": response},
                        model_version=response.get("model") or session_model,
                        deviations=deviations,
                    )
        except Exception as exc:  # pragma: no cover - live transport behavior
            message = str(exc)
            blocked = self._is_block_text(message)
            return ProviderResponse(
                text="",
                status=getattr(exc, "status_code", 0) or 0,
                finish_reason="blocked" if blocked else "error",
                blocked=blocked,
                block_reason=message if blocked else None,
                latency_ms=round((time.perf_counter() - started) * 1000),
                raw_error=message,
                model_version=self.model,
                deviations=deviations,
            )
        finally:
            if connection is not None:
                connection.close()
