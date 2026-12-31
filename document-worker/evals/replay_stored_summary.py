"""Conservative, offline reconstruction of a stored summary; never a raw replay.

The stored JSON has lost provider fragment boundaries. A cross-statement join
requires a complete quote or substantial excerpt, visible verbatim apart from
whitespace and linked to every affected statement. Other bullets stay separate.
No provider, database or network client is constructed by this module.
"""
from __future__ import annotations

import re
from difflib import SequenceMatcher
from typing import Any
from uuid import UUID

from ai_summary import (
    CitationDraft, ProviderResult, SectionCatalog, _parse_positioned_fragments,
    build_sources, readability_report, verify_result,
)


def _compact_with_offsets(text: str) -> tuple[str, list[int], list[int]]:
    """Whitespace-only normalization, with an exact map to stored characters."""
    chunks, starts, ends = [], [], []
    for match in re.finditer(r"\S+|\s+", text):
        part = " " if match.group().isspace() else match.group()
        for offset, char in enumerate(part):
            chunks.append(char)
            starts.append(match.start() if char == " " else match.start() + offset)
            ends.append(match.end() if char == " " else match.start() + offset + 1)
    return "".join(chunks), starts, ends


def _excerpt_patterns(quote: str, compact: str) -> list[str]:
    """Recover substantial *exact contiguous* copied word sequences.

    SequenceMatcher only locates equal runs; no similarity ratio, substitutions,
    case folding or semantic matching is used. The recovered substring must
    subsequently pass uniqueness, structural-anchor and citation-link checks.
    """
    quote_words = quote.split()
    text_words = list(re.finditer(r"\S+", compact))
    matcher = SequenceMatcher(None, quote_words,
                              [word.group() for word in text_words], autojunk=False)
    patterns = set()
    for match in matcher.get_matching_blocks():
        if match.size < 6:
            continue
        phrase = compact[text_words[match.b].start():text_words[match.b + match.size - 1].end()]
        if len(phrase) >= 48:
            patterns.add(phrase)
    return sorted(patterns, key=lambda item: (-len(item), item))


def _identity(citation: dict[str, Any]) -> tuple[str, str, str]:
    return (citation["sourceKind"], str(citation["sourceId"]), citation["quotedText"])


def _tag(statements: list[dict[str, Any]]) -> str:
    for statement in statements:
        kind, key = statement.get("statementKind"), statement.get("checklistKey")
        if kind == "CONTRADICTION":
            return f"[contradiccion:{key or 'libre'}] "
        if kind == "MISSING" and key:
            return f"[laguna:{key}] "
    return ""


def replay_stored_summary(summary: dict[str, Any], catalog: SectionCatalog,
        matter: str) -> tuple[ProviderResult, dict[str, Any]]:
    """Return reparsed statements and explicit evidence/limitations metadata.

    This is deliberately lossy: exact provider block positions cannot be
    recovered. Citation-less prose, unmatched quotations and ambiguous matches
    are preserved; no semantic or approximate matching is used to join bullets.
    """
    citations = summary.get("citations") or []
    citation_by_id = {citation["id"]: citation for citation in citations}
    fragments: list[tuple[str, tuple[CitationDraft, ...]]] = []
    metadata: dict[str, Any] = {
        "mode": "stored-summary-reconstruction", "reconstructed": True,
        "lossy": True, "rawProviderMessageAvailable": False,
        "networkCalls": 0, "providerCalls": 0, "databaseConnections": 0,
        "originalStatements": 0, "originalCitations": len(citations),
        "literalMatches": 0, "fullQuoteMatches": 0, "excerptMatches": 0,
        "crossStatementMatches": 0,
        "joinedStatementBoundaries": 0, "ambiguousMatches": 0,
        "excerptMinimumCharacters": 48, "excerptMinimumWords": 6,
        "originalSourcePairs": len({(c["sourceKind"], str(c["sourceId"])) for c in citations}),
        "originalCitationIdentities": len({_identity(c) for c in citations}),
        "limitations": [
            "Los límites originales de fragmentos y viñetas no se conservan.",
            "Solo se unen viñetas cuando una cita completa o un subtramo literal sustancial las cruza y está ligado a todas.",
            "Una coincidencia observable no demuestra la posición original de la cita.",
        ],
    }
    catalog_sections = {section.key: section for section in catalog.sections}
    for section in summary["content"]["sections"]:
        if section["key"] not in catalog_sections:
            raise ValueError("La sección guardada no existe en el catálogo")
        statements = section["statements"]
        metadata["originalStatements"] += len(statements)
        fragments.append((f"\n## {catalog_sections[section['key']].title}\n", ()))
        if not statements:
            continue
        spans, linked, cursor = [], [], 0
        for statement in statements:
            text = statement["text"]
            spans.append((cursor, cursor + len(text)))
            cursor += len(text) + 1
            attached = [citation_by_id[cid] for cid in statement.get("citationIds", [])
                        if cid in citation_by_id]
            attached.extend(c for c in citations if c.get("statementId") == statement["id"])
            linked.append(set(_identity(c) for c in attached))
        text = "\n".join(statement["text"] for statement in statements)
        compact, starts, ends = _compact_with_offsets(text)
        identities = set().union(*linked)
        candidates: dict[tuple[int, int], set[tuple[str, str, str]]] = {}
        full_quote_ranges: set[tuple[int, int]] = set()
        for identity in sorted(identities):
            quote = " ".join(identity[2].split())
            if not quote:
                continue

            def eligible_occurrences(pattern: str, *, excerpt: bool = False):
                eligible = []
                for match in re.finditer(re.escape(pattern), compact):
                    # Never start or stop inside a word/token.
                    if excerpt and (
                            (match.start() and re.match(r"\w", compact[match.start() - 1])
                             and re.match(r"\w", pattern[0]))
                            or (match.end() < len(compact)
                                and re.match(r"\w", compact[match.end()])
                                and re.match(r"\w", pattern[-1]))):
                        continue
                    start, end = starts[match.start()], ends[match.end() - 1]
                    covered = [i for i, (left, right) in enumerate(spans)
                               if left < end and right > start]
                    if not covered or not all(identity in linked[i] for i in covered):
                        continue
                    if excerpt:
                        before = text[spans[covered[0]][0]:start].rstrip()
                        # With no raw provider boundaries, an internal matching
                        # phrase is insufficient. Require a bullet start or
                        # explicit source appendix punctuation.
                        if before and not re.search(r"[:,]\s*[«\"“]?$", before):
                            continue
                    eligible.append((start, end))
                return eligible

            full_matches = eligible_occurrences(quote)
            if len(full_matches) > 1:
                metadata["ambiguousMatches"] += 1
                continue
            if full_matches:
                candidates.setdefault(full_matches[0], set()).add(identity)
                full_quote_ranges.add(full_matches[0])
                continue
            for pattern in _excerpt_patterns(quote, compact):
                eligible = eligible_occurrences(pattern, excerpt=True)
                if len(eligible) > 1:
                    metadata["ambiguousMatches"] += 1
                elif eligible:
                    candidates.setdefault(eligible[0], set()).add(identity)
        selected: list[tuple[int, int, set[tuple[str, str, str]]]] = []
        for (start, end), matches in sorted(candidates.items(), key=lambda item: (
                -(item[0][1] - item[0][0]), item[0][0])):
            if any(start < right and end > left for left, right, _ in selected):
                continue
            selected.append((start, end, matches))
        selected.sort(key=lambda item: item[0])
        joins = set()
        for start, end, _ in selected:
            covered = [i for i, (left, right) in enumerate(spans) if left < end and right > start]
            metadata["literalMatches"] += 1
            metadata["fullQuoteMatches" if (start, end) in full_quote_ranges else "excerptMatches"] += 1
            if len(covered) > 1:
                metadata["crossStatementMatches"] += 1
                joins.update(range(covered[0], covered[-1]))
        metadata["joinedStatementBoundaries"] += len(joins)
        group_start = 0
        groups = []
        for index in range(len(statements)):
            if index not in joins:
                groups.append((group_start, index))
                group_start = index + 1
        for first, last in groups:
            left, right = spans[first][0], spans[last][1]
            fragments.append(("\n- " + _tag(statements[first:last + 1]), ()))
            matches = [item for item in selected if item[0] >= left and item[1] <= right]
            matched_identities = set().union(*(item[2] for item in matches)) if matches else set()
            outstanding = set().union(*linked[first:last + 1]) - matched_identities
            cursor = left
            for start, end, identities_at_match in matches:
                if cursor < start:
                    # An unmatched citation belongs to this existing statement,
                    # not to a neighbour inferred from similar prose.
                    overlapping = set().union(*(linked[i] for i in range(first, last + 1)
                        if spans[i][0] < start and spans[i][1] > cursor))
                    attached = outstanding & overlapping
                    fragments.append((text[cursor:start], tuple(CitationDraft(*c) for c in sorted(attached))))
                    outstanding -= attached
                attached = identities_at_match
                if end == right:
                    attached = attached | outstanding
                    outstanding = set()
                fragments.append((text[start:end], tuple(CitationDraft(*c) for c in sorted(attached))))
                cursor = end
            if cursor < right:
                fragments.append((text[cursor:right], tuple(CitationDraft(*c) for c in sorted(outstanding))))
    literal_audit: dict[str, int] = {}
    parsed = tuple(_parse_positioned_fragments(fragments, catalog, matter, audit=literal_audit))
    metadata["literalHandling"] = {
        key: literal_audit.get(key, 0) for key in (
            "literalCandidateFragments", "removedAppendices", "removedLiteralFragments",
            "preservedLiteralFragments", "restoredStatements", "literalOnlyStatements",
        )
    }
    result = ProviderResult(parsed, summary.get("servedModel") or summary.get("model") or "unknown",
                            summary.get("inputTokens") or 0, summary.get("outputTokens") or 0)
    replay_identities = {(c.source_kind, c.source_id, c.cited_text)
                         for statement in parsed for c in statement.citations}
    replay_pairs = {(kind, source_id) for kind, source_id, _ in replay_identities}
    metadata.update({
        "reconstructedStatements": len(parsed),
        "reconstructedCitations": sum(len(statement.citations) for statement in parsed),
        "reconstructedSourcePairs": len(replay_pairs),
        "reconstructedCitationIdentities": len(replay_identities),
        "lostCitationIdentities": len({_identity(c) for c in citations} - replay_identities),
        "lostSourcePairs": len({(c["sourceKind"], str(c["sourceId"])) for c in citations} - replay_pairs),
    })
    return result, metadata


def evaluate_stored_summary(case_id: UUID, summary: dict[str, Any],
        canonical_input: dict[str, Any], catalog: SectionCatalog,
        matter: str) -> dict[str, Any]:
    result, metadata = replay_stored_summary(summary, catalog, matter)
    content, citations = verify_result(case_id, result, build_sources(case_id, canonical_input), catalog.sections)
    return {"content": content, "citations": citations, "reconstruction": metadata,
            "readability": readability_report(content, catalog.sections)}
