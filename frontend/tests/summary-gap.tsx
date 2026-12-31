import { createRoot } from "react-dom/client";
import { SummarySection } from "../src/SummarySection";
import type { AiSummary, Case, SummaryCitation } from "../src/types";
import "../src/style.css";

// All records are synthetic. This harness replaces fetch before rendering and
// never connects to an application API, database, or AI provider.
const caseItem: Case = {
  id: "case-fixture", reference: "BC-TEST-001", clientId: "client-fixture",
  title: "Expediente ficticio", caseType: "BANK_FRAUD", status: "ACTIVE",
  description: null, outcomeAssessment: null, terminationType: null,
  outcomeReason: null, terminationOtherExplanation: null,
  closedAt: null, closedBy: null, createdAt: "2026-10-13T10:00:00Z",
  updatedAt: "2026-10-13T10:00:00Z",
};
const quote = "El registro anota el envío de OTP a las 14:32.";
const citation: SummaryCitation = {
  id: "verified-source", statementId: "gap-with-source", sourceKind: "TEXT_BLOCK",
  sourceId: "source-fixture", quotedText: quote, verified: true,
  verificationMessage: null, documentId: "document-fixture",
  documentName: "registro-ficticio.pdf", pageNumber: 1, sourceTitle: null,
  sourceBlocks: [{ id: "block-fixture", blockIndex: 0, extractionMethod: "NATIVE",
    xMin: 10, yMin: 10, xMax: 300, yMax: 25, startChar: 0, endChar: quote.length }],
};
const summary: AiSummary = {
  id: "summary-fixture", caseId: caseItem.id, version: 1, status: "COMPLETED",
  provider: "mock", requestedModel: "mock", servedModel: "mock",
  requestedBy: "user-fixture", requestedAt: "2026-10-13T10:00:00Z",
  processingStartedAt: null, completedAt: "2026-10-13T10:00:01Z",
  attempts: 1, maxAttempts: 1, inputFingerprint: "fixture",
  sectionsConfigVersion: "fixture", inputTokens: 0, outputTokens: 0,
  errorCode: null, errorMessage: null, stale: false,
  content: { sections: [{ key: "gaps", title: "Lagunas", statements: [
    { id: "gap-without-source", text: "No consta denuncia policial.",
      statementKind: "MISSING", checklistKey: "police_report", citationIds: [],
      citationStatus: "MISSING", policyWarnings: [] },
    { id: "gap-with-source", text: "El cliente no menciona el OTP que el registro anota a las 14:32.",
      statementKind: "MISSING", checklistKey: "unauthorized_operations",
      citationIds: [citation.id], citationStatus: "VERIFIED", policyWarnings: [] },
    { id: "gap-with-unbacked-datum", text: "El cliente no menciona el OTP que el registro anota a las 16:30.",
      statementKind: "MISSING", checklistKey: "unauthorized_operations",
      citationIds: [citation.id], citationStatus: "UNVERIFIED",
      policyWarnings: ["Dato no encontrado en la fuente: 16:30."] },
    { id: "gap-with-invalid-source", text: "No consta la comunicación al banco que esta fuente describe.",
      statementKind: "MISSING", checklistKey: "bank_notification",
      citationIds: ["invalid-source"], citationStatus: "UNVERIFIED", policyWarnings: [] },
  ] }] },
  citations: [citation, { ...citation, id: "invalid-source",
    statementId: "gap-with-invalid-source", verified: false,
    verificationMessage: "El texto citado no aparece en la fuente." }],
};
window.fetch = async (input) => {
  const path = String(input);
  if (path === `/api/cases/${caseItem.id}/summaries/latest`) {
    const errorCode = new URLSearchParams(window.location.search).get("error");
    if (errorCode && ["provider_max_tokens", "provider_timeout", "provider_malformed_response"].includes(errorCode)) {
      return Response.json({ ...summary, status: "ERROR", content: null, citations: [],
        errorCode, errorMessage: null });
    }
    return Response.json(summary);
  }
  if (path === `/api/documents/${citation.documentId}/pages/1/blocks`) {
    return Response.json([{ blockIndex: 0, text: `${quote} Texto adicional sin citar.`,
      xMin: 10, yMin: 10, xMax: 300, yMax: 25,
      extractionMethod: "NATIVE", confidence: null, verified: true }]);
  }
  throw new Error(`Unexpected network request in fixture: ${path}`);
};
createRoot(document.getElementById("root")!).render(<SummarySection caseItem={caseItem}
  client={null} tracking={null} documents={[]} templates={[]}
  onUnauthorized={() => { throw new Error("Unexpected authentication request"); }} />);
