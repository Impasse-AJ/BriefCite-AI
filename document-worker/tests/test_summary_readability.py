"""Editorial notices measure readability without weakening source validation."""
import copy
from dataclasses import replace
from pathlib import Path
from uuid import uuid4

import pytest

from ai_summary import (
    CitationDraft, InputSource, ProviderResult, SectionCatalog, StatementDraft,
    READABILITY_FIELDS_WARNING, READABILITY_ISO_WARNING,
    _policy_warnings, apply_readability_warnings, readability_features,
    readability_report, verify_result,
)


@pytest.fixture
def catalog():
    return SectionCatalog.load(Path(__file__).parents[1] / "summary-sections.json")


@pytest.mark.parametrize(("text", "feature"), [
    ("Cliente: Referencia: CL-DEMO-006 Nombre: Andrés Apellidos: Ejemplo.", "fieldLabels"),
    ("Consta con Estado: Terminado Inicio: 4 oct 2022.", "fieldLabels"),
    ("Cuenta: ES0000000000000000000000.", "fieldLabels"),
    ("Procedimiento: 123/2026.", "fieldLabels"),
    ("Campo: valor.", "fieldLabels"),
    ("El registro anota SMS_IN y PAY_OK.", "technicalCodes"),
    ("Consta el 2022-09-20.", "isoDates"),
    ("Consta el 2022-09-20T12:46:02+00:00.", "isoDates"),
    ("El registro indica 2022-09-20 12:46:02.", "isoDates"),
])
def test_readability_notices_detect_raw_fields_codes_and_dates(text, feature):
    assert readability_features(text)[feature]


def test_normal_narrative_and_legal_abbreviations_are_not_technical_field_dumps():
    assert not any(readability_features(
        "Según el cliente, hubo dos cargos de 1.003,53 € el 20 de septiembre de 2022. "
        "La entidad sostiene que las credenciales eran correctas."
    ).values())
    assert not any(readability_features("El cliente aporta su DNI y recibe un SMS.").values())


def test_style_warning_does_not_change_a_valid_citation_or_discard_text(catalog):
    case_id = uuid4()
    text = "Estado: Terminado. El registro contiene PAY_OK el 2022-09-20."
    source = InputSource(case_id, "TEXT_BLOCK", "log", "registro.pdf", text)
    result = ProviderResult((StatementDraft("facts", text, (
        CitationDraft(source.kind, source.id, text),
    )),), "fake", 1, 1)

    content, citations = verify_result(case_id, result, (source,), catalog.sections)
    statement = next(section for section in content["sections"] if section["key"] == "facts")["statements"][0]
    assert statement["text"] == text
    assert statement["citationStatus"] == "VERIFIED"
    assert statement["policyWarnings"] == [READABILITY_FIELDS_WARNING, READABILITY_ISO_WARNING]
    assert citations[0]["verified"] is True
    assert citations[0]["quotedText"] == text


def test_readability_notices_do_not_hide_a_concrete_data_error(catalog):
    case_id = uuid4()
    source = InputSource(case_id, "TEXT_BLOCK", "log", "registro.pdf", "El cargo fue de 1.500 €.")
    result = ProviderResult((StatementDraft("facts", "Importe: 9.999 €.", (
        CitationDraft(source.kind, source.id, source.text),
    )),), "fake", 1, 1)
    content, _ = verify_result(case_id, result, (source,), catalog.sections)
    statement = next(s for s in content["sections"] if s["key"] == "facts")["statements"][0]
    assert statement["citationStatus"] == "UNVERIFIED"
    assert READABILITY_FIELDS_WARNING in statement["policyWarnings"]
    assert any("Dato no encontrado" in warning for warning in statement["policyWarnings"])


@pytest.mark.parametrize(("count", "expected"), [(4, False), (5, True)])
def test_section_length_warning_uses_double_guidance_and_never_truncates(catalog, count, expected):
    section = replace(catalog.sections[2], suggested_min_items=1, suggested_max_items=2)
    content = {"sections": [{"key": section.key, "title": section.title, "statements": [
        {"id": f"s{i}", "text": f"El documento aporta el hecho {i}.",
         "citationStatus": "VERIFIED", "policyWarnings": []} for i in range(count)
    ]}]}
    before = copy.deepcopy(content)
    apply_readability_warnings(content, (section,))
    report = readability_report(content, (section,))
    assert report["counts"]["sectionLength"] == int(expected)
    assert report["sections"][0]["warningThreshold"] == 4
    assert report["sections"][0]["lengthWarning"] is expected
    assert len(content["sections"][0]["statements"]) == count
    assert [s["text"] for s in content["sections"][0]["statements"]] == [
        s["text"] for s in before["sections"][0]["statements"]]
    assert all(s["citationStatus"] == "VERIFIED" for s in content["sections"][0]["statements"])
    assert sum(bool(s["policyWarnings"]) for s in content["sections"][0]["statements"]) == int(expected)
    first_pass = copy.deepcopy(content)
    apply_readability_warnings(content, (section,))
    assert content == first_pass


def test_baseline_measures_stored_text_without_rechecking_citations(catalog):
    content = {"sections": [{"key": "facts", "title": "Hechos", "statements": [
        {"id": "s1", "text": "Estado: OPEN en 2022-09-20.", "citationStatus": "VERIFIED", "policyWarnings": []},
        {"id": "s2", "text": "El registro anota PAY_OK.", "citationStatus": "VERIFIED", "policyWarnings": []},
    ]}]}
    before = copy.deepcopy(content)
    result = readability_report(content, catalog.sections)
    assert result["counts"] == {"fieldLabels": 1, "technicalCodes": 1, "fieldsOrCodes": 2,
                                 "isoDates": 1, "sectionLength": 0}
    assert result["flaggedStatementIds"]["fieldsOrCodes"] == ["s1", "s2"]
    assert content == before


@pytest.mark.parametrize(("text", "section", "allowed"), [
    ("Conviene pedir al cliente copia del documento mencionado.", "client_communication", True),
    ("Conviene informar al cliente que la demanda sigue en tramitación.", "client_communication", True),
    ("Conviene pedir al cliente copia del documento mencionado.", "next_steps", False),
    ("Conviene recurrir la resolución.", "client_communication", False),
    ("Conviene informar al cliente que debería demandar al banco.", "client_communication", False),
])
def test_documentary_communication_is_not_a_legal_strategy_recommendation(text, section, allowed):
    warnings = _policy_warnings(text, [], section)
    assert ("La frase introduce una recomendación de estrategia" not in warnings) is allowed

