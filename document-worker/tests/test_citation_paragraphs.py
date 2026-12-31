"""Paragraph regressions for legal prose and OCR message captures.

These fixtures describe visible lines, not the parser's internal decisions.  The
expected units keep sentences intact while retaining the original highlight map.
"""

from uuid import uuid4

import pytest

from ai_summary import _units_for_page, build_sources


def block(identifier: str, text: str, *, x: float = 50, y: float = 50,
          width: float = 460, height: float = 12,
          method: str = "NATIVE", index: int = 0) -> dict:
    return {
        "id": identifier, "blockIndex": index, "text": text,
        "xMin": x, "yMin": y, "xMax": x + width, "yMax": y + height,
        "extractionMethod": method, "confidence": 92 if method == "OCR" else None,
    }


def test_short_colon_continuation_completes_bank_prose_sentence() -> None:
    units = _units_for_page([
        block("bank-a", "Analizadas las circunstancias concurrentes, le comunicamos que no procede acceder a su solicitud de", y=100),
        block("bank-b", "devolución, con base en las siguientes consideraciones:", y=118, width=310),
    ])

    assert [(unit["unitKind"], unit["text"]) for unit in units] == [
        ("SENTENCE", "Analizadas las circunstancias concurrentes, le comunicamos que no procede acceder a su solicitud de devolución, con base en las siguientes consideraciones:"),
    ]
    assert [item["id"] for item in units[0]["blocks"]] == ["bank-a", "bank-b"]


@pytest.mark.parametrize("marker,next_marker", [
    ("1.", "2."), ("a)", "b)"), ("Primero.", "Segundo."),
    ("PRIMERO.—", "SEGUNDO.—"), ("Primero.-", "Segundo.-"),
    ("I.", "II."), ("-", "-"), ("*", "*"), ("•", "•"),
])
def test_legal_list_item_keeps_hanging_indent_continuation(marker: str, next_marker: str) -> None:
    units = _units_for_page([
        block("item-a", f"{marker} Los registros acreditan que las operaciones fueron autenticadas mediante la introducción", y=100),
        block("item-b", "correcta de las credenciales del titular.", x=76, y=118, width=260),
        block("next-item", f"{next_marker} El cliente comunicó las operaciones a la entidad.", y=136, width=370),
    ])

    assert [(unit["unitKind"], unit["text"]) for unit in units] == [
        ("SENTENCE", f"{marker} Los registros acreditan que las operaciones fueron autenticadas mediante la introducción correcta de las credenciales del titular."),
        ("SENTENCE", f"{next_marker} El cliente comunicó las operaciones a la entidad."),
    ]
    assert [item["id"] for item in units[0]["blocks"]] == ["item-a", "item-b"]


def test_detached_list_number_does_not_turn_prose_into_a_table_row() -> None:
    units = _units_for_page([
        block("number", "1.", x=40, y=100, width=10),
        block("body", "La entidad sostiene que el titular introdujo", x=80, y=100, width=400),
        block("continuation", "sus credenciales en el formulario.", x=80, y=118, width=250),
    ])

    assert [(unit["unitKind"], unit["text"]) for unit in units] == [
        ("SENTENCE", "1. La entidad sostiene que el titular introdujo sus credenciales en el formulario."),
    ]
    assert [item["id"] for item in units[0]["blocks"]] == ["number", "body", "continuation"]


def test_each_sentence_in_numbered_paragraph_has_its_original_character_spans() -> None:
    second_line = "de seguridad. La entidad respondió el 04/03/2026."
    units = _units_for_page([
        block("first", "1. La entidad sostiene que el titular introdujo sus credenciales", y=100),
        block("second", second_line, x=76, y=118, width=340),
    ])

    assert [unit["text"] for unit in units] == [
        "1. La entidad sostiene que el titular introdujo sus credenciales de seguridad.",
        "La entidad respondió el 04/03/2026.",
    ]
    assert all(unit["unitKind"] == "SENTENCE" for unit in units)
    assert [item["id"] for item in units[0]["blocks"]] == ["first", "second"]
    assert units[0]["blocks"][1]["startChar"] == 0
    assert units[0]["blocks"][1]["endChar"] == len("de seguridad.")
    assert units[1]["blocks"][0]["startChar"] == len("de seguridad. ")
    assert units[1]["blocks"][0]["endChar"] == len(second_line)


def test_ocr_bubble_joins_generous_line_spacing_and_split_domain() -> None:
    texts = [
        "Si NO reconoce este movimiento,",
        "anulelo de inmediato en:",
        "http://bancoejemplo-seguridad.",
        "verificacion-cliente.invalid/anular",
    ]
    units = _units_for_page([
        block(f"sms-{index}", text, x=82 + index % 2, y=100 + index * 21,
              width=280, height=11, method="OCR", index=index)
        for index, text in enumerate(texts)
    ])

    assert [(unit["unitKind"], unit["text"]) for unit in units] == [
        ("SENTENCE", "Si NO reconoce este movimiento, anulelo de inmediato en: http://bancoejemplo-seguridad. verificacion-cliente.invalid/anular"),
    ]
    assert [item["id"] for item in units[0]["blocks"]] == ["sms-0", "sms-1", "sms-2", "sms-3"]


def test_ocr_messages_split_at_bubble_gap_and_keep_date_and_timestamp_separate() -> None:
    units = _units_for_page([
        block("date", "23 de mayo de 2022", y=50, x=110, width=170, height=10, method="OCR"),
        block("salary-a", "Hemos abonado su nomina de", y=85, x=80, width=230, height=10, method="OCR"),
        block("salary-b", "septiembre en la cuenta *0000.", y=104, x=82, width=245, height=10, method="OCR"),
        block("timestamp", "12:51", y=138, x=270, width=40, height=10, method="OCR"),
        block("warning-a", "BANCO EJEMPLO: Hemos detectado", y=174, x=80, width=250, height=10, method="OCR"),
        block("warning-b", "operaciones poco habituales en su cuenta.", y=194, x=81, width=300, height=10, method="OCR"),
    ])

    assert [unit["text"] for unit in units] == [
        "23 de mayo de 2022",
        "Hemos abonado su nomina de septiembre en la cuenta *0000.",
        "12:51",
        "BANCO EJEMPLO: Hemos detectado operaciones poco habituales en su cuenta.",
    ]
    assert units[1]["unitKind"] == units[3]["unitKind"] == "SENTENCE"


def test_heading_is_not_joined_to_following_prose_or_previous_complete_sentence() -> None:
    units = _units_for_page([
        block("before", "El titular presentó la reclamación el 04/03/2026.", y=80),
        block("heading", "CONSIDERACIONES DE LA ENTIDAD", y=105, width=300),
        block("prose-a", "Los registros de la entidad reflejan el acceso realizado", y=129),
        block("prose-b", "con las credenciales del titular.", y=147, width=240),
    ])

    assert [unit["text"] for unit in units] == [
        "El titular presentó la reclamación el 04/03/2026.",
        "CONSIDERACIONES DE LA ENTIDAD",
        "Los registros de la entidad reflejan el acceso realizado con las credenciales del titular.",
    ]
    assert units[1]["unitKind"] == "LINE_FALLBACK"


def test_uppercase_title_is_separate_even_after_tightly_spaced_unfinished_line() -> None:
    units = _units_for_page([
        block("before", "Se incorporan los documentos que describen el incidente", y=100),
        block("heading", "CONSIDERACIONES DE LA ENTIDAD:", y=116, width=300),
    ])

    assert [unit["text"] for unit in units] == [
        "Se incorporan los documentos que describen el incidente",
        "CONSIDERACIONES DE LA ENTIDAD:",
    ]


def test_document_reference_abbreviation_does_not_split_a_sentence() -> None:
    units = _units_for_page([
        block("reference-a", "El cliente incorpora como DOC. 02 la captura del mensaje", y=100),
        block("reference-b", "recibido en su teléfono el 04/03/2026.", y=118, width=310),
    ])

    assert [unit["text"] for unit in units] == [
        "El cliente incorpora como DOC. 02 la captura del mensaje recibido en su teléfono el 04/03/2026.",
    ]
    assert units[0]["unitKind"] == "SENTENCE"


@pytest.mark.parametrize("noun", ["titular", "entidad", "seguridad"])
def test_full_word_ending_is_not_mistaken_for_an_abbreviation(noun: str) -> None:
    text = f"La fuente atribuye la afirmación a la {noun}. El cliente presentó una denuncia."
    units = _units_for_page([block("full-word", text, width=470)])

    assert [unit["text"] for unit in units] == [
        f"La fuente atribuye la afirmación a la {noun}.",
        "El cliente presentó una denuncia.",
    ]


@pytest.mark.parametrize("reference", ["D. Carlos Ficticio", "art. 4 del contrato", "DOC. 02"])
def test_real_abbreviation_is_preserved_inside_its_sentence(reference: str) -> None:
    text = f"El cliente identificó en la documentación la referencia {reference} para fundamentar su petición."
    units = _units_for_page([block("abbreviation", text, width=470)])

    assert [unit["text"] for unit in units] == [text]
    assert units[0]["unitKind"] == "SENTENCE"


def test_two_column_numbered_prose_keeps_each_column_and_its_hanging_indent() -> None:
    blocks = [
        block("left-a", "1. La entidad sostiene que el titular introdujo", x=40, y=100, width=225),
        block("left-b", "sus credenciales en el formulario de la página", x=56, y=118, width=209),
        block("left-c", "antes de solicitar la devolución de los cargos.", x=56, y=136, width=209),
        block("right-a", "2. El cliente afirma que comunicó el incidente", x=330, y=100, width=225),
        block("right-b", "a la entidad después de consultar los movimientos", x=346, y=118, width=209),
        block("right-c", "y de presentar una denuncia ante la policía.", x=346, y=136, width=209),
    ]
    units = _units_for_page(blocks)

    assert [unit["text"] for unit in units] == [
        "1. La entidad sostiene que el titular introdujo sus credenciales en el formulario de la página antes de solicitar la devolución de los cargos.",
        "2. El cliente afirma que comunicó el incidente a la entidad después de consultar los movimientos y de presentar una denuncia ante la policía.",
    ]
    assert all(unit["unitKind"] == "SENTENCE" for unit in units)
    assert [{item["id"].split("-")[0] for item in unit["blocks"]} for unit in units] == [{"left"}, {"right"}]


def test_build_sources_preserves_source_blocks_and_original_character_ranges() -> None:
    case_id = uuid4()
    original = "  La entidad informó al cliente. El cliente presentó la denuncia.  "
    source_block = block("shared", original, y=100)
    payload = {
        "case": {"id": str(case_id), "reference": "BC-SYNTHETIC-001"},
        "client": {"id": str(uuid4())},
        "documents": [{"id": "doc-test", "filename": "ficticio.pdf",
                       "pages": [{"pageNumber": 1, "blocks": [source_block]}]}],
    }

    sources = [source for source in build_sources(case_id, payload) if source.kind == "TEXT_BLOCK"]

    assert [source.text for source in sources] == [
        "La entidad informó al cliente.", "El cliente presentó la denuncia.",
    ]
    for source in sources:
        assert source.data["unitKind"] == "SENTENCE"
        mapped = source.data["sourceBlocks"]
        assert len(mapped) == 1
        assert mapped[0]["id"] == "shared"
        assert original[mapped[0]["startChar"]:mapped[0]["endChar"]] == source.text
        assert (mapped[0]["xMin"], mapped[0]["yMin"], mapped[0]["xMax"], mapped[0]["yMax"]) == (50, 100, 510, 112)
