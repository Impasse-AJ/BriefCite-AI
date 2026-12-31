// Full application harness. Default records are fictitious; fetch is replaced
// before importing main.tsx. The fictional demo export is read
// from the local Vite server only; production and AI services are never contacted.
import { caseItem as originalCase, client as originalClient, documents as originalDocuments,
  summaryFixture, technicalWarning, templates as originalTemplates, tracking as originalTracking } from "./summary-reader-fixtures";
import * as sourcePresentation from "../src/summarySources";
import type { AiSummary, Case, Client, Dashboard, Document, DocumentPage, StageTemplate, TextBlock, Tracking } from "../src/types";

const parameters = new URLSearchParams(location.search);
const page = parameters.get("page") || "summary";
const role = parameters.get("role") === "ADMIN" ? "ADMIN" : "LAWYER";
const state = parameters.get("state") || "normal";
const variant = parameters.get("fixture") || "real-shape";
const caseReference = parameters.get("caseReference") || "BC-DEMO-006";
type LocalBundle = { summary?: AiSummary; caseItem?: Case; case?: Case; cases?: Case[]; client?: Client; clients?: Client[];
  tracking?: Tracking; trackingByCase?: Record<string, Tracking>; documents?: Document[]; documentsByCase?: Record<string, Document[]>; dashboard?: Dashboard; templates?: StageTemplate[];
  pagesByDocument?: Record<string, DocumentPage[]>; blocksByDocument?: Record<string, Record<string, TextBlock[]>> };
const localBundle: LocalBundle | null = variant === "local-palette"
  ? await Promise.all([
      fetch("/tests/demo-fixtures/bc-demo-006-v5.json"),
      fetch("/tests/demo-fixtures/tracking-demo-cases.json"),
    ]).then(async responses => {
      if (responses.some(response => !response.ok)) throw new Error("Local demo exports are missing; no remote connection is attempted");
      const [summaryBundle, trackingBundle] = await Promise.all(responses.map(response => response.json()));
      const item = trackingBundle.cases.find((item: Case) => item.reference === caseReference);
      return { ...summaryBundle, ...trackingBundle, caseItem: item,
        client: trackingBundle.clients.find((client: Client) => client.id === item?.clientId) };
    }) : variant === "local-production"
  ? await fetch("/tests/demo-fixtures/bc-demo-006-v5.json").then(response => {
      if (!response.ok) throw new Error("Local BC-DEMO-006 v5 fixture is missing; export it before reviewing this variant");
      return response.json(); }) : variant.startsWith("local-tracking")
  ? await fetch("/tests/demo-fixtures/tracking-demo-cases.json").then(response => {
      if (!response.ok) throw new Error("Local tracking fixture is missing; export it before reviewing this variant");
      return response.json(); }) : null;
if (parameters.get("storage") !== "preserve") localStorage.clear();
if (parameters.get("storage") === "blocked") {
  Storage.prototype.getItem = () => { throw new DOMException("Fixture denies storage", "SecurityError"); };
  Storage.prototype.setItem = () => { throw new DOMException("Fixture denies storage", "SecurityError"); };
}
const instant = new Date();
instant.setUTCHours(10, 0, 0, 0);
function relative(days: number): string {
  const value = new Date(instant); value.setUTCDate(value.getUTCDate() + days); return value.toISOString();
}
const demoCase: Case = localBundle?.caseItem ?? localBundle?.case ?? localBundle?.cases?.find(item => item.reference === caseReference) ?? { ...originalCase, reference: caseReference,
  title: "Transferencias no reconocidas en una cuenta de prueba",
  description: "Expediente enteramente ficticio para revisar la interfaz. No contiene documentos de producción." };
const client: Client = localBundle?.client ?? localBundle?.clients?.find(item => item.id === demoCase.clientId) ?? { ...originalClient, id: demoCase.clientId };
const matters = ["BANK_FRAUD", "CRYPTO_FRAUD", "DATA_BREACH", "CONTENT_REMOVAL", "CYBERCRIME_CRIMINAL", "BANK_FRAUD"];
const titles = [demoCase.title, "Transferencias a una plataforma ficticia", "Notificación de un incidente simulado",
  "Retirada de un perfil de demostración", "Defensa en diligencias ficticias", "Reclamación bancaria de prueba"];
const names = ["Alicia", "Bruno", "Celia", "Damián", "Elena", "Felipe"];
const cases: Case[] = localBundle?.cases ?? Array.from({ length: 6 }, (_, index) => index === 0 ? demoCase : ({ ...demoCase,
  id: `case-visual-${index + 1}`, reference: `BC-DEMO-${String(index).padStart(3, "0")}`,
  clientId: `client-visual-${index + 1}`, caseType: matters[index], title: titles[index] }));
const clients: Client[] = localBundle?.clients ?? cases.map((item, index) => index === 0 ? client : ({ ...client,
  id: item.clientId, reference: `CL-FICTICIO-${index + 1}`, firstName: names[index],
  lastName: "Ejemplo Inventado", email: `${names[index].toLowerCase()}@example.invalid` }));
const templates: StageTemplate[] = localBundle?.templates ?? [...originalTemplates, { type: "CIVIL_FIRST_INSTANCE", label: "Primera instancia",
  route: "CIVIL", routeLabel: "Civil", step: "FIRST_INSTANCE", stepLabel: "Primera instancia",
  defaultAuthority: "Juzgado de demostración" }];
const tracking: Tracking = localBundle?.trackingByCase?.[demoCase.id] ?? localBundle?.tracking ?? { ...originalTracking,
  stages: [{ ...originalTracking.stages[0], startedAt: relative(-40), endedAt: relative(-25) },
    { id: "stage-visual-current", stageType: "CIVIL_FIRST_INSTANCE", route: "CIVIL", step: "FIRST_INSTANCE",
      authority: "Juzgado de demostración", status: "IN_PROGRESS", startedAt: relative(-23), endedAt: null,
      reviewAt: null, result: null, notes: "Trámite simulado para comprobar la línea temporal." }],
  actions: [{ id: "action-visual", title: "Revisar la documentación recibida", kind: "INTERNAL",
    assigneeId: "user-visual", dueAt: relative(2), status: "OPEN", completedAt: null,
    sourceDocumentId: null, notes: "Fecha interna ficticia, sin cómputo jurídico.", overdue: false }],
  deadlines: [{ id: "deadline-visual", title: "Comprobar el vencimiento anotado", deadlineType: "OTHER_LEGAL",
    dueAt: relative(4), source: "Notificación enteramente ficticia", calculationExplanation: "Fecha manual de demostración.",
    status: "OPEN", verified: false, verifiedBy: null, verifiedAt: null, completedAt: null,
    sourceDocumentId: null, overdue: false }],
  waits: [{ ...originalTracking.waits[0], startedAt: relative(-6), expectedAt: relative(5) }],
  communications: [{ id: "communication-visual", caseId: demoCase.id, direction: "INBOUND", channel: "EMAIL",
    counterpartyType: "CLIENT", occurredAt: relative(-3), sender: "alicia@example.invalid", recipients: "despacho@example.invalid",
    subject: "Documentación del expediente de prueba", summary: "La clienta pregunta por el siguiente trámite y adjunta los justificantes ficticios.",
    providerMessageId: "visual-fixture@example.invalid", inReplyToId: null, createdAt: relative(-3) }], responses: [] };
// State-contract records are deliberately fictitious. A date on a cancelled
// item is not invented: the null examples lock down the no-date fallback.
if (variant === "tracking-contract") {
  tracking.actions.push(
    { ...tracking.actions[0], id: "action-finished", title: "Actuación ficticia terminada", status: "COMPLETED", completedAt: "2026-10-12T10:00:00Z", overdue: true },
    { ...tracking.actions[0], id: "action-cancelled", title: "Actuación ficticia anulada sin fecha", status: "CANCELLED", completedAt: null, overdue: true });
  tracking.deadlines.push(
    { ...tracking.deadlines[0], id: "deadline-finished", title: "Vencimiento ficticio terminado", status: "COMPLETED", completedAt: "2026-10-12T10:00:00Z", overdue: true },
    { ...tracking.deadlines[0], id: "deadline-cancelled", title: "Vencimiento ficticio anulado sin fecha", status: "CANCELLED", completedAt: null, overdue: true });
  tracking.waits.push(
    { ...tracking.waits[0], id: "wait-received", description: "Espera ficticia recibida", status: "RECEIVED", closedAt: "2026-10-12T10:00:00Z", overdue: true },
    { ...tracking.waits[0], id: "wait-cancelled", description: "Espera ficticia anulada sin fecha", status: "CANCELLED", closedAt: null, overdue: true });
  if (state === "tracking-only-closed") {
    tracking.actions = tracking.actions.filter(item => item.status !== "OPEN");
    tracking.deadlines = tracking.deadlines.filter(item => item.status !== "OPEN");
    tracking.waits = tracking.waits.filter(item => item.status !== "OPEN");
  }
  if (state === "tracking-no-pending") {
    tracking.communications = [];
    tracking.responses = [];
  }
}
if (variant === "local-tracking-closed") {
  // Display-only additions, visibly labelled and never written to the export.
  // Production currently has no closed actions/waits in these two demo cases.
  tracking.actions.push({ id: "closed-action-visual-only", title: "Actuación de prueba visual (ficticia)", kind: "INTERNAL",
    assigneeId: null, dueAt: relative(-8), status: "COMPLETED", completedAt: "2026-10-12T10:00:00Z",
    sourceDocumentId: null, notes: "Añadida solo al fixture local para revisar el historial cerrado; no existe en producción.", overdue: false });
  tracking.deadlines.push({ id: "closed-deadline-visual-only", title: "Vencimiento de prueba visual (ficticio)", deadlineType: "OTHER_LEGAL",
    dueAt: relative(-8), source: "Fuente de prueba visual, ficticia", calculationExplanation: "Fecha ficticia sin cómputo jurídico.",
    status: "CANCELLED", verified: false, verifiedBy: null, verifiedAt: null, completedAt: null, sourceDocumentId: null, overdue: false });
  tracking.waits.push({ id: "closed-wait-visual-only", waitingFor: "OTHER", description: "Espera de prueba visual (ficticia)",
    startedAt: relative(-12), expectedAt: relative(-8), status: "RECEIVED", closedAt: "2026-10-12T10:00:00Z",
    sourceActionId: null, notes: "Añadida solo al fixture local; no existe en producción.", overdue: false });
}
if (state === "ink-history-reference" && tracking.communications[0]) {
  tracking.communications[0].subject = "BC-DEMO-006 · Comunicación ficticia para revisar la referencia en el historial";
}
const documents = localBundle?.documentsByCase?.[demoCase.id] ?? localBundle?.documents ?? (variant.startsWith("local-tracking") ? [] : originalDocuments.map((item, index) => ({ ...item, pageCount: variant.startsWith("real-shape") ? 2 : index === 1 ? 1 : 2, createdAt: relative(-4) })));
const summary = localBundle?.summary ?? summaryFixture(variant);
if (!localBundle?.summary) {
  summary.version = 5;
  summary.caseId = demoCase.id;
  summary.sectionsConfigVersion = "visual-fixture";
  summary.content!.sections[0].title = "Situación del asunto";
  summary.stale = parameters.get("stale") === "true";
}
// Display-only failure states. The source exports remain untouched; these are
// explicitly identified as fictional overlays in palette capture provenance.
if (state === "ink-unverified") {
  const byId = new Map(summary.citations?.map(item => [item.id, item]));
  const statements = summary.content?.sections.flatMap(item => item.statements) ?? [];
  // Reuse an existing two-source difference when available, so the screenshot
  // can show a verified pinned group beside the fictional unverified group.
  const statement = statements.find(item => item.statementKind === "CONTRADICTION"
    && new Set(item.citationIds.map(id => byId.get(id)?.documentId).filter(Boolean)).size >= 2)
    ?? summary.content?.sections.find(item => item.key === "evidence")?.statements.find(item => item.citationIds.length > 0);
  const citation = statement?.citationIds.map(id => byId.get(id)).find(item => item?.documentId);
  if (citation && statement) {
    citation.verified = false;
    citation.verificationMessage = "Estado ficticio de prueba visual: esta fuente requiere revisión.";
    statement.citationStatus = "UNVERIFIED";
  }
}
if (state === "ink-generation-error") {
  summary.status = "ERROR";
  summary.content = null;
  summary.citations = [];
  summary.errorCode = "provider_max_tokens";
}
if (state === "ink-document-error" && documents[0]) {
  documents[0].status = "ERROR";
  documents[0].processingError = "Fallo ficticio de procesamiento para comprobar el aviso visual.";
}
// The demo exports contain two demo cases and their real tracking DTOs,
// but no dashboard response. Reconstruct only those open items locally for
// palette captures; no clients, dates or tracking records are fabricated.
const localPaletteDashboard: Dashboard | null = variant === "local-palette" ? {
  calculatedAt: new Date().toISOString(), upcomingWindowDays: 7,
  requiresAction: cases.flatMap(item => {
    const values = localBundle?.trackingByCase?.[item.id];
    if (!values) return [];
    const actions = values.actions.filter(action => action.status === "OPEN").map(action => ({
      category: action.overdue ? "ACTION_OVERDUE" : "ACTION_UPCOMING", caseId: item.id,
      caseReference: item.reference, caseTitle: item.title, itemId: action.id, title: action.title,
      dueAt: action.dueAt, sinceAt: null, verified: false, verifiedBy: null, verifiedAt: null,
    }));
    const deadlines = values.deadlines.filter(deadline => deadline.status === "OPEN").map(deadline => ({
      category: `${deadline.deadlineType === "OTHER_LEGAL" ? "OTHER" : "LEGAL"}_DEADLINE_${deadline.overdue ? "OVERDUE" : "UPCOMING"}`,
      caseId: item.id, caseReference: item.reference, caseTitle: item.title, itemId: deadline.id,
      title: deadline.title, dueAt: deadline.dueAt, sinceAt: null, verified: deadline.verified,
      verifiedBy: deadline.verifiedBy, verifiedAt: deadline.verifiedAt,
    }));
    return [...actions, ...deadlines];
  }),
  waiting: cases.flatMap(item => (localBundle?.trackingByCase?.[item.id]?.waits ?? [])
    .filter(wait => wait.status === "OPEN").map(wait => ({ ...wait, caseId: item.id,
      caseReference: item.reference, caseTitle: item.title }))),
  withoutNextStep: cases.filter(item => {
    const values = localBundle?.trackingByCase?.[item.id];
    return values && ![...values.actions, ...values.deadlines, ...values.waits].some(value => value.status === "OPEN");
  }).map(item => ({ caseId: item.id, caseReference: item.reference, caseTitle: item.title, matter: item.caseType })),
} : null;
const dashboard: Dashboard = localBundle?.dashboard ?? localPaletteDashboard ?? (variant.startsWith("local-tracking")
  ? { calculatedAt: relative(0), upcomingWindowDays: 7, requiresAction: [], waiting: [], withoutNextStep: [] } : null) ?? { calculatedAt: relative(0), upcomingWindowDays: 7,
  requiresAction: [
    { category: "LEGAL_DEADLINE_OVERDUE", caseId: cases[1].id, caseReference: cases[1].reference, caseTitle: cases[1].title,
      itemId: "deadline-overdue-visual", title: "Revisar el plazo de la notificación ficticia", dueAt: relative(-1),
      sinceAt: null, verified: true, verifiedBy: "user-visual", verifiedAt: relative(-6) },
    { category: "OTHER_DEADLINE_UPCOMING", caseId: demoCase.id, caseReference: demoCase.reference, caseTitle: demoCase.title,
      itemId: "deadline-visual", title: "Comprobar el vencimiento anotado", dueAt: relative(4),
      sinceAt: null, verified: false, verifiedBy: null, verifiedAt: null },
    { category: "CLIENT_UNANSWERED", caseId: demoCase.id, caseReference: demoCase.reference, caseTitle: demoCase.title,
      itemId: "communication-visual", title: "Documentación del expediente de prueba", dueAt: null,
      sinceAt: relative(-3), verified: false, verifiedBy: null, verifiedAt: null },
    { category: "ACTION_UPCOMING", caseId: cases[2].id, caseReference: cases[2].reference, caseTitle: cases[2].title,
      itemId: "action-upcoming-visual", title: "Revisar los datos aportados", dueAt: relative(2),
      sinceAt: null, verified: false, verifiedBy: null, verifiedAt: null }],
  waiting: [{ id: "wait-reader", caseId: demoCase.id, caseReference: demoCase.reference, caseTitle: demoCase.title,
    waitingFor: "COURT", description: "Contestación al escrito de demostración", startedAt: relative(-6), expectedAt: relative(5), overdue: false },
    { id: "wait-bank", caseId: cases[1].id, caseReference: cases[1].reference, caseTitle: cases[1].title,
      waitingFor: "BANK", description: "Respuesta a la reclamación de prueba", startedAt: relative(-15), expectedAt: relative(-2), overdue: true },
    { id: "wait-client", caseId: cases[2].id, caseReference: cases[2].reference, caseTitle: cases[2].title,
      waitingFor: "CLIENT", description: "Justificantes solicitados a la clienta ficticia", startedAt: relative(-4), expectedAt: null, overdue: false }],
  withoutNextStep: [{ caseId: cases[3].id, caseReference: cases[3].reference, caseTitle: cases[3].title, matter: cases[3].caseType }] };
const requests: { path: string; method: string }[] = [];
const user = { id: "user-visual", email: "abogado@example.invalid", name: "Abogada de demostración", role, appMode: "demo" };
const pageRecord = (documentId: string, pageNumber: number): DocumentPage => ({ id: `${documentId}-page-${pageNumber}`,
  pageNumber, widthPt: 595, heightPt: 842, charCount: 120, hasTextLayer: !documentId.endsWith("-2"),
  requiresOcr: documentId.endsWith("-2"), ocrReason: documentId.endsWith("-2") ? "NO_NATIVE_TEXT" : null,
  imageAreaRatio: documentId.endsWith("-2") ? 1 : 0, text: "Texto enteramente ficticio para revisar la lectura de documentos.",
  ocrStatus: documentId.endsWith("-2") ? state === "ink-ocr-error" ? "ERROR" : "PROCESSED" : "NOT_REQUIRED", ocrAttempts: documentId.endsWith("-2") ? 1 : 0,
  ocrError: state === "ink-ocr-error" ? "Fallo ficticio de OCR para comprobar el aviso visual." : null, ocrEngine: documentId.endsWith("-2") ? "Tesseract" : null, ocrEngineVersion: "5.3.0",
  ocrRenderDpi: 300, ocrLanguage: "spa", ocrConfidence: 94.5, ocrProcessedAt: relative(-4) });
declare global { interface Window { visualRedesignFixture: { summary: typeof summary; technicalWarning: string;
  sources: typeof sourcePresentation; requests: typeof requests; originalSerialized: string; cases: Case[]; tracking: Tracking; state: string } } }
window.visualRedesignFixture = { summary, technicalWarning, sources: sourcePresentation, requests, originalSerialized: JSON.stringify(summary), cases, tracking, state };
window.fetch = async (input, options) => {
  const url = new URL(typeof input === "string" ? input : input instanceof Request ? input.url : input.toString(), location.origin);
  if (url.origin !== location.origin) throw new Error("Fixture blocks all external requests");
  const path = url.pathname, method = options?.method || "GET";
  requests.push({ path, method });
  if (path === "/api/auth/login" && method === "POST") {
    if (state === "login-loading") return new Promise<Response>(() => {});
    return Response.json({ message: "Credenciales ficticias rechazadas" }, { status: 401 });
  }
  if (method !== "GET") throw new Error(`Fixture blocks writes and generation: ${method} ${path}`);
  if (path === "/api/auth/me") return page === "login" ? Response.json({}, { status: 401 }) : Response.json(user);
  if (state === "loading") return new Promise<Response>(() => {});
  if (state === "error") return Response.json({ message: "Fallo ficticio de carga" }, { status: 503 });
  if (path === "/api/cases") return Response.json(state === "empty" ? [] : cases);
  if (path === "/api/clients") return Response.json(clients);
  if (path === "/api/tracking/dashboard") return Response.json(state === "empty"
    ? { ...dashboard, requiresAction: [], waiting: [], withoutNextStep: [] } : dashboard);
  if (path === "/api/tracking/stage-templates") return Response.json(templates);
  if (/^\/api\/clients\//.test(path)) return Response.json(clients.find(item => path.endsWith(`/${item.id}`)) || client);
  const tracked = path.match(/^\/api\/cases\/([^/]+)\/tracking$/);
  if (tracked) return Response.json(localBundle?.trackingByCase?.[tracked[1]]
    ?? (tracked[1] === demoCase.id ? tracking : { ...tracking, caseId: tracked[1] }));
  const caseDocuments = path.match(/^\/api\/cases\/([^/]+)\/documents$/);
  if (caseDocuments) return Response.json(localBundle?.documentsByCase?.[caseDocuments[1]] ?? (caseDocuments[1] === demoCase.id ? documents : []));
  if (path.endsWith("/summaries/latest")) return Response.json(summary);
  if (path.endsWith("/summaries")) return Response.json([summary]);
  if (path.includes("/summaries/")) return Response.json(summary);
  const blocks = path.match(/^\/api\/documents\/([^/]+)\/pages\/(\d+)\/blocks$/);
  if (blocks) {
    const actual = localBundle?.blocksByDocument?.[blocks[1]]?.[blocks[2]];
    if (actual) return Response.json(actual);
    const sources = summary.citations!.filter(item => item.documentId === blocks[1] && item.pageNumber === Number(blocks[2]));
    return Response.json(sources.map(source => ({ blockIndex: source.sourceBlocks?.[0]?.blockIndex ?? 0, text: source.quotedText,
      xMin: 30, yMin: 40, xMax: 500, yMax: 60, extractionMethod: blocks[1].endsWith("-2") ? "OCR" : "NATIVE",
      confidence: blocks[1].endsWith("-2") ? 94.5 : null, verified: source.verified })));
  }
  const pages = path.match(/^\/api\/documents\/([^/]+)\/pages(?:\/(\d+))?$/);
  if (pages && localBundle?.pagesByDocument?.[pages[1]]) {
    const actual = localBundle.pagesByDocument[pages[1]];
    return Response.json(pages[2] ? actual.find(page => page.pageNumber === Number(pages[2])) : actual);
  }
  if (pages) return Response.json(pages[2] ? pageRecord(pages[1], Number(pages[2])) : [pageRecord(pages[1], 1), pageRecord(pages[1], 2)]);
  throw new Error(`Unexpected network request in visual fixture: ${method} ${path}`);
};
const pathname = page === "login" || page === "panel" ? "/" : page === "list" ? "/expedientes" : `/expedientes/${demoCase.reference}`;
history.replaceState({}, "", pathname);
await import("../src/main");
