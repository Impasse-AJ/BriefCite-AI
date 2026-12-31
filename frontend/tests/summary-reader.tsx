import { createRoot } from "react-dom/client";
import { SummarySection } from "../src/SummarySection";
import { caseItem, client, documents, sectionDefinitions, summaryFixture, technicalWarning, templates, tracking } from "./summary-reader-fixtures";
import * as readerPresentation from "../src/summaryPresentation";
import "../src/style.css";

const parameters = new URLSearchParams(window.location.search);
// The browser suite owns an isolated Firefox profile. Reset only its local
// preferences before React mounts; persistence cases opt out explicitly.
if (parameters.get("storage") === "clear") localStorage.clear();
if (parameters.get("storage") === "blocked") {
  for (const name of ["getItem", "setItem"] as const) {
    Storage.prototype[name] = () => { throw new DOMException("Fixture denies storage", "SecurityError"); };
  }
}
const variant = parameters.get("fixture") || "long";
const role = parameters.get("role") === "ADMIN" ? "ADMIN" : "LAWYER";
const summary = summaryFixture(variant);
function freezeRecords(value: unknown): void {
  if (!value || typeof value !== "object" || Object.isFrozen(value)) return;
  Object.values(value).forEach(freezeRecords);
  Object.freeze(value);
}
freezeRecords(summary);
declare global { interface Window { summaryReaderFixture: { summary: typeof summary; technicalWarning: string; requests: string[]; originalSerialized: string; presentation: typeof readerPresentation } } }
window.summaryReaderFixture = { summary, technicalWarning, requests: [], originalSerialized: JSON.stringify(summary), presentation: readerPresentation };
window.fetch = async (input, options) => {
  const path = String(input);
  if (options?.method && options.method !== "GET") throw new Error("Fixture blocks all writes and generation");
  window.summaryReaderFixture.requests.push(path);
  if (path === `/api/cases/${caseItem.id}/summaries/latest`) return Response.json(summary);
  if (/^\/api\/documents\/document-reader-\d+\/pages\/\d+\/blocks$/.test(path)) {
    const source = summary.citations!.find(value => value.documentId && path.includes(value.documentId));
    return Response.json([{ blockIndex: 0, text: source?.quotedText || "Documento de prueba ficticio.",
      xMin: 30, yMin: 40, xMax: 500, yMax: 60, extractionMethod: "NATIVE", confidence: null, verified: true }]);
  }
  throw new Error(`Unexpected network request in fixture: ${path}`);
};
document.documentElement.dataset.fixtureCount = String(summary.content!.sections.reduce((sum, section) => sum + section.statements.length, 0));
document.documentElement.dataset.fixtureSections = String(sectionDefinitions.length);
createRoot(document.getElementById("root")!).render(<>
  <header className="app-header"><div className="header-inner"><div className="brand"><span className="brand-mark">BC</span><span>BriefCite <b>AI</b></span></div><div className="header-actions"><span className="demo-label">EJEMPLO FICTICIO</span></div></div></header>
  <main className="content"><h1 style={{ fontSize: "1.7rem" }}>Expediente de demostración</h1>
    <SummarySection caseItem={caseItem} client={client} tracking={tracking} documents={documents} templates={templates} role={role}
      onUnauthorized={() => { throw new Error("Unexpected authentication request in fixture"); }} />
  </main>
</>);
