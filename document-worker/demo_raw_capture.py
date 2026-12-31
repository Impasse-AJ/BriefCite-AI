"""Opt-in, private demo replay artifacts. No SDK or database clients are created.

Captures intentionally contain source text. They are never suitable for real
cases, even when external processing of those cases has been approved.
"""

from __future__ import annotations

import argparse
from dataclasses import asdict
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from uuid import UUID, uuid4


def _json_value(value: Any) -> Any:
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if isinstance(value, UUID):
        return str(value)
    if isinstance(value, (tuple, list)):
        return [_json_value(item) for item in value]
    if isinstance(value, dict):
        return {str(key): _json_value(item) for key, item in value.items()}
    if callable(getattr(value, "model_dump", None)):
        return value.model_dump(mode="json")
    if isinstance(value, SimpleNamespace):
        return _json_value(vars(value))
    raise TypeError("Unsupported artifact value")


def _digest(value: Any) -> str:
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
                                     separators=(",", ":")).encode("utf-8")).hexdigest()


class DemoRawCapture:
    def __init__(self, enabled: bool = False,
            directory: str | Path = "/app/ai-demo-raw") -> None:
        self.enabled = enabled
        self.directory = Path(directory)

    def write(self, *, is_demo: bool, job: Any, provider: str, result: Any,
            sources: tuple, catalog: Any, matter: str,
            input_fingerprint: str) -> Path | None:
        # A second gate at the I/O boundary: a reference prefix or approval of
        # external real cases can never substitute the database is_demo flag.
        if self.enabled is not True or is_demo is not True or result.raw_response is None:
            return None
        raw = _json_value(result.raw_response)
        if (not isinstance(raw, dict) or raw.get("stop_reason") != "end_turn"
                or not isinstance(raw.get("content"), list) or not raw["content"]):
            return None
        source_values = _json_value([asdict(source) for source in sources])
        if any(source["case_id"] != str(job.case_id) for source in source_values):
            raise ValueError("Capture source belongs to another case")
        artifact = {
            "schemaVersion": 1,
            "mode": "demo-raw-capture",
            "status": "completed",
            "isDemo": True,
            "capturedAt": datetime.now(timezone.utc).isoformat(),
            "caseId": str(job.case_id),
            "summaryId": str(job.id),
            "summaryVersion": job.version,
            "provider": provider,
            "requestedModel": job.requested_model,
            "configurationVersion": catalog.version,
            "inputFingerprint": input_fingerprint,
            "matter": matter,
            "sourceCatalog": _json_value(asdict(catalog)),
            "sources": source_values,
            "sourceManifestSha256": _digest(source_values),
            # SDK message only, never the client, request headers or API key.
            "rawProviderMessage": raw,
            "responseMetadata": (_json_value(asdict(result.response_metadata))
                                 if result.response_metadata else None),
        }
        return self._write_private_artifact(job.id, artifact)

    def _write_private_artifact(self, summary_id: UUID, artifact: dict) -> Path:
        # UUID-only filenames do not use client-supplied paths or case names.
        name = f"{UUID(str(summary_id))}.json"
        self.directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        directory_fd = os.open(self.directory, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        temp_name = f".capture-{uuid4()}.tmp"
        try:
            if os.fstat(directory_fd).st_uid != os.getuid():
                raise PermissionError("Capture directory has a different owner")
            os.fchmod(directory_fd, 0o700)
            flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW
            descriptor = os.open(temp_name, flags, 0o600, dir_fd=directory_fd)
            with os.fdopen(descriptor, "w", encoding="utf-8") as output:
                os.fchmod(output.fileno(), 0o600)
                json.dump(artifact, output, ensure_ascii=False, indent=2)
                output.write("\n")
                output.flush()
                os.fsync(output.fileno())
            # Exclusive atomic publication: never overwrite an earlier capture,
            # a symlink, or a concurrently written artifact for the same summary.
            os.link(temp_name, name, src_dir_fd=directory_fd, dst_dir_fd=directory_fd,
                    follow_symlinks=False)
            os.fsync(directory_fd)
        finally:
            try:
                os.unlink(temp_name, dir_fd=directory_fd)
            except FileNotFoundError:
                pass
            os.close(directory_fd)
        return self.directory / name


def replay_artifact(saved: dict, catalog: Any | None = None) -> dict:
    """Reparse a complete demo with today's parser and original or new catalog."""
    from ai_summary import (
        ChecklistItem, InputSource, ProviderResult, SectionCatalog,
        SummarySection, _parse_anthropic_content, verify_result,
    )

    if (saved.get("mode") != "demo-raw-capture" or saved.get("schemaVersion") != 1
            or saved.get("isDemo") is not True or saved.get("status") != "completed"):
        raise ValueError("Replay requires a complete demo capture")
    source_values = saved["sources"]
    if _digest(source_values) != saved["sourceManifestSha256"]:
        raise ValueError("The source manifest has changed")
    case_id = UUID(saved["caseId"])
    if any(source["case_id"] != str(case_id) for source in source_values):
        raise ValueError("Replay source belongs to another case")
    sources = tuple(InputSource(**{**source, "case_id": case_id}) for source in source_values)
    if catalog is None:
        raw_catalog = saved["sourceCatalog"]
        catalog = SectionCatalog(
            str(raw_catalog["version"]),
            tuple(SummarySection(**section) for section in raw_catalog["sections"]),
            tuple(raw_catalog["writing_rules"]),
            tuple(ChecklistItem.from_json(item) for item in raw_catalog["generic_checklist"]),
            {matter: tuple(ChecklistItem.from_json(item) for item in items)
             for matter, items in raw_catalog["matter_checklists"].items()},
        )
    raw = json.loads(json.dumps(saved["rawProviderMessage"]),
                     object_hook=lambda value: SimpleNamespace(**value))
    if raw.stop_reason != "end_turn":
        raise ValueError("A partial response cannot be replayed")
    result = ProviderResult(
        tuple(_parse_anthropic_content(raw.content, list(sources), catalog, saved["matter"])),
        raw.model, raw.usage.input_tokens, raw.usage.output_tokens,
    )
    content, citations = verify_result(case_id, result, sources, catalog.sections)
    return {
        "mode": "demo-raw-replay", "sourceSummaryId": saved["summaryId"],
        "sourceConfigurationVersion": saved["configurationVersion"],
        "configurationVersion": catalog.version,
        "networkCalls": 0, "databaseConnections": 0, "providerCalls": 0,
        "replayCostUsd": 0, "verifiedSummary": content, "verifiedCitations": citations,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--replay", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--sections", type=Path,
                        help="Use this catalog; otherwise the captured original catalog is used")
    arguments = parser.parse_args()
    saved = json.loads(arguments.replay.read_text(encoding="utf-8"))
    if arguments.sections:
        from ai_summary import SectionCatalog
        catalog = SectionCatalog.load(arguments.sections)
    else:
        catalog = None
    result = replay_artifact(saved, catalog)
    # A replay is another copy of demo text. Keep it private and never overwrite
    # the source artifact (including aliases and hardlinks).
    descriptor = os.open(arguments.output, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
                         0o600)
    with os.fdopen(descriptor, "w", encoding="utf-8") as output:
        os.fchmod(output.fileno(), 0o600)
        json.dump(result, output, ensure_ascii=False, indent=2)
        output.write("\n")
    print(json.dumps({key: result[key] for key in (
        "mode", "sourceSummaryId", "sourceConfigurationVersion", "configurationVersion",
        "networkCalls", "databaseConnections", "providerCalls", "replayCostUsd",
    )}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
