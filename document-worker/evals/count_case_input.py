"""Count one exported demo request. Never generate text or connect to a database."""

from __future__ import annotations

import argparse
import json
import logging
import os
from pathlib import Path
import sys
from uuid import UUID

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ai_summary import AnthropicProvider, SectionCatalog, _source_header, build_sources


def count_export(export: dict, catalog: SectionCatalog, provider: AnthropicProvider) -> dict:
    if export.get("isDemo") is not True:
        raise ValueError("Solo se permite contar una exportación de demostración")
    payload = export["payload"]
    case_id = UUID(export["caseId"])
    if payload["case"]["id"] != str(case_id):
        raise ValueError("La exportación no corresponde al expediente declarado")
    if payload["case"]["reference"] != "BC-DEMO-006":
        raise ValueError("Esta medición está limitada a BC-DEMO-006")
    expected_documents = {f"DOC-{n:02d}" for n in range(1, 9)}
    documents = payload.get("documents", [])
    if len(documents) != 8 or {d["filename"][:6] for d in documents} != expected_documents:
        raise ValueError("La entrada debe contener exclusivamente DOC-01 a DOC-08")
    sources = build_sources(case_id, payload)
    # count_tokens sends the same system, document content, citation flags,
    # thinking, effort and beta configuration as generation. No tools are used.
    tokens = provider.count_tokens(sources, catalog, payload["case"]["matter"])
    return {
        "caseReference": "BC-DEMO-006",
        "configurationVersion": catalog.version,
        "model": provider.model,
        "effort": provider.effort,
        "inputTokens": tokens,
        "maximumOutputTokens": provider.max_tokens,
        "inputPricePerMillionUsd": 4,
        "outputPricePerMillionUsd": 20,
        "maximumGenerationCostUsd": (tokens * 4 + provider.max_tokens * 20) / 1_000_000,
        "technicalHeaderCharacters": sum(len(_source_header(source)) for source in sources),
        "sourceCount": len(sources),
        "documentCount": len(documents),
        "toolCount": 0,
        "inputFingerprint": export.get("inputFingerprint"),
        "networkCalls": 1,
        "networkOperation": "messages/count_tokens",
        "generationCalls": 0,
        "databaseConnections": 0,
        "sdkMaxRetries": 0,
        "countingCostUsd": 0,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--export", type=Path, required=True)
    parser.add_argument("--key-file", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    logging.disable(logging.CRITICAL)
    forbidden = ("POSTGRES_HOST", "POSTGRES_DB", "POSTGRES_USER", "POSTGRES_PASSWORD",
                 "SPRING_DATASOURCE_URL", "DATABASE_URL")
    if any(os.environ.get(name) for name in forbidden):
        raise SystemExit("La medición debe ejecutarse sin configuración de base de datos")
    if args.output.exists():
        raise SystemExit("Ya existe un resultado: no se repetirá la llamada")
    catalog = SectionCatalog.load(ROOT / "summary-sections.json")
    export = json.loads(args.export.read_text())
    from anthropic import Anthropic
    # The key is read only inside this disposable process; it is never an
    # environment variable, shell argument, log field or output value.
    client = Anthropic(api_key=args.key_file.read_text().strip(), max_retries=0)
    provider = AnthropicProvider("", "claude-opus-5-5", max_tokens=32000,
                                 effort="high", client=client)
    try:
        result = count_export(export, catalog, provider)
    except Exception as error:
        # SDK exceptions may contain a request/response body. Never print them.
        print(json.dumps({"status": "failed", "errorType": type(error).__name__,
                          "statusCode": getattr(error, "status_code", None),
                          "generationCalls": 0}, ensure_ascii=False))
        return 1
    finally:
        client.close()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(args.output, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w") as output:
        json.dump(result, output, ensure_ascii=False, indent=2)
        output.write("\n")
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
