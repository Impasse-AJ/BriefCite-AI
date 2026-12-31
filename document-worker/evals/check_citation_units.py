"""Offline golden audit of citation boundaries in the reconstructed BC-2024-001 PDFs."""

from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path
import sys
from uuid import UUID

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ai_summary import InputSource, build_sources, normalize_text  # noqa: E402
from evals.run_real_case import atomic_json, extract_payload  # noqa: E402

DEFAULT_GOLD = ROOT / "evals/real/BC-2024-001-citation-gold.json"
DEFAULT_REFERENCE = ROOT / "evals/real/BC-2024-001.json"


def audit_sources(sources: tuple[InputSource, ...], gold: dict) -> list[dict]:
    """Match manually reviewed sentences; do not reuse the paragraph heuristics."""
    results = []
    for document in gold["documents"]:
        units = [source for source in sources
                 if source.kind == "TEXT_BLOCK" and source.document_id == document["id"]]
        checks = []
        for expected in document["sentences"]:
            text = normalize_text(expected["text"])
            page_units = [unit for unit in units if unit.page_number == expected["page"]]
            containing = [unit for unit in page_units if text in normalize_text(unit.text)]
            if len(containing) > 1:
                status = "DUPLICATED"
                identifiers = [unit.id for unit in containing]
            elif containing:
                unit = containing[0]
                if normalize_text(unit.text) != text:
                    status = "OVERGROUPED"
                elif unit.data["unitKind"] != "SENTENCE":
                    status = "WRONG_KIND"
                else:
                    status = "COMPLETE"
                identifiers = [unit.id]
            elif text in normalize_text(" ".join(unit.text for unit in page_units)):
                status = "SPLIT"
                identifiers = []
            else:
                status = "MISSING"
                identifiers = []
            checks.append({"page": expected["page"], "text": expected["text"],
                           "status": status, "unitIds": identifiers})
        counts = Counter(check["status"] for check in checks)
        kinds = Counter(unit.data["unitKind"] for unit in units)
        results.append({
            "documentId": document["id"],
            "expectedSentences": len(checks),
            "complete": counts["COMPLETE"],
            "split": counts["SPLIT"],
            "missing": counts["MISSING"],
            "wrongKind": counts["WRONG_KIND"],
            "overgrouped": counts["OVERGROUPED"],
            "duplicated": counts["DUPLICATED"],
            "units": dict(kinds),
            "passed": counts["COMPLETE"] == len(checks),
            "checks": checks,
        })
    return results


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--documents-dir", type=Path, required=True)
    parser.add_argument("--reference", type=Path, default=DEFAULT_REFERENCE)
    parser.add_argument("--gold", type=Path, default=DEFAULT_GOLD)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    reference = json.loads(args.reference.read_text(encoding="utf-8"))
    gold = json.loads(args.gold.read_text(encoding="utf-8"))
    if gold["caseReference"] != reference["id"]:
        raise ValueError("La referencia y la lista de oro no corresponden al mismo expediente")
    payload, _ = extract_payload(args.documents_dir, reference)
    sources = build_sources(UUID(payload["case"]["id"]), payload)
    results = audit_sources(sources, gold)
    report = {
        "caseReference": reference["id"],
        "configurationVersion": reference["configurationVersion"],
        "networkCalls": False, "databaseConnections": False,
        "costUsd": 0, "passed": all(result["passed"] for result in results),
        "documents": results,
    }
    print("Documento | Frases de oro | Completas | Cortadas | Ausentes | Tipo incorrecto | Agrupadas de más | Duplicadas")
    for result in results:
        print(f"{result['documentId']} | {result['expectedSentences']} | {result['complete']} | "
              f"{result['split']} | {result['missing']} | {result['wrongKind']} | "
              f"{result['overgrouped']} | {result['duplicated']}")
    if args.output:
        atomic_json(args.output, report)
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
