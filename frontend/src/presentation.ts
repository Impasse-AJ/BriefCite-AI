import {
  actionKindLabels, assessmentLabels, attentionLabels, channelLabels, citationStatusLabels,
  dateOnly, dateTime, deadlineTypeLabels, directionLabels, documentSourceLabels,
  extractionMethodLabels, label, matterLabels, ocrReasonLabels, roleLabels, sourceKindLabels,
  stageLabels, statementKindLabels, statusLabels, terminationLabels, trackingDate, waitingForLabel, waitingForLabels,
} from "./format";
import type { StageTemplate } from "./types";

// Presentation only: this never changes stored summaries, source quotes, their
// hashes, or the text used by server verification. Original PDF text stays literal.
export function readableGeneratedText(value: string, templates: StageTemplate[],
  dateMode: "auto" | "day" | "timestamp" = "auto"): string {
  const stageTypes = stageLabels(templates, "type");
  const routes = stageLabels(templates, "route");
  const steps = stageLabels(templates, "step");
  const fields: [string, Record<string, string>][] = [
    ["Tipo de trámite", stageTypes], ["Tipo de etapa", stageTypes],
    ["Paso", steps], ["Vía", Object.fromEntries(Object.entries(routes).map(
      ([value, text]) => [value, text.replace(/^Vía /, "")]))], ["Materia", matterLabels],
    ["Estado", statusLabels], ["Situación", statusLabels], ["Canal", channelLabels],
    ["Tipo", { ...actionKindLabels, ...deadlineTypeLabels }], ["Tipo de plazo", deadlineTypeLabels],
    ["Interlocutor", waitingForLabels], ["Valoración", assessmentLabels],
    ["Forma de terminación", terminationLabels],
    ["Dirección", directionLabels], ["Se espera a", waitingForLabels],
    ["Se espera de", waitingForLabels], ["Origen", documentSourceLabels],
  ];
  let readable = value;
  for (const [field, values] of fields) {
    readable = readable.replace(new RegExp(`(${field}:\\s*)([A-Z][A-Z0-9_]*)(?![\\w])`, "g"),
      (_, prefix: string, internal: string) => `${prefix}${label(values, internal)}`);
  }
  const values = new Map<string, string>([
    ...Object.entries(matterLabels), ...Object.entries(statusLabels),
    ...Object.entries(actionKindLabels), ...Object.entries(deadlineTypeLabels),
    ...Object.entries(waitingForLabels), ...Object.entries(channelLabels),
    ...Object.entries(assessmentLabels), ...Object.entries(terminationLabels),
    ...Object.entries(attentionLabels), ...Object.entries(directionLabels),
    ...Object.entries(documentSourceLabels), ...Object.entries(extractionMethodLabels),
    ...Object.entries(ocrReasonLabels), ...Object.entries(roleLabels),
    ...Object.entries(sourceKindLabels), ...Object.entries(statementKindLabels),
    ...Object.entries(citationStatusLabels), ...Object.entries(stageTypes),
    ...Object.entries(routes), ...Object.entries(steps),
  ]);
  // Longer keys first; whole tokens only. Do not translate codes merely because
  // they contain underscores (OTP_SENT is evidence, not a UI enumeration).
  for (const [internal, visible] of [...values].sort(([left], [right]) => right.length - left.length)) {
    // Contract a recipient's article while translating its enum, without
    // rewriting prepositions inside arbitrary source text.
    if (Object.hasOwn(waitingForLabels, internal)) {
      readable = readable.replace(new RegExp(`\\b(a|de)\\s+${internal}\\b`, "g"),
        (_, preposition: "a" | "de") => waitingForLabel(internal, preposition));
    }
    readable = readable.replace(new RegExp(`\\b${internal}\\b`, "g"), visible);
  }
  return readable.replace(
    /\b\d{4}-\d{2}-\d{2}(?:T\d{2}:\d{2}(?::\d{2}(?:\.\d+)?)?(?:Z|[+-]\d{2}:\d{2})?)?\b/g,
    (candidate: string, offset: number, text: string) => {
      if (!candidate.includes("T")) return dateOnly(candidate);
      // Server timestamps without an offset follow the worker's UTC convention;
      // never let the browser's own zone reinterpret an exported ISO value.
      const zoned = /(?:Z|[+-]\d{2}:\d{2})$/.test(candidate) ? candidate : `${candidate}Z`;
      // Day fields are dates even if an old source contains a technical hour.
      // A known real timestamp keeps its hour; otherwise exact UTC midnight is
      // the documented calendar-day fallback used by legacy tracking records.
      const prefix = text.slice(0, offset);
      if (dateMode === "day" || /(?:Inicio|Fin|Revisión|Desde|Fecha prevista):\s*$/i.test(prefix)) {
        return dateOnly(zoned);
      }
      if (dateMode === "timestamp"
          || /(?:Fecha|Vencimiento|Fecha anotada|Recibido|Recepción|Incorporado|Respuesta registrada):\s*$/i.test(prefix)) {
        return dateTime(zoned);
      }
      return trackingDate(zoned);
    },
  );
}
