"""Prompt and citation metadata for relevant differences in accounts, offline."""

from pathlib import Path
from uuid import uuid4

import pytest

from ai_summary import (
    CitationDraft,
    InputSource,
    ProviderResult,
    SectionCatalog,
    _parse_positioned_fragments,
    _summary_instructions,
    _system_prompt,
    reassemble_legacy_statements,
    verify_result,
)


@pytest.fixture
def catalog():
    return SectionCatalog.load(Path(__file__).parents[1] / "summary-sections.json")


def test_v7_prompt_distinguishes_incompatibility_scope_and_compatible_facts(catalog):
    system = _system_prompt(catalog)
    instructions = _summary_instructions(catalog, "DATA_BREACH")

    assert catalog.version == "2026-10-20-v10.1"
    assert "incompatibles sobre el mismo hecho" in system
    assert "describen el mismo hecho con distinto alcance" in system
    assert "afecta a lo discutido por las partes" in system
    assert "mera falta de una mención en una negación" in system
    assert "dos hechos distintos que pueden coexistir" in instructions
    assert "Tanto las contradicciones como las diferencias relevantes entre relatos" in instructions
    assert "una sola viñeta de «Lagunas»" in instructions
    assert "'[contradiccion:CLAVE]'" in instructions
    assert "'[contradiccion:libre]'" in instructions
    assert "al menos dos citas, una por cada fuente" in instructions
    assert "no elijas una versión ni decidas quién tiene razón" in instructions
    assert "BC-2024-001" not in system + instructions
    assert "DOC-04" not in system + instructions
    assert "DOC-06" not in system + instructions


@pytest.mark.parametrize(("tag", "expected_key"), (
    ("libre", None),
    ("affected_data_people", "affected_data_people"),
))
def test_narrative_difference_retains_two_verified_citations_and_hides_tag(
        catalog, tag, expected_key):
    case_id = uuid4()
    sources = (
        InputSource(case_id, "TEXT_BLOCK", "client", "Declaración, página 1",
                    "El cliente refiere haber remitido el informe por correo."),
        InputSource(case_id, "TEXT_BLOCK", "recipient", "Respuesta, página 1",
                    "La destinataria afirma haber recibido el informe y los anexos."),
    )
    received = tuple(CitationDraft(source.kind, source.id, source.text)
                     for source in sources)
    visible_text = (
        "El cliente refiere haber remitido el informe por correo; la destinataria "
        "afirma haber recibido también los anexos."
    )

    drafts = _parse_positioned_fragments([
        ("## Lagunas\n- ", ()),
        (f"[contradiccion:{tag}] {visible_text}", received),
    ], catalog, "DATA_BREACH")
    content, citations = verify_result(
        case_id, ProviderResult(tuple(drafts), "fake", 0, 0), sources,
        catalog.sections,
    )
    gap = next(section for section in content["sections"]
               if section["key"] == "gaps")["statements"][0]

    assert len(drafts) == 1
    assert drafts[0].text == visible_text
    assert drafts[0].citations == received
    assert gap["text"] == visible_text
    assert gap["statementKind"] == "CONTRADICTION"
    assert gap["checklistKey"] == expected_key
    assert gap["citationIds"] == ["c1", "c2"]
    assert gap["citationStatus"] == "VERIFIED"
    assert gap["policyWarnings"] == []
    assert all(citation["verified"] for citation in citations)


def test_narrative_difference_with_one_citation_stays_visible_but_unverified(catalog):
    case_id = uuid4()
    source = InputSource(case_id, "TEXT_BLOCK", "client", "Declaración",
                         "El cliente refiere haber remitido el informe por correo.")
    drafts = _parse_positioned_fragments([
        ("## Lagunas\n- ", ()),
        ("[contradiccion:libre] El cliente refiere el informe y la "
         "destinataria añade los anexos.",
         (CitationDraft(source.kind, source.id, source.text),)),
    ], catalog, "DATA_BREACH")
    content, citations = verify_result(
        case_id, ProviderResult(tuple(drafts), "fake", 0, 0), (source,),
        catalog.sections,
    )
    gap = next(section for section in content["sections"]
               if section["key"] == "gaps")["statements"][0]

    assert gap["statementKind"] == "CONTRADICTION"
    assert gap["citationStatus"] == "UNVERIFIED"
    assert gap["policyWarnings"] == [
        "La contradicción etiquetada necesita al menos dos citas",
    ]
    assert citations[0]["verified"] is True


def test_v7_reassembly_never_invents_a_difference_absent_from_saved_response(catalog):
    fragments = [
        ("## Hechos y cronología\n- El cliente refiere haber remitido el informe.", ()),
        ("\n- La destinataria refiere haber recibido el informe y los anexos.", ()),
    ]
    drafts = _parse_positioned_fragments(fragments, catalog, "DATA_BREACH")

    rebuilt = reassemble_legacy_statements(tuple(drafts), catalog, "DATA_BREACH")

    assert len(rebuilt) == 2
    assert [draft.text for draft in rebuilt] == [draft.text for draft in drafts]
    assert all(draft.section_key == "facts" for draft in rebuilt)
    assert all(draft.checklist_state is None for draft in rebuilt)
    assert all(draft.checklist_key is None for draft in rebuilt)
