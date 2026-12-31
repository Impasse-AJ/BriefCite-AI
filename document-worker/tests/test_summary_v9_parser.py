"""Offline regressions for copied citation text and safe visible narratives.

Fixtures mimic the provider's actual text blocks. No API client or network is
constructed, and every citation still passes the existing strict verifier.
"""

from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import pytest

from ai_summary import (
    CitationDraft,
    InputSource,
    ProviderResult,
    SectionCatalog,
    _is_copied_citation_fragment,
    _parse_anthropic_content,
    _parse_positioned_fragments,
    _system_prompt,
    verify_result,
)


LITERAL_ONLY_WARNING = (
    "Viñeta compuesta solo por texto literal de la fuente; se conserva normalizado"
)


@pytest.fixture
def catalog():
    return SectionCatalog.load(Path(__file__).parents[1] / "summary-sections.json")


def text_block(text, cited_text=None):
    citations = [] if cited_text is None else [SimpleNamespace(
        type="content_block_location", document_index=0,
        start_block_index=0, end_block_index=1, cited_text=cited_text,
    )]
    return SimpleNamespace(type="text", text=text, citations=citations)


def checked(case_id, drafts, sources, catalog, section_key="facts"):
    content, citations = verify_result(
        case_id, ProviderResult(tuple(drafts), "offline-fixture", 0, 0),
        tuple(sources), catalog.sections,
    )
    section = next(item for item in content["sections"] if item["key"] == section_key)
    return section["statements"], citations


def test_v9_prompt_unambiguously_requests_original_words_around_citations(catalog):
    prompt = _system_prompt(catalog)
    assert catalog.version == "2026-10-20-v10.1"
    assert (
        "No reproduzcas el texto de la fuente en la viñeta, ni detrás de dos puntos "
        "ni entre comillas. La plataforma muestra el literal al abrir la cita. "
        "El fragmento que acompaña a cada cita es tu propia frase."
    ) in prompt
    assert "el literal únicamente en la cita" not in prompt
    assert "el literal de la fuente ya va en la cita" not in prompt
    assert all(name not in prompt for name in (
        "Vallserena", "Banco Ejemplo", "DOC-06", "BC-2024-001",
    ))


def test_adapter_reads_the_providers_block_text_without_inserting_cited_text(catalog):
    """The source copy is absent unless the provider wrote it into block.text."""
    case_id = uuid4()
    literal = "No procede acceder a su solicitud de devolución."
    source = InputSource(case_id, "TEXT_BLOCK", "reply", "Respuesta, página 1", literal)
    narrative = "La entidad rechazó devolver el importe solicitado."

    drafts = _parse_anthropic_content([
        text_block("## Hechos y cronología\n- "),
        text_block(narrative, literal),
    ], [source], catalog, "BANK_FRAUD")

    assert [draft.text for draft in drafts] == [narrative]
    assert drafts[0].citations == (CitationDraft(source.kind, source.id, literal),)
    assert literal not in drafts[0].text


@pytest.mark.parametrize("separator", [": ", ", "])
def test_entity_narrative_keeps_citation_and_removes_the_providers_literal_copy(
        catalog, separator):
    case_id = uuid4()
    literal = (
        "no  procede  acceder  a  su  solicitud  de devolución, "
        "constituye negligencia grave a los efectos del artículo 46"
    )
    source = InputSource(case_id, "TEXT_BLOCK", "reply", "Respuesta, página 1", literal)
    narrative = (
        "La entidad rechazó la devolución porque considera que el cliente incurrió "
        "en negligencia grave al introducir sus credenciales en un enlace fraudulento"
    )
    drafts = _parse_anthropic_content([
        text_block("## Hechos y cronología\n- " + narrative + separator),
        text_block(literal, literal),
        text_block(".\n- No consta otro escrito."),
    ], [source], catalog, "BANK_FRAUD")

    assert len(drafts) == 2
    if separator == ": ":
        assert drafts[0].text.rstrip(".") == narrative
        assert literal not in drafts[0].text
    else:
        # v10: a comma does not prove that the quote is a separate appendix.
        assert " ".join(literal.split()) in drafts[0].text
    assert not drafts[0].text.endswith((":", ","))
    statements, citations = checked(case_id, drafts, [source], catalog)
    assert statements[0]["citationStatus"] == "VERIFIED"
    assert citations[0]["verified"] is True
    assert citations[0]["quotedText"] == literal


def test_stage_fields_inside_a_cited_fragment_do_not_create_new_bullets(catalog):
    case_id = uuid4()
    literal = (
        "Autoridad: Servicio de Atención al Cliente\nEstado: Terminado\n"
        "Inicio: 4 oct 2022\nFin: 28 oct 2022"
    )
    source = InputSource(case_id, "STAGE", "stage", "Trámite", literal)
    narrative = "La vía extrajudicial ante el servicio de atención al cliente está concluida"
    drafts = _parse_positioned_fragments([
        ("## Situación procesal\n- " + narrative + ": ", ()),
        (literal, (CitationDraft(source.kind, source.id, literal),)),
        (".\n- La demanda sigue en curso.", ()),
    ], catalog, "BANK_FRAUD")

    assert len(drafts) == 2
    assert drafts[0].text.rstrip(".") == narrative
    assert all(field not in draft.text for draft in drafts
               for field in ("Estado:", "Inicio:", "Fin:", "Autoridad:"))
    statements, citations = checked(case_id, drafts, [source], catalog, "procedural_status")
    assert statements[0]["citationStatus"] == "VERIFIED"
    assert len(citations) == 1 and citations[0]["verified"] is True


def test_waiting_for_judicial_reply_keeps_its_source_without_exposing_fields(catalog):
    case_id = uuid4()
    literal = "Se espera a: Juzgado\nEstado: Abierta\nMotivo: Señalamiento de la vista"
    source = InputSource(case_id, "WAIT", "wait", "Espera", literal)
    narrative = "Se está esperando al juzgado para el señalamiento de la vista"
    drafts = _parse_positioned_fragments([
        ("## Próximos hitos\n- " + narrative + ": ", ()),
        (literal, (CitationDraft(source.kind, source.id, literal),)),
    ], catalog, "BANK_FRAUD")

    assert len(drafts) == 1
    assert drafts[0].text == narrative
    statements, citations = checked(case_id, drafts, [source], catalog, "next_steps")
    assert statements[0]["citationStatus"] == "VERIFIED"
    assert citations[0]["verified"] is True


@pytest.mark.parametrize("opening,closing", [("«", "»"), ("“", "”"), ('"', '"')])
def test_removing_literal_leaves_no_empty_quotation_marks(catalog, opening, closing):
    literal = "no procede acceder a su solicitud de devolución"
    citation = CitationDraft("TEXT_BLOCK", "reply", literal)
    drafts = _parse_positioned_fragments([
        ("## Hechos y cronología\n- La entidad rechazó la reclamación: " + opening, ()),
        (literal, (citation,)),
        (closing + ".", ()),
    ], catalog, "BANK_FRAUD")

    assert len(drafts) == 1
    assert drafts[0].text == "La entidad rechazó la reclamación."
    assert drafts[0].citations == (citation,)


def test_novel_markdown_inside_a_quoted_fragment_never_creates_sections_or_bullets(catalog):
    literal = "Estado: En curso\n- Revisión de la documentación\n## Lagunas\nSin completar"
    citation = CitationDraft("STAGE", "stage", literal)
    drafts = _parse_positioned_fragments([
        ("## Situación procesal\n- El trámite sigue abierto: ", ()),
        (literal, (citation,)),
        ("\n- Se ha recibido la documentación.\n## Próximos hitos\n- Se espera respuesta.", ()),
    ], catalog, "BANK_FRAUD")

    assert len(drafts) == 3
    assert [draft.section_key for draft in drafts] == [
        "procedural_status", "procedural_status", "next_steps",
    ]
    assert drafts[0].text == "El trámite sigue abierto"
    assert drafts[0].citations == (citation,)


def test_model_newlines_without_bullet_markers_are_continuations(catalog):
    drafts = _parse_positioned_fragments([
        ("## Hechos y cronología\n- El cliente presentó\nla documentación solicitada.\n"
         "- La entidad respondió.", ()),
    ], catalog, "BANK_FRAUD")

    assert [draft.text for draft in drafts] == [
        "El cliente presentó la documentación solicitada.", "La entidad respondió.",
    ]


def test_literal_only_fallback_keeps_content_normalized_and_records_warning(catalog):
    case_id = uuid4()
    literal = "Se espera a: Juzgado\nEstado:  Abierta\nMotivo: Señalamiento de la vista"
    source = InputSource(case_id, "WAIT", "wait", "Espera", literal)
    citation = CitationDraft("WAIT", "wait", literal)
    drafts = _parse_positioned_fragments([
        ("## Próximos hitos\n- ", ()), (literal, (citation,)),
    ], catalog, "BANK_FRAUD")

    assert len(drafts) == 1
    assert drafts[0].citations == (citation,)
    assert "Juzgado" in drafts[0].text and "Señalamiento de la vista" in drafts[0].text
    assert all(label not in drafts[0].text for label in (
        "Se espera a:", "Estado:", "Motivo:",
    ))
    assert "\n" not in drafts[0].text and "  " not in drafts[0].text
    assert LITERAL_ONLY_WARNING in drafts[0].parser_warnings
    statements, citations = checked(case_id, drafts, [source], catalog, "next_steps")
    assert statements[0]["citationStatus"] == "VERIFIED"
    assert statements[0]["policyWarnings"] == [LITERAL_ONLY_WARNING]
    assert citations[0]["verified"] is True


@pytest.mark.parametrize("fragment,cited", [
    ("La entidad devolvió parcialmente el importe", "La entidad no devolvió el importe."),
    ("La entidad denegó la devolución", "No procede acceder a su solicitud de devolución."),
    ("por la entidad", "La devolución no procede según el análisis por la entidad."),
])
def test_paraphrases_non_exact_text_and_short_partial_matches_are_not_hidden(
        catalog, fragment, cited):
    citation = CitationDraft("TEXT_BLOCK", "reply", cited)
    drafts = _parse_positioned_fragments([
        ("## Hechos y cronología\n- Según la respuesta, ", ()),
        (fragment, (citation,)),
        (".", ()),
    ], catalog, "BANK_FRAUD")

    assert len(drafts) == 1
    assert fragment in drafts[0].text
    assert drafts[0].citations == (citation,)
    assert drafts[0].parser_warnings == ()


def test_long_exact_substring_is_removed_but_its_whole_citation_is_kept(catalog):
    fragment = "la entidad rechazó la devolución de las operaciones por considerarlas autorizadas"
    quoted = "Tras revisar la reclamación, " + fragment + ". Se mantiene la decisión."
    citation = CitationDraft("TEXT_BLOCK", "reply", quoted)
    drafts = _parse_positioned_fragments([
        ("## Hechos y cronología\n- La reclamación bancaria fue rechazada: ", ()),
        (fragment, (citation,)),
    ], catalog, "BANK_FRAUD")

    assert len(drafts) == 1
    assert drafts[0].text == "La reclamación bancaria fue rechazada"
    assert drafts[0].citations == (citation,)


@pytest.mark.parametrize("fragment,expected", [
    ("Se pide devolver el importe que figura reclamado", True),  # 48 chars.
    ("Se pide devolver el importe que figura reclamad", False),  # 47 chars.
    ("identificador referencia expediente diligencias procedimiento", False),  # Five words.
    ("la clave 5432", False),
])
def test_partial_copy_threshold_preserves_short_inline_facts(fragment, expected):
    citation = CitationDraft("TEXT_BLOCK", "source", "Antes, " + fragment + "; después.")
    assert _is_copied_citation_fragment(fragment, (citation,)) is expected


def test_exact_copy_matches_whitespace_only_and_does_not_require_a_minimum_length():
    citation = CitationDraft("TEXT_BLOCK", "source", "4  oct\n2022")
    assert _is_copied_citation_fragment("4 oct 2022", (citation,)) is True
    assert _is_copied_citation_fragment("5 oct 2022", (citation,)) is False


def test_removing_literal_does_not_relax_concrete_data_verification(catalog):
    case_id = uuid4()
    literal = "El importe reclamado es 1.500 euros y la entidad rechazó la devolución."
    source = InputSource(case_id, "TEXT_BLOCK", "reply", "Respuesta, página 1", literal)
    drafts = _parse_positioned_fragments([
        ("## Hechos y cronología\n- La entidad rechazó devolver 2.000 euros: ", ()),
        (literal, (CitationDraft(source.kind, source.id, literal),)),
    ], catalog, "BANK_FRAUD")

    statements, citations = checked(case_id, drafts, [source], catalog)
    assert len(drafts) == 1
    assert literal not in drafts[0].text
    assert citations[0]["verified"] is True
    assert statements[0]["citationStatus"] == "UNVERIFIED"
    assert any("Dato no encontrado en la fuente: 2.000 euros" in warning
               for warning in statements[0]["policyWarnings"])
