"""Reparse a saved BC-2024-001 raw response without an API key, SDK client or database."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import sys
from types import SimpleNamespace
from uuid import UUID

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ai_summary import (  # noqa: E402
    ProviderResult, SectionCatalog, _parse_anthropic_content, build_sources, verify_result,
)
from evals.run_evals import provider_result_payload  # noqa: E402
from evals.run_real_case import atomic_json, evaluate, extract_payload  # noqa: E402


def replay_saved_response(saved: dict, sources, catalog: SectionCatalog,
        matter: str) -> ProviderResult:
    if saved.get("status") != "completed" or not saved.get("rawProviderMessage"):
        raise ValueError("El replay exige un artefacto completo con la respuesta cruda")
    raw = json.loads(json.dumps(saved["rawProviderMessage"]),
                     object_hook=lambda values: SimpleNamespace(**values))
    if raw.stop_reason != "end_turn":
        raise ValueError("La respuesta original no terminó con end_turn")
    return ProviderResult(
        tuple(_parse_anthropic_content(raw.content, list(sources), catalog, matter)),
        raw.model, raw.usage.input_tokens, raw.usage.output_tokens,
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--replay", type=Path, required=True)
    parser.add_argument("--documents-dir", type=Path, required=True)
    parser.add_argument("--reference", type=Path, default=ROOT / "evals/real/BC-2024-001.json")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    source = args.replay.expanduser().resolve(strict=True)
    output = args.output.expanduser().resolve()
    if source == output or (output.exists() and source.samefile(output)):
        raise SystemExit("El replay no puede sobrescribir la respuesta pagada original")
    saved = json.loads(source.read_text(encoding="utf-8"))
    reference = json.loads(args.reference.read_text(encoding="utf-8"))
    if saved.get("caseReference") != reference["id"]:
        raise ValueError("La respuesta guardada pertenece a otro expediente")
    expected_documents = [item["id"] for item in reference["allowedDocuments"]]
    if saved.get("includedDocuments") != expected_documents or "DOC-09" in expected_documents:
        raise ValueError("El inventario del replay no coincide con los ocho documentos autorizados")
    catalog = SectionCatalog.load(ROOT / "summary-sections.json")
    if reference["configurationVersion"] != catalog.version:
        raise ValueError("La referencia no corresponde a la configuración activa")
    payload, extraction = extract_payload(args.documents_dir.resolve(), reference)
    case_id = UUID(payload["case"]["id"])
    sources = build_sources(case_id, payload)
    result = replay_saved_response(saved, sources, catalog, reference["matter"])
    content, citations = verify_result(case_id, result, sources, catalog.sections)
    evaluation = evaluate(reference, content, citations, catalog)
    artifact = {
        "schemaVersion": 3, "status": "completed", "mode": "replay",
        "caseReference": reference["id"], "configurationVersion": catalog.version,
        "sourceConfigurationVersion": saved.get("configurationVersion"),
        "sourceArtifact": str(source),
        "sourceArtifactSha256": hashlib.sha256(source.read_bytes()).hexdigest(),
        "networkCalls": False, "databaseConnections": False, "providerCalls": 0,
        "replayCostUsd": 0, "originalCostUsd": saved.get("actualCostUsd"),
        "originalUsage": saved.get("usage"),
        "includedDocuments": expected_documents, "extraction": extraction,
        "providerResponse": provider_result_payload(result),
        "verifiedSummary": content, "verifiedCitations": citations, "evaluation": evaluation,
        "evaluationPassed": evaluation["passed"],
    }
    atomic_json(output, artifact)
    print(json.dumps({key: artifact[key] for key in (
        "status", "mode", "configurationVersion", "sourceConfigurationVersion",
        "networkCalls", "providerCalls", "replayCostUsd", "evaluationPassed",
    )}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
