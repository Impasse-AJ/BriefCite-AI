"""Offline contract checks for a readable, source-grounded situation report.

These tests check the request and its citation/label plumbing, not whether an
external language model obeys the new writing instructions. That needs the next
separately authorised generation.
"""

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
    verify_result,
)


@pytest.fixture
def catalog():
    return SectionCatalog.load(Path(__file__).parents[1] / "summary-sections.json")


def test_v8_sections_define_suggested_lengths_in_one_catalog(catalog):
    assert catalog.version == "2026-10-20-v10.1"
    expected = {
        "executive": (4, 7),
        "identification": (6, 10),
        "facts": (10, 20),
        "evidence": (5, 10),
        "procedural_status": (5, 10),
        "next_steps": (5, 10),
        "client_communication": (5, 10),
        "gaps": (5, 10),
    }
    assert {section.key: (section.suggested_min_items, section.suggested_max_items)
            for section in catalog.sections} == expected
    instructions = _summary_instructions(catalog, "BANK_FRAUD")
    assert "entre 4 y 7 frases completas y autónomas" in instructions
    assert "entre 10 y 20 viñetas" in instructions
    assert "No rellenes ni recortes" in instructions
    assert "una sola viñeta basta" in instructions


def test_v8_executive_covers_claim_other_party_and_next_registered_step(catalog):
    executive = next(section for section in catalog.sections
                     if section.key == "executive").instruction
    assert "qué ocurrió y cómo" in executive
    assert "qué se reclama, con los importes" in executive
    assert "la posición de la otra parte y su fundamento" in executive
    assert "en qué punto procesal está y qué es lo próximo que consta" in executive
    assert "diferencia principal entre relatos, sin valorarlo" in executive
    assert "sin copiar campos, fechas internas simuladas ni metadatos" in executive
    assert "Cada frase lleva sus propias citas" in executive


def test_v8_prompt_redacts_groups_deduplicates_and_keeps_exact_concrete_data(catalog):
    prompt = _system_prompt(catalog)
    instructions = _summary_instructions(catalog, "BANK_FRAUD")
    assert "Redacta, no copies" in prompt
    assert "La plataforma muestra el literal al abrir la cita" in prompt
    assert "etiquetas de campo" in prompt
    assert "códigos de registro en mayúsculas con guion bajo" in prompt
    assert "formatos de fecha ISO" in prompt
    assert "cabeceras de tabla" in prompt
    assert "Agrupa los eventos que forman una secuencia" in prompt
    assert "No desgloses cada fila de un registro en una viñeta" in prompt
    assert "misma afirmación en dos secciones" in prompt
    assert "Conserva exactamente importes, fechas y horas reales" in prompt
    assert "No remitas a otra sección" in prompt
    assert "cita todas las unidades que los contienen" in prompt
    assert "una secuencia de hechos relacionados puede compartir viñeta" in instructions
    assert "una sola afirmación por viñeta" not in prompt + instructions
    for unwanted in ("Vallserena", "OTP", "Banco Ejemplo", "BC-2024-001", "DOC-06"):
        assert unwanted not in prompt + instructions


def test_v8_keeps_case_gaps_and_useful_client_information_separate_from_metadata(catalog):
    sections = {section.key: section.instruction for section in catalog.sections}
    prompt = _system_prompt(catalog)
    assert "campos vacíos del seguimiento" in sections["gaps"]
    assert "no constan" in sections["gaps"]
    assert "documentación o aclaración falta pedirle" in sections["client_communication"]
    assert "con citas a las fuentes que justifican lo que falta" in sections["client_communication"]
    assert "no crees actuaciones, plazos o esperas" in sections["client_communication"]
    assert "No hagas recomendaciones de estrategia" in sections["client_communication"]
    assert "No describas el correo técnico" in sections["client_communication"]
    assert "basta una sola viñeta" in sections["client_communication"]
    for metadata in ("reconstrucciones", "fechas técnicas de recepción",
                     "direcciones de correo", "listas de anexos"):
        assert metadata in prompt
    assert "No emitas valoraciones jurídicas propias" in prompt
    assert "No crees actuaciones, vencimientos o esperas" in prompt


def test_v8_prompt_supports_the_credentials_difference_without_hard_coding_the_case(catalog):
    """The disputed example is test input, never an example inside the system prompt."""
    case_id = uuid4()
    sources = (
        InputSource(case_id, "TEXT_BLOCK", "client", "Relato del cliente",
                    "El cliente refiere que introdujo su código de acceso."),
        InputSource(case_id, "TEXT_BLOCK", "bank", "Respuesta de la entidad",
                    "La entidad afirma que introdujo el código de acceso, "
                    "la firma electrónica y el DNI."),
        InputSource(case_id, "TEXT_BLOCK", "log", "Registro de la entidad",
                    "12:51:10 OTP_SENT; 12:51:30 OTP_VALIDATED; "
                    "12:53:10 DEVICE_ADDED: dispositivo desconocido."),
    )
    prompt = _system_prompt(catalog)
    instructions = _summary_instructions(catalog, "BANK_FRAUD")
    assert "distinto alcance" in prompt
    assert "afecta a lo discutido por las partes" in prompt
    assert "no decidas quién tiene razón" in prompt
    assert "'[contradiccion:libre]'" in instructions
    assert "al menos dos citas, una por cada fuente" in instructions
    assert "'credenciales correctas' y 'pago sin segundo factor'" in prompt
    assert all(source.text not in prompt + instructions for source in sources)

    sequence = (
        "Entre las 12:51:10 y las 12:53:10, el registro de la entidad recoge "
        "el envío y la validación de una clave y el alta de un dispositivo desconocido."
    )
    difference = (
        "El cliente refiere haber introducido su código de acceso; la entidad afirma "
        "que introdujo además la firma electrónica y el DNI."
    )
    drafts = _parse_positioned_fragments([
        ("## Hechos y cronología\n- ", ()),
        (sequence,
         (CitationDraft("TEXT_BLOCK", "log", sources[2].text),)),
        ("\n## Lagunas\n- ", ()),
        (f"[contradiccion:libre] {difference}",
         tuple(CitationDraft(source.kind, source.id, source.text)
               for source in sources[:2])),
    ], catalog, "BANK_FRAUD")
    content, citations = verify_result(
        case_id, ProviderResult(tuple(drafts), "offline-fixture", 0, 0), sources,
        catalog.sections,
    )
    facts = next(section for section in content["sections"]
                 if section["key"] == "facts")["statements"]
    gap = next(section for section in content["sections"]
               if section["key"] == "gaps")["statements"][0]
    assert len(facts) == 1
    assert facts[0]["text"] == sequence
    assert facts[0]["citationStatus"] == "VERIFIED"
    assert "OTP_SENT" not in facts[0]["text"]
    assert gap["text"] == difference
    assert gap["statementKind"] == "CONTRADICTION"
    assert gap["checklistKey"] is None
    assert len(gap["citationIds"]) == 2
    assert gap["citationStatus"] == "VERIFIED"
    assert all(citation["verified"] for citation in citations)

