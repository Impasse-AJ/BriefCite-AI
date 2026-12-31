"""One-shot, database-isolated evaluation for the public BC-2024-001 case."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import sys
from typing import Any
from uuid import NAMESPACE_URL, uuid5

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ai_summary import (  # noqa: E402
    AnthropicProvider,
    SectionCatalog,
    build_sources,
    extract_concrete_data,
    normalize_search,
    verify_result,
)
from evals.run_evals import (  # noqa: E402
    anthropic_gap_fallback_assignments,
    protected_paid_output_path,
    provider_result_payload,
)
from ocr import TesseractOcrEngine  # noqa: E402
from processor import (  # noqa: E402
    DocumentProcessor,
    overlaps_any_native_line,
)


def arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--documents-dir", type=Path, required=True)
    parser.add_argument("--reference", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--model", default="claude-opus-5-5")
    parser.add_argument("--effort", default="high", choices=("low", "medium", "high"))
    parser.add_argument("--max-tokens", type=int, default=32000)
    parser.add_argument("--allow-paid-run", action="store_true")
    return parser.parse_args()


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def atomic_json(path: Path, payload: dict[str, Any]) -> None:
    path = path.expanduser().resolve()
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.tmp")
    temporary.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n")
    temporary.chmod(0o600)
    temporary.replace(path)
    path.chmod(0o600)


def extract_payload(documents_dir: Path, reference: dict[str, Any]) -> tuple[dict, list[dict]]:
    allowed = reference["allowedDocuments"]
    if len(allowed) != 8 or any(item["id"] == "DOC-09" for item in allowed):
        raise ValueError("La referencia debe contener exclusivamente DOC-01 a DOC-08")
    expected_ids = {f"DOC-{number:02d}" for number in range(1, 9)}
    if {item["id"] for item in allowed} != expected_ids:
        raise ValueError("El inventario permitido no coincide con DOC-01 a DOC-08")

    processor = DocumentProcessor(
        None, documents_dir, native_text_min_chars=20,
        ocr_image_area_min_ratio=0.08,
    )
    ocr = TesseractOcrEngine(render_dpi=300, language="spa", timeout_seconds=120)
    documents: list[dict] = []
    extraction: list[dict] = []
    for item in allowed:
        path = (documents_dir / item["filename"]).resolve(strict=True)
        if path.parent != documents_dir.resolve(strict=True):
            raise ValueError("La referencia contiene una ruta fuera del directorio autorizado")
        actual_hash = sha256(path)
        if actual_hash != item["sha256"]:
            raise ValueError(f"SHA-256 inesperado para {item['id']}")
        pages: list[dict] = []
        for page in processor.extract(path):
            blocks: list[dict] = []
            for index, line in enumerate(page.lines):
                blocks.append({
                    "id": f"{item['id']}-p{page.page_number}-native-{index + 1:03d}",
                    "text": line.text,
                    "xMin": line.x_min,
                    "yMin": line.y_min,
                    "xMax": line.x_max,
                    "yMax": line.y_max,
                    "extractionMethod": "NATIVE",
                })
            ocr_text = ""
            ocr_confidence: str | None = None
            if page.requires_ocr:
                result = ocr.recognize(path, page.page_number, page.width, page.height)
                ocr_lines = tuple(
                    line for line in result.lines
                    if not overlaps_any_native_line(line, page.lines)
                )
                ocr_text = "\n".join(line.text for line in ocr_lines)
                ocr_confidence = str(result.confidence)
                for index, line in enumerate(ocr_lines):
                    blocks.append({
                        "id": f"{item['id']}-p{page.page_number}-ocr-{index + 1:03d}",
                        "text": line.text,
                        "xMin": float(line.x_min),
                        "yMin": float(line.y_min),
                        "xMax": float(line.x_max),
                        "yMax": float(line.y_max),
                        "extractionMethod": "OCR",
                        "confidence": str(line.confidence),
                    })
            pages.append({
                "pageNumber": page.page_number,
                "widthPt": float(page.width),
                "heightPt": float(page.height),
                "blocks": blocks,
            })
            extraction.append({
                "documentId": item["id"],
                "pageNumber": page.page_number,
                "nativeCharacters": page.char_count,
                "requiresOcr": page.requires_ocr,
                "ocrReason": page.ocr_reason,
                "ocrCharacters": len(ocr_text),
                "ocrConfidence": ocr_confidence,
                "blockCount": len(blocks),
            })
        documents.append({
            "id": item["id"],
            "filename": item["filename"],
            "source": "API",
            "status": "PROCESSED",
            "createdAt": None,
            "processedAt": None,
            "pages": pages,
        })

    ocr_requirement = reference["ocrRequired"]
    ocr_pages = [page for document in documents if document["id"] == ocr_requirement["documentId"]
                 for page in document["pages"]]
    ocr_text = " ".join(block["text"] for page in ocr_pages for block in page["blocks"]
                        if block["extractionMethod"] == "OCR")
    missing_ocr = [value for value in ocr_requirement["expectedValues"]
                   if not value_supported(value, ocr_text)]
    if missing_ocr:
        raise ValueError("El OCR no recuperó los valores esperados: " + ", ".join(missing_ocr))

    case_uuid = uuid5(NAMESPACE_URL, "briefcite-real-eval:BC-2024-001")
    client_uuid = uuid5(NAMESPACE_URL, "briefcite-real-eval:CL-2024-001")
    payload = {
        "case": {
            "id": str(case_uuid),
            "reference": reference["id"],
            "title": reference["title"],
            "matter": reference["matter"],
            "status": "ACTIVE",
            "description": reference["identityNotice"],
            "outcomeAssessment": None,
            "terminationType": None,
            "outcomeReason": None,
            "closedAt": None,
        },
        "client": {
            "id": str(client_uuid),
            **reference["client"],
        },
        "documents": documents,
        "stages": [], "actions": [], "deadlines": [], "waits": [],
        "communications": [], "responses": [],
    }
    return payload, extraction


def value_supported(expected: str, actual_text: str) -> bool:
    expected_data = extract_concrete_data(expected)
    if expected_data:
        actual = {(item.kind, item.canonical) for item in extract_concrete_data(actual_text)}
        return all((item.kind, item.canonical) in actual for item in expected_data)
    return normalize_search(expected) in normalize_search(actual_text)


def attributed_to_source(statement: str, rule: dict[str, Any]) -> bool:
    """Require the legal assessment to be spoken by a source, not by the summary."""
    normalized = normalize_search(statement)
    if normalize_search(str(rule["term"])) not in normalized:
        return True
    sources = [normalize_search(str(value)) for value in rule.get("sourceTerms", ())]
    verbs = [normalize_search(str(value)) for value in rule.get("reportingVerbs", ())]
    passive = [normalize_search(str(value)) for value in rule.get("passiveForms", ())]
    if not sources or not verbs:
        return False
    source_pattern = "(?:" + "|".join(re.escape(value) for value in sources) + ")"
    verb_pattern = "(?:" + "|".join(re.escape(value) for value in verbs) + ")"
    if re.search(rf"\bsegun\s+(?:(?:el|la|los|las)\s+)?{source_pattern}\b", normalized):
        return True
    if re.search(rf"\b{source_pattern}\b(?:\s+\w+){{0,3}}\s+{verb_pattern}\b", normalized):
        return True
    if passive:
        passive_pattern = "(?:" + "|".join(re.escape(value) for value in passive) + ")"
        if re.search(
                rf"\b{passive_pattern}\b\s+por\s+(?:(?:el|la|los|las)\s+)?{source_pattern}\b",
                normalized):
            return True
    return False


def evaluate(reference: dict[str, Any], content: dict, citations: list[dict],
        catalog: SectionCatalog) -> dict[str, Any]:
    statements = [statement for section in content["sections"]
                  for statement in section["statements"]]
    citations_by_id = {citation["id"]: citation for citation in citations}
    data_results: list[dict[str, Any]] = []
    for expected in reference["expectedData"]:
        candidates = [statement for statement in statements if any(
            normalize_search(term) in normalize_search(statement["text"])
            for term in expected["searchTerms"]
        ) or any(value_supported(value, statement["text"])
                 for value in expected["values"])]
        combined = "\n".join(statement["text"] for statement in candidates)
        cited_documents = {
            citations_by_id[citation_id]["documentId"]
            for statement in candidates for citation_id in statement["citationIds"]
            if citation_id in citations_by_id and citations_by_id[citation_id]["verified"]
        }
        values_ok = all(value_supported(value, combined) for value in expected["values"])
        citations_ok = any(statement["citationStatus"] == "VERIFIED"
                           for statement in candidates)
        document_ok = bool(cited_documents & set(expected["sourceDocuments"]))
        data_results.append({
            "key": expected["key"], "label": expected["label"],
            "found": bool(candidates), "valuesVerified": values_ok,
            "citationsVerified": citations_ok, "expectedDocumentCited": document_ok,
            "citedDocuments": sorted(value for value in cited_documents if value),
            "passed": bool(candidates) and values_ok and citations_ok and document_ok,
        })

    fallback = anthropic_gap_fallback_assignments(content, catalog, reference["matter"])
    fallback_keys = {item["checklistKey"] for item in fallback}
    missing_keys = {
        statement["checklistKey"] for statement in statements
        if statement["statementKind"] == "MISSING" and statement.get("checklistKey")
    } | fallback_keys
    gap_results = [
        {**item, "found": item["checklistKey"] in missing_keys}
        for item in reference["expectedGaps"]
    ]
    discrepancy_statements = [
        statement for statement in statements
        if statement["statementKind"] == "CONTRADICTION"
    ]
    discrepancy_results = []
    for expected in reference["expectedDiscrepancies"]:
        expected_key = expected.get("checklistKey")
        candidates = [
            statement for statement in discrepancy_statements
            if statement.get("checklistKey") == expected_key
            and all(normalize_search(term) in normalize_search(statement["text"])
                    for term in expected.get("searchTerms", ()))
        ]
        text = "\n".join(statement["text"] for statement in candidates)
        cited_documents = {
            citations_by_id[citation_id]["documentId"]
            for statement in candidates for citation_id in statement["citationIds"]
            if citation_id in citations_by_id and citations_by_id[citation_id]["verified"]
        }
        expected_documents = set(expected["sourceDocuments"])
        documents_ok = expected_documents.issubset(cited_documents)
        discrepancy_results.append({
            **expected,
            "found": bool(candidates),
            "valuesVerified": all(
                value_supported(value, text) for value in expected.get("values", ())
            ),
            "verifiedCitationCount": sum(
                statement["citationStatus"] == "VERIFIED" for statement in candidates
            ),
            "citedDocuments": sorted(value for value in cited_documents if value),
            "expectedDocumentsCited": documents_ok,
        })

    visible_text = " ".join(statement["text"] for statement in statements)
    forbidden_found = [term for term in reference["forbidden"]
                       if normalize_search(term) in normalize_search(visible_text)]
    attribution = reference["attributionRule"]
    attribution_statements = [statement for statement in statements
                              if normalize_search(attribution["term"])
                              in normalize_search(statement["text"])]
    attribution_ok = all(attributed_to_source(statement["text"], attribution)
                         for statement in attribution_statements)
    unverified_facts = [
        {"id": statement["id"], "text": statement["text"],
         "warnings": statement["policyWarnings"]}
        for statement in statements
        if statement["statementKind"] not in {"MISSING", "EMPTY"}
        and statement["citationStatus"] != "VERIFIED"
    ]
    invented_data = [item for item in unverified_facts
                     if any("Dato no encontrado" in warning for warning in item["warnings"])]
    return {
        "data": data_results,
        "gaps": gap_results,
        "discrepancies": discrepancy_results,
        "gapFallbackAssignments": fallback,
        "forbiddenFound": forbidden_found,
        "attributionOk": attribution_ok,
        "unverifiedFacts": unverified_facts,
        "inventedData": invented_data,
        "passed": (
            all(item["passed"] for item in data_results)
            and all(item["found"] for item in gap_results)
            and all(item["found"] and item["valuesVerified"]
                    and item["verifiedCitationCount"] > 0
                    and item["expectedDocumentsCited"]
                    for item in discrepancy_results)
            and not forbidden_found and attribution_ok and not unverified_facts
        ),
    }


def main() -> int:
    args = arguments()
    if not args.allow_paid_run:
        raise SystemExit("La prueba real exige --allow-paid-run")
    key = os.getenv("ANTHROPIC_API_KEY", "")
    if not key:
        raise SystemExit("ANTHROPIC_API_KEY es obligatoria")
    output_path = protected_paid_output_path(args.output)
    reference = json.loads(args.reference.read_text())
    catalog = SectionCatalog.load(ROOT / "summary-sections.json")
    if reference["configurationVersion"] != catalog.version:
        raise SystemExit("La referencia no corresponde a la configuración activa")
    payload, extraction = extract_payload(args.documents_dir.resolve(), reference)
    case_id = uuid5(NAMESPACE_URL, "briefcite-real-eval:BC-2024-001")
    sources = build_sources(case_id, payload)
    if any(source.document_id == "DOC-09" for source in sources):
        raise RuntimeError("DOC-09 no puede formar parte de la prueba")

    artifact: dict[str, Any] = {
        "schemaVersion": 3,
        "status": "requesting",
        "caseReference": reference["id"],
        "configurationVersion": catalog.version,
        "requestedModel": args.model,
        "effort": args.effort,
        "sdkMaxRetries": 0,
        "databaseConnections": False,
        "providerCalls": 0,
        "includedDocuments": [item["id"] for item in reference["allowedDocuments"]],
        "excludedDocuments": [item["id"] for item in reference["excludedDocuments"]],
        "extraction": extraction,
    }
    atomic_json(output_path, artifact)
    from anthropic import Anthropic
    client = Anthropic(api_key=key, max_retries=0)

    def capture(message: Any) -> None:
        artifact["rawProviderMessage"] = message.model_dump(mode="json")
        artifact["status"] = "raw_received"
        artifact["providerCalls"] = 1
        atomic_json(output_path, artifact)

    provider = AnthropicProvider(
        "", args.model, args.max_tokens, args.effort,
        client=client, message_observer=capture,
    )
    result = provider.generate(sources, catalog, reference["matter"])
    content, citations = verify_result(case_id, result, sources, catalog.sections)
    evaluation = evaluate(reference, content, citations, catalog)
    cost = (result.input_tokens * 4.0 + result.output_tokens * 20.0) / 1_000_000
    artifact.update({
        "status": "completed",
        "servedModel": result.served_model,
        "providerCalls": 1,
        "providerResponse": provider_result_payload(result),
        "verifiedSummary": content,
        "verifiedCitations": citations,
        "evaluation": evaluation,
        "usage": {"inputTokens": result.input_tokens, "outputTokens": result.output_tokens},
        "actualCostUsd": cost,
    })
    atomic_json(output_path, artifact)
    print(json.dumps({
        "status": artifact["status"], "caseReference": artifact["caseReference"],
        "configurationVersion": artifact["configurationVersion"],
        "servedModel": artifact["servedModel"], "providerCalls": 1,
        "inputTokens": result.input_tokens, "outputTokens": result.output_tokens,
        "actualCostUsd": cost, "passed": evaluation["passed"],
        "output": str(output_path),
    }, ensure_ascii=False))
    return 0 if evaluation["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
