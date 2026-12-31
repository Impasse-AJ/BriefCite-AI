"""Application source text is readable without changing PDF evidence or verification."""
import copy
from pathlib import Path
import re
from uuid import uuid4

import pytest

from ai_summary import (
    CitationDraft, ProviderResult, SectionCatalog, StatementDraft, VALUE_LABELS,
    _display, _tracking_date, build_sources, extract_concrete_data, verify_result,
)


@pytest.mark.parametrize(("raw", "visible"), [
    ("2026-10-13T18:54:54.365896+00:00", "13 oct 2026, 20:54"),
    ("2026-01-15T23:30:00Z", "16 ene 2026, 0:30"),
    ("2026-07-15T23:30:00Z", "16 jul 2026, 1:30"),
    ("2026-03-29T00:30:00+00:00", "29 mar 2026, 1:30"),
    ("2026-03-29T01:30:00+00:00", "29 mar 2026, 3:30"),
    ("2026-10-25T00:30:00+00:00", "25 oct 2026, 2:30"),
    ("2026-10-25T01:30:00+00:00", "25 oct 2026, 2:30"),
    ("2026-12-31T23:30:00", "1 ene 2027, 0:30"),
    ("2026-10-15", "15 oct 2026"),
    ("2022-10-04T00:00:00+00:00", "4 oct 2022"),
    ("2022-10-04T00:00:00.000000Z", "4 oct 2022"),
    ("not-a-date", "Fecha no disponible"),
])
def test_server_tracking_dates_use_spanish_and_madrid(raw, visible):
    assert _tracking_date(raw) == visible


def test_localised_dates_remain_subject_to_concrete_data_verification():
    case_id = uuid4()
    source = next(item for item in build_sources(case_id, {
        "case": {"id": str(case_id)}, "client": {"id": "client"},
        "actions": [{"id": "action", "title": "Revisar notificaciones",
                     "due_at": "2026-01-15T23:30:00Z", "status": "OPEN"}],
    }) if item.kind == "ACTION")
    assert "16 ene 2026, 0:30" in source.text
    assert {datum.canonical for datum in extract_concrete_data(source.text)
            if datum.kind == "date"} == {"2026-01-16"}
    catalog = SectionCatalog.load(Path(__file__).parents[1] / "summary-sections.json")
    citation = CitationDraft(source.kind, source.id, source.text)
    result = ProviderResult((
        StatementDraft("next_steps", "Consta el vencimiento el 16/01/2026 a las 00:30.", (citation,)),
        StatementDraft("next_steps", "Consta el vencimiento el 17/01/2026 a las 00:30.", (citation,)),
    ), "mock-v2", 0, 0)
    content, _ = verify_result(case_id, result, (source,), catalog.sections)
    statements = next(s for s in content["sections"] if s["key"] == "next_steps")["statements"]
    assert statements[0]["citationStatus"] == "VERIFIED"
    assert statements[1]["citationStatus"] == "UNVERIFIED"
    assert any("Dato no encontrado" in warning for warning in statements[1]["policyWarnings"])


def test_sources_translate_structured_values_but_leave_original_evidence_literal():
    case_id = uuid4()
    literal = "El registro dice BANK_CLAIM y 2026-10-13T18:54:54+00:00."
    payload = {
        "case": {"id": str(case_id), "matter": "BANK_FRAUD", "status": "ACTIVE"},
        "client": {"id": "client"},
        "documents": [{"id": "doc", "filename": "registro.pdf", "source": "EMAIL",
                       "createdAt": "2026-10-13T18:54:54+00:00",
                       "pages": [{"pageNumber": 1, "blocks": [{"id": "block", "text": literal}]}]}],
        "stages": [{"id": "stage", "step": "BANK_CLAIM", "route": "EXTRAJUDICIAL",
                    "stage_type": "BANK_CUSTOMER_SERVICE", "status": "COMPLETED",
                    "started_at": "2026-10-13T18:54:54+00:00"}],
    }
    before = copy.deepcopy(payload)
    sources = build_sources(case_id, payload)
    stage = next(source for source in sources if source.kind == "STAGE")
    document = next(source for source in sources if source.kind == "DOCUMENT")
    assert "Paso: Reclamación bancaria" in stage.text
    assert "BANK_CLAIM" not in stage.text
    assert "EXTRAJUDICIAL" not in stage.text
    assert "Inicio: 13 oct 2026\n" in stage.text
    assert "20:54" not in stage.text and "13 oct 2026, 20:54" in document.text
    assert next(source for source in sources if source.kind == "TEXT_BLOCK").text == literal
    assert payload == before


@pytest.mark.parametrize("field", [
    "matter", "status", "outcomeAssessment", "terminationType", "stage_type", "route",
    "step", "kind", "deadline_type", "waiting_for", "direction", "channel", "counterparty_type",
])
def test_unknown_structured_enum_is_generic_not_an_internal_code(field):
    assert _display("FUTURE_INTERNAL_CODE", field) == "Sin clasificar"
    assert _display(None, field) == "no consta"
    assert _display("FUTURE_INTERNAL_CODE", "notes") == "FUTURE_INTERNAL_CODE"


def test_source_labels_cover_backend_stage_template_values():
    # This is a contract with the actual backend catalog, not a copy of its values.
    backend = Path(__file__).parents[2] / "backend"
    if not backend.exists():
        backend = Path("/backend")
    catalog = backend / "src/main/java/com/briefcite/api/StageTemplateCatalog.java"
    templates = re.findall(r'template\((\s*".*?)\)', catalog.read_text(), flags=re.S)
    assert len(templates) == 11
    for template in templates:
        values = re.findall(r'"([^"\n]*)"', template)
        assert len(values) == 7
        for index in (0, 2, 4):
            assert values[index] in VALUE_LABELS, values[index]


@pytest.mark.parametrize("raw", ["16 ene 2026", "16 ene. 2026", "16 ENE 2026"])
def test_short_spanish_dates_have_the_same_canonical_value(raw):
    data = extract_concrete_data(raw)
    assert any(datum.kind == "date" and datum.canonical == "2026-01-16" for datum in data)
    assert not any(datum.kind == "crypto_amount" for datum in data)


@pytest.mark.parametrize("raw", ["Vence el 16 ene.", "Vence el 16 ENE", "Vence el 16 ENE."])
def test_short_spanish_dates_without_a_year_are_not_crypto(raw):
    data = extract_concrete_data(raw)
    assert any(datum.kind == "date" and datum.canonical == "--01-16" for datum in data)
    assert not any(datum.kind == "crypto_amount" for datum in data)


@pytest.mark.parametrize("field", ["started_at", "ended_at", "review_at", "expected_at"])
def test_documentary_day_fields_never_imply_an_event_hour(field):
    assert _display("2022-10-04T00:00:00+00:00", field) == "4 oct 2022"
    assert _display("2022-10-04T18:54:00+00:00", field) == "4 oct 2022"
    assert _display("2022-10-04T23:30:00+00:00", field) == "5 oct 2022"


@pytest.mark.parametrize("field", ["occurred_at", "createdAt", "processedAt", "due_at", "respondedAt"])
def test_known_receipt_and_deadline_timestamps_keep_a_real_midnight_hour(field):
    assert _display("2022-10-04T00:00:00+00:00", field) == "4 oct 2022, 2:00"
