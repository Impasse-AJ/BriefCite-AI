import json
import os
from pathlib import Path
from uuid import uuid4

import pytest

from ai_summary import (
    CitationDraft, InputSource, SectionCatalog, _system_prompt, verify_result,
)
from evals.replay_real_case import replay_saved_response


def test_real_replay_uses_raw_citation_discarded_by_old_parser_without_a_provider(monkeypatch):
    from ai_summary import AnthropicProvider

    def forbidden_constructor(*_, **__):
        raise AssertionError("Un replay nunca debe construir el proveedor")

    monkeypatch.setattr(AnthropicProvider, "__init__", forbidden_constructor)
    case_id = uuid4()
    text = "2022-09-20 12:52:10 OTP_SENT — Clave de un solo uso enviada."
    source = InputSource(case_id, "TEXT_BLOCK", "log", "registro.pdf, página 1", text)
    saved = {
        "status": "completed", "providerResponse": {"statements": []},
        "rawProviderMessage": {
            "stop_reason": "end_turn", "model": "claude-opus-5-5",
            "usage": {"input_tokens": 15, "output_tokens": 20},
            "content": [
                {"type": "text", "text": "## Lagunas\n- Los relatos del cliente no mencionan la clave que el registro anota: ", "citations": None},
                {"type": "text", "text": text, "citations": [{
                    "type": "content_block_location", "document_index": 0,
                    "start_block_index": 0, "end_block_index": 1,
                    "cited_text": "[Fuente TEXT_BLOCK:log; registro.pdf, página 1]\n" + text,
                }]},
            ],
        },
    }
    catalog = SectionCatalog.load(Path(__file__).parents[1] / "summary-sections.json")

    result = replay_saved_response(saved, (source,), catalog, "BANK_FRAUD")
    content, citations = verify_result(case_id, result, (source,), catalog.sections)

    assert result.statements[0].checklist_state == "MISSING"
    assert result.statements[0].citations == (CitationDraft(
        "TEXT_BLOCK", "log", "[Fuente TEXT_BLOCK:log; registro.pdf, página 1]\n" + text,
    ),)
    gap = next(section for section in content["sections"] if section["key"] == "gaps")["statements"][0]
    assert gap["statementKind"] == "MISSING"
    assert gap["citationStatus"] == "VERIFIED"
    # v10 retains an ambiguous construction instead of deleting its evidence.
    assert gap["text"] == "Los relatos del cliente no mencionan la clave que el registro anota: " + text
    # Conserved log text can carry presentation warnings; it is not a false
    # concrete datum, and the actual source remains verified.
    assert any("códigos técnicos" in warning for warning in gap["policyWarnings"])
    assert not any("Dato no encontrado" in warning for warning in gap["policyWarnings"])
    assert citations[0]["verified"] is True
    assert result.input_tokens == 15 and result.output_tokens == 20


@pytest.mark.parametrize("saved", [
    {"status": "failed", "rawProviderMessage": {}},
    {"status": "completed"},
])
def test_real_replay_rejects_missing_raw_response(saved):
    catalog = SectionCatalog.load(Path(__file__).parents[1] / "summary-sections.json")
    with pytest.raises(ValueError, match="respuesta cruda"):
        replay_saved_response(saved, (), catalog, "BANK_FRAUD")


def test_prompt_contains_self_contained_citations_and_same_fact_contradictions():
    path = Path(__file__).parents[1] / "summary-sections.json"
    catalog = SectionCatalog.load(path)
    prompt = _system_prompt(catalog)
    assert catalog.version == "2026-10-20-v10.1"
    assert "Cada viñeta debe sostenerse sola con sus propias citas" in prompt
    assert "'citados en la cronología'" in prompt and "'véase arriba'" in prompt
    assert "cita todas las unidades que los contienen" in prompt
    assert "incompatibles sobre el mismo hecho" in prompt
    assert "'credenciales correctas' y 'pago sin segundo factor'" in prompt
    assert json.loads(path.read_text())["version"] == catalog.version


def test_real_replay_cannot_overwrite_original_through_another_path(tmp_path, monkeypatch):
    from evals.replay_real_case import main

    original = tmp_path / "original.json"
    original.write_text('{"retained": true}', encoding="utf-8")
    alias = tmp_path / "alias.json"
    os.link(original, alias)
    monkeypatch.setattr("sys.argv", [
        "replay_real_case.py", "--replay", str(original),
        "--documents-dir", str(tmp_path), "--output", str(alias),
    ])

    with pytest.raises(SystemExit, match="sobrescribir"):
        main()
    assert original.read_text(encoding="utf-8") == '{"retained": true}'


def _evaluate_expected_fact(key, text, *, verified=True, document_id="DOC-07"):
    """Exercise the unchanged comparator with a single, already verified fact."""
    from evals.run_real_case import evaluate

    worker = Path(__file__).parents[1]
    reference = json.loads((worker / "evals/real/BC-2024-001.json").read_text())
    reference["expectedData"] = [item for item in reference["expectedData"]
                                 if item["key"] == key]
    reference["expectedGaps"] = []
    reference["expectedDiscrepancies"] = []
    content = {"sections": [{"key": "facts", "statements": [{
        "id": "s1", "text": text, "citationIds": ["c1"],
        "citationStatus": "VERIFIED" if verified else "UNVERIFIED",
        "policyWarnings": [], "statementKind": "FACT", "checklistKey": None,
    }]}, {"key": "gaps", "statements": []}]}
    citations = [{"id": "c1", "verified": verified, "documentId": document_id}]
    result = evaluate(reference, content, citations,
                      SectionCatalog.load(worker / "summary-sections.json"))
    return result["data"][0]


@pytest.mark.parametrize("text", [
    "El extracto recoge ese mismo día el alta como no reconocida y explica que "
    "supuso vincular la tarjeta a una aplicación de pago desde un terminal "
    "distinto de los registrados.",
    "El registro recoge el alta de un dispositivo no reconocido por el titular.",
    "La entidad registra el alta de dispositivo no registrado.",
    "Se dio de alta un terminal que no figuraba entre los dispositivos del titular.",
])
def test_real_comparator_accepts_precise_unknown_device_paraphrases(text):
    assert _evaluate_expected_fact("unknown_device", text)["passed"] is True


@pytest.mark.parametrize("text", [
    "Se registró un alta de dispositivo conocido por el titular.",
    "Se dio de alta un dispositivo que figuraba en la lista del titular.",
    "Se dio de alta un dispositivo.",
    "El dispositivo no reconocido ya existía; no consta su alta.",
    "Se utilizó un terminal NO presente en la lista, sin que conste su alta.",
])
def test_real_comparator_rejects_known_or_incomplete_device_events(text):
    result = _evaluate_expected_fact("unknown_device", text)
    assert result["found"] is False
    assert result["passed"] is False


@pytest.mark.parametrize("text", [
    "Según la nota del registro, no se solicitó al titular un segundo factor "
    "adicional porque se aplicó el análisis de riesgo transaccional.",
    "El registro explica que no se solicitó un segundo factor adicional.",
    "Las operaciones se completaron sin un segundo factor adicional.",
    "La entidad afirma que no se pidió al titular un segundo factor adicional.",
    "Los pagos se procesaron mediante 3DS frictionless.",
])
def test_real_comparator_accepts_precise_second_factor_paraphrases(text):
    assert _evaluate_expected_fact("frictionless", text)["passed"] is True


@pytest.mark.parametrize("text", [
    "Se solicitó al titular un segundo factor adicional antes de autorizar el pago.",
    "No se solicitó al titular la copia del registro.",
    "Se aplicó el análisis de riesgo transaccional.",
    "El registro menciona un segundo factor adicional.",
])
def test_real_comparator_rejects_required_or_unspecified_second_factor(text):
    result = _evaluate_expected_fact("frictionless", text)
    assert result["found"] is False
    assert result["passed"] is False


@pytest.mark.parametrize("key,text", [
    ("unknown_device", "El extracto identifica el alta como no reconocida."),
    ("frictionless", "No se solicitó al titular un segundo factor adicional."),
])
def test_real_comparator_still_requires_verified_citations_and_expected_document(key, text):
    assert _evaluate_expected_fact(key, text, verified=False)["passed"] is False
    assert _evaluate_expected_fact(key, text, document_id="DOC-01")["passed"] is False
