"""Regression checks for mixed gap statements and concrete crypto quantities."""

from pathlib import Path
from uuid import uuid4

import pytest

from ai_summary import (
    CitationDraft,
    InputSource,
    ProviderResult,
    SectionCatalog,
    StatementDraft,
    _parse_positioned_fragments,
    extract_concrete_data,
    reassemble_legacy_statements,
    verify_result,
)
from evals.run_evals import reclassify_replay_absences


@pytest.fixture
def catalog() -> SectionCatalog:
    return SectionCatalog.load(Path(__file__).parents[1] / "summary-sections.json")


def checked_gap(catalog, case_id, text, sources=(), citations=()):
    drafts = _parse_positioned_fragments([
        ("## Lagunas\n- ", ()),
        (f"[laguna:police_report] {text}", tuple(citations)),
    ], catalog, "BANK_FRAUD")
    content, checked_citations = verify_result(
        case_id, ProviderResult(tuple(drafts), "fake", 0, 0),
        tuple(sources), catalog.sections,
    )
    statements = next(section for section in content["sections"]
                      if section["key"] == "gaps")["statements"]
    assert len(drafts) == len(statements) == 1
    assert drafts[0].checklist_state == "MISSING"
    assert statements[0]["statementKind"] == "MISSING"
    assert statements[0]["checklistKey"] == "police_report"
    return drafts[0], statements[0], checked_citations


def test_gap_without_citation_remains_valid_absence(catalog):
    draft, statement, citations = checked_gap(
        catalog, uuid4(), "No consta si se presentó denuncia policial ni su fecha.",
    )

    assert draft.citations == ()
    assert statement["citationStatus"] == "MISSING"
    assert statement["citationIds"] == []
    assert statement["policyWarnings"] == []
    assert citations == []


def test_gap_preserves_citation_and_verifies_its_positive_fact(catalog):
    case_id = uuid4()
    source = InputSource(case_id, "TEXT_BLOCK", "register", "Registro, página 1",
                         "La anotación de entrada figura el 21/09/2026.")
    received = CitationDraft(source.kind, source.id, source.text)
    draft, statement, citations = checked_gap(
        catalog, case_id,
        "No consta denuncia policial, aunque el registro anota la entrada el 21/09/2026.",
        (source,), (received,),
    )

    assert draft.citations == (received,)
    assert statement["citationStatus"] == "VERIFIED"
    assert statement["citationIds"] == ["c1"]
    assert statement["policyWarnings"] == []
    assert citations[0]["quotedText"] == source.text
    assert citations[0]["verified"] is True


def test_gap_with_unsupported_date_warns_without_discarding_valid_citation(catalog):
    case_id = uuid4()
    source = InputSource(case_id, "TEXT_BLOCK", "register", "Registro, página 1",
                         "Se ha recibido un escrito.")
    received = CitationDraft(source.kind, source.id, source.text)
    draft, statement, citations = checked_gap(
        catalog, case_id,
        "No consta denuncia policial, aunque el registro anota la entrada el 21/09/2026.",
        (source,), (received,),
    )

    assert draft.citations == (received,)
    assert statement["citationStatus"] == "UNVERIFIED"
    assert statement["citationIds"] == ["c1"]
    assert statement["policyWarnings"] == [
        "Dato no encontrado en la fuente: 21/09/2026",
    ]
    assert citations[0]["verified"] is True


def test_gap_keeps_cross_case_citation_visible_and_unverified(catalog):
    case_id = uuid4()
    foreign = InputSource(uuid4(), "TEXT_BLOCK", "foreign", "Ajeno, página 1",
                          "La entrada figura el 21/09/2026.")
    received = CitationDraft(foreign.kind, foreign.id, foreign.text)
    draft, statement, citations = checked_gap(
        catalog, case_id,
        "No consta denuncia policial, aunque el registro anota la entrada el 21/09/2026.",
        (foreign,), (received,),
    )

    assert draft.citations == (received,)
    assert statement["citationStatus"] == "UNVERIFIED"
    assert statement["citationIds"] == ["c1"]
    assert citations[0]["verified"] is False
    assert citations[0]["verificationMessage"] == (
        "La fuente no pertenece a este expediente o ya no existe"
    )
    assert "Dato no encontrado en la fuente: 21/09/2026" in statement["policyWarnings"]


def test_replay_absence_reclassification_preserves_received_citation():
    citation = CitationDraft("TEXT_BLOCK", "register", "El registro anota un OTP.")
    original = ProviderResult((StatementDraft(
        "gaps", "Los relatos no mencionan la clave OTP que el registro anota.",
        (citation,),
    ),), "fake", 10, 20)

    replayed = reclassify_replay_absences(original)

    assert replayed.statements[0].checklist_state == "MISSING"
    assert replayed.statements[0].citations == (citation,)
    assert replayed.input_tokens == original.input_tokens
    assert replayed.output_tokens == original.output_tokens


@pytest.mark.parametrize("legacy_state", (None, "MISSING"))
def test_legacy_gap_reassembly_preserves_citations(catalog, legacy_state):
    citation = CitationDraft("TEXT_BLOCK", "register", "El registro anota un OTP.")
    original = (StatementDraft(
        "gaps", "Los relatos no mencionan la clave OTP que el registro anota.",
        (citation,), checklist_state=legacy_state,
    ),)

    rebuilt = reassemble_legacy_statements(original, catalog, "BANK_FRAUD")

    assert len(rebuilt) == 1
    assert rebuilt[0].checklist_state == "MISSING"
    assert rebuilt[0].citations == (citation,)


def crypto_data(text):
    return [(datum.kind, datum.canonical) for datum in extract_concrete_data(text)
            if datum.kind == "crypto_amount"]


@pytest.mark.parametrize(("text", "expected"), (
    ("Se transfirieron 0,5 BTC.", "BTC:0.5"),
    ("Recibió 1.200,5 USDT.", "USDT:1200.5"),
    ("La transferencia fue de 12.25 LINK.", "LINK:12.25"),
))
def test_standalone_crypto_quantity_is_detected_exactly(text, expected):
    assert crypto_data(text) == [("crypto_amount", expected)]


def test_crypto_amount_with_dot_separator_is_detected_without_changing_normalization():
    extracted = [datum for datum in extract_concrete_data("Recibió 1.200 USDT.")
                 if datum.kind == "crypto_amount"]

    assert len(extracted) == 1
    assert extracted[0].raw == "1.200 USDT"
    assert extracted[0].canonical.startswith("USDT:")


@pytest.mark.parametrize("text", (
    "12:52:10 OTP_SENT",
    "3 SMS",
    "Registro :10 BTC",
    "Registro /10 BTC",
    "Registro -10 BTC",
    "Registro ABC10 BTC",
    "Registro 10ABC BTC",
    "Registro 12:52:10 BTC",
    "Registro 21/09/2026 BTC",
    "Registro 2026-09-21 BTC",
    "Registro 1.200 USDT_RECEIVED",
    "Registro 0,5 BTC_ADDRESS",
    "Registro 3 SMS_count",
    "Registro 0,5 BTC2",
    "Registro 0,5 BTCfoo",
))
def test_time_date_code_or_partial_ticker_never_becomes_crypto_amount(text):
    assert crypto_data(text) == []


@pytest.mark.parametrize("noncurrency", (
    "OTP", "SMS", "DNI", "NIE", "IBAN", "CET", "UTC", "IP", "PIN", "EUR",
))
def test_noncurrency_acronym_is_not_a_crypto_ticker(noncurrency):
    assert crypto_data(f"Registro: 3 {noncurrency}.") == []


def test_time_detection_survives_crypto_false_positive_fix():
    extracted = extract_concrete_data("12:52:10 OTP_SENT")
    assert crypto_data("12:52:10 OTP_SENT") == []
    assert ("time", "12:52") in {(datum.kind, datum.canonical) for datum in extracted}
