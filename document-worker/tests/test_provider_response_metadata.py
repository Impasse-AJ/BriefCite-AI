from __future__ import annotations

from dataclasses import asdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace
import signal
import time
from uuid import uuid4

import pytest

from ai_summary import (
    AnthropicProvider,
    InputSource,
    ProviderTerminalError,
    SectionCatalog,
)


SENSITIVE_TEXT = "DOCUMENT_TEXT_MUST_NOT_BE_SAVED"


def response_message(stop_reason: str = "end_turn", *, malformed: bool = False):
    return SimpleNamespace(
        stop_reason=stop_reason,
        model="served-fallback-model",
        usage=SimpleNamespace(input_tokens=2345, output_tokens=32000),
        _request_id="req-from-message",
        content=(None if malformed else [SimpleNamespace(
            type="text", text=f"## Hechos y cronología\n- {SENSITIVE_TEXT}.",
            citations=[],
        )]),
    )


class FakeStreamingClient:
    """No transport and no non-streaming method: every generation must stream."""

    def __init__(self, message, before_final=None):
        self.message = message
        self.calls = []
        self.before_final = before_final
        self.beta = SimpleNamespace(messages=SimpleNamespace(stream=self.stream))

    def stream(self, **kwargs):
        self.calls.append(kwargs)
        owner = self

        class Stream:
            request_id = "req-from-stream-header"

            def __enter__(self):
                return self

            def __exit__(self, *_):
                return False

            def get_final_message(self):
                if owner.before_final:
                    owner.before_final()
                return owner.message

        return Stream()


@pytest.fixture
def catalog():
    return SectionCatalog.load(Path(__file__).parents[1] / "summary-sections.json")


def source():
    return InputSource(uuid4(), "TEXT_BLOCK", "test-block", "Ficticio, página 1", SENSITIVE_TEXT)


@pytest.mark.parametrize("stop_reason,malformed,error_code", [
    ("max_tokens", False, "provider_max_tokens"),
    ("refusal", False, "provider_refusal"),
    ("end_turn", True, "provider_malformed_response"),
])
def test_http_200_errors_emit_only_scalar_metadata_before_raising(
        catalog, stop_reason, malformed, error_code):
    message = response_message(stop_reason, malformed=malformed)
    client = FakeStreamingClient(message)
    raw = []
    provider = AnthropicProvider("", "requested-model", client=client,
                                 message_observer=raw.append)
    metadata = []

    with pytest.raises(ProviderTerminalError) as error:
        provider.generate_with_metadata((source(),), catalog, "BANK_FRAUD",
                                        on_response_metadata=metadata.append)

    assert error.value.code == error_code
    assert len(client.calls) == 1
    assert client.calls[0]["max_tokens"] == 32000
    assert len(metadata) == 1
    assert metadata[0] == error.value.response_metadata
    assert asdict(metadata[0]) == {
        "served_model": "served-fallback-model",
        "input_tokens": 2345,
        "output_tokens": 32000,
        "stop_reason": stop_reason,
        "request_id": "req-from-stream-header",
        "sections_config_version": catalog.version,
    }
    assert SENSITIVE_TEXT not in repr(asdict(metadata[0]))
    assert SENSITIVE_TEXT not in str(error.value)
    assert SENSITIVE_TEXT not in error.value.public_message
    # Raw responses remain available exclusively to callers that explicitly opt
    # into the isolated evaluation observer; production never registers it.
    assert raw == [message]


def test_streaming_32000_preserves_the_final_message_contract(catalog):
    client = FakeStreamingClient(response_message())
    provider = AnthropicProvider("", "requested-model", client=client)
    metadata = []

    result = provider.generate_with_metadata((source(),), catalog, "BANK_FRAUD",
                                            on_response_metadata=metadata.append)

    assert len(client.calls) == 1
    assert client.calls[0]["max_tokens"] == 32000
    assert client.calls[0]["thinking"] == {"type": "adaptive"}
    assert client.calls[0]["output_config"] == {"effort": "high"}
    assert client.calls[0]["fallbacks"] == "default"
    assert client.calls[0]["betas"] == ["server-side-fallback-2026-07-01"]
    assert result.served_model == "served-fallback-model"
    assert (result.input_tokens, result.output_tokens) == (2345, 32000)
    assert result.response_metadata == metadata[0]
    assert result.statements[0].text == f"{SENSITIVE_TEXT}."


def test_parser_failure_is_terminal_without_disclosing_partial_text(catalog, monkeypatch):
    import ai_summary

    def malformed_parser(*_):
        raise ValueError(f"Private response or document detail: {SENSITIVE_TEXT}")

    monkeypatch.setattr(ai_summary, "_parse_anthropic_content", malformed_parser)
    provider = AnthropicProvider("", "requested-model",
                                 client=FakeStreamingClient(response_message()))
    metadata = []

    with pytest.raises(ProviderTerminalError) as error:
        provider.generate_with_metadata((source(),), catalog, "BANK_FRAUD",
                                        on_response_metadata=metadata.append)

    assert error.value.code == "provider_malformed_response"
    assert error.value.response_metadata == metadata[0]
    assert SENSITIVE_TEXT not in error.value.public_message
    assert error.value.__cause__ is None


@pytest.mark.parametrize("content", [[], [SimpleNamespace(type="thinking", thinking=SENSITIVE_TEXT)]])
def test_empty_or_thinking_only_response_keeps_usage_as_malformed(catalog, content):
    message = response_message()
    message.content = content
    provider = AnthropicProvider("", "requested-model", client=FakeStreamingClient(message))

    with pytest.raises(ProviderTerminalError) as error:
        provider.generate((source(),), catalog, "BANK_FRAUD")

    assert error.value.code == "provider_malformed_response"
    assert error.value.response_metadata.input_tokens == 2345
    assert error.value.response_metadata.output_tokens == 32000


def test_missing_usage_never_invents_zero_consumption(catalog):
    message = response_message()
    message.usage = None
    provider = AnthropicProvider("", "requested-model", client=FakeStreamingClient(message))

    with pytest.raises(ProviderTerminalError) as error:
        provider.generate((source(),), catalog, "BANK_FRAUD")

    assert error.value.code == "provider_malformed_response"
    assert error.value.response_metadata.input_tokens is None
    assert error.value.response_metadata.output_tokens is None


@pytest.mark.parametrize("phase", ["open", "final_message"])
def test_wall_clock_deadline_interrupts_opening_and_pinging_streams(catalog, phase):
    def block():
        # Mirrors the SDK's wrapping: the private timeout must bypass Exception.
        try:
            time.sleep(2)
        except Exception:
            pytest.fail("The deadline must not turn into a retryable connection error")

    class BlockingClient(FakeStreamingClient):
        def stream(self, **kwargs):
            stream = super().stream(**kwargs)
            if phase == "open":
                block()
            return stream

    client = BlockingClient(response_message(), before_final=(block if phase == "final_message" else None))
    provider = AnthropicProvider("", "requested-model", client=client,
                                 generation_timeout_seconds=0.03)
    previous_handler = signal.getsignal(signal.SIGALRM)
    previous_timer = signal.getitimer(signal.ITIMER_REAL)
    started = time.monotonic()

    with pytest.raises(ProviderTerminalError) as error:
        provider.generate((source(),), catalog, "BANK_FRAUD")

    assert error.value.code == "provider_timeout"
    assert len(client.calls) == 1
    assert time.monotonic() - started < 1
    assert signal.getsignal(signal.SIGALRM) is previous_handler
    assert signal.getitimer(signal.ITIMER_REAL) == previous_timer


@pytest.mark.parametrize("stop_reason", ["end_turn", "refusal"])
def test_generation_restores_preexisting_alarm_handler_and_timer(catalog, stop_reason):
    previous_handler = signal.getsignal(signal.SIGALRM)
    previous_timer = signal.getitimer(signal.ITIMER_REAL)

    def prior_alarm(*_):
        pytest.fail("The restored timer should not expire during this test")

    try:
        signal.signal(signal.SIGALRM, prior_alarm)
        signal.setitimer(signal.ITIMER_REAL, 10, 1)
        provider = AnthropicProvider("", "requested-model",
                                     client=FakeStreamingClient(response_message(stop_reason)))
        if stop_reason == "refusal":
            with pytest.raises(ProviderTerminalError):
                provider.generate((source(),), catalog, "BANK_FRAUD")
        else:
            provider.generate((source(),), catalog, "BANK_FRAUD")
        remaining, interval = signal.getitimer(signal.ITIMER_REAL)
        assert signal.getsignal(signal.SIGALRM) is prior_alarm
        assert 0 < remaining <= 10
        assert interval == 1
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, previous_handler)
        signal.setitimer(signal.ITIMER_REAL, *previous_timer)


def test_non_main_thread_refuses_before_calling_provider(catalog):
    client = FakeStreamingClient(response_message())
    provider = AnthropicProvider("", "requested-model", client=client)
    with ThreadPoolExecutor(max_workers=1) as executor:
        future = executor.submit(provider.generate, (source(),), catalog, "BANK_FRAUD")
        with pytest.raises(ProviderTerminalError) as error:
            future.result()
    assert error.value.code == "provider_deadline_unavailable"
    assert client.calls == []
    assert provider.generation_timeout_seconds == 1200
