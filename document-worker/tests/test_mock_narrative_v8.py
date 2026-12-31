"""The demo is readable prose; original data stays in its real citations."""

from pathlib import Path
import re
from uuid import UUID

from ai_summary import InputSource, MockAiProvider, SectionCatalog, verify_result
from evals.run_evals import case_paths, evaluate_case, load_case


CATALOG = Path(__file__).parents[1] / "summary-sections.json"
CASE_ID = UUID("d0c00000-0000-4000-8000-000000000001")


def source(kind, id, text, **kwargs):
    return InputSource(CASE_ID, kind, id, kind, text, **kwargs)


def narrative_sources():
    rows = [
        "2022-09-20 12:51:44 LOGIN_OK Acceso con credenciales correctas",
        "2022-09-20 12:52:10 OTP_SENT Envío de clave al teléfono del titular",
        "2022-09-20 12:52:15 OTP_OK Validación de la clave de un solo uso",
        "2022-09-20 12:52:23 DEVICE_NEW Alta de dispositivo no registrado",
        "2022-09-20 13:12:01 PAY_OK Pago de 1.003,53 € sin segundo factor",
    ]
    return (
        source("CASE", "case", "Referencia: BC-DEMO-006\nTítulo: Smishing y cargos no autorizados\nMateria: Fraude bancario digital\nEstado: Activo\nDescripción: Documento reconstruido con fines de demostración"),
        source("CLIENT", "client", "Referencia: CL-DEMO-006\nNombre: Andrés\nApellidos: Vilanova Soler"),
        source("TEXT_BLOCK", "bank", "La entidad responde que rechazó la devolución de las operaciones.",
               document_id="bank", document_name="respuesta-entidad.pdf", page_number=1),
        *(source("TEXT_BLOCK", f"log-{index}", text,
                 document_id="logs", document_name="registro-operaciones.pdf", page_number=1)
          for index, text in enumerate(rows)),
        source("STAGE", "stage", "Tipo de trámite: Primera instancia\nVía: Civil\nAutoridad: Juzgado de Primera Instancia\nEstado: En curso\nInicio: 2023-11-21T00:00:00+00:00"),
        source("ACTION", "action", "Título: Revisar las notificaciones de primera instancia\nEstado: Abierto\nVence el: 18 oct 2026, 20:54\nResponsable: no consta\nNotas: Fecha interna simulada para la demo"),
        source("COMMUNICATION", "mail", "Canal: Correo electrónico\nFecha: 13 oct 2026, 21:00\nAsunto: BC-DEMO-006\nResumen: no consta\nRemitente: transport@example.invalid\nDestinatarios: ingestion@example.invalid"),
    )


def test_mock_exec_has_four_to_seven_self_contained_sentences_not_transport_metadata():
    catalog = SectionCatalog.load(CATALOG)
    result = MockAiProvider().generate(narrative_sources(), catalog, "BANK_FRAUD")
    executive = [statement.text for statement in result.statements
                 if statement.section_key == "executive"]

    assert 4 <= len(executive) <= 7
    assert "smishing" in executive[0].lower()
    assert "1.003,53 €" in executive[1]
    assert "no accede" in executive[2]
    assert "primera instancia" in executive[3].lower()
    assert "notificaciones" in executive[3].lower()
    assert all(not re.search(r"@|simulada|reconstruido", sentence)
               for sentence in executive)


def test_mock_does_not_copy_field_labels_log_codes_or_email_metadata():
    catalog = SectionCatalog.load(CATALOG)
    result = MockAiProvider().generate(narrative_sources(), catalog, "BANK_FRAUD")
    visible = "\n".join(statement.text for statement in result.statements)

    assert not re.search(r"Estado:|Inicio:|Nombre:|Apellidos:|Responsable:|Resumen:", visible)
    assert not re.search(r"\b[A-Z]+_[A-Z_]+\b|\b\d{4}-\d{2}-\d{2}T|\S+@\S+", visible)
    assert "reconstruido" not in visible.lower()
    assert "simulada" not in visible.lower()
    assert "13 oct 2026" not in visible
    assert not any("responsable" in statement.text.lower()
                   for statement in result.statements if statement.section_key == "gaps")


def test_mock_groups_the_log_sequence_with_all_its_real_sources():
    catalog = SectionCatalog.load(CATALOG)
    sources = narrative_sources()
    result = MockAiProvider().generate(sources, catalog, "BANK_FRAUD")
    log_statements = [statement for statement in result.statements
                      if any(citation.source_id.startswith("log-")
                             for citation in statement.citations)]

    sequence = next(statement for statement in log_statements if statement.section_key == "evidence")
    assert len(sequence.citations) == 5
    assert "secuencia" in sequence.text
    assert all(citation.cited_text in next(source.text for source in sources
                                          if source.id == citation.source_id)
               for citation in sequence.citations)
    _, citations = verify_result(CASE_ID, result, sources, catalog.sections)
    assert citations and all(citation["verified"] for citation in citations)


def test_mock_keeps_distinct_occurrence_discovery_and_notification_dates():
    catalog = SectionCatalog.load(CATALOG)
    _, sources = load_case(next(path for path in case_paths() if path.stem == "data_breach"))
    result = MockAiProvider().generate(sources, catalog, "DATA_BREACH")
    statements = {statement.checklist_key: statement for statement in result.statements
                  if statement.checklist_state == "FOUND"}

    assert "1 de mayo de 2026" in statements["incident_date"].text
    assert "2 de mayo de 2026" in statements["awareness_date"].text
    assert "3 de mayo de 2026" in statements["aepd_notification"].text
    assert "30 de abril" not in statements["aepd_notification"].text


def test_mock_chooses_the_named_platform_not_the_word_following_platform_in_an_ack():
    catalog = SectionCatalog.load(CATALOG)
    _, sources = load_case(next(path for path in case_paths() if path.stem == "content_removal"))
    result = MockAiProvider().generate(sources, catalog, "CONTENT_REMOVAL")
    platform = next(statement for statement in result.statements
                    if statement.checklist_key == "content_platform")

    assert platform.text == "El contenido se sitúa en la plataforma Red Ejemplo."
    assert "registra" not in platform.text


def test_mock_preserves_names_that_happen_to_describe_demo_data():
    catalog = SectionCatalog.load(CATALOG)
    _, sources = load_case(next(path for path in case_paths() if path.stem == "cybercrime_criminal"))
    result = MockAiProvider().generate(sources, catalog, "CYBERCRIME_CRIMINAL")

    assert any(statement.text == "El cliente es Diego Simulado." for statement in result.statements)
    assert any("Diligencias Previas 123/2026" in statement.text for statement in result.statements)


def test_all_six_matter_evaluations_keep_their_data_and_document_coverage():
    catalog = SectionCatalog.load(CATALOG)
    for path in case_paths():
        fixture, sources = load_case(path)
        generated = MockAiProvider().generate(sources, catalog, fixture["matter"])
        result, content, citations, _ = evaluate_case(
            fixture, sources, generated, catalog, "mock", 4, 20)

        assert result.passed, fixture["id"]
        assert all(citation["verified"] for citation in citations)
        facts = [statement for section in content["sections"] for statement in section["statements"]
                 if statement["statementKind"] not in {"MISSING", "EMPTY"}]
        assert all(statement["citationStatus"] == "VERIFIED" for statement in facts)


def test_mock_keeps_the_crypto_quantity_in_the_grouped_transfer_account():
    catalog = SectionCatalog.load(CATALOG)
    _, sources = load_case(next(path for path in case_paths() if path.stem == "crypto_fraud"))
    result = MockAiProvider().generate(sources, catalog, "CRYPTO_FRAUD")
    transfer = next(statement for statement in result.statements
                    if statement.checklist_key == "crypto_transfers"
                    and statement.checklist_state == "FOUND")

    assert "2.000 €" in transfer.text
    assert "0,5 BTC" in transfer.text
    assert transfer.text.startswith("El cliente refiere")
    assert "2.500 €" in transfer.text
    assert all(value in transfer.citations[0].cited_text
               for value in ("2.000 €", "0,5 BTC"))
    assert "La denuncia recoge otra transferencia de 2.500 €" in transfer.text
    assert "transferencias el 12 de abril" not in transfer.text
    assert len(transfer.citations) == 2
    content, _ = verify_result(sources[0].case_id, result, sources, catalog.sections)
    saved = next(statement for section in content["sections"] for statement in section["statements"]
                 if statement["text"] == transfer.text)
    assert saved["citationStatus"] == "VERIFIED"


def test_bank_response_is_not_repeated_in_another_section_and_keeps_its_date():
    catalog = SectionCatalog.load(CATALOG)
    _, sources = load_case(next(path for path in case_paths() if path.stem == "bank_fraud"))
    result = MockAiProvider().generate(sources, catalog, "BANK_FRAUD")
    denials = [statement for statement in result.statements
               if "no accede a la reclamación" in statement.text]

    assert len(denials) == 1
    assert denials[0].section_key == "executive"
    assert denials[0].checklist_key == "bank_response"
    assert "12 de marzo de 2026" in denials[0].text
    assert "12 de marzo de 2026" in denials[0].citations[0].cited_text


def test_mock_does_not_promote_completed_cancelled_or_planned_stage_to_current():
    catalog = SectionCatalog.load(CATALOG)
    for status in ("Terminado", "Anulado", "Previsto"):
        stages = tuple(source("STAGE", f"stage-{index}",
                              f"Tipo de trámite: Atención al cliente bancario\nEstado: {status}")
                       for index in range(2))
        sources = (source("CASE", "case", "Título: Reclamación bancaria"), *stages)
        generated = MockAiProvider().generate(sources, catalog, "BANK_FRAUD")
        executive = " ".join(statement.text for statement in generated.statements
                             if statement.section_key == "executive")
        procedural = " ".join(statement.text for statement in generated.statements
                              if statement.section_key == "procedural_status")

        assert "El asunto está en" not in executive
        assert "No constan un trámite actual" in executive
        assert status.lower() in procedural


def test_mock_distinguishes_suspended_from_in_progress_and_ignores_inactive_stages():
    catalog = SectionCatalog.load(CATALOG)
    for current_status, expected in (
            ("En curso", "El asunto está en primera instancia"),
            ("Suspendido", "El trámite de primera instancia consta suspendido")):
        sources = (
            source("CASE", "case", "Título: Reclamación bancaria"),
            source("STAGE", "a-old", "Tipo de trámite: Atención al cliente bancario\nEstado: Terminado"),
            source("STAGE", "z-current", f"Tipo de trámite: Primera instancia\nEstado: {current_status}"),
        )
        generated = MockAiProvider().generate(sources, catalog, "BANK_FRAUD")
        executive = [statement for statement in generated.statements
                     if statement.section_key == "executive"]

        assert expected in executive[3].text
        assert "atención al cliente" not in executive[3].text
        assert executive[3].citations[0].source_id == "z-current"


def test_separate_crypto_transfer_and_sending_vs_registration_are_compatible():
    catalog = SectionCatalog.load(CATALOG)
    for name, key in (("crypto_fraud", "crypto_transfers"),
                      ("content_removal", "removal_request_date")):
        fixture, sources = load_case(next(path for path in case_paths() if path.stem == name))
        generated = MockAiProvider().generate(sources, catalog, fixture["matter"])

        assert fixture["expected"]["contradictions"] == []
        assert not any(statement.checklist_key == key
                       and statement.checklist_state == "CONTRADICTION"
                       for statement in generated.statements)
        result, _, citations, _ = evaluate_case(
            fixture, sources, generated, catalog, "mock", 4, 20)
        assert result.passed
        assert result.contradictions == "0/0"
        assert all(citation["verified"] for citation in citations)


def test_same_event_differences_remain_detected_in_the_other_four_fixtures():
    catalog = SectionCatalog.load(CATALOG)
    for name in ("bank_fraud", "data_breach", "cybercrime_criminal", "generic_online_fraud"):
        fixture, sources = load_case(next(path for path in case_paths() if path.stem == name))
        generated = MockAiProvider().generate(sources, catalog, fixture["matter"])
        differences = {statement.checklist_key for statement in generated.statements
                       if statement.checklist_state == "CONTRADICTION"}

        assert set(fixture["expected"]["contradictions"]) <= differences
        assert all(len(statement.citations) >= 2 for statement in generated.statements
                   if statement.checklist_state == "CONTRADICTION")
        if name == "generic_online_fraud":
            assert "key_dates" not in differences
