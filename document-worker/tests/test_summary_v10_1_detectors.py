"""Typed verification false positives: no provider, database or network."""

from pathlib import Path
from uuid import uuid4

import pytest

from ai_summary import (
    CitationDraft, InputSource, ProviderResult, SectionCatalog, StatementDraft,
    _concrete_data_warnings, _policy_warnings, extract_concrete_data, verify_result,
)


CATALOG = SectionCatalog.load(Path(__file__).parents[1] / "summary-sections.json")
S5 = ("Las operaciones afectan a la cuenta ES00 0000 0000 0000 0000 0000 y a la "
      "tarjeta 4921 **** **** 7310, ambas vinculadas al contrato.")
S19 = ("A las 13:12:04 y a las 13:12:55 se completaron dos pagos de 1.003,53 euros "
       "cada uno a TECHSTORE EXAMPLE LTD (GB). Según la nota del registro, no se "
       "solicitó al titular un segundo factor adicional porque se aplicó el "
       "análisis de riesgo transaccional. En el extracto, los dos cargos hicieron "
       "bajar el saldo de 4.032,31 a 2.025,25 euros.")
S47 = ("Conviene pedirle la fecha y el medio de su contacto con el departamento "
       "de ciberseguridad de la entidad, ya que el contrato prevé comunicar las "
       "operaciones no autorizadas por el servicio telefónico de 24 horas.")


def verified_statement(text, quotes, section="facts"):
    case_id = uuid4()
    sources = tuple(InputSource(case_id, "TEXT_BLOCK", str(index), "Ficticio", quote)
                    for index, quote in enumerate(quotes))
    result = ProviderResult((StatementDraft(section, text, tuple(
        CitationDraft(source.kind, source.id, source.text) for source in sources)),),
        "mock", 0, 0)
    content, citations = verify_result(case_id, result, sources, CATALOG.sections)
    statement = next(section["statements"][0] for section in content["sections"]
                     if section["key"] == result.statements[0].section_key)
    assert all(citation["verified"] for citation in citations)
    return statement


def test_s5_iban_stops_before_prose_and_is_not_a_second_account():
    data = extract_concrete_data(S5)
    assert [(datum.kind, datum.canonical) for datum in data] == [
        ("iban", "ES0000000000000000000000")]
    statement = verified_statement(S5, ["Cuenta: ES00 0000 0000 0000 0000 0000"])
    assert not any("Dato no encontrado" in warning for warning in statement["policyWarnings"])


@pytest.mark.parametrize("iban", ["ES0000000000000000000000", "es00 0049 0000 0000 0000 0000",
                                  "GB29 NWBK 6016 1331 9268 19", "gb29 nwbk 6016 1331 9268 19"])
def test_formatted_and_compact_identifiers_do_not_absorb_conjunctions(iban):
    data = [datum for datum in extract_concrete_data(f"Cuenta {iban} y a la tarjeta.")
            if datum.kind == "iban"]
    assert len(data) == 1
    assert data[0].canonical == iban.replace(" ", "").upper()


@pytest.mark.parametrize("iban", ["GB82 WEST 1234 5698 7654 32", "DE89 3704 0044 0532 0130 00",
                                  "gb82 west 1234 5698 7654 32"])
def test_foreign_iban_does_not_absorb_four_letter_prose(iban):
    data = [datum for datum in extract_concrete_data(f"Cuenta {iban} para esta cuenta.")
            if datum.kind == "iban"]
    assert len(data) == 1
    assert data[0].canonical == iban.replace(" ", "").upper()


def test_different_iban_and_different_numeric_account_still_warn():
    assert _concrete_data_warnings("La cuenta es ES00 0000 0000 0000 0000 0001.",
                                   ["ES00 0000 0000 0000 0000 0000"])
    assert _concrete_data_warnings("La cuenta es 1234567890.", ["Cuenta 1234567891"])


def test_s19_currency_omitted_in_balance_cell_supports_exact_amount():
    quotes = ["13:12:04 pago 1.003,53 EUR. 13:12:55 pago 1.003,53 EUR.",
              "Saldo anterior: 4.032,31. Saldo posterior: 2.025,25"]
    assert _concrete_data_warnings(S19, quotes) == []
    statement = verified_statement(S19, quotes)
    assert not any("Dato no encontrado" in warning for warning in statement["policyWarnings"])


@pytest.mark.parametrize("amount", ["2.025,26 euros", "20.025,25 euros", "2.052,25 euros"])
def test_invented_amount_is_not_supported_by_nearby_balance(amount):
    assert _concrete_data_warnings(f"El saldo es {amount}.", ["Saldo: 2.025,25"])


@pytest.mark.parametrize("quote", ["2025", "12:25", "21/02/2025", "Cuenta 123456202525",
                                   "Tarjeta: 2025.25", "Referencia: 2025.25", "2025,25 %",
                                   "0,5 BTC", "04.03.2025", "Cuenta: 1234.56"])
def test_money_fallback_does_not_use_untyped_integers_or_other_identifiers(quote):
    assert _concrete_data_warnings("El importe es 2025,25 euros.", [quote])


def test_money_fallback_does_not_join_numbers_across_distinct_quotes():
    assert _concrete_data_warnings("El importe es 2.025,25 euros.", ["2.", "025,25"])


@pytest.mark.parametrize("quote", ["Peso: 2.025,25 kg", "Dimensión: 2.025,25 mm",
                                   "Código ABC: 2.025,25", "Código del producto ABC: 2.025,25",
                                   "2.025,25 kg", "2.025,25 mm", "2.025,25 MB",
                                   "2.025,25 usuarios", "Temperatura: 2.025,25 °C"])
def test_money_fallback_rejects_non_monetary_units_and_identifier_labels(quote):
    assert _concrete_data_warnings("El importe es 2.025,25 euros.", [quote])


@pytest.mark.parametrize("quote", ["2.025,25", "Saldo: 2.025,25", "Saldo posterior: 2.025,25",
                                   "Saldo de 2.025,25 a fin de mes"])
def test_money_fallback_retains_unlabelled_and_balance_cells(quote):
    assert _concrete_data_warnings("El saldo es 2.025,25 euros.", [quote]) == []


@pytest.mark.parametrize("text", [S47, "Conviene pedirle el medio de contacto.",
                                  "Conviene solicitarle información sobre el incidente.",
                                  "Conviene pedir al cliente la fecha de la reclamación."])
def test_asking_for_client_information_is_not_strategy(text):
    assert "La frase introduce una recomendación de estrategia" not in _policy_warnings(
        text, [], "client_communication")


@pytest.mark.parametrize("text", ["Conviene presentar recurso.",
                                  "Conviene pedirle la fecha y presentar recurso.",
                                  "Conviene informar al cliente que debería interponer una demanda.",
                                  "Conviene solicitar al cliente documentación para recurrir."])
def test_allowed_opening_does_not_mask_legal_strategy(text):
    assert "La frase introduce una recomendación de estrategia" in _policy_warnings(
        text, [], "client_communication")


def test_information_request_outside_client_section_is_not_a_blanket_exemption():
    assert "La frase introduce una recomendación de estrategia" in _policy_warnings(
        "Conviene pedirle la fecha del incidente.", [], "next_steps")
