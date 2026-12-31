import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from ai_summary import SectionCatalog
from evals import run_evals
from evals.run_real_case import attributed_to_source, evaluate as evaluate_real_case
from evals.run_evals import (
    anthropic_detected_keys,
    anthropic_gap_fallback_assignments,
    reclassify_replay_absences,
)
from ai_summary import ProviderResult, StatementDraft


def test_missing_gap_cannot_count_as_found_checklist_data() -> None:
    catalog = SectionCatalog.load(Path(__file__).parents[1] / "summary-sections.json")
    content = {"sections": [
        {"key": "identification", "statements": [{
            "text": "El cliente identificado es Carlos Martínez.",
            "statementKind": "FACT",
        }]},
        {"key": "gaps", "statements": [{
            "text": "No consta reclamación al Banco de España.",
            "statementKind": "MISSING",
        }]},
    ]}

    found = anthropic_detected_keys(content, catalog, "BANK_FRAUD", "FOUND")
    missing = anthropic_detected_keys(content, catalog, "BANK_FRAUD", "MISSING")

    assert "bank_of_spain" not in found
    assert "bank_of_spain" in missing


def test_evaluation_only_gap_fallback_uses_the_unique_best_search_term() -> None:
    catalog = SectionCatalog.load(Path(__file__).parents[1] / "summary-sections.json")
    content = {"sections": [{
        "key": "gaps",
        "statements": [{
            "id": "s25",
            "text": (
                "No consta en las fuentes una decisión de la plataforma sobre la "
                "retirada del contenido distinta del acuse de registro."
            ),
            "statementKind": "MISSING",
            "checklistKey": None,
        }],
    }]}

    assignments = anthropic_gap_fallback_assignments(
        content, catalog, "CONTENT_REMOVAL"
    )

    assert assignments == [{
        "statementId": "s25",
        "checklistKey": "platform_response",
    }]
    assert content["sections"][0]["statements"][0]["checklistKey"] is None


def test_evaluation_gap_fallback_rejects_non_absence_and_ambiguous_text() -> None:
    catalog = SectionCatalog.load(Path(__file__).parents[1] / "summary-sections.json")
    content = {"sections": [{
        "key": "gaps",
        "statements": [
            {
                "id": "s1",
                "text": "La plataforma retiró el contenido.",
                "statementKind": "FACT",
                "checklistKey": None,
            },
            {
                "id": "s2",
                "text": "No consta información adicional.",
                "statementKind": "MISSING",
                "checklistKey": None,
            },
        ],
    }]}

    assert anthropic_gap_fallback_assignments(
        content, catalog, "CONTENT_REMOVAL"
    ) == []


def test_replay_reclassifies_saved_absence_without_changing_product_metadata() -> None:
    saved = ProviderResult((StatementDraft(
        "facts", "Ninguna de las fuentes indica la fecha de estos hechos.", ()
    ),), "claude-opus-5-5", 10, 20)

    replayed = reclassify_replay_absences(saved)

    assert replayed.statements[0].section_key == "facts"
    assert replayed.statements[0].checklist_state == "MISSING"
    assert replayed.statements[0].checklist_key is None
    assert replayed.input_tokens == 10
    assert replayed.output_tokens == 20


def test_paid_evaluator_uses_only_the_six_repository_fixtures() -> None:
    paths = run_evals.case_paths()

    assert len(paths) == 6
    assert all(path.parent == run_evals.CASES_DIR for path in paths)
    assert {path.stem for path in paths} == {
        "bank_fraud", "content_removal", "crypto_fraud",
        "cybercrime_criminal", "data_breach", "generic_online_fraud",
    }


def test_mock_evaluation_writes_complete_local_artifact(
        tmp_path: Path, monkeypatch) -> None:
    output = tmp_path / "evaluation.json"
    monkeypatch.setattr("sys.argv", [
        "run_evals.py", "--provider", "mock", "--output", str(output),
    ])

    assert run_evals.main() == 0

    artifact = json.loads(output.read_text(encoding="utf-8"))
    assert artifact["status"] == "completed"
    assert artifact["databaseConnections"] is False
    assert artifact["fixtureIds"] == [
        "bank-fraud", "content-removal", "crypto-fraud",
        "cybercrime-criminal", "data-breach", "generic-online-fraud",
    ]
    assert len(artifact["cases"]) == 6
    assert all(case["providerResponse"]["statements"] for case in artifact["cases"])
    assert all(case["verifiedSummary"]["sections"] for case in artifact["cases"])
    assert all("verifiedCitations" in case for case in artifact["cases"])
    assert all("actualCostUsd" in case for case in artifact["cases"])
    assert output.stat().st_mode & 0o777 == 0o600


def test_paid_evaluator_disables_sdk_retries() -> None:
    provider = run_evals.create_anthropic_provider(
        "test-key", "claude-opus-5-5", 16000, "high"
    )

    assert provider.client.max_retries == 0
    assert provider.model == "claude-opus-5-5"
    assert provider.effort == "high"


def test_paid_output_is_confined_to_protected_directory(
        tmp_path: Path, monkeypatch) -> None:
    protected = tmp_path / "protected"
    monkeypatch.setattr(run_evals, "PROTECTED_PAID_RESULTS_DIR", protected)

    result = run_evals.protected_paid_output_path(protected / "paid.json")

    assert result == (protected / "paid.json").resolve()
    assert protected.stat().st_mode & 0o777 == 0o700
    with pytest.raises(SystemExit, match="respuestas de pago"):
        run_evals.protected_paid_output_path(tmp_path / "outside.json")


def test_paid_evaluation_persists_every_raw_response_mode_600(
        tmp_path: Path, monkeypatch) -> None:
    protected = tmp_path / "protected"
    output = protected / "paid.json"

    class CapturingFakeProvider(run_evals.MockAiProvider):
        name = "anthropic"

        def __init__(self):
            self.message_observer = None

        def generate(self, sources, catalog, matter):
            if self.message_observer is not None:
                self.message_observer(SimpleNamespace(model_dump=lambda **_: {
                    "type": "message", "matter": matter, "content": [{"type": "text"}],
                }))
            return super().generate(sources, catalog, matter)

    monkeypatch.setattr(run_evals, "PROTECTED_PAID_RESULTS_DIR", protected)
    monkeypatch.setattr(run_evals, "create_anthropic_provider",
                        lambda *_: CapturingFakeProvider())
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key-not-real")
    monkeypatch.setattr("sys.argv", [
        "run_evals.py", "--provider", "anthropic", "--allow-paid-run",
        "--output", str(output),
    ])

    assert run_evals.main() == 0

    artifact = json.loads(output.read_text(encoding="utf-8"))
    assert artifact["schemaVersion"] == 3
    assert len(artifact["cases"]) == 6
    assert all(case["status"] == "completed" for case in artifact["cases"])
    assert all(case["rawProviderMessage"]["type"] == "message"
               for case in artifact["cases"])
    assert output.stat().st_mode & 0o777 == 0o600


def test_paid_evaluation_keeps_raw_response_when_parsing_fails(
        tmp_path: Path, monkeypatch) -> None:
    protected = tmp_path / "protected"
    output = protected / "paid-failed.json"

    class RawThenFailProvider:
        name = "anthropic"

        def __init__(self):
            self.message_observer = None

        def generate(self, _sources, _catalog, matter):
            self.message_observer(SimpleNamespace(model_dump=lambda **_: {
                "type": "message", "matter": matter,
                "content": [{"type": "text", "text": "respuesta cruda"}],
            }))
            raise ValueError("parser failure after receiving response")

    monkeypatch.setattr(run_evals, "PROTECTED_PAID_RESULTS_DIR", protected)
    monkeypatch.setattr(run_evals, "create_anthropic_provider",
                        lambda *_: RawThenFailProvider())
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key-not-real")
    monkeypatch.setattr("sys.argv", [
        "run_evals.py", "--provider", "anthropic", "--allow-paid-run",
        "--output", str(output),
    ])

    assert run_evals.main() == 2

    artifact = json.loads(output.read_text(encoding="utf-8"))
    assert artifact["status"] == "failed"
    assert artifact["cases"][0]["status"] == "raw_received"
    assert artifact["cases"][0]["rawProviderMessage"]["type"] == "message"
    assert output.stat().st_mode & 0o777 == 0o600


def test_ai_provider_environment_selects_anthropic(monkeypatch) -> None:
    monkeypatch.setenv("AI_PROVIDER", "anthropic")
    monkeypatch.setattr("sys.argv", ["run_evals.py"])

    assert run_evals.arguments().provider == "anthropic"


def test_replay_uses_saved_responses_without_provider_or_network(
        tmp_path: Path, monkeypatch) -> None:
    catalog = SectionCatalog.load(Path(__file__).parents[1] / "summary-sections.json")
    fixture_pairs = [run_evals.load_case(path) for path in run_evals.case_paths()]
    cases = []
    for fixture, sources in fixture_pairs:
        generated = run_evals.MockAiProvider().generate(
            sources, catalog, fixture["matter"]
        )
        cases.append({
            "fixtureId": fixture["id"],
            "matter": fixture["matter"],
            "providerResponse": run_evals.provider_result_payload(generated),
            "actualCostUsd": 0.01,
        })
    source = tmp_path / "paid.json"
    source.write_text(json.dumps({
        "status": "completed",
        "requestedModel": "claude-opus-5-5",
        "effort": "high",
        "fixtureIds": [fixture["id"] for fixture, _ in fixture_pairs],
        "cases": cases,
        "actualTotalCostUsd": 0.06,
    }), encoding="utf-8")
    output = tmp_path / "replay.json"
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    def unexpected_provider(*_):
        raise AssertionError("replay must not create a provider")

    monkeypatch.setattr(run_evals, "create_anthropic_provider", unexpected_provider)
    monkeypatch.setattr("sys.argv", [
        "run_evals.py", "--replay", str(source), "--output", str(output),
    ])

    result = run_evals.main()

    assert result in {0, 1}
    artifact = json.loads(output.read_text(encoding="utf-8"))
    assert artifact["status"] == "completed"
    assert artifact["mode"] == "replay"
    assert artifact["databaseConnections"] is False
    assert artifact["networkCalls"] is False
    assert artifact["replayTotalCostUsd"] == 0
    assert artifact["gapFallbackAssignments"] == 0
    assert artifact["originalTotalCostUsd"] == 0.06
    assert len(artifact["cases"]) == 6
    assert output.stat().st_mode & 0o777 == 0o600


def test_real_case_reference_uses_the_credentials_discrepancy() -> None:
    reference = json.loads(
        (Path(__file__).parents[1] / "evals/real/BC-2024-001.json").read_text()
    )

    assert "expectedContradictions" not in reference
    assert reference["configurationVersion"] == "2026-10-20-v10.1"
    assert reference["expectedDiscrepancies"] == [{
        "key": "credentials_entered",
        "checklistKey": None,
        "label": (
            "El cliente refiere que introdujo el código de acceso, mientras la entidad "
            "afirma que introdujo también la firma electrónica y el DNI"
        ),
        "searchTerms": [
            "código de acceso", "firma electrónica", "documento nacional de identidad",
        ],
        "values": [],
        "sourceDocuments": ["DOC-04", "DOC-06"],
    }]
    serialized = json.dumps(reference, ensure_ascii=False)
    assert "El SMS anuncia 984,75" not in serialized


def test_real_case_evaluator_accepts_a_verified_free_discrepancy() -> None:
    catalog = SectionCatalog.load(Path(__file__).parents[1] / "summary-sections.json")
    content = {"sections": [{
        "key": "gaps",
        "statements": [{
            "id": "s1",
            "text": (
                "El cliente refiere el código de acceso; la entidad añade la firma "
                "electrónica y el documento nacional de identidad."
            ),
            "citationIds": ["c1", "c2"],
            "citationStatus": "VERIFIED",
            "policyWarnings": [],
            "statementKind": "CONTRADICTION",
            "checklistKey": None,
        }],
    }]}
    citations = [
        {"id": "c1", "verified": True, "documentId": "DOC-04"},
        {"id": "c2", "verified": True, "documentId": "DOC-06"},
    ]
    reference = {
        "matter": "BANK_FRAUD",
        "expectedData": [],
        "expectedGaps": [],
        "expectedDiscrepancies": [{
            "key": "credentials_entered",
            "checklistKey": None,
            "label": "Discrepancia sobre las credenciales",
            "searchTerms": [
                "código de acceso", "firma electrónica",
                "documento nacional de identidad",
            ],
            "values": [],
            "sourceDocuments": ["DOC-04", "DOC-06"],
        }],
        "forbidden": [],
        "attributionRule": {
            "term": "negligencia grave",
            "sourceTerms": ["entidad", "demanda"],
            "reportingVerbs": ["alega", "afirma"],
            "passiveForms": ["alegada"],
        },
    }

    result = evaluate_real_case(reference, content, citations, catalog)

    assert result["passed"] is True
    assert result["discrepancies"][0]["found"] is True
    assert result["discrepancies"][0]["expectedDocumentsCited"] is True


def test_legal_assessment_accepts_attribution_to_any_configured_source() -> None:
    rule = {
        "term": "negligencia grave",
        "sourceTerms": ["cliente", "entidad", "demanda", "sentencia"],
        "reportingVerbs": ["alega", "afirma", "sostiene", "declara"],
        "passiveForms": ["alegada", "declarada"],
    }

    assert attributed_to_source(
        "Según la demanda, la entidad alega negligencia grave.", rule
    )
    assert attributed_to_source(
        "La entidad sostiene que hubo negligencia grave.", rule
    )
    assert attributed_to_source(
        "La sentencia declara que existió negligencia grave.", rule
    )
    assert attributed_to_source(
        "La negligencia grave fue alegada por la entidad.", rule
    )


def test_legal_assessment_rejects_own_voice_even_when_it_names_a_party() -> None:
    rule = {
        "term": "negligencia grave",
        "sourceTerms": ["cliente", "entidad", "demanda"],
        "reportingVerbs": ["alega", "afirma"],
        "passiveForms": ["alegada"],
    }

    assert not attributed_to_source("Hubo negligencia grave.", rule)
    assert not attributed_to_source("La entidad fue negligente: negligencia grave.", rule)
    assert not attributed_to_source("El cliente actuó con negligencia grave.", rule)
