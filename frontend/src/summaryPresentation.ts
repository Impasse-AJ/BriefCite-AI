import { dateOnly, label, sourceKindLabels } from "./format";
import type { SummaryCitation, SummaryStatement } from "./types";

// Presentation helpers deliberately never edit the stored statement, its
// source quote, or the content checked by the server.
export function compactCitationLabel(citation: SummaryCitation): string {
  if (citation.documentId || citation.documentName) {
    const reference = citation.documentName?.match(/\bDOC[-_ ]?(\d{1,3})(?=[_\s.\-]|$)/i)?.[1];
    const document = reference ? `DOC-${reference.padStart(2, "0")}` : "Documento";
    return `${document}${citation.pageNumber ? ` · p. ${citation.pageNumber}` : ""}`;
  }
  return `Seguimiento · ${label(sourceKindLabels, citation.sourceKind)}`;
}

export function needsStatementReview(statement: SummaryStatement): boolean {
  return statement.citationStatus === "UNVERIFIED"
    || statement.citationStatus === "MISSING"
      && !["MISSING", "EMPTY"].includes(statement.statementKind ?? "");
}

const months: Record<string, number> = {
  enero: 1, ene: 1, febrero: 2, feb: 2, marzo: 3, mar: 3, abril: 4, abr: 4,
  mayo: 5, may: 5, junio: 6, jun: 6, julio: 7, jul: 7, agosto: 8, ago: 8,
  septiembre: 9, setiembre: 9, sept: 9, sep: 9, octubre: 10, oct: 10,
  noviembre: 11, nov: 11, diciembre: 12, dic: 12,
};

/** Only an explicit, complete leading date (optionally after a time) becomes a
 * timeline label. No searching within prose, guessing years or date maths. */
export function leadingChronologyDate(text: string): { date: string; text: string } | null {
  const original = text.trim();
  const timePrefix = /^A\s+las?\s+\d{1,2}:\d{2}(?::\d{2})?\s+del?\s+/i.exec(original);
  const dateStart = timePrefix ? original.slice(timePrefix[0].length) : original;
  const match = /^(?:El\s+)?(?:(\d{4})-(\d{2})-(\d{2})|(\d{1,2})[\/.-](\d{1,2})[\/.-](\d{4})|(\d{1,2})\s+(?:de\s+)?([a-záéíóú]+)\.?\s+(?:de\s+)?(\d{4}))(?=\s|:|,|;|\.|$)/i.exec(dateStart);
  if (!match) return null;
  const year = Number(match[1] ?? match[6] ?? match[9]);
  const month = match[2] ? Number(match[2]) : match[5] ? Number(match[5]) : months[match[8]?.toLocaleLowerCase("es")];
  const day = Number(match[3] ?? match[4] ?? match[7]);
  const candidate = new Date(Date.UTC(year, (month ?? 0) - 1, day));
  if (!month || candidate.getUTCFullYear() !== year || candidate.getUTCMonth() !== month - 1
      || candidate.getUTCDate() !== day) return null;
  const remainder = dateStart.slice(match[0].length).replace(/^\s*[:,;—–-]?\s*/, "");
  if (!remainder || /^\.$/.test(remainder)) return null;
  // Keep the complete wording when removing the date could leave a dependent
  // fragment or separate a time from its date. This is deliberately lexical,
  // conservative presentation, not an attempt to rewrite legal prose.
  const dependentStart = /^(?:(?:de|del|que|y|o|a|al|con|por|para|en|sin|sobre)\b|A\s+las?\s+\d{1,2}:\d{2}(?::\d{2})?\s+del?\b)/i.test(remainder);
  const visibleText = timePrefix || dependentStart ? original
    : remainder.replace(/\p{L}/u, (letter) => letter.toLocaleUpperCase("es"));
  return { date: dateOnly(`${year}-${String(month).padStart(2, "0")}-${String(day).padStart(2, "0")}`), text: visibleText };
}

export function communicationPurpose(text: string): "inform" | "ask" | null {
  if (/^(?:Puede\s+informarse|Se\s+puede\s+informar|Informar\s+al\s+cliente)\b/i.test(text.trim())) return "inform";
  if (/^(?:Conviene\s+pedirle|Puede\s+preguntársele|Puede\s+preguntarse|Se\s+puede\s+preguntar|Pedir\s+al\s+cliente)\b/i.test(text.trim())) return "ask";
  return null;
}

/** Split only two explicitly attributed clauses separated by a semicolon.
 * The original clauses are displayed verbatim; ambiguous narration stays whole. */
export function splitAttributedVersions(text: string): { label: string; text: string }[] | null {
  const clauses = text.split(/;\s*/);
  if (clauses.length !== 2) return null;
  const subject = (clause: string): string | null => {
    if (/^(?:Según\s+el\s+cliente[,\s]|El\s+cliente\s+(?:alega|afirma|refiere|indica|declara|relata)\b)/i.test(clause.trim())) return "Según el cliente";
    if (/^(?:Según\s+(?:la\s+entidad|el\s+banco)[,\s]|(?:La\s+entidad|El\s+banco)\s+(?:alega|afirma|refiere|indica|declara|responde|sostiene)\b)/i.test(clause.trim())) return "Según la entidad";
    return null;
  };
  const labels = clauses.map(subject);
  if (labels.some((value) => !value) || labels[0] === labels[1]) return null;
  return clauses.map((clause, index) => ({ label: labels[index]!, text: clause.trim() }));
}

export function policyReviewExplanation(warnings: string[]): string {
  if (warnings.some((warning) => /dato no encontrado|concrete|amount|importe|fecha.*fuente/i.test(warning))) {
    return "Compruebe las cifras y las fechas de esta afirmación en sus fuentes.";
  }
  if (warnings.some((warning) => /atribuci|attribution|valoraci|negligencia/i.test(warning))) {
    return "Compruebe que la afirmación se atribuye correctamente a quien la hizo.";
  }
  if (warnings.some((warning) => /cita|source|fuente/i.test(warning))) {
    return "Compruebe que las fuentes respaldan esta afirmación.";
  }
  return "Conviene revisar la redacción y contrastarla con las fuentes antes de usarla.";
}
