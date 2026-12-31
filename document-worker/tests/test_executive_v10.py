"""The executive remains self-contained without making unsupported claims."""

from pathlib import Path
from uuid import uuid4

import pytest

from ai_summary import (
    CitationDraft, InputSource, MockAiProvider, ProviderResult, SectionCatalog,
    StatementDraft, _sentence_count, _summary_instructions, verify_result,
)
from evals.run_evals import case_paths, load_case


CATALOG = Path(__file__).parents[1] / "summary-sections.json"


@pytest.mark.parametrize("count", [3, 4, 5, 6, 7, 8])
def test_executive_length_limits_come_from_catalog(count):
    catalog = SectionCatalog.load(CATALOG)
    case_id = uuid4()
    source = InputSource(case_id, "CASE", "case", "Datos", "El expediente está activo.")
    result = ProviderResult(tuple(StatementDraft(
        "executive", "El expediente está activo.",
        (CitationDraft(source.kind, source.id, source.text),),
    ) for _ in range(count)), "offline", 0, 0)
    content, _ = verify_result(case_id, result, (source,), catalog.sections)
    executive = content["sections"][0]
    warnings = executive["statements"][0]["policyWarnings"]

    assert executive["title"] == "Situación del asunto"
    length_warnings = [warning for warning in warnings if "frases" in warning]
    assert bool(length_warnings) == (count not in range(4, 8))
    if count == 8:
        assert any("supera el máximo de 7 frases" in warning for warning in length_warnings)


def test_executive_config_covers_five_legal_questions_with_own_citations():
    catalog = SectionCatalog.load(CATALOG)
    executive = catalog.sections[0]
    instructions = _summary_instructions(catalog, "BANK_FRAUD")

    assert catalog.version == "2026-10-20-v10.1"
    assert executive.key == "executive"
    assert executive.title == "Situación del asunto"
    assert (executive.suggested_min_items, executive.suggested_max_items) == (4, 7)
    assert "entre 4 y 7 frases completas y autónomas" in instructions
    assert "entre cuatro y siete frases completas y autónomas" in executive.instruction
    assert "entre 4 y 6" not in instructions
    assert "entre cuatro y seis" not in instructions
    assert "qué ocurrió y cómo" in executive.instruction
    assert "qué se reclama, con los importes" in executive.instruction
    assert "la posición de la otra parte y su fundamento" in executive.instruction
    assert "en qué punto procesal está y qué es lo próximo" in executive.instruction
    assert "diferencia principal entre relatos, sin valorarlo" in executive.instruction
    assert "Cada frase lleva sus propias citas" in executive.instruction
    assert "tres frases" not in instructions


@pytest.mark.parametrize("path", case_paths(), ids=lambda path: path.stem)
def test_six_mock_overviews_have_four_to_seven_complete_grounded_sentences(path):
    catalog = SectionCatalog.load(CATALOG)
    fixture, sources = load_case(path)
    generated = MockAiProvider().generate(sources, catalog, fixture["matter"])
    content, citations = verify_result(sources[0].case_id, generated, sources, catalog.sections)
    executive = content["sections"][0]["statements"]

    assert 4 <= sum(_sentence_count(item["text"]) for item in executive) <= 7
    assert all(item["text"].endswith(".") for item in executive)
    assert all(item["citationStatus"] == "VERIFIED" for item in executive
               if item["statementKind"] != "MISSING")
    assert all(citation["verified"] for citation in citations)


def test_missing_amount_or_position_stays_explicit_without_inventing_data():
    case_id = uuid4()
    source = InputSource(case_id, "CASE", "case", "Datos", "Título: Incidente comunicado")
    catalog = SectionCatalog.load(CATALOG)
    result = MockAiProvider().generate((source,), catalog, "DATA_BREACH")
    executive = [item for item in result.statements if item.section_key == "executive"]

    assert len(executive) == 4
    assert executive[1].text == "No consta el importe reclamado en las fuentes aportadas."
    assert executive[1].checklist_state == "MISSING"
    assert executive[2].text == "No consta la posición de la otra parte."
    assert executive[2].checklist_state == "MISSING"
    assert not any(item.citations for item in executive[1:])


def test_mock_does_not_convert_document_amounts_into_a_claim_or_its_own_legal_judgment():
    case_id = uuid4()
    sources = (
        InputSource(case_id, "CASE", "case", "Datos", "Título: Cargos discutidos"),
        InputSource(case_id, "TEXT_BLOCK", "bank", "Respuesta", "La entidad responde "
                    "que rechazó la devolución por negligencia grave del cliente. "
                    "El cargo fue de 1.000 €, según el documento anexado a la demanda."),
    )
    catalog = SectionCatalog.load(CATALOG)
    result = MockAiProvider().generate(sources, catalog, "BANK_FRAUD")
    executive = [item for item in result.statements if item.section_key == "executive"]

    assert executive[1].text == "La documentación recoge importes de 1.000 €."
    assert "importe reclamado" not in executive[1].text
    assert executive[2].text.startswith("La entidad responde")
    assert "atribuyendo negligencia grave al cliente" in executive[2].text
    assert executive[2].citations[0].source_id == "bank"
