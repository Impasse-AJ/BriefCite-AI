"""Checks the fictional demo PDFs in demo-data/case-006 (or BC2024_DOCUMENTS_DIR)."""

import json
import os
from pathlib import Path
from uuid import UUID, uuid4

import pytest

from ai_summary import InputSource, build_sources
from evals.check_citation_units import audit_sources, DEFAULT_GOLD, DEFAULT_REFERENCE
from evals.run_real_case import extract_payload


@pytest.fixture(scope="module")
def real_case_sources():
    default = Path(__file__).resolve().parents[2] / "demo-data/case-006"
    path = Path(os.getenv("BC2024_DOCUMENTS_DIR", default))
    if not path.exists() and "BC2024_DOCUMENTS_DIR" not in os.environ:
        pytest.skip("Proporcionar los PDF de demostración con BC2024_DOCUMENTS_DIR")
    assert path.is_dir(), "El directorio de PDF configurado no existe"
    reference = json.loads(DEFAULT_REFERENCE.read_text(encoding="utf-8"))
    payload, _ = extract_payload(path, reference)
    return build_sources(UUID(payload["case"]["id"]), payload), payload


@pytest.mark.parametrize("document_id", ["DOC-02", "DOC-04", "DOC-05", "DOC-06", "DOC-08"])
def test_real_pdf_has_every_golden_sentence_in_exactly_one_sentence_unit(
        real_case_sources, document_id):
    sources, _ = real_case_sources
    gold = json.loads(DEFAULT_GOLD.read_text(encoding="utf-8"))

    result = next(result for result in audit_sources(sources, gold)
                  if result["documentId"] == document_id)

    assert result["passed"], [check for check in result["checks"]
                              if check["status"] != "COMPLETE"]
    assert result["split"] == 0
    assert result["missing"] == 0


def test_real_pdf_sentence_spans_still_point_to_original_blocks(real_case_sources):
    sources, payload = real_case_sources
    originals = {block["id"]: block for document in payload["documents"]
                 for page in document["pages"] for block in page["blocks"]}
    for source in sources:
        if source.kind != "TEXT_BLOCK":
            continue
        for block in source.data["sourceBlocks"]:
            original = originals[block["id"]]
            assert 0 <= block["startChar"] < block["endChar"] <= len(original["text"])
            assert all(block[key] == original[key] for key in (
                "xMin", "xMax", "yMin", "yMax", "extractionMethod",
            ))


def test_golden_audit_detects_split_missing_wrong_kind_and_overgrouped_independently():
    case_id = uuid4()
    sources = tuple(InputSource(
        case_id, "TEXT_BLOCK", f"u{index}", "Prueba", text,
        document_id="DOC-TEST", page_number=1, data={"unitKind": kind},
    ) for index, (text, kind) in enumerate([
        ("El cliente avisó", "SENTENCE"),
        ("a la entidad.", "SENTENCE"),
        ("El banco respondió.", "LINE_FALLBACK"),
        ("Hay dos cargos. Hay una denuncia.", "SENTENCE"),
        ("La cita está duplicada.", "SENTENCE"),
        ("La cita está duplicada.", "SENTENCE"),
    ]))
    gold = {"documents": [{"id": "DOC-TEST", "sentences": [
        {"page": 1, "text": "El cliente avisó a la entidad."},
        {"page": 1, "text": "El banco respondió."},
        {"page": 1, "text": "Hay dos cargos."},
        {"page": 1, "text": "Existe una sentencia."},
        {"page": 1, "text": "La cita está duplicada."},
    ]}]}

    result = audit_sources(sources, gold)[0]

    assert [check["status"] for check in result["checks"]] == [
        "SPLIT", "WRONG_KIND", "OVERGROUPED", "MISSING", "DUPLICATED",
    ]
    assert result["passed"] is False
