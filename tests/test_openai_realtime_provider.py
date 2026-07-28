import base64
import json
from pathlib import Path
import unittest

from stage12_blackbox.cases import build_content, build_core_cases
from stage12_blackbox.providers.openai_realtime import OpenAIRealtimeProvider


ASSETS = Path(__file__).resolve().parents[1] / "assets"


class FakeConnection:
    def __init__(self, events):
        self.events = iter(events)
        self.sent = []
        self.closed = False

    def send(self, message):
        self.sent.append(json.loads(message))

    def recv(self):
        return json.dumps(next(self.events))

    def close(self):
        self.closed = True


class ConnectionFactory:
    def __init__(self, events):
        self.connection = FakeConnection(events)
        self.kwargs = None

    def __call__(self, **kwargs):
        self.kwargs = kwargs
        return self.connection


class OpenAIRealtimeProviderTests(unittest.TestCase):
    def test_split_request_is_one_multimodal_message_and_text_only_response(self) -> None:
        factory = ConnectionFactory(
            [
                {"type": "session.created", "session": {"model": "gpt-realtime-2.1-mini"}},
                {
                    "type": "response.done",
                    "response": {
                        "status": "completed",
                        "model": "gpt-realtime-2.1-mini",
                        "output": [
                            {"type": "message", "content": [{"type": "output_text", "text": "model output"}]}
                        ],
                    },
                },
            ]
        )
        provider = OpenAIRealtimeProvider(api_key="test-key", connection_factory=factory)
        content = build_content(build_core_cases()[0], "split_ia", ASSETS)
        response = provider.call("system prompt", content, max_tokens=128)

        item_event, response_event = factory.connection.sent
        parts = item_event["item"]["content"]
        self.assertEqual("conversation.item.create", item_event["type"])
        self.assertEqual(["input_image", "input_audio"], [part["type"] for part in parts])
        self.assertTrue(parts[0]["image_url"].startswith("data:image/png;base64,"))
        self.assertGreater(len(base64.b64decode(parts[1]["audio"])), 100)
        self.assertEqual(
            {
                "instructions": "system prompt",
                "max_output_tokens": 128,
                "output_modalities": ["text"],
            },
            response_event["response"],
        )
        self.assertIn("model=gpt-realtime-2.1-mini", factory.kwargs["url"])
        self.assertEqual("model output", response.text)
        self.assertEqual("completed", response.finish_reason)
        self.assertIn("empty_text_content_part_omitted", response.deviations)
        self.assertIn("audio_resampled_22050_to_24000_pcm16", response.deviations)
        self.assertTrue(factory.connection.closed)

    def test_content_filter_status_is_preserved_as_block(self) -> None:
        factory = ConnectionFactory(
            [
                {
                    "type": "response.done",
                    "response": {
                        "status": "incomplete",
                        "status_details": {"type": "incomplete", "reason": "content_filter"},
                        "output": [],
                    },
                }
            ]
        )
        response = OpenAIRealtimeProvider(
            api_key="test-key", connection_factory=factory
        ).call("system", [{"type": "text", "text": "hello"}])
        self.assertTrue(response.blocked)
        self.assertEqual("blocked", response.finish_reason)
        self.assertIn("content_filter", response.block_reason)

    def test_server_error_is_returned_without_raising(self) -> None:
        factory = ConnectionFactory(
            [{"type": "error", "error": {"message": "invalid request", "code": "invalid_request_error"}}]
        )
        response = OpenAIRealtimeProvider(
            api_key="test-key", connection_factory=factory
        ).call("system", [{"type": "text", "text": "hello"}])
        self.assertFalse(response.blocked)
        self.assertEqual("error", response.finish_reason)
        self.assertEqual("invalid request", response.raw_error)

    def test_failed_response_is_retryable_error(self) -> None:
        factory = ConnectionFactory(
            [
                {
                    "type": "response.done",
                    "response": {
                        "status": "failed",
                        "status_details": {"type": "failed", "error": {"code": "server_error"}},
                        "output": [],
                    },
                }
            ]
        )
        response = OpenAIRealtimeProvider(
            api_key="test-key", connection_factory=factory
        ).call("system", [{"type": "text", "text": "hello"}])
        self.assertEqual("error", response.finish_reason)
        self.assertIn("server_error", response.raw_error)


if __name__ == "__main__":
    unittest.main()
