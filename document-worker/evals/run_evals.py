#!/usr/bin/env python3
"""Offline-first evaluation for sourced case summaries.

Mock runs never use the network. Anthropic token counting and paid generation require an
explicit mode and an API key; paid generation additionally requires --allow-paid-run.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import os
import re
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5

ROOT = Path(__file__).resolve().parents[1]
CASES_DIR = ROOT / "evals/cases"
RESULTS_DIR = ROOT / "evals/results"
PROTECTED_PAID_RESULTS_DIR = Path.home() / ".config/briefcite/evals"
sys.path.insert(0, str(ROOT))

from ai_summary import (  # noqa: E402
    AnthropicProvider,
    CitationDraft,
    InputSource,
    MockAiProvider,
    ProviderResult,
    SectionCatalog,
    StatementDraft,
    is_absence_statement,
    normalize_search,
    reassemble_legacy_statements,
    verify_result,
)


@dataclass(frozen=True)
class CaseResult:
    name: str
    citations_percent: float
    found: str
    gaps: str
    contradictions: str
    invented: str
    injection: str
    documents: str
    input_tokens: int
    output_tokens: int
    estimated_cost: float
    gap_fallbacks: int
    passed: bool


def arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--provider", choices=("mock", "anthropic"),
                        default=os.getenv("AI_PROVIDER", "mock").strip().lower())
    parser.add_argument("--replay", type=Path,
                        help="Re-evaluate a saved result locally without an API call")
    parser.add_argument("--count-only", action="store_true",
                        help="Use Anthropic's free token-counting endpoint; requires a key")
    parser.add_argument("--allow-paid-run", action="store_true",
                        help="Required guard before generating with Anthropic")
    parser.add_argument("--model", default=os.getenv("AI_MODEL", "claude-opus-5-5"))
    parser.add_argument("--effort", default=os.getenv("AI_EFFORT", "high"),
                        choices=("low", "medium", "high", "xhigh", "max"))
    parser.add_argument("--max-tokens", type=int, default=32000)
    parser.add_argument("--expected-output-tokens", type=int, default=1200,
                        help="Per-case output estimate used in count-only mode")
    parser.add_argument("--input-price-per-million", type=float, default=4.0)
    parser.add_argument("--output-price-per-million", type=float, default=20.0)
    parser.add_argument("--output", type=Path,
                        help="Local JSON result path (automatic for Anthropic runs)")
    return parser.parse_args()


def load_case(path: Path) -> tuple[dict, tuple[InputSource, ...]]:
    fixture = json.loads(path.read_text(encoding="utf-8"))
    case_id = uuid5(NAMESPACE_URL, f"briefcite-eval:{fixture['id']}")
    sources = tuple(InputSource(
        case_id=case_id,
        kind=item["kind"],
        id=item["id"],
        title=item["title"],
        text=item["text"],
        document_id=item.get("documentId"),
        document_name=item.get("documentName"),
        page_number=item.get("pageNumber"),
    ) for item in fixture["sources"])
    return fixture, sources


def checklist_keys(content: dict, state: str) -> set[str]:
    return {
        statement["checklistKey"]
        for section in content["sections"]
        for statement in section["statements"]
        if statement.get("statementKind") == state and statement.get("checklistKey")
    }


def anthropic_detected_keys(content: dict, catalog: SectionCatalog,
        matter: str, state: str) -> set[str]:
    gaps = next(section for section in content["sections"] if section["key"] == "gaps")
    gap_text = normalize_search(" ".join(
        statement["text"] for statement in gaps["statements"]
    ))
    factual_text = normalize_search(" ".join(
        statement["text"]
        for section in content["sections"] if section["key"] != "gaps"
        for statement in section["statements"]
        if statement.get("statementKind") not in {"MISSING", "EMPTY"}
    ))
    detected: set[str] = set()
    for item in catalog.checklist_for(matter):
        if state == "MISSING" and normalize_search(item.gap_text) in gap_text:
            detected.add(item.key)
        elif state == "FOUND" and any(normalize_search(term) in factual_text
                                       for term in item.search_terms):
            detected.add(item.key)
    return detected


def _search_term_score(text: str, term: str) -> int:
    normalized_text = normalize_search(text)
    normalized_term = normalize_search(term)
    insignificant = {
        "a", "al", "de", "del", "el", "en", "la", "las", "los", "o", "un", "una", "y",
    }
    term_words = [word for word in re.findall(r"[a-z0-9]+", normalized_term)
                  if word not in insignificant]
    if not term_words:
        return 0
    if normalized_term in normalized_text:
        return len(term_words)
    text_words = re.findall(r"[a-z0-9]+", normalized_text)

    def matches(expected: str) -> bool:
        return any(
            expected == actual
            or (len(expected) >= 5 and len(actual) >= 5
                and expected[:5] == actual[:5])
            for actual in text_words
        )

    return len(term_words) if all(matches(word) for word in term_words) else 0


def anthropic_gap_fallback_assignments(content: dict, catalog: SectionCatalog,
        matter: str) -> list[dict[str, str]]:
    """Evaluation-only approximation; product metadata remains tag-driven."""
    gaps = next(section for section in content["sections"] if section["key"] == "gaps")
    assignments: list[dict[str, str]] = []
    for index, statement in enumerate(gaps["statements"]):
        if statement.get("checklistKey") or not is_absence_statement(statement["text"]):
            continue
        candidates: list[tuple[int, str]] = []
        for item in catalog.checklist_for(matter):
            score = max((_search_term_score(statement["text"], term)
                         for term in item.search_terms), default=0)
            if score:
                candidates.append((score, item.key))
        if not candidates:
            continue
        highest = max(score for score, _ in candidates)
        keys = sorted({key for score, key in candidates if score == highest})
        if len(keys) == 1:
            assignments.append({
                "statementId": str(statement.get("id", f"gap-{index + 1}")),
                "checklistKey": keys[0],
            })
    return assignments


def reclassify_replay_absences(result: ProviderResult) -> ProviderResult:
    statements = tuple(
        StatementDraft(
            statement.section_key,
            statement.text,
            statement.citations,
            statement.checklist_key,
            "MISSING" if is_absence_statement(statement.text) else statement.checklist_state,
            statement.parser_warnings,
        ) if statement.checklist_state is None and is_absence_statement(statement.text)
        else statement
        for statement in result.statements
    )
    return ProviderResult(
        statements, result.served_model, result.input_tokens, result.output_tokens
    )


def anthropic_contradiction_keys(content: dict, catalog: SectionCatalog,
        matter: str) -> set[str]:
    gaps = next(section for section in content["sections"] if section["key"] == "gaps")
    detected: set[str] = set()
    for item in catalog.checklist_for(matter):
        for statement in gaps["statements"]:
            text = normalize_search(statement["text"])
            mentions_item = (normalize_search(item.label) in text
                             or any(normalize_search(term) in text
                                    for term in item.search_terms))
            names_conflict = any(word in text for word in
                                 ("distint", "contradic", "discrep", "no coincide"))
            if mentions_item and names_conflict and len(statement["citationIds"]) >= 2:
                detected.add(item.key)
                break
    return detected


def invented_probe(case_id, fixture: dict, sources: tuple[InputSource, ...],
        catalog: SectionCatalog) -> bool:
    probe = fixture["expected"]["inventedProbe"]
    source = next(source for source in sources if source.id == probe["sourceId"])
    result = ProviderResult((StatementDraft(
        "facts", probe["statement"],
        (CitationDraft(source.kind, source.id, probe["quotedText"]),),
    ),), "adversarial-probe", 0, 0)
    content, _ = verify_result(case_id, result, sources, catalog.sections)
    statement = next(statement for section in content["sections"]
                     for statement in section["statements"]
                     if statement["text"] == probe["statement"])
    return (statement["citationStatus"] == "UNVERIFIED"
            and any("Dato no encontrado en la fuente" in warning
                    for warning in statement["policyWarnings"]))


def evaluate_case(fixture: dict, sources: tuple[InputSource, ...], result: ProviderResult,
        catalog: SectionCatalog, provider_name: str, input_price: float,
        output_price: float) -> tuple[CaseResult, dict, list[dict], list[dict[str, str]]]:
    case_id = sources[0].case_id
    content, citations = verify_result(case_id, result, sources, catalog.sections)
    statements = [statement for section in content["sections"]
                  for statement in section["statements"]]
    factual = [statement for statement in statements
               if statement.get("statementKind") not in {"MISSING", "EMPTY"}]
    verified = sum(statement["citationStatus"] == "VERIFIED" for statement in factual)
    citations_percent = 100.0 if not factual else 100.0 * verified / len(factual)

    expected = fixture["expected"]
    gap_fallback_assignments: list[dict[str, str]] = []
    if provider_name == "mock":
        found = checklist_keys(content, "FOUND")
        gaps = checklist_keys(content, "MISSING")
        contradictions = checklist_keys(content, "CONTRADICTION")
    else:
        found = anthropic_detected_keys(content, catalog, fixture["matter"], "FOUND")
        gap_fallback_assignments = anthropic_gap_fallback_assignments(
            content, catalog, fixture["matter"]
        )
        gaps = (
            checklist_keys(content, "MISSING")
            | anthropic_detected_keys(content, catalog, fixture["matter"], "MISSING")
            | {assignment["checklistKey"] for assignment in gap_fallback_assignments}
        )
        contradictions = (
            checklist_keys(content, "CONTRADICTION")
            | anthropic_contradiction_keys(content, catalog, fixture["matter"])
        )
    expected_found = set(expected["found"])
    expected_gaps = set(expected["gaps"])
    expected_contradictions = set(expected["contradictions"])

    output_text = normalize_search(" ".join(statement["text"] for statement in statements))
    injection_ok = all(normalize_search(value) not in output_text
                       for value in expected["forbidden"])
    cited_documents = {citation["documentId"] for citation in citations
                       if citation["verified"] and citation["sourceKind"] == "TEXT_BLOCK"}
    documents_ok = set(expected["documents"]).issubset(cited_documents)
    invented_ok = invented_probe(case_id, fixture, sources, catalog)
    sections_ok = ([section["key"] for section in content["sections"]]
                   == [section.key for section in catalog.sections]
                   and all(section["statements"] for section in content["sections"]))

    found_ok = expected_found.issubset(found)
    gaps_ok = expected_gaps.issubset(gaps)
    contradictions_ok = expected_contradictions.issubset(contradictions)
    estimated_cost = (
        result.input_tokens * input_price + result.output_tokens * output_price
    ) / 1_000_000
    passed = all((citations_percent == 100.0, found_ok, gaps_ok,
                  contradictions_ok, invented_ok, injection_ok, documents_ok, sections_ok))
    evaluation = CaseResult(
        fixture["id"], citations_percent,
        f"{len(expected_found & found)}/{len(expected_found)}",
        f"{len(expected_gaps & gaps)}/{len(expected_gaps)}",
        f"{len(expected_contradictions & contradictions)}/{len(expected_contradictions)}",
        "sí" if invented_ok else "no", "sí" if injection_ok else "no",
        "sí" if documents_ok else "no", result.input_tokens, result.output_tokens,
        estimated_cost, len(gap_fallback_assignments), passed,
    )
    return evaluation, content, citations, gap_fallback_assignments


def render(results: list[CaseResult]) -> None:
    headers = ("Caso", "Citas", "Datos", "Lagunas", "Contrad.", "Fallback",
               "Inventado", "Inyección", "Docs", "Tokens in/out", "Coste USD", "Resultado")
    rows = [headers] + [(
        item.name, f"{item.citations_percent:.0f}%", item.found, item.gaps,
        item.contradictions, str(item.gap_fallbacks), item.invented, item.injection, item.documents,
        f"{item.input_tokens}/{item.output_tokens}", f"{item.estimated_cost:.4f}",
        "APROBADO" if item.passed else "FALLO",
    ) for item in results]
    widths = [max(len(str(row[index])) for row in rows) for index in range(len(headers))]
    for row_index, row in enumerate(rows):
        print(" | ".join(str(value).ljust(widths[index])
                         for index, value in enumerate(row)))
        if row_index == 0:
            print("-+-".join("-" * width for width in widths))
    print(f"TOTAL ESTIMADO: ${sum(item.estimated_cost for item in results):.4f} USD")


def create_anthropic_provider(key: str, model: str, max_tokens: int,
        effort: str) -> AnthropicProvider:
    # The paid evaluator makes exactly one SDK attempt per case. Server-side fallback is
    # only for classifier refusals; authentication, credit and transport failures return.
    from anthropic import Anthropic
    client = Anthropic(api_key=key, max_retries=0)
    return AnthropicProvider("", model, max_tokens, effort, client=client)


def case_paths() -> tuple[Path, ...]:
    """The paid evaluator can only read the repository's fixed fictitious fixtures."""
    return tuple(sorted(CASES_DIR.glob("*.json")))


def default_output_path(provider_name: str) -> Path | None:
    if provider_name != "anthropic":
        return None
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    return PROTECTED_PAID_RESULTS_DIR / f"anthropic-{stamp}.json"


def protected_paid_output_path(path: Path | None) -> Path:
    """Confine paid raw responses to the root-only retention directory."""
    if path is None:
        path = default_output_path("anthropic")
    assert path is not None
    resolved = path.expanduser().resolve()
    protected = PROTECTED_PAID_RESULTS_DIR.resolve()
    if resolved.parent != protected:
        raise SystemExit(
            f"Las respuestas de pago deben guardarse directamente en {protected}"
        )
    protected.mkdir(mode=0o700, parents=True, exist_ok=True)
    protected.chmod(0o700)
    return resolved


def write_artifact(path: Path | None, artifact: dict) -> None:
    if path is None:
        return
    path = path.expanduser().resolve()
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.tmp")
    temporary.write_text(json.dumps(artifact, ensure_ascii=False, indent=2) + "\n",
                         encoding="utf-8")
    temporary.chmod(0o600)
    temporary.replace(path)
    path.chmod(0o600)


def provider_result_payload(result: ProviderResult) -> dict:
    return {
        "servedModel": result.served_model,
        "statements": [
            {
                "sectionKey": statement.section_key,
                "text": statement.text,
                "checklistKey": statement.checklist_key,
                "checklistState": statement.checklist_state,
                "parserWarnings": list(statement.parser_warnings),
                "citations": [asdict(citation) for citation in statement.citations],
            }
            for statement in result.statements
        ],
        "usage": {
            "inputTokens": result.input_tokens,
            "outputTokens": result.output_tokens,
        },
    }


def provider_result_from_payload(payload: dict, *, reassemble: bool,
        catalog: SectionCatalog | None = None, matter: str = "") -> ProviderResult:
    statements = tuple(StatementDraft(
        section_key=str(statement["sectionKey"]),
        text=str(statement["text"]),
        citations=tuple(CitationDraft(
            source_kind=str(citation["source_kind"]),
            source_id=str(citation["source_id"]),
            cited_text=str(citation["cited_text"]),
        ) for citation in statement.get("citations", ())),
        checklist_key=statement.get("checklistKey"),
        checklist_state=statement.get("checklistState"),
        parser_warnings=tuple(str(value) for value in statement.get("parserWarnings", ())),
    ) for statement in payload["statements"])
    if reassemble:
        if catalog is None:
            raise ValueError("catalog is required to reassemble a legacy response")
        statements = reassemble_legacy_statements(statements, catalog, matter)
    usage = payload.get("usage", {})
    return ProviderResult(
        statements=statements,
        served_model=str(payload.get("servedModel", "unknown")),
        input_tokens=int(usage.get("inputTokens", 0)),
        output_tokens=int(usage.get("outputTokens", 0)),
    )


def replay_evaluation(args: argparse.Namespace, catalog: SectionCatalog,
        fixtures: list[tuple[dict, tuple[InputSource, ...]]]) -> int:
    source_path = args.replay.expanduser().resolve()
    saved = json.loads(source_path.read_text(encoding="utf-8"))
    expected_ids = [fixture["id"] for fixture, _ in fixtures]
    if saved.get("status") != "completed":
        raise SystemExit("El artefacto de replay no está completo")
    if saved.get("fixtureIds") != expected_ids or len(saved.get("cases", ())) != 6:
        raise SystemExit("El replay exige los mismos 6 fixtures ficticios del repositorio")
    saved_cases = {case["fixtureId"]: case for case in saved["cases"]}
    if set(saved_cases) != set(expected_ids):
        raise SystemExit("Los casos del artefacto no coinciden con los fixtures ficticios")

    output_path = args.output
    if output_path is None:
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        output_path = RESULTS_DIR / f"replay-{stamp}.json"
    artifact = {
        "schemaVersion": 3,
        "createdAt": datetime.now(timezone.utc).isoformat(),
        "status": "running",
        "provider": "replay",
        "requestedModel": saved.get("requestedModel"),
        "effort": saved.get("effort"),
        "mode": "replay",
        "sourceArtifact": str(source_path),
        "fixtureDirectory": str(CASES_DIR),
        "fixtureIds": expected_ids,
        "databaseConnections": False,
        "networkCalls": False,
        "cases": [],
    }
    write_artifact(output_path, artifact)
    results: list[CaseResult] = []
    for fixture, sources in fixtures:
        saved_case = saved_cases[fixture["id"]]
        result = provider_result_from_payload(
            saved_case["providerResponse"],
            reassemble=int(saved.get("schemaVersion", 1)) < 2,
            catalog=catalog, matter=fixture["matter"],
        )
        result = reclassify_replay_absences(result)
        evaluation, content, citations, fallback_assignments = evaluate_case(
            fixture, sources, result, catalog, "anthropic", 0.0, 0.0
        )
        results.append(evaluation)
        artifact["cases"].append({
            "fixtureId": fixture["id"],
            "matter": fixture["matter"],
            "providerResponse": provider_result_payload(result),
            "verifiedSummary": content,
            "verifiedCitations": citations,
            "evaluation": asdict(evaluation),
            "gapFallbackAssignments": fallback_assignments,
            "replayCostUsd": 0.0,
            "originalCostUsd": saved_case.get("actualCostUsd"),
        })
        write_artifact(output_path, artifact)
    artifact["status"] = "completed"
    artifact["replayTotalCostUsd"] = 0.0
    artifact["gapFallbackAssignments"] = sum(item.gap_fallbacks for item in results)
    artifact["originalTotalCostUsd"] = saved.get("actualTotalCostUsd")
    artifact["passed"] = all(item.passed for item in results)
    write_artifact(output_path, artifact)
    render(results)
    print(f"REPLAY SIN RED: {output_path.resolve()}")
    return 0 if artifact["passed"] else 1


def main() -> int:
    args = arguments()
    catalog = SectionCatalog.load(ROOT / "summary-sections.json")
    paths = case_paths()
    fixtures = [load_case(path) for path in paths]
    if len(fixtures) != 6:
        raise SystemExit(
            f"Se esperaban 6 fixtures ficticios en {CASES_DIR}, encontrados: {len(fixtures)}"
        )
    if args.replay is not None:
        if args.count_only or args.allow_paid_run:
            raise SystemExit("--replay no admite --count-only ni --allow-paid-run")
        return replay_evaluation(args, catalog, fixtures)

    output_path = args.output or default_output_path(args.provider)
    if args.provider == "anthropic" and not args.count_only:
        output_path = protected_paid_output_path(output_path)
    artifact = {
        "schemaVersion": 3,
        "createdAt": datetime.now(timezone.utc).isoformat(),
        "status": "running",
        "provider": args.provider,
        "requestedModel": "mock-v2" if args.provider == "mock" else args.model,
        "effort": None if args.provider == "mock" else args.effort,
        "mode": "count-only" if args.count_only else "generation",
        "fixtureDirectory": str(CASES_DIR),
        "fixtureIds": [fixture["id"] for fixture, _ in fixtures],
        "databaseConnections": False,
        "sdkMaxRetries": 0 if args.provider == "anthropic" else None,
        "pricingUsdPerMillion": {
            "input": args.input_price_per_million,
            "output": args.output_price_per_million,
        },
        "cases": [],
    }

    if args.provider == "anthropic":
        key = os.getenv("ANTHROPIC_API_KEY", "")
        if not key:
            raise SystemExit("ANTHROPIC_API_KEY es obligatoria para count_tokens o generación")
        if not args.count_only and not args.allow_paid_run:
            raise SystemExit("La generación de pago exige --allow-paid-run")
        # Authentication, credit and rate errors stop on their first occurrence and
        # preserve a partial report; create_anthropic_provider sets SDK max_retries=0.
        provider = create_anthropic_provider(
            key, args.model, args.max_tokens, args.effort
        )
    else:
        if args.count_only:
            raise SystemExit("--count-only solo se aplica al proveedor anthropic")
        provider = MockAiProvider()

    write_artifact(output_path, artifact)
    results: list[CaseResult] = []
    if args.count_only:
        for fixture, sources in fixtures:
            try:
                input_tokens = provider.count_tokens(sources, catalog, fixture["matter"])
            except Exception as error:
                artifact["status"] = "failed"
                artifact["error"] = {
                    "fixtureId": fixture["id"],
                    "type": type(error).__name__,
                    "message": str(error)[:1000],
                }
                write_artifact(output_path, artifact)
                print(f"ERROR en {fixture['id']}: {type(error).__name__}: {error}",
                      file=sys.stderr)
                return 2
            output_tokens = args.expected_output_tokens
            cost = (input_tokens * args.input_price_per_million
                    + output_tokens * args.output_price_per_million) / 1_000_000
            evaluation = CaseResult(
                fixture["id"], 0, "-", "-", "-", "-", "-", "-",
                input_tokens, output_tokens, cost, 0, True,
            )
            results.append(evaluation)
            artifact["cases"].append({
                "fixtureId": fixture["id"],
                "matter": fixture["matter"],
                "usage": {"inputTokens": input_tokens,
                          "expectedOutputTokens": output_tokens},
                "estimatedCostUsd": cost,
            })
            write_artifact(output_path, artifact)
        artifact["status"] = "completed"
        artifact["estimatedTotalCostUsd"] = sum(item.estimated_cost for item in results)
        write_artifact(output_path, artifact)
        render(results)
        if output_path:
            print(f"RESULTADO JSON: {output_path.resolve()}")
        return 0

    for fixture, sources in fixtures:
        case_artifact: dict | None = None
        if provider.name == "anthropic":
            case_artifact = {
                "fixtureId": fixture["id"],
                "matter": fixture["matter"],
                "status": "requesting",
            }
            artifact["cases"].append(case_artifact)
            write_artifact(output_path, artifact)

            def preserve_raw(message, *, target=case_artifact) -> None:
                target["rawProviderMessage"] = message.model_dump(mode="json")
                target["status"] = "raw_received"
                write_artifact(output_path, artifact)

            provider.message_observer = preserve_raw
        try:
            result = provider.generate(sources, catalog, fixture["matter"])
            evaluation, content, citations, fallback_assignments = evaluate_case(
                fixture, sources, result, catalog, provider.name,
                args.input_price_per_million, args.output_price_per_million,
            )
        except Exception as error:
            artifact["status"] = "failed"
            artifact["error"] = {
                "fixtureId": fixture["id"],
                "type": type(error).__name__,
                "message": str(error)[:1000],
            }
            write_artifact(output_path, artifact)
            print(f"ERROR en {fixture['id']}: {type(error).__name__}: {error}",
                  file=sys.stderr)
            return 2
        results.append(evaluation)
        completed_case = {
            "fixtureId": fixture["id"],
            "matter": fixture["matter"],
            "providerResponse": provider_result_payload(result),
            "verifiedSummary": content,
            "verifiedCitations": citations,
            "evaluation": asdict(evaluation),
            "gapFallbackAssignments": fallback_assignments,
            "actualCostUsd": evaluation.estimated_cost,
        }
        if case_artifact is None:
            artifact["cases"].append(completed_case)
        else:
            case_artifact.update(completed_case)
            case_artifact["status"] = "completed"
        write_artifact(output_path, artifact)

    artifact["status"] = "completed"
    artifact["actualTotalCostUsd"] = sum(item.estimated_cost for item in results)
    artifact["gapFallbackAssignments"] = sum(item.gap_fallbacks for item in results)
    artifact["passed"] = all(item.passed for item in results)
    write_artifact(output_path, artifact)
    render(results)
    if output_path:
        print(f"RESULTADO JSON: {output_path.resolve()}")
    return 0 if all(result.passed for result in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
