import { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState, type CSSProperties, type ReactNode } from "react";
import { api, ApiError, apiOrigin, friendlyError } from "./api";
import {
  actionKindLabels,
  channelLabels,
  dateOnly,
  dateTime,
  deadlineTypeLabels,
  label,
  statusLabels,
  sourceKindLabels,
  waitingForLabel,
} from "./format";
import { readableGeneratedText } from "./presentation";
import {
  communicationPurpose, leadingChronologyDate, needsStatementReview,
  policyReviewExplanation, splitAttributedVersions,
} from "./summaryPresentation";
import {
  groupSummaryCitations, sortSourceInventory, sourceGroupAriaLabel, sourceGroupLabel, sourceGroupPages,
  type SummarySourceGroup,
} from "./summarySources";
import { Modal } from "./Modal";
import { Icon } from "./Icon";
import { Skeleton } from "./Skeleton";
import "./summary-reader.css";
import type {
  AiSummary,
  Case,
  Client,
  Document,
  SummaryCitation,
  SummaryStatement,
  StageTemplate,
  TextBlock,
  Tracking,
} from "./types";

const activeStatuses = new Set(["PENDING", "PROCESSING"]);

const summaryErrors: Record<string, string> = {
  provider_mismatch: "La configuración del generador ha cambiado. Solicita una nueva versión.",
  real_case_external_ai_blocked: "Este expediente no está autorizado para usar un proveedor externo.",
  provider_refusal: "El proveedor no pudo elaborar este resumen.",
  provider_max_tokens: "La IA alcanzó el límite de longitud de la respuesta antes de terminar. No se ha guardado ningún resumen. Avise al administrador.",
  provider_timeout: "La generación superó el tiempo máximo permitido. No se ha guardado ningún resumen. Avise al administrador.",
  provider_malformed_response: "La respuesta de la IA no pudo interpretarse de forma segura. No se ha guardado ningún resumen. Avise al administrador.",
  processing_timeout: "La generación tardó demasiado y se detuvo de forma segura.",
  generation_failed: "No se pudo generar el resumen después de varios intentos.",
};

function normalized(value: string): string {
  return value.normalize("NFKC").toLocaleLowerCase("es").replace(/\s+/g, " ").trim();
}

function citationLabel(citation: SummaryCitation): string {
  if (citation.documentName) {
    return citation.pageNumber
      ? `${citation.documentName}, página ${citation.pageNumber}`
      : citation.documentName;
  }
  return label(sourceKindLabels, citation.sourceKind);
}

// Compact rows share part of their invisible 44px targets. Resolve a pointer
// to the nearest visible row first, then the nearest label in that row, so DOM
// paint order cannot send a click to a reference on the adjacent row.
function pointerReference(line: HTMLElement, x: number, y: number): HTMLButtonElement | null {
  const candidates = Array.from(line.querySelectorAll<HTMLButtonElement>(
    ".summary-reference-button, .summary-reference-more",
  )).map((button) => ({ button, rect: button.getBoundingClientRect() }));
  if (!candidates.length) return null;
  const rowDistance = Math.min(...candidates.map(({ rect }) => Math.abs(y - (rect.top + rect.bottom) / 2)));
  const row = candidates.filter(({ rect }) => Math.abs(y - (rect.top + rect.bottom) / 2) <= rowDistance + .5);
  const distance = (rect: DOMRect) => Math.max(rect.left - x, 0, x - rect.right);
  row.sort((a, b) => distance(a.rect) - distance(b.rect)
    || Math.abs(x - (a.rect.left + a.rect.right) / 2) - Math.abs(x - (b.rect.left + b.rect.right) / 2));
  return row[0].button;
}

function SourceDetails({ citation, caseItem, client, tracking, documents, templates }: {
  citation: SummaryCitation;
  caseItem: Case;
  client: Client | null;
  tracking: Tracking | null;
  documents: Document[] | null;
  templates: StageTemplate[];
}) {
  if (citation.sourceKind === "CASE") return <dl className="citation-details">
    <div><dt>Expediente</dt><dd>{caseItem.reference} · {caseItem.title}</dd></div>
    <div><dt>Situación</dt><dd>{label(statusLabels, caseItem.status)}</dd></div>
  </dl>;
  if (citation.sourceKind === "CLIENT" && client) return <dl className="citation-details">
    <div><dt>Cliente</dt><dd>{client.firstName} {client.lastName}</dd></div>
    <div><dt>Referencia</dt><dd>{client.reference}</dd></div>
  </dl>;
  if (citation.sourceKind === "STAGE") {
    const item = tracking?.stages.find((value) => value.id === citation.sourceId);
    if (item) return <dl className="citation-details">
      <div><dt>Trámite</dt><dd>{templates.find((template) => template.type === item.stageType)?.label
        ?? "Trámite jurídico"}</dd></div>
      <div><dt>Autoridad</dt><dd>{item.authority}</dd></div>
      <div><dt>Situación</dt><dd>{label(statusLabels, item.status)}</dd></div>
      {item.startedAt && <div><dt>Inicio</dt><dd>{dateOnly(item.startedAt)}</dd></div>}
      {item.endedAt && <div><dt>Fin</dt><dd>{dateOnly(item.endedAt)}</dd></div>}
      {item.reviewAt && <div><dt>Revisión</dt><dd>{dateOnly(item.reviewAt)}</dd></div>}
      {item.result && <div><dt>Resultado</dt><dd>{item.result}</dd></div>}
    </dl>;
  }
  if (citation.sourceKind === "ACTION") {
    const item = tracking?.actions.find((value) => value.id === citation.sourceId);
    if (item) return <dl className="citation-details">
      <div><dt>Actuación</dt><dd>{item.title}</dd></div>
      <div><dt>Tipo</dt><dd>{label(actionKindLabels, item.kind)}</dd></div>
      <div><dt>Situación</dt><dd>{label(statusLabels, item.status)}</dd></div>
      {item.dueAt && <div><dt>Fecha</dt><dd>{dateTime(item.dueAt)}</dd></div>}
    </dl>;
  }
  if (citation.sourceKind === "DEADLINE") {
    const item = tracking?.deadlines.find((value) => value.id === citation.sourceId);
    if (item) return <dl className="citation-details">
      <div><dt>Vencimiento</dt><dd>{item.title}</dd></div>
      <div><dt>Tipo</dt><dd>{label(deadlineTypeLabels, item.deadlineType)}</dd></div>
      <div><dt>Fecha anotada</dt><dd>{dateTime(item.dueAt)}</dd></div>
      <div><dt>Comprobación</dt><dd>{item.verified ? "Plazo verificado" : "Plazo sin verificar"}</dd></div>
      <div><dt>Fuente declarada</dt><dd>{item.source}</dd></div>
    </dl>;
  }
  if (citation.sourceKind === "WAIT") {
    const item = tracking?.waits.find((value) => value.id === citation.sourceId);
    if (item) return <dl className="citation-details">
      <div><dt>Espera</dt><dd>{item.description}</dd></div>
      <div><dt>Se espera</dt><dd>{waitingForLabel(item.waitingFor)}</dd></div>
      <div><dt>Desde</dt><dd>{dateOnly(item.startedAt)}</dd></div>
      {item.expectedAt && <div><dt>Fecha prevista</dt><dd>{dateOnly(item.expectedAt)}</dd></div>}
    </dl>;
  }
  if (citation.sourceKind === "COMMUNICATION") {
    const item = tracking?.communications.find((value) => value.id === citation.sourceId);
    if (item) return <dl className="citation-details">
      <div><dt>Comunicación</dt><dd>{item.subject || "Sin asunto"}</dd></div>
      <div><dt>Canal</dt><dd>{label(channelLabels, item.channel)}</dd></div>
      <div><dt>Fecha</dt><dd>{dateTime(item.occurredAt)}</dd></div>
      {item.sender && <div><dt>Remitente</dt><dd>{item.sender}</dd></div>}
    </dl>;
  }
  if (citation.sourceKind === "RESPONSE") {
    const item = tracking?.responses.find((value) => value.id === citation.sourceId);
    if (item) return <dl className="citation-details">
      <div><dt>Respuesta registrada</dt><dd>{dateTime(item.respondedAt)}</dd></div>
      <div><dt>Canal</dt><dd>{label(channelLabels, item.channel)}</dd></div>
      {item.note && <div><dt>Nota</dt><dd>{item.note}</dd></div>}
    </dl>;
  }
  if (citation.documentId) {
    const item = documents?.find((value) => value.id === citation.documentId);
    return <dl className="citation-details">
      <div><dt>Documento</dt><dd>{citation.documentName || item?.originalFilename || "Documento del expediente"}</dd></div>
      {citation.pageNumber && <div><dt>Página</dt><dd>{citation.pageNumber}</dd></div>}
      {item?.createdAt && <div><dt>Incorporado</dt><dd>{dateTime(item.createdAt)}</dd></div>}
    </dl>;
  }
  return <p className="muted">El elemento original ya no está disponible en la ficha.</p>;
}

function highlightedBlockText(block: TextBlock, citation: SummaryCitation,
  quoteMatches: boolean): ReactNode {
  const matches = citation.sourceBlocks?.filter((sourceBlock) =>
    sourceBlock.blockIndex === block.blockIndex
    && sourceBlock.extractionMethod === block.extractionMethod
  ) ?? [];
  if (matches.length === 0) return quoteMatches ? <mark>{block.text}</mark> : block.text;
  if (matches.some((match) => match.startChar === undefined || match.endChar === undefined)) {
    return <mark>{block.text}</mark>;
  }
  const ranges = matches.map((match) => ({
    start: Math.max(0, Math.min(block.text.length, match.startChar ?? 0)),
    end: Math.max(0, Math.min(block.text.length, match.endChar ?? block.text.length)),
  })).filter((range) => range.start < range.end)
    .sort((left, right) => left.start - right.start || left.end - right.end)
    .reduce<{ start: number; end: number }[]>((merged, range) => {
      const previous = merged[merged.length - 1];
      if (previous && range.start <= previous.end) previous.end = Math.max(previous.end, range.end);
      else merged.push({ ...range });
      return merged;
    }, []);
  if (ranges.length === 0) return <mark>{block.text}</mark>;
  const parts: ReactNode[] = [];
  let cursor = 0;
  ranges.forEach((range, index) => {
    if (cursor < range.start) parts.push(block.text.slice(cursor, range.start));
    parts.push(<mark key={`${range.start}-${range.end}-${index}`}>
      {block.text.slice(range.start, range.end)}
    </mark>);
    cursor = range.end;
  });
  if (cursor < block.text.length) parts.push(block.text.slice(cursor));
  return parts;
}

function CitationDialog({ citation, caseItem, client, tracking, documents, templates,
  close, onUnauthorized }: {
  citation: SummaryCitation;
  caseItem: Case;
  client: Client | null;
  tracking: Tracking | null;
  documents: Document[] | null;
  templates: StageTemplate[];
  close: () => void;
  onUnauthorized: () => void;
}) {
  const [blocks, setBlocks] = useState<TextBlock[] | null>(null);
  const [loadError, setLoadError] = useState("");

  useEffect(() => {
    if (!citation.documentId || !citation.pageNumber) return;
    let active = true;
    api<TextBlock[]>(`/api/documents/${citation.documentId}/pages/${citation.pageNumber}/blocks`)
      .then((loaded) => { if (active) setBlocks(loaded); })
      .catch((cause) => {
        if (!active) return;
        if (cause instanceof ApiError && cause.status === 401) onUnauthorized();
        else setLoadError("No se pudo cargar el texto completo de la página.");
      });
    return () => { active = false; };
  }, [citation.documentId, citation.pageNumber, onUnauthorized]);

  const quote = normalized(citation.quotedText);
  return <Modal title="Fuente de la afirmación" onClose={close} wide variant="citation"
    footer={<button type="button" onClick={close}>Volver al resumen</button>}
    intro={citation.verified
      ? "La fuente y el texto citado han sido comprobados por el servidor."
      : "Esta cita no ha superado todas las comprobaciones y requiere revisión manual."}>
    <div className={`citation-verification ${citation.verified ? "citation-verified" : "citation-unverified"}`}
      data-tone={citation.verified ? undefined : "alert"}>
      <strong><Icon name={citation.verified ? "check" : "alert"} />
        {citation.verified ? "Fuente verificada" : "Fuente no verificada"}</strong>
      {!citation.verified && <span>{citation.verificationMessage || "No se pudo comprobar esta fuente."}</span>}
    </div>
    <SourceDetails citation={citation} caseItem={caseItem} client={client}
      tracking={tracking} documents={documents} templates={templates} />
    <div className="quoted-source"><span>Texto citado</span><blockquote><mark>{citation.documentId
      ? citation.quotedText
      : readableGeneratedText(citation.quotedText, templates,
        ["STAGE", "WAIT"].includes(citation.sourceKind) ? "day" : "timestamp")}</mark></blockquote></div>
    {citation.documentId && <a className="document-source-link"
      href={`${apiOrigin}/api/documents/${citation.documentId}/download`}>
      Abrir documento original</a>}
    {citation.documentId && citation.pageNumber && <div className="citation-page">
      <h3>Texto extraído de la página {citation.pageNumber}</h3>
      {loadError ? <p className="error" data-tone="alert" role="alert"><Icon name="alert" />{loadError} Cierre la fuente y vuelva a abrirla para intentarlo de nuevo.</p>
        : blocks === null ? <Skeleton label="Cargando página…" />
        : blocks.length === 0 ? <p className="muted">No hay bloques de texto disponibles.</p>
        : <div className="citation-page-blocks">{blocks.map((block) => {
          const sourceMatch = citation.sourceBlocks?.some((sourceBlock) =>
            sourceBlock.blockIndex === block.blockIndex
            && sourceBlock.extractionMethod === block.extractionMethod
          ) ?? false;
          const quoteMatch = quote.length > 0 && normalized(block.text).includes(quote);
          const matches = sourceMatch || quoteMatch;
          return <p className={matches ? "citation-page-match" : ""}
            key={`${block.extractionMethod}-${block.blockIndex}`}>
            {highlightedBlockText(block, citation, quoteMatch)}
          </p>;
        })}</div>}
    </div>}
  </Modal>;
}

type SourceSelection = { statementId: string; group: SummarySourceGroup };

function SourceGroupContents({ group, templates, openCitation }: {
  group: SummarySourceGroup;
  templates: StageTemplate[];
  openCitation: (citation: SummaryCitation) => void;
}) {
  const firstDocument = group.citations.find((citation) => citation.documentId);
  return <div className="summary-source-context" data-source-key={group.key}>
    <p className="summary-source-name">{group.name}</p>
    {group.pages.length > 0 && <p className="summary-source-pages">{sourceGroupPages(group)}</p>}
    {firstDocument && <button type="button" className="summary-source-open"
      onClick={() => openCitation(firstDocument)}>Abrir documento <Icon name="external" /></button>}
    <div className="summary-source-fragments">{group.citations.map((citation) =>
      <div className="summary-source-fragment" key={citation.id} data-citation-id={citation.id}>
        {citation.documentId && citation.pageNumber
          ? <button type="button" className="summary-source-page" onClick={() => openCitation(citation)}
            aria-label={`Abrir documento: ${citationLabel(citation)}`}>Página {citation.pageNumber} <Icon name="external" /></button>
          : <span className="summary-source-kind">{label(sourceKindLabels, citation.sourceKind)}</span>}
        <blockquote>{group.document ? citation.quotedText : readableGeneratedText(citation.quotedText, templates)}</blockquote>
        <p className={`summary-source-verification ${citation.verified ? "is-verified" : "is-unverified"}`}
          data-tone={citation.verified ? undefined : "alert"}>
          <Icon name={citation.verified ? "check" : "alert"} />{citation.verified ? "Verificada" : "No verificada"}</p>
        {!citation.verified && <p className="summary-source-verification-message">{citation.verificationMessage || "Requiere revisión manual."}</p>}
        {!group.document && <button type="button" className="summary-source-page"
          onClick={() => openCitation(citation)}>Ver detalle de la fuente</button>}
      </div>)}</div>
  </div>;
}

export function SummarySection({ caseItem, client, tracking, documents, templates, role = "LAWYER", onUnauthorized }: {
  caseItem: Case;
  client: Client | null;
  tracking: Tracking | null;
  documents: Document[] | null;
  templates: StageTemplate[];
  role?: "ADMIN" | "LAWYER";
  onUnauthorized: () => void;
}) {
  const [summary, setSummary] = useState<AiSummary | null | undefined>(undefined);
  const [selectedCitation, setSelectedCitation] = useState<SummaryCitation | null>(null);
  const [requesting, setRequesting] = useState(false);
  const [pollRevision, setPollRevision] = useState(0);
  const [error, setError] = useState("");
  const [mobileReader, setMobileReader] = useState(() => window.innerWidth < 768);
  const [collapseChoice, setCollapseChoice] = useState<{ key: string; sections: Set<string> } | null>(null);
  const [activeSection, setActiveSection] = useState("");
  const [headerOffset, setHeaderOffset] = useState(0);
  const [toolbarOffset, setToolbarOffset] = useState(0);
  const [dismissedTooltip, setDismissedTooltip] = useState<string | null>(null);
  const [desktopSources, setDesktopSources] = useState(() => window.innerWidth >= 1200);
  const [hoveredSource, setHoveredSource] = useState<SourceSelection | null>(null);
  const [focusedSource, setFocusedSource] = useState<SourceSelection | null>(null);
  const [pinnedSource, setPinnedSource] = useState<SourceSelection | null>(null);
  const [mobileSource, setMobileSource] = useState<SourceSelection | null>(null);
  const [expandedReferences, setExpandedReferences] = useState<Set<string>>(() => new Set());
  const sourcePanel = useRef<HTMLElement>(null);
  const summaryToolbar = useRef<HTMLDivElement>(null);
  const hoverLeaveTimer = useRef<number | null>(null);
  const contextualSource = hoveredSource ?? focusedSource ?? pinnedSource;
  const showingPinned = contextualSource !== null && pinnedSource?.statementId === contextualSource.statementId
    && pinnedSource.group.key === contextualSource.group.key;
  const stickyOffset = headerOffset + toolbarOffset;

  function cancelHoverLeave() {
    if (hoverLeaveTimer.current !== null) {
      window.clearTimeout(hoverLeaveTimer.current);
      hoverLeaveTimer.current = null;
    }
  }

  function leaveReference() {
    cancelHoverLeave();
    // Crossing the small gaps between labels must not briefly restore the
    // pinned document (or the inventory) before the next preview arrives.
    hoverLeaveTimer.current = window.setTimeout(() => {
      hoverLeaveTimer.current = null;
      setHoveredSource(null);
    }, 100);
  }

  function pinReference(selection: SourceSelection) {
    cancelHoverLeave();
    setHoveredSource(null);
    setPinnedSource(selection);
  }

  function clearSourceSelection() {
    cancelHoverLeave();
    setPinnedSource(null); setHoveredSource(null); setFocusedSource(null);
  }

  useEffect(() => {
    const handleEscape = (event: KeyboardEvent) => {
      if (event.key === "Escape") clearSourceSelection();
    };
    window.addEventListener("keydown", handleEscape);
    return () => {
      window.removeEventListener("keydown", handleEscape);
      cancelHoverLeave();
    };
  }, []);

  // Finish the version reset before the newly loaded references become
  // interactive. A passive effect can otherwise erase a source opened just
  // after returning to this tab, including the mobile source sheet.
  useLayoutEffect(() => {
    clearSourceSelection(); setMobileSource(null); setSelectedCitation(null);
    setExpandedReferences(new Set());
  }, [summary?.id]);

  useEffect(() => {
    const updateReaderWidth = () => {
      setMobileReader(window.innerWidth < 768);
      const desktop = window.innerWidth >= 1200;
      setDesktopSources(desktop);
      if (desktop) setMobileSource(null);
    };
    window.addEventListener("resize", updateReaderWidth);
    return () => window.removeEventListener("resize", updateReaderWidth);
  }, []);

  useEffect(() => {
    const header = document.querySelector<HTMLElement>(".app-header");
    const measure = () => setHeaderOffset(Math.ceil(header?.getBoundingClientRect().height ?? 0));
    measure();
    const observer = header && window.ResizeObserver ? new ResizeObserver(measure) : null;
    if (header) observer?.observe(header);
    window.addEventListener("resize", measure);
    return () => { observer?.disconnect(); window.removeEventListener("resize", measure); };
  }, []);

  useEffect(() => {
    const toolbar = summaryToolbar.current;
    if (!toolbar) return;
    // The controls remain under the global header on tablet and desktop.
    // Observe height, never position: sticking or scrolling must not feed back
    // into this measurement. Mobile keeps the toolbar in normal flow.
    const measure = () => setToolbarOffset(mobileReader ? 0
      : Math.ceil(toolbar.getBoundingClientRect().height) + 12);
    measure();
    const observer = window.ResizeObserver ? new ResizeObserver(measure) : null;
    observer?.observe(toolbar);
    window.addEventListener("resize", measure);
    return () => { observer?.disconnect(); window.removeEventListener("resize", measure); };
  }, [mobileReader]);

  useEffect(() => {
    const panel = sourcePanel.current;
    if (!desktopSources || !panel) return;
    let frame: number | null = null;
    const measure = () => {
      frame = null;
      // Before sticking, the panel begins below the summary toolbar. Bound it
      // to the space below that actual position, then let it grow as it sticks.
      // Only this one viewport box is measured; citations need no positioning.
      const bottomGap = parseFloat(getComputedStyle(panel).paddingBottom);
      const top = Math.max(stickyOffset, panel.getBoundingClientRect().top);
      const available = `${Math.max(0, Math.floor(window.innerHeight - top - bottomGap))}px`;
      if (panel.style.getPropertyValue("--source-panel-height") !== available) {
        panel.style.setProperty("--source-panel-height", available);
      }
    };
    const schedule = () => { if (frame === null) frame = requestAnimationFrame(measure); };
    const observer = window.ResizeObserver ? new ResizeObserver(schedule) : null;
    const reader = panel.closest(".summary-reader");
    if (reader) observer?.observe(reader);
    schedule();
    window.addEventListener("scroll", schedule, { passive: true });
    window.addEventListener("resize", schedule);
    return () => {
      if (frame !== null) cancelAnimationFrame(frame);
      observer?.disconnect();
      window.removeEventListener("scroll", schedule);
      window.removeEventListener("resize", schedule);
      panel.style.removeProperty("--source-panel-height");
    };
  }, [desktopSources, stickyOffset, summary?.id, summary?.status, summary?.stale]);

  const loadLatest = useCallback(async () => {
    try {
      const loaded = await api<AiSummary>(`/api/cases/${caseItem.id}/summaries/latest`);
      setSummary(loaded);
      setError("");
    } catch (cause) {
      if (cause instanceof ApiError && cause.status === 404) {
        setSummary(null);
        return;
      }
      if (cause instanceof ApiError && cause.status === 401) onUnauthorized();
      else setError("No se pudo consultar el resumen del expediente.");
    }
  }, [caseItem.id, onUnauthorized]);

  useEffect(() => { setSummary(undefined); void loadLatest(); }, [loadLatest]);

  useEffect(() => {
    if (!summary || !activeStatuses.has(summary.status)) return;
    const timer = window.setTimeout(() => {
      void loadLatest().finally(() => setPollRevision((value) => value + 1));
    }, 2000);
    return () => window.clearTimeout(timer);
  }, [loadLatest, pollRevision, summary]);

  async function generate() {
    setRequesting(true);
    setError("");
    try {
      const created = await api<AiSummary>(`/api/cases/${caseItem.id}/summaries`, { method: "POST" });
      setSummary(created);
    } catch (cause) {
      if (cause instanceof ApiError && cause.status === 401) onUnauthorized();
      else if (cause instanceof ApiError && cause.status === 409) {
        setError("Ya hay un resumen en proceso. Se actualizará cuando termine.");
        await loadLatest();
      } else setError(friendlyError(cause, "No se pudo solicitar el resumen."));
    } finally {
      setRequesting(false);
    }
  }

  const citations = useMemo(() => new Map(
    (summary?.citations ?? []).map((citation) => [citation.id, citation]),
  ), [summary?.citations]);

  const sections = summary?.content?.sections ?? [];
  const sectionKeys = sections.map((section) => section.key).join("|");
  const collapseStorageKey = `briefcite:summary-fold:v1:${caseItem.id}:${summary?.id ?? "loading"}:${mobileReader ? "mobile" : "desktop"}`;
  const initialCollapsed = useMemo(() => {
    const keys = sectionKeys ? sectionKeys.split("|") : [];
    const defaults = new Set(mobileReader ? keys.filter((key) => key !== "executive") : []);
    try {
      const stored = window.localStorage.getItem(collapseStorageKey);
      if (stored !== null) {
        const parsed: unknown = JSON.parse(stored);
        if (Array.isArray(parsed) && parsed.every((value) => typeof value === "string")) {
          return new Set(parsed.filter((value) => keys.includes(value)));
        }
      }
    } catch { /* Private browsing, unavailable storage or invalid data: use the width's defaults. */ }
    return defaults;
  }, [collapseStorageKey, sectionKeys, mobileReader]);
  const collapsed = collapseChoice?.key === collapseStorageKey ? collapseChoice.sections : initialCollapsed;

  function chooseCollapsed(next: Set<string>) {
    setCollapseChoice({ key: collapseStorageKey, sections: next });
    // Only explicit interaction is saved. Width-specific defaults are never a
    // user's choice, and a mobile preference must not collapse the desktop.
    try { window.localStorage.setItem(collapseStorageKey, JSON.stringify([...next])); }
    catch { /* Folding remains available when storage is disabled. */ }
  }

  const allStatements = sections.flatMap((section) => section.statements);
  const attention = [
    ...allStatements.filter((statement) => statement.statementKind === "CONTRADICTION"),
    ...allStatements.filter((statement) => statement.statementKind !== "CONTRADICTION"
      && needsStatementReview(statement)),
  ];
  const attentionIds = new Set(attention.map((statement) => statement.id));
  const reviewStatements = allStatements.filter(needsStatementReview);
  const verifiedSources = summary?.citations?.filter((citation) => citation.verified).length ?? 0;
  const withoutSource = allStatements.filter((statement) => statement.citationStatus === "MISSING"
    && !["MISSING", "EMPTY"].includes(statement.statementKind ?? "")).length;

  // Attention is kept in one place; references always belong to a statement.
  const readingGroups = [
    ...sections.filter((section) => section.key === "executive").map((section) => ({
      key: section.key, title: section.title,
      statements: section.statements.filter((statement) => !attentionIds.has(statement.id)),
    })),
    ...(attention.length ? [{ key: "attention", title: "Puntos de atención", statements: attention }] : []),
    ...sections.filter((section) => section.key !== "executive").map((section) => ({
      key: section.key, title: section.title,
      statements: section.statements.filter((statement) => !attentionIds.has(statement.id)),
    })),
  ];
  const contextualSectionTitle = contextualSource
    ? readingGroups.find((section) => section.statements.some((statement) => statement.id === contextualSource.statementId))?.title
      ?? "Resumen del expediente"
    : "";
  const sourceInventory = sortSourceInventory(groupSummaryCitations(allStatements.flatMap((statement) =>
    statement.citationIds.map((id) => citations.get(id)).filter((citation): citation is SummaryCitation => Boolean(citation)))));

  useEffect(() => {
    setActiveSection(summary?.content?.sections[0]?.key ?? "");
  }, [summary?.id, summary?.status]);

  useEffect(() => {
    if (!summary?.content) return;
    let frame: number | null = null;
    const updateActiveSection = () => {
      frame = null;
      const reader = document.getElementById("resumen");
      const elements = Array.from(reader?.querySelectorAll<HTMLElement>(
        ".summary-reader-section[data-section-key]",
      ) ?? []);
      if (!elements.length) return;
      const mobileNavigation = window.matchMedia("(max-width: 74.99rem)").matches;
      const navigationHeight = mobileNavigation
        ? reader?.querySelector(".summary-reader-nav")?.getBoundingClientRect().height ?? 0 : 0;
      const readingLine = stickyOffset + navigationHeight + 32;
      let current = elements[0];
      for (const element of elements) {
        if (element.getBoundingClientRect().top <= readingLine) current = element;
      }
      // The last section may be too short to reach the reading line before the
      // document ends. It is still the current section when it is in view there.
      const last = elements[elements.length - 1];
      if (window.scrollY + window.innerHeight >= document.documentElement.scrollHeight - 2
          && last.getBoundingClientRect().top < window.innerHeight) current = last;
      setActiveSection(current.getAttribute("data-section-key") ?? "");
    };
    const schedule = () => { if (frame === null) frame = requestAnimationFrame(updateActiveSection); };
    schedule();
    window.addEventListener("scroll", schedule, { passive: true });
    window.addEventListener("resize", schedule);
    return () => {
      if (frame !== null) cancelAnimationFrame(frame);
      window.removeEventListener("scroll", schedule);
      window.removeEventListener("resize", schedule);
    };
  }, [summary?.id, summary?.status, stickyOffset]);

  function navigateSection(key: string) {
    const next = new Set(collapsed); next.delete(key); chooseCollapsed(next);
    setActiveSection(key);
    requestAnimationFrame(() => {
      const target = document.getElementById(key === "attention" ? "summary-attention" : `summary-section-${key}`);
      const navigationHeight = window.matchMedia("(max-width: 74.99rem)").matches
        ? document.querySelector(".summary-reader-nav")?.getBoundingClientRect().height ?? 0 : 0;
      if (target) window.scrollTo({
        top: window.scrollY + target.getBoundingClientRect().top - stickyOffset - navigationHeight - 16,
        behavior: window.matchMedia("(prefers-reduced-motion: reduce)").matches ? "instant" : "smooth",
      });
      (target?.querySelector<HTMLButtonElement>(".summary-reader-section-toggle") ?? target)?.focus({ preventScroll: true });
    });
  }

  function goToReview() {
    if (!reviewStatements.length) return;
    const target = document.getElementById(`summary-statement-${reviewStatements[0].id}`);
    const navigationHeight = window.matchMedia("(max-width: 74.99rem)").matches
      ? document.querySelector(".summary-reader-nav")?.getBoundingClientRect().height ?? 0 : 0;
    if (target) window.scrollTo({
      top: window.scrollY + target.getBoundingClientRect().top - stickyOffset - navigationHeight - 16,
      behavior: window.matchMedia("(prefers-reduced-motion: reduce)").matches ? "instant" : "smooth",
    });
    target?.focus({ preventScroll: true });
  }

  function renderReferences(groups: SummarySourceGroup[], statementId: string) {
    const expanded = expandedReferences.has(statementId);
    const hasMore = groups.length >= 5 && !expanded;
    const visible = hasMore ? groups.slice(0, 4) : groups;
    const selectReference = (button: HTMLButtonElement) => {
      const group = groups.find((item) => item.key === button.dataset.sourceKey);
      if (!group) {
        setExpandedReferences((current) => new Set([...current, statementId]));
      } else if (desktopSources) pinReference({ statementId, group });
      else { clearSourceSelection(); setMobileSource({ statementId, group }); }
    };
    return <div className="statement-sources summary-reference-line" data-statement-id={statementId}
      onClickCapture={(event) => {
        // Keyboard/programmatic activation has no pointer coordinates.
        if (event.detail === 0 || !(event.target instanceof Element)
            || !event.target.closest("button")) return;
        const target = pointerReference(event.currentTarget, event.clientX, event.clientY);
        if (!target) return;
        event.preventDefault(); event.stopPropagation();
        target.focus({ preventScroll: true }); selectReference(target);
      }}
      onMouseMove={(event) => {
        const target = pointerReference(event.currentTarget, event.clientX, event.clientY);
        const group = groups.find((item) => item.key === target?.dataset.sourceKey);
        if (!group) { leaveReference(); return; }
        cancelHoverLeave();
        setHoveredSource((current) => current?.statementId === statementId && current.group.key === group.key
          ? current : { statementId, group });
      }} onMouseLeave={leaveReference}>
      {visible.map((group, index) => {
        const selection = { statementId, group };
        const isPinned = pinnedSource?.statementId === statementId && pinnedSource.group.key === group.key;
        const highlighted = contextualSource?.statementId === statementId && contextualSource.group.key === group.key;
        const isPreview = highlighted && !isPinned;
        return <span className="summary-reference-item" key={group.key}>
          <button type="button" className={`summary-reference-button${isPinned ? " is-pinned" : ""}${isPreview ? " is-preview" : ""}${group.unverifiedCount > 0 ? " is-unverified" : ""}`}
            data-source-key={group.key} data-statement-id={statementId}
            data-tone={group.unverifiedCount > 0 ? "alert" : undefined}
            data-highlighted={highlighted ? "true" : undefined}
            data-pinned={isPinned ? "true" : undefined} data-preview={isPreview ? "true" : undefined}
            aria-label={sourceGroupAriaLabel(group)}
            aria-pressed={desktopSources ? isPinned : undefined}
            aria-controls={desktopSources ? "summary-source-panel" : undefined}
            aria-haspopup={desktopSources ? undefined : "dialog"}
            onFocus={() => setFocusedSource(selection)} onBlur={() => setFocusedSource(null)}
            onClick={() => {
              if (desktopSources) pinReference(selection);
              else { clearSourceSelection(); setMobileSource(selection); }
            }}>
            <span>{sourceGroupLabel(group)}</span>
            {group.unverifiedCount > 0 && <Icon name="alert" className="summary-reference-warning" />}
          </button>
          {(index < visible.length - 1 || hasMore) && <span className="summary-reference-separator" aria-hidden="true">·</span>}
        </span>;
      })}
      {hasMore && <span className="summary-reference-item">
        <button type="button" className="summary-reference-more" aria-expanded={false}
          aria-label={`Mostrar ${groups.length - 4} ${groups.length - 4 === 1 ? "referencia" : "referencias"} más`}
          onClick={() => setExpandedReferences((current) => new Set([...current, statementId]))}>+{groups.length - 4}</button>
      </span>}
      <span className="summary-reference-print" aria-hidden="true">{groups.map((group, index) =>
        <span key={group.key}>{index > 0 && " · "}<span data-tone={group.unverifiedCount > 0 ? "alert" : undefined}>
          {group.unverifiedCount > 0 && <><Icon name="alert" /> No verificada: </>}{sourceGroupLabel(group)}</span></span>)}</span>
    </div>;
  }

  function renderStatement(statement: SummaryStatement, sectionKey: string, inAttention = false) {
    const statementCitations = statement.citationIds
      .map((id) => citations.get(id)).filter((value): value is SummaryCitation => Boolean(value));
    const controlledGap = statement.statementKind === "MISSING" || statement.statementKind === "EMPTY";
    const emptySection = statement.statementKind === "EMPTY";
    const requiresReview = needsStatementReview(statement);
    const text = readableGeneratedText(statement.text, templates);
    const inTimeline = sectionKey === "facts" && !inAttention;
    const date = inTimeline ? leadingChronologyDate(text) : null;
    const purpose = sectionKey === "client_communication" ? communicationPurpose(text) : null;
    const versions = inAttention && statement.statementKind === "CONTRADICTION"
      ? splitAttributedVersions(text) : null;
    const warningId = `summary-policy-${statement.id}`;
    const sourceGroups = groupSummaryCitations(statementCitations);

    return <article id={`summary-statement-${statement.id}`} data-statement-id={statement.id}
      className={`summary-statement${requiresReview ? " statement-review" : ""}${controlledGap ? " statement-gap" : ""}${inAttention ? " summary-attention-card" : ""}${inTimeline ? " summary-timeline-item" : ""}${purpose ? " summary-communication-item" : ""}`}
      key={statement.id} tabIndex={inAttention ? -1 : undefined}>
      {inTimeline && (date ? <time className="summary-timeline-date">{date.date}</time>
        : <span className="summary-timeline-date" aria-hidden="true" />)}
      <div className={`summary-statement-content${inTimeline ? " summary-timeline-text" : ""}`}>
        {inAttention && <p className={`summary-attention-label${requiresReview ? " is-unverified" : ""}`}
          data-tone={requiresReview ? "alert" : undefined}>{requiresReview && <Icon name="alert" />}{statement.statementKind === "CONTRADICTION"
          ? "Diferencia entre fuentes" : "Afirmación que requiere revisión"}</p>}
        {versions ? <div className="summary-versions">{versions.map((version) => <div
          className="summary-version" key={version.label}><strong>{version.label}</strong><p>{version.text}</p></div>)}</div>
          : <p className="summary-statement-prose">{purpose && <><span className="summary-communication-label"><Icon name={purpose === "inform" ? "info" : "file"} />
            {purpose === "inform" ? "Para informar" : "Para pedir"}</span>{" "}</>}
            <span className="summary-statement-copy">{date ? date.text : text}</span></p>}
        {sourceGroups.length > 0 && renderReferences(sourceGroups, statement.id)}
        {statement.citationStatus === "MISSING" && <span className={controlledGap ? "gap-marker" : "missing-citation"}
          data-tone={controlledGap ? undefined : "alert"}>{!controlledGap && <Icon name="alert" />}
          {emptySection ? "Sin datos registrados" : controlledGap ? "Dato no localizado" : "Sin fuente comprobable"}</span>}
        {statement.citationStatus === "MISSING" && <p className="citation-explanation">
          {controlledGap ? emptySection ? "No hay contenido documentado para esta sección."
            : "La documentación disponible no contiene este dato de la lista de comprobación."
            : "Esta afirmación no incluye una fuente. No debe utilizarse sin comprobarla."}</p>}
        {statement.citationStatus === "UNVERIFIED" && <p className="citation-explanation">
          Alguna fuente no se pudo verificar o el contenido requiere revisión manual.</p>}
        {statement.policyWarnings.length > 0 && <span className="summary-policy-wrap"
          onMouseEnter={() => setDismissedTooltip(null)} onFocusCapture={() => setDismissedTooltip(null)}
          onKeyDown={(event) => { if (event.key === "Escape") setDismissedTooltip(warningId); }}>
          <span className="summary-policy-mark" data-policy-warning="review" data-tone="alert" tabIndex={0}
            aria-describedby={warningId}><Icon name="alert" /> Requiere revisión</span>
          <span id={warningId} className="summary-policy-tooltip" role="tooltip"
            style={dismissedTooltip === warningId ? { display: "none" } : undefined}>{policyReviewExplanation(statement.policyWarnings)}</span>
        </span>}
        {role === "ADMIN" && statement.policyWarnings.length > 0 && <details className="summary-admin-diagnostics">
          <summary>Detalle técnico de revisión</summary>
          <ul>{statement.policyWarnings.map((warning, index) => <li key={`${index}-${warning}`}>{warning}</li>)}</ul>
        </details>}
      </div>
    </article>;
  }

  function renderPrintNotes(statements: SummaryStatement[]) {
    const groups = groupSummaryCitations(statements.flatMap((statement) =>
      statement.citationIds.map((id) => citations.get(id)).filter((citation): citation is SummaryCitation => Boolean(citation))));
    return <div className="summary-section-print-notes" aria-hidden="true">{groups.map((group) =>
      <div className="summary-print-source-group" key={group.key}>
        <strong data-tone={group.unverifiedCount > 0 ? "alert" : undefined}>
          {group.unverifiedCount > 0 && <Icon name="alert" />}{sourceGroupLabel(group)}</strong>
        {group.citations.map((citation) => <p key={citation.id}>
          {citation.pageNumber ? `Página ${citation.pageNumber}. ` : ""}
          {citation.documentId || citation.documentName ? citation.quotedText : readableGeneratedText(citation.quotedText, templates)}
          {" "}<em data-tone={citation.verified ? undefined : "alert"}>
            {!citation.verified && <Icon name="alert" />}{citation.verified ? "Verificada" : "No verificada"}</em>
        </p>)}
      </div>)}</div>;
  }

  function renderSection(section: typeof sections[number]) {
    const visible = section.statements.filter((statement) => !attentionIds.has(statement.id));
    const isCollapsed = collapsed.has(section.key);
    const bodyId = `summary-section-body-${section.key}`;
    return <section className={`summary-reader-section summary-section${section.key === "executive" ? " summary-executive" : ""}`}
      id={`summary-section-${section.key}`} data-section-key={section.key} key={section.key}>
      <h3><button type="button" className="summary-reader-section-toggle"
        aria-expanded={!isCollapsed} aria-controls={bodyId} onClick={() => {
          const next = new Set(collapsed); if (next.has(section.key)) next.delete(section.key); else next.add(section.key); chooseCollapsed(next);
        }}><span>{section.title}</span><span className="summary-section-count">{visible.length}</span>
        <Icon name="chevron-down" className={isCollapsed ? "summary-fold-icon" : "summary-fold-icon is-open"} /></button>
        <span className="summary-print-only">{section.title}</span></h3>
      <div id={bodyId} className={`summary-reader-section-body${isCollapsed ? " is-collapsed" : ""}`}>
        <div className="summary-statements">{visible.length ? visible.map((statement) => renderStatement(statement, section.key))
          : <p className="summary-section-empty">{section.statements.length
            ? "Las afirmaciones de esta sección se muestran en Puntos de atención."
            : "No hay información en esta sección."}</p>}</div>
        {renderPrintNotes(visible)}
      </div>
    </section>;
  }

  return <section className="panel summary-panel summary-reader" id="resumen" role="tabpanel"
    style={{ "--summary-header-offset": `${headerOffset}px`, "--summary-toolbar-offset": `${toolbarOffset}px` } as CSSProperties}
    aria-labelledby="summary-tab">
    <h2 className="sr-only">Resumen del expediente</h2>
    <div ref={summaryToolbar} className="summary-reader-toolbar"><div className="summary-reader-meta">
      {summary?.status === "COMPLETED" && <><span>Versión {summary.version}</span>
        {summary.completedAt && <span>{dateTime(summary.completedAt)}</span>}
        <span className="summary-model">{summary.provider === "mock" ? "Generador simulado" : summary.servedModel || summary.requestedModel}</span></>}
    <div className="summary-draft-note" role="note">
      <strong>Borrador generado por IA.</strong> Compruebe las fuentes antes de usarlo.
    </div>
    {summary?.status === "COMPLETED" && <div className="summary-reader-verification">
      <span><Icon name="check" /> {verifiedSources} {verifiedSources === 1 ? "fuente verificada" : "fuentes verificadas"} · {withoutSource} sin fuente</span>
      {reviewStatements.length > 0 && <button type="button" className="summary-review-link" data-tone="alert" onClick={goToReview}>
        <Icon name="alert" />{reviewStatements.length} {reviewStatements.length === 1 ? "requiere" : "requieren"} revisión <Icon name="chevron-down" /></button>}
    </div>}
    </div>
      {summary?.status === "COMPLETED" && <div className="summary-reader-actions summary-screen-only">
        {!summary.stale && <button type="button"
          className="secondary-button" disabled={requesting} onClick={generate}>
          {requesting ? "Solicitando…" : "Generar nueva versión"}</button>}
      <div className="summary-collapse-controls summary-screen-only">
        <button type="button" className="text-action" onClick={() => chooseCollapsed(new Set(sections.map((section) => section.key)))}>Plegar todo</button>
        <button type="button" className="text-action" onClick={() => chooseCollapsed(new Set())}>Desplegar todo</button>
      </div>
    </div>}
    </div>
    {error && <p className="error" data-tone="alert" role="alert"><Icon name="alert" />{error}</p>}

    {summary === undefined && !error && <div className="summary-state" aria-live="polite">
      <div><span>Consultando el resumen…</span><Skeleton /></div>
    </div>}

    {summary === null && <div className="summary-empty">
      <div className="summary-empty-mark" aria-hidden="true"><Icon name="file" /></div>
      <h3>Todavía no hay un resumen</h3>
      <p>Genera un borrador con fuentes a partir de los documentos y el seguimiento del expediente.</p>
      <button type="button" disabled={requesting} onClick={generate}>
        {requesting ? "Solicitando…" : "Generar resumen"}</button>
    </div>}

    {summary && activeStatuses.has(summary.status) && <div className="summary-state summary-generating"
      aria-live="polite">
      <div><strong>{summary.status === "PENDING" ? "Resumen en cola" : "Generando el resumen"}</strong>
        <p>Puede seguir trabajando. Esta vista se actualizará automáticamente.</p><Skeleton /></div>
    </div>}

    {summary?.status === "ERROR" && <div className="summary-failed" data-tone="alert">
      <strong><Icon name="alert" /> No se pudo completar esta versión</strong>
      <p>{summaryErrors[summary.errorCode ?? ""] || "Se produjo un problema durante la generación."}</p>
      <button type="button" disabled={requesting} onClick={generate}>
        {requesting ? "Solicitando…" : "Intentar de nuevo"}</button>
    </div>}

    {summary?.status === "COMPLETED" && summary.stale && <div className="summary-stale">
      <div><strong><Icon name="alert" /> Este resumen está desactualizado</strong>
        <p>El expediente cambió después de generarlo. Las fuentes siguen disponibles, pero conviene crear una versión nueva.</p></div>
      <button type="button" disabled={requesting} onClick={generate}>
        {requesting ? "Solicitando…" : "Regenerar resumen"}</button>
    </div>}

    {summary?.status === "COMPLETED" && summary.content && <>
      <div className="summary-reader-layout">
        <nav className="summary-reader-nav" aria-label="Secciones del resumen">
          <span className="summary-index-title">En este resumen</span>
          {readingGroups.map((section) => <a key={section.key} href={section.key === "attention" ? "#summary-attention" : `#summary-section-${section.key}`}
            aria-current={activeSection === section.key ? "location" : undefined}
            onClick={(event) => { event.preventDefault(); navigateSection(section.key); }}>
            <span>{section.title}</span><span className="summary-index-count">{section.statements.length}</span>
          </a>)}
        </nav>
        <div className="summary-reader-content">
          {sections.filter((section) => section.key === "executive").map(renderSection)}
          {attention.length > 0 && <section className="summary-reader-section summary-attention" id="summary-attention" data-section-key="attention" aria-labelledby="summary-attention-title" tabIndex={-1}>
            <div className="summary-attention-heading"><h3 id="summary-attention-title">Puntos de atención</h3>
              <span>{attention.length}</span></div>
            <p className="summary-attention-intro">Diferencias entre fuentes y afirmaciones que conviene comprobar antes de usar el resumen.</p>
            <div className="summary-attention-grid">{attention.map((statement) => renderStatement(statement, "attention", true))}</div>
            {renderPrintNotes(attention)}
          </section>}
          {sections.filter((section) => section.key !== "executive").map(renderSection)}
        </div>
        <aside ref={sourcePanel} id="summary-source-panel" className="summary-source-panel" aria-labelledby="summary-source-panel-title"
          data-mode={contextualSource ? "context" : "inventory"} data-pinned={showingPinned ? "true" : "false"}
          data-has-pinned={pinnedSource ? "true" : "false"} data-preview={contextualSource && !showingPinned ? "true" : "false"}>
          <div className="summary-source-panel-heading"><h3 id="summary-source-panel-title">Fuente citada</h3>
            {contextualSource && <div className="summary-source-panel-actions">
              {showingPinned && <span className="summary-source-state">Fijada</span>}
              <button type="button" className="summary-source-close" onClick={clearSourceSelection}>Cerrar</button>
            </div>}
          </div>
          {contextualSource ? <>
            {!showingPinned && <p className="summary-source-state summary-source-preview">Vista previa · clic para fijar</p>}
            <p className="summary-source-origin">Citado en: {contextualSectionTitle}</p>
            <SourceGroupContents group={contextualSource.group} templates={templates}
              openCitation={setSelectedCitation} />
          </>
            : <><p className="summary-source-inventory-title">Documentos citados en este resumen</p>
              <ul className="summary-source-inventory">{sourceInventory.map((group) => <li key={group.key}
                data-source-key={group.key} data-source-document={group.document ? "true" : "false"}>
                <strong>{group.shortName}</strong>
                <span>{group.citations.length} {group.citations.length === 1 ? "cita" : "citas"}
                  {group.document && <> · {group.pages.length} {group.pages.length === 1 ? "página" : "páginas"}</>}</span>
                {group.unverifiedCount > 0 && <span className="summary-source-unverified" data-tone="alert"><Icon name="alert" />{group.unverifiedCount} {group.unverifiedCount === 1 ? "cita no verificada" : "citas no verificadas"}</span>}
              </li>)}</ul>
              <p className="summary-source-help">Selecciona una referencia para ver el fragmento citado</p>
            </>}
        </aside>
      </div>
    </>}

    {selectedCitation ? <CitationDialog key="page-detail" citation={selectedCitation} caseItem={caseItem}
      client={client} tracking={tracking} documents={documents} templates={templates}
      onUnauthorized={onUnauthorized} close={() => setSelectedCitation(null)} />
      : mobileSource && <Modal key="grouped-source" title="Fuente citada" variant="citation" wide
        onClose={() => setMobileSource(null)}
        footer={<button type="button" onClick={() => setMobileSource(null)}>Volver al resumen</button>}>
        <SourceGroupContents group={mobileSource.group} templates={templates} openCitation={setSelectedCitation} />
      </Modal>}
  </section>;
}
