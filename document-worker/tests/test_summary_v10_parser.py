"""Integrated quotations are information, never removable source appendices."""
from pathlib import Path
from uuid import uuid4

import pytest

from ai_summary import (
    CitationDraft, InputSource, LITERAL_RESTORED_WARNING, ProviderResult,
    SectionCatalog, _parse_positioned_fragments, verify_result,
)

CATALOG = SectionCatalog.load(Path(__file__).parents[1] / "summary-sections.json")


def parse(parts, audit=None):
    fragments = [("## Hechos y cronología\n- ", ())]
    fragments.extend((text, (CitationDraft("TEXT_BLOCK", str(i), text),) if cited else ())
                     for i, (text, cited) in enumerate(parts))
    return _parse_positioned_fragments(fragments, CATALOG, "BANK_FRAUD", audit=audit)


@pytest.mark.parametrize("parts", [
    [("El cliente sostiene que, tras recibir un SMS que suplantaba a su banco, ", False),
     ("se ejecutaron dos cargos de 1.003,53 euros cada uno", True),
     (", cantidad que reclama judicialmente.", False)],
    [("La entidad rechazó la devolución porque, según sus registros, ", False),
     ("se introdujeron las credenciales del titular", True),
     (" y considera esa conducta ", False), ("negligencia grave", True), (".", False)],
    [("La diferencia afecta al relato, ya que la entidad afirma que facilitó ", False),
     ("su código de acceso, su firma electrónica y su documento nacional de identidad", True),
     (" mientras su denuncia se refiere a que introdujo su código de acceso.", False)],
    [("Puede preguntársele por lo ocurrido tras la indicación de la entidad sobre el ", False),
     ("envío de la clave de un solo uso", True),
     (", y si ha recibido otras comunicaciones.", False)],
    [("No consta información sobre la tramitación posterior de la denuncia penal, en la que se pedía ", False),
     ("la investigación de los hechos y la identificación de sus autores", True), (".", False)],
])
def test_five_integrated_narratives_keep_every_cited_word(parts):
    audit = {}
    result = parse(parts, audit)
    assert len(result) == 1
    assert result[0].text == " ".join("".join(text for text, _ in parts).split())
    assert len(result[0].citations) == sum(cited for _, cited in parts)
    assert audit.get("removedAppendices", 0) == 0
    assert audit["preservedLiteralFragments"] == sum(cited for _, cited in parts)


@pytest.mark.parametrize("separator", [": ", ". ", " — "])
def test_only_a_terminal_appendix_after_a_complete_proposition_is_removed(separator):
    quote = "no  procede acceder a su solicitud de devolución"
    audit = {}
    result = parse([("La entidad rechazó la devolución" + separator, False),
                    (quote, True), (".", False)], audit)
    assert result[0].text == "La entidad rechazó la devolución."
    assert result[0].citations[0].cited_text == quote
    assert audit["removedAppendices"] == audit["removedLiteralFragments"] == 1
    assert audit["preservedLiteralFragments"] == 0


def test_multiple_terminal_quotes_are_one_appendix_and_keep_all_citations():
    audit = {}
    result = parse([("La entidad rechazó la devolución: ", False),
                    ("no procede acceder a su solicitud", True), (", ", False),
                    ("considera autorizadas las operaciones", True), (".", False)], audit)
    assert result[0].text == "La entidad rechazó la devolución."
    assert len(result[0].citations) == 2
    assert audit["removedAppendices"] == 1 and audit["removedLiteralFragments"] == 2


@pytest.mark.parametrize("prefix", [
    "La entidad rechazó la devolución, ",  # A comma is not an appendix marker.
    "La entidad rechazó la devolución ",
    "La entidad rechazó la devolución «",
    "La policía: ",  # Noun ending in -ía is not a finite verb.
    "La posición de la entidad: ",
])
def test_ambiguity_keeps_the_literal(prefix):
    result = parse([(prefix, False), ("no procede devolver el importe", True)])
    assert "no procede devolver el importe" in result[0].text


@pytest.mark.parametrize("prefix", [
    "La entidad afirma que: ", "La actuación se refiere a: ",
    "La denuncia se presentó y: ", "El cliente consulta sobre el: ",
    "La entidad considera: ", "No consta información sobre la denuncia, en la que se pedía: ",
    "La entidad afirma lo siguiente: ", "La entidad rechazó la devolución por este motivo: ",
    "La denuncia recoge este hecho: ", "La entidad respondió en estos términos: ",
])
def test_final_guard_restores_a_dangling_proposition_and_records_warning(prefix):
    # These candidates have an apparent verb and appendix punctuation. Removing
    # the quote would leave an incomplete clause, so the original is restored.
    audit = {}
    quote = "la investigación de los hechos"
    result = parse([(prefix, False), (quote, True), (".", False)], audit)
    assert result[0].text == prefix.rstrip() + " " + quote + "."
    assert LITERAL_RESTORED_WARNING in result[0].parser_warnings
    assert audit["restoredStatements"] == 1
    assert audit.get("removedAppendices", 0) == 0


def test_a_quote_in_the_middle_is_not_removed_even_after_a_colon():
    result = parse([("La entidad rechazó la devolución: ", False),
                    ("no procede acceder a su solicitud", True),
                    (", pero no consta una resolución posterior.", False)])
    assert "no procede acceder a su solicitud, pero" in result[0].text


def test_retained_field_labels_and_whitespace_are_normalized_without_losing_values():
    result = parse([("La respuesta se espera el ", False),
                    ("Fecha esperada:  4 oct 2026\nEstado: Abierta", True),
                    (", sin fecha verificada.", False)])
    assert result[0].text == "La respuesta se espera el 4 oct 2026 Abierta, sin fecha verificada."
    assert result[0].citations[0].cited_text.startswith("Fecha esperada:")


def test_preservation_does_not_relax_verification_of_concrete_data():
    case_id = uuid4()
    source = InputSource(case_id, "TEXT_BLOCK", "s", "Fuente", "Se reclamaron 1.500 euros.")
    drafts = _parse_positioned_fragments([
        ("## Hechos y cronología\n- El cliente reclama ", ()),
        ("2.000 euros", (CitationDraft("TEXT_BLOCK", "s", "Se reclamaron 1.500 euros."),)),
        (".", ()),
    ], CATALOG, "BANK_FRAUD")
    content, citations = verify_result(case_id, ProviderResult(tuple(drafts), "offline", 0, 0),
                                       (source,), CATALOG.sections)
    statement = next(s for sec in content["sections"] if sec["key"] == "facts"
                     for s in sec["statements"])
    assert citations[0]["verified"] and statement["citationStatus"] == "UNVERIFIED"


def test_start_and_end_dates_keep_their_relationship_in_an_integrated_quote():
    result = parse([("El registro muestra ", False),
                    ("Inicio: 4 oct 2022\nFin: 28 oct 2022", True), (".", False)])
    assert result[0].text == "El registro muestra desde 4 oct 2022 hasta 28 oct 2022."
    assert "Inicio:" in result[0].citations[0].cited_text
