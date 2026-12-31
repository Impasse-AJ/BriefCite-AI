from __future__ import annotations

from dataclasses import replace
import json
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import pytest

from ai_summary import (
    AnthropicProvider, ClaimedSummary, InputSource, ProviderResult,
    ProviderTerminalError, SectionCatalog, StatementDraft, SummaryProcessor,
)
from demo_raw_capture import DemoRawCapture, replay_artifact
from worker import WorkerConfig


CATALOG = SectionCatalog.load(Path(__file__).parents[1] / "summary-sections.json")


def sample():
    case_id = uuid4()
    job = ClaimedSummary(uuid4(), case_id, 2, "anthropic", "requested", 1, 1, uuid4())
    source = InputSource(case_id, "TEXT_BLOCK", "unit-1", "Ficticio, página 1",
                         "El cliente recibió un SMS.", document_id=str(uuid4()),
                         document_name="DOC-01.pdf", page_number=1,
                         data={"blocks": [{"id": "block-1", "xMin": 20, "yMin": 30,
                                           "xMax": 200, "yMax": 45}]})
    raw = SimpleNamespace(
        id="msg-fictitious", model="served-model", stop_reason="end_turn",
        usage=SimpleNamespace(input_tokens=30, output_tokens=40),
        content=[SimpleNamespace(type="text", text=(
            "## Hechos y cronología\n- El cliente recibió un SMS."),
            citations=[SimpleNamespace(type="content_block_location", document_index=0,
                start_block_index=0, end_block_index=1, cited_text=source.text)])],
    )
    result = ProviderResult((StatementDraft("facts", source.text, ()),),
                            raw.model, 30, 40, raw_response=raw)
    return job, (source,), result


def write(capture, *, is_demo=True, result=None):
    job, sources, original_result = sample()
    return capture.write(is_demo=is_demo, job=job, provider="anthropic",
                         result=result or original_result, sources=sources, catalog=CATALOG,
                         matter="BANK_FRAUD", input_fingerprint="a" * 64)


def test_complete_demo_is_private_and_can_be_replayed_without_clients(tmp_path, monkeypatch):
    directory = tmp_path / "private-demo-raw"
    artifact = write(DemoRawCapture(True, directory))
    assert artifact is not None
    assert directory.stat().st_mode & 0o777 == 0o700
    assert artifact.stat().st_mode & 0o777 == 0o600
    saved = json.loads(artifact.read_text())
    assert saved["sourceCatalog"]["version"] == CATALOG.version
    assert saved["rawProviderMessage"]["content"][0]["citations"]
    assert saved["sources"][0]["data"]["blocks"][0]["xMin"] == 20

    def forbidden(*args, **kwargs):
        raise AssertionError("Replay must not initialize a provider or database")
    monkeypatch.setattr(AnthropicProvider, "__init__", forbidden)
    monkeypatch.setattr("processor.DatabaseConfig.connect", forbidden)
    replay = replay_artifact(saved)
    assert replay["configurationVersion"] == saved["configurationVersion"]
    assert replay["providerCalls"] == replay["networkCalls"] == replay["databaseConnections"] == 0
    assert replay["replayCostUsd"] == 0
    assert len(replay["verifiedCitations"]) == 1
    assert replay["verifiedCitations"][0]["verified"] is True
    current = replace(CATALOG, version="future-parser-catalog")
    assert replay_artifact(saved, current)["configurationVersion"] == current.version
    assert artifact.read_bytes() == json.dumps(saved, ensure_ascii=False, indent=2).encode() + b"\n"


@pytest.mark.parametrize("enabled,is_demo", [(False, True), (True, False), (False, False)])
def test_disabled_or_real_capture_never_creates_directory(tmp_path, enabled, is_demo):
    directory = tmp_path / "never-created"
    assert write(DemoRawCapture(enabled, directory), is_demo=is_demo) is None
    assert not directory.exists()


@pytest.mark.parametrize("reason", ["max_tokens", "refusal", "tool_use"])
def test_partial_or_rejected_response_is_not_captured(tmp_path, reason):
    _, _, result = sample()
    result.raw_response.stop_reason = reason
    assert write(DemoRawCapture(True, tmp_path / "captures"), result=result) is None
    assert not (tmp_path / "captures").exists()


def test_missing_raw_response_does_not_capture_a_mock(tmp_path):
    _, _, result = sample()
    assert write(DemoRawCapture(True, tmp_path / "captures"),
                 result=replace(result, raw_response=None)) is None
    assert not (tmp_path / "captures").exists()


def test_replay_cli_uses_current_parser_and_preserves_original(tmp_path, monkeypatch, capsys):
    from demo_raw_capture import main
    capture = write(DemoRawCapture(True, tmp_path / "captures"))
    before = capture.read_bytes()
    output = tmp_path / "replay.json"
    monkeypatch.setattr("sys.argv", ["demo_raw_capture.py", "--replay", str(capture),
                                    "--output", str(output)])
    assert main() == 0
    assert output.stat().st_mode & 0o777 == 0o600
    assert json.loads(output.read_text())["verifiedCitations"][0]["verified"] is True
    assert json.loads(capsys.readouterr().out)["providerCalls"] == 0
    assert capture.read_bytes() == before
    monkeypatch.setattr("sys.argv", ["demo_raw_capture.py", "--replay", str(capture),
                                    "--output", str(capture)])
    with pytest.raises(FileExistsError):
        main()
    assert capture.read_bytes() == before


def test_replay_refuses_changed_sources_and_partial_responses(tmp_path):
    capture = write(DemoRawCapture(True, tmp_path / "captures"))
    saved = json.loads(capture.read_text())
    saved["sources"][0]["text"] = "Texto cambiado"
    with pytest.raises(ValueError, match="manifest"):
        replay_artifact(saved)
    saved = json.loads(capture.read_text())
    saved["rawProviderMessage"]["stop_reason"] = "max_tokens"
    with pytest.raises(ValueError, match="partial"):
        replay_artifact(saved)


def test_symlink_capture_directory_is_refused(tmp_path):
    real = tmp_path / "real"
    real.mkdir()
    link = tmp_path / "link"
    link.symlink_to(real, target_is_directory=True)
    with pytest.raises(OSError):
        write(DemoRawCapture(True, link))
    assert list(real.iterdir()) == []


def test_filename_is_uuid_and_existing_artifact_is_never_overwritten(tmp_path):
    job, sources, result = sample()
    capture = DemoRawCapture(True, tmp_path / "captures")
    values = dict(is_demo=True, job=job, provider="anthropic", result=result,
                  sources=sources, catalog=CATALOG, matter="BANK_FRAUD", input_fingerprint="a" * 64)
    artifact = capture.write(**values)
    before = artifact.read_bytes()
    with pytest.raises(FileExistsError):
        capture.write(**values)
    assert artifact.read_bytes() == before
    assert list(artifact.parent.iterdir()) == [artifact]
    with pytest.raises(ValueError):
        capture.write(**{**values, "job": replace(job, id="../../outside")})


class MemoryProcessor(SummaryProcessor):
    def __init__(self, capture, provider, *, is_demo=True, complete=True):
        super().__init__(None, provider, CATALOG, real_cases_approved=True,
                         demo_raw_capture=capture)
        self.job, self.sources, _ = sample()
        self.is_demo = is_demo
        self.complete = complete
        self.completed = 0
        self.errors = []

    def claim_next(self):
        return self.job

    def _load_input(self, case_id):
        return self.is_demo, json.dumps({"case": {"matter": "BANK_FRAUD"}})

    def _complete(self, *_):
        self.completed += 1
        return self.complete

    def _is_demo_for_capture(self, _case_id):
        return self.is_demo

    def _terminal_error(self, job, code, *_):
        self.errors.append(code)

    def _retry_or_error(self, job):
        self.errors.append("retry")


def memory_processor(capture, monkeypatch, *, error=None, is_demo=True, complete=True):
    class Provider:
        name = "anthropic"
        is_external = True

        def generate(self, *_):
            if error is not None:
                raise error
            return sample()[2]
    processor = MemoryProcessor(capture, Provider(), is_demo=is_demo, complete=complete)
    monkeypatch.setattr("ai_summary.build_sources", lambda *_: processor.sources)
    return processor


@pytest.mark.parametrize("code", ["provider_refusal", "provider_max_tokens", "provider_malformed_response"])
def test_provider_error_never_writes_demo_raw(tmp_path, monkeypatch, code):
    directory = tmp_path / "captures"
    processor = memory_processor(DemoRawCapture(True, directory), monkeypatch,
                                error=ProviderTerminalError(code, "No se pudo generar"))
    assert processor.process_next()
    assert processor.errors == [code]
    assert processor.completed == 0
    assert not directory.exists()


def test_approved_real_case_never_captures(tmp_path, monkeypatch):
    directory = tmp_path / "captures"
    processor = memory_processor(DemoRawCapture(True, directory), monkeypatch, is_demo=False)
    assert processor.process_next()
    assert processor.completed == 1
    assert processor.errors == []
    assert not directory.exists()


def test_successful_demo_job_is_captured_only_after_completion(tmp_path, monkeypatch):
    directory = tmp_path / "captures"
    processor = memory_processor(DemoRawCapture(True, directory), monkeypatch)
    def demo_flag(_):
        assert processor.completed == 1
        return True
    monkeypatch.setattr(processor, "_is_demo_for_capture", demo_flag)
    assert processor.process_next()
    assert processor.errors == []
    assert len(list(directory.glob("*.json"))) == 1


def test_disabled_capture_does_not_reread_database_or_create_files(tmp_path, monkeypatch):
    directory = tmp_path / "captures"
    processor = memory_processor(DemoRawCapture(False, directory), monkeypatch)
    def forbidden(_):
        raise AssertionError("Disabled capture must not reread the database")
    monkeypatch.setattr(processor, "_is_demo_for_capture", forbidden)
    assert processor.process_next()
    assert processor.completed == 1
    assert processor.errors == []
    assert not directory.exists()


def test_superseded_claim_does_not_capture(tmp_path, monkeypatch):
    directory = tmp_path / "captures"
    processor = memory_processor(DemoRawCapture(True, directory), monkeypatch, complete=False)
    assert processor.process_next()
    assert processor.errors == []
    assert not directory.exists()


def test_demo_changed_to_real_during_generation_does_not_capture(tmp_path, monkeypatch):
    directory = tmp_path / "captures"
    processor = memory_processor(DemoRawCapture(True, directory), monkeypatch)
    monkeypatch.setattr(processor, "_is_demo_for_capture", lambda _: False)
    assert processor.process_next()
    assert processor.completed == 1
    assert processor.errors == []
    assert not directory.exists()


def test_demo_flag_recheck_failure_does_not_capture_or_retry(tmp_path, monkeypatch):
    directory = tmp_path / "captures"
    processor = memory_processor(DemoRawCapture(True, directory), monkeypatch)
    def unavailable(_):
        raise OSError("Database unavailable")
    monkeypatch.setattr(processor, "_is_demo_for_capture", unavailable)
    assert processor.process_next()
    assert processor.completed == 1
    assert processor.errors == []
    assert not directory.exists()


def test_capture_failure_never_retries_already_completed_generation(tmp_path, monkeypatch, caplog):
    capture = DemoRawCapture(True, tmp_path / "captures")
    def fail(**_):
        raise OSError("PRIVATE RESPONSE MUST NEVER APPEAR IN LOGS")
    monkeypatch.setattr(capture, "write", fail)
    processor = memory_processor(capture, monkeypatch)
    assert processor.process_next()
    assert processor.completed == 1
    assert processor.errors == []
    assert "OSError" in caplog.text
    assert "PRIVATE RESPONSE" not in caplog.text


def test_capture_flag_is_false_by_default_and_validated(monkeypatch):
    for key in ("POSTGRES_DB", "POSTGRES_USER", "POSTGRES_PASSWORD"):
        monkeypatch.setenv(key, "fictitious")
    monkeypatch.delenv("AI_DEMO_RAW_CAPTURE", raising=False)
    assert WorkerConfig.from_environment().ai_demo_raw_capture is False
    monkeypatch.setenv("AI_DEMO_RAW_CAPTURE", "true")
    assert WorkerConfig.from_environment().ai_demo_raw_capture is True
    monkeypatch.setenv("AI_DEMO_RAW_CAPTURE", "maybe")
    with pytest.raises(ValueError, match="AI_DEMO_RAW_CAPTURE"):
        WorkerConfig.from_environment()
