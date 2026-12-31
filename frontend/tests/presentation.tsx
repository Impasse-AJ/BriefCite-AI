import { createRoot } from "react-dom/client";
import { SummarySection } from "../src/SummarySection";
import * as format from "../src/format";
import { readableGeneratedText } from "../src/presentation";
import type { AiSummary, Case, StageTemplate, SummaryCitation, Tracking } from "../src/types";
import "../src/style.css";

declare global {
  interface Window { presentation: typeof format & { readableGeneratedText: typeof readableGeneratedText } }
}
window.presentation = { ...format, readableGeneratedText };
// Synthetic demo only. No API, production database, browser credentials, or AI calls.
const caseItem: Case = {
  id: "case-demo", reference: "BC-DEMO-006", clientId: "client-demo",
  title: "Smishing y cargos no autorizados", caseType: "BANK_FRAUD", status: "ACTIVE",
  description: "Datos ficticios de demostración", outcomeAssessment: null, terminationType: null,
  outcomeReason: null, terminationOtherExplanation: null, closedAt: null, closedBy: null,
  createdAt: "2026-10-13T10:00:00Z", updatedAt: "2026-10-13T10:00:00Z",
};
const templates: StageTemplate[] = [{
  type: "BANK_CUSTOMER_SERVICE", label: "Reclamación al servicio de atención al cliente",
  route: "EXTRAJUDICIAL", routeLabel: "Vía extrajudicial", step: "BANK_CLAIM",
  stepLabel: "Reclamación bancaria", defaultAuthority: "Servicio de atención al cliente de la entidad",
}];
const quote = "Tipo de trámite: BANK_CUSTOMER_SERVICE. Vía: EXTRAJUDICIAL. Paso: BANK_CLAIM. "
  + "Autoridad: Servicio de atención al cliente de la entidad. Estado: COMPLETED. "
  + "Inicio: 2022-10-04T00:00:00+00:00. Fin: 2022-10-28T00:00:00Z. Resultado: Respuesta recibida.";
const citation: SummaryCitation = {
  id: "citation-stage", statementId: "statement-stage", sourceKind: "STAGE", sourceId: "stage-demo",
  quotedText: quote, verified: true, verificationMessage: null, documentId: null,
  documentName: null, pageNumber: null, sourceTitle: null,
};
const documentCitation: SummaryCitation = { ...citation, id: "citation-document", sourceKind: "TEXT_BLOCK",
  sourceId: "block-demo", documentId: "document-demo", documentName: "documento-ficticio.pdf", pageNumber: 1,
  quotedText: "El registro original indica BANK_CLAIM a las 2026-10-13T10:00:00Z.",
};
const waitCitation: SummaryCitation = { ...citation, id: "citation-wait", statementId: "statement-wait",
  sourceKind: "WAIT", sourceId: "wait-demo",
  quotedText: "Desde: 2022-10-04T00:00:00+00:00. Fecha prevista: 2022-10-28T00:00:00Z.",
};
const communicationCitation: SummaryCitation = { ...citation, id: "citation-communication",
  statementId: "statement-communication", sourceKind: "COMMUNICATION", sourceId: "communication-demo",
  quotedText: "Fecha: 2022-10-04T00:00:00+00:00. Asunto: Consulta ficticia.",
};
const tracking: Tracking = {
  caseId: caseItem.id, actions: [], deadlines: [], responses: [],
  waits: [{ id: "wait-demo", waitingFor: "BANK", description: "Respuesta a la reclamación",
    startedAt: "2022-10-04T00:00:00+00:00", expectedAt: "2022-10-28T00:00:00Z",
    status: "OPEN", closedAt: null, sourceActionId: null, notes: null, overdue: false }],
  communications: [{ id: "communication-demo", caseId: caseItem.id, direction: "INBOUND",
    channel: "EMAIL", counterpartyType: "CLIENT", occurredAt: "2022-10-04T00:00:00+00:00",
    sender: null, recipients: null, subject: "Consulta ficticia", summary: null,
    providerMessageId: "synthetic", inReplyToId: null, createdAt: "2022-10-04T00:00:00Z" }],
  stages: [{ id: "stage-demo", stageType: "BANK_CUSTOMER_SERVICE", route: "EXTRAJUDICIAL",
    step: "BANK_CLAIM", authority: "Servicio de atención al cliente de la entidad", status: "COMPLETED",
    startedAt: "2022-10-04T00:00:00+00:00", endedAt: "2022-10-28T00:00:00Z", reviewAt: null,
    result: "Respuesta recibida", notes: null }],
};
const summary: AiSummary = {
  id: "summary-demo", caseId: caseItem.id, version: 2, status: "COMPLETED",
  provider: "anthropic", requestedModel: "synthetic", servedModel: "synthetic",
  requestedBy: "user-demo", requestedAt: "2026-10-13T10:00:00Z", processingStartedAt: null,
  completedAt: "2026-10-13T11:30:00Z", attempts: 1, maxAttempts: 1,
  inputFingerprint: "fixture", sectionsConfigVersion: "2026-10-15-v7", stale: false,
  inputTokens: 0, outputTokens: 0, errorCode: null, errorMessage: null,
  content: { sections: [{ key: "procedural_status", title: "Situación procesal", statements: [
    { id: "statement-stage", text: "El trámite BANK_CLAIM terminó el 2022-10-28T00:00:00Z.",
      statementKind: "FACT", checklistKey: null, citationIds: [citation.id],
      citationStatus: "VERIFIED", policyWarnings: [] },
    { id: "statement-document", text: "El registro identifica un trámite.", statementKind: "FACT",
      checklistKey: null, citationIds: [documentCitation.id], citationStatus: "VERIFIED", policyWarnings: [] },
    { id: "statement-wait", text: "Se espera la respuesta de la entidad.", statementKind: "FACT",
      checklistKey: null, citationIds: [waitCitation.id], citationStatus: "VERIFIED", policyWarnings: [] },
    { id: "statement-communication", text: "El cliente envió una consulta.", statementKind: "FACT",
      checklistKey: null, citationIds: [communicationCitation.id], citationStatus: "VERIFIED", policyWarnings: [] },
  ] }] }, citations: [citation, documentCitation, waitCitation, communicationCitation],
};
window.fetch = async (input, options) => {
  if (options?.method && options.method !== "GET") throw new Error("Writes forbidden in fixture");
  if (String(input) === `/api/cases/${caseItem.id}/summaries/latest`) return Response.json(summary);
  if (String(input) === "/api/documents/document-demo/pages/1/blocks") return Response.json([]);
  throw new Error(`Unexpected network request: ${String(input)}`);
};
createRoot(document.getElementById("root")!).render(<>
  <header className="app-header"><div className="header-inner">
    <span className="brand"><span className="brand-mark">BC</span><span>BriefCite <b>AI</b></span></span>
    <div className="header-actions"><span className="demo-label">DEMO · DATOS FICTICIOS</span></div>
  </div></header>
  <main className="content"><h1>{caseItem.reference} · {caseItem.title}</h1>
    <SummarySection caseItem={caseItem} client={null} tracking={tracking} documents={[]}
      templates={templates} onUnauthorized={() => { throw new Error("Unexpected authentication"); }} />
  </main>
</>);
