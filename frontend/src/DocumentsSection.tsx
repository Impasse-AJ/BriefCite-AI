import { useEffect, useState, type FormEvent } from "react";
import { api, ApiError, apiOrigin } from "./api";
import { dateTime, fileSize, label, statusLabels } from "./format";
import { Icon } from "./Icon";
import { Skeleton } from "./Skeleton";
import type { Document, DocumentPage, TextBlock } from "./types";

function orderBlocks(blocks: TextBlock[]): TextBlock[] {
  const bands: { yMin: number; yMax: number; blocks: TextBlock[] }[] = [];
  const sorted = [...blocks].sort((left, right) =>
    left.yMin - right.yMin || left.xMin - right.xMin || left.yMax - right.yMax);
  for (const block of sorted) {
    const height = Math.max(0, block.yMax - block.yMin);
    const overlap = (band: { yMin: number; yMax: number }) => {
      const shared = Math.min(band.yMax, block.yMax) - Math.max(band.yMin, block.yMin);
      const reference = Math.min(band.yMax - band.yMin, height);
      return reference > 0 ? Math.max(0, shared) / reference : 0;
    };
    const matching = bands.filter((band) => overlap(band) > 0.5)
      .sort((left, right) => overlap(right) - overlap(left))[0];
    if (matching) matching.blocks.push(block);
    else bands.push({ yMin: block.yMin, yMax: block.yMax, blocks: [block] });
  }
  bands.sort((left, right) => left.yMin - right.yMin
    || Math.min(...left.blocks.map((block) => block.xMin))
      - Math.min(...right.blocks.map((block) => block.xMin)));
  return bands.flatMap((band) => band.blocks.sort((left, right) =>
    left.xMin - right.xMin || left.yMin - right.yMin));
}

function PageText({ documentId, page, onUnauthorized }: {
  documentId: string;
  page: DocumentPage;
  onUnauthorized: () => void;
}) {
  const [blocks, setBlocks] = useState<TextBlock[] | null>(null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    let active = true;
    api<TextBlock[]>(`/api/documents/${documentId}/pages/${page.pageNumber}/blocks`)
      .then((loaded) => { if (active) setBlocks(orderBlocks(loaded)); })
      .catch((cause) => {
        if (!active) return;
        if (cause instanceof ApiError && cause.status === 401) onUnauthorized();
        else setFailed(true);
      });
    return () => { active = false; };
  }, [documentId, page.pageNumber, onUnauthorized]);

  if (failed) return <>
    <p className="error" role="alert" data-tone="alert"><Icon name="alert" />No se pudieron cargar los bloques de texto. Cierra el documento y vuelve a abrirlo.</p>
    <pre>{page.text}</pre>
  </>;
  if (blocks === null) return <Skeleton rows={4} label="Cargando bloques de texto" />;
  if (blocks.length === 0) return <pre>{page.text || (page.ocrStatus === "PROCESSED"
    ? "OCR completado sin texto reconocible." : "Sin texto nativo.")}</pre>;
  return <div className="text-blocks">
    {blocks.map((block) => <div className="text-block"
      key={`${block.extractionMethod}-${block.blockIndex}`}>
      <span>{block.text}</span>
      {block.extractionMethod === "OCR" && <span className="ocr-block-label">
        OCR{block.confidence !== null && ` · ${block.confidence.toFixed(1)} %`}
      </span>}
    </div>)}
  </div>;
}

function ExtractedText({ documentId, onUnauthorized }: {
  documentId: string;
  onUnauthorized: () => void;
}) {
  const [pages, setPages] = useState<DocumentPage[] | null>(null);
  const [pageIndex, setPageIndex] = useState(0);
  const [message, setMessage] = useState("");
  const [revision, setRevision] = useState(0);

  useEffect(() => {
    let active = true;
    api<DocumentPage[]>(`/api/documents/${documentId}/pages`).then((loaded) => {
      if (active) setPages(loaded);
    }).catch((cause) => {
      if (!active) return;
      if (cause instanceof ApiError && cause.status === 401) onUnauthorized();
      else setMessage("No se pudo cargar el texto extraído.");
    });
    return () => { active = false; };
  }, [documentId, revision, onUnauthorized]);

  useEffect(() => {
    if (!pages?.some((page) => page.requiresOcr
      && (page.ocrStatus === "PENDING" || page.ocrStatus === "PROCESSING"))) return;
    const timer = window.setTimeout(() => setRevision((value) => value + 1), 3000);
    return () => window.clearTimeout(timer);
  }, [pages]);

  if (message) return <p className="error" role="alert" data-tone="alert"><Icon name="alert" />{message} Cierra el documento y vuelve a intentarlo.</p>;
  if (pages === null) return <Skeleton rows={4} label="Cargando texto" />;
  if (pages.length === 0) return <p className="muted">Este documento todavía no tiene texto procesado.</p>;
  const page = pages[Math.min(pageIndex, pages.length - 1)];
  return <div className="extracted-text">
    <div className="page-controls">
      <button type="button" className="secondary-button" disabled={pageIndex === 0}
        onClick={() => setPageIndex((value) => value - 1)}><Icon name="chevron-left" />Anterior</button>
      <strong>Página {page.pageNumber} de {pages.length}</strong>
      <button type="button" className="secondary-button" disabled={pageIndex === pages.length - 1}
        onClick={() => setPageIndex((value) => value + 1)}>Siguiente<Icon name="chevron-right" /></button>
    </div>
    {page.requiresOcr && page.ocrStatus === "PROCESSED" && <p className="ocr-notice ocr-complete">
      <Icon name="info" />Texto reconocido mediante OCR
      {page.ocrConfidence !== null && ` · Confianza media ${page.ocrConfidence.toFixed(1)} %`}.
    </p>}
    {page.requiresOcr && page.ocrStatus === "PROCESSING" && <p className="ocr-notice">
      <Icon name="clock" />Reconociendo el texto de esta página mediante OCR…
    </p>}
    {page.requiresOcr && page.ocrStatus === "PENDING" && <p className="ocr-notice"><Icon name="clock" />
      {page.ocrReason === "IMAGE_WITHOUT_NATIVE_TEXT"
        ? "Esta página contiene una zona de imagen sin texto nativo y está pendiente de OCR."
        : "Esta página no tiene texto nativo suficiente y está pendiente de OCR."}
    </p>}
    {page.requiresOcr && page.ocrStatus === "ERROR" && <p className="ocr-notice ocr-failed" role="alert" data-tone="alert">
      <Icon name="alert" />No se pudo reconocer esta página después de {page.ocrAttempts} intentos.
      {page.ocrError && ` ${page.ocrError}`}
    </p>}
    <PageText key={`${page.id}-${page.ocrStatus}-${page.ocrAttempts}`}
      documentId={documentId} page={page} onUnauthorized={onUnauthorized} />
  </div>;
}

export function DocumentsSection({ caseId, documents, canEdit, onRefresh, onUnauthorized }: {
  caseId: string;
  documents: Document[] | null;
  canEdit: boolean;
  onRefresh: () => void;
  onUnauthorized: () => void;
}) {
  const [textDocumentId, setTextDocumentId] = useState<string | null>(null);
  const [uploading, setUploading] = useState(false);
  const [message, setMessage] = useState("");
  const [uploadSucceeded, setUploadSucceeded] = useState(false);

  async function upload(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const input = form.elements.namedItem("file") as HTMLInputElement;
    if (!input.files?.length) return;
    const body = new FormData();
    body.append("file", input.files[0]);
    setUploading(true);
    setMessage("");
    setUploadSucceeded(false);
    try {
      await api<Document>(`/api/cases/${caseId}/documents`, { method: "POST", body });
      form.reset();
      setMessage("Documento guardado correctamente.");
      setUploadSucceeded(true);
      onRefresh();
    } catch (cause) {
      if (cause instanceof ApiError && cause.status === 401) onUnauthorized();
      else if (cause instanceof ApiError && cause.status === 409) {
        setMessage("Este documento ya existe en el expediente.");
      } else if (cause instanceof ApiError && cause.status === 413) {
        setMessage("El fichero supera el tamaño máximo permitido.");
      } else if (cause instanceof ApiError && cause.status === 415) {
        setMessage("El fichero no contiene un PDF válido.");
      } else setMessage("No se pudo guardar el documento.");
    } finally {
      setUploading(false);
    }
  }

  return <section className="panel detail-section documents-section" id="documentos">
    <div className="section-heading">
      <div><h2>Documentos</h2><p className="muted">Originales del expediente y estado de su lectura.</p></div>
      <span className="document-count">{documents?.length ?? 0} {documents?.length === 1 ? "documento" : "documentos"}</span>
    </div>
    {canEdit && <form className="upload-form" onSubmit={upload} aria-busy={uploading}>
      <label htmlFor="document-file">Añadir documento PDF</label>
      <div className="upload-controls">
        <input id="document-file" name="file" type="file" accept="application/pdf,.pdf"
          required disabled={uploading} />
        <button type="submit" disabled={uploading}><Icon name="upload" />{uploading ? "Guardando…" : "Subir PDF"}</button>
      </div>
      <p className="form-help">El original se conserva sin modificar. Solo se admiten documentos PDF.</p>
      {uploading && <Skeleton rows={1} label="Guardando documento" />}
    </form>}
    {message && <p className={uploadSucceeded ? "document-message" : "error"}
      role={uploadSucceeded ? "status" : "alert"} data-tone={uploadSucceeded ? undefined : "alert"}><Icon name={uploadSucceeded ? "check" : "alert"} />{message}</p>}
    {documents === null ? <Skeleton rows={4} label="Cargando documentos" />
      : documents.length === 0 ? <div className="empty-inline"><Icon name="file" />
        <strong>Todavía no hay documentos.</strong><p>{canEdit
          ? "Sube un PDF con el control de arriba o envíalo al buzón de ingesta con la referencia de este expediente."
          : "No se han incorporado documentos a este expediente."}</p></div>
      : <table className="documents-table">
        <caption className="sr-only">Documentos del expediente</caption>
        <thead><tr><th scope="col">Documento</th><th scope="col" className="numeric-cell">Tamaño</th>
          <th scope="col" className="numeric-cell">Páginas</th><th scope="col">Procesamiento</th>
          <th scope="col">OCR</th><th scope="col"><span className="sr-only">Acciones</span></th></tr></thead>
        <tbody>{documents.map((item) => <DocumentRow key={item.id} document={item}
          expanded={textDocumentId === item.id}
          toggle={() => setTextDocumentId((current) => current === item.id ? null : item.id)}
          onUnauthorized={onUnauthorized} />)}</tbody>
      </table>}
  </section>;
}

function DocumentRow({ document: item, expanded, toggle, onUnauthorized }: {
  document: Document;
  expanded: boolean;
  toggle: () => void;
  onUnauthorized: () => void;
}) {
  const readable = item.status === "PROCESSED";
  return <>
    <tr className="document-table-row">
      <td className="document-filename"><a href={`${apiOrigin}/api/documents/${item.id}/download`}>
        <Icon name="file" />{item.originalFilename}</a>
        <time dateTime={item.createdAt}>{dateTime(item.createdAt)}</time></td>
      <td data-label="Tamaño" className="numeric-cell">{fileSize(item.fileSize)}</td>
      <td data-label="Páginas" className="numeric-cell">{item.pageCount ?? "Pendiente"}</td>
      <td data-label="Procesamiento"><span className={`status-label status-${item.status.toLowerCase()}`} data-tone={item.status === "ERROR" ? "alert" : undefined}>
        {item.status === "ERROR" && <Icon name="alert" />}{label(statusLabels, item.status)}</span></td>
      <td data-label="OCR">{readable ? <span className="document-ocr-help">Consultar por página</span> : "Pendiente de lectura"}</td>
      <td className="document-actions">{readable && <button type="button" className="secondary-button"
        aria-expanded={expanded} aria-controls={`document-text-${item.id}`} onClick={toggle}>
        {expanded ? "Ocultar texto" : "Ver texto"}<Icon name={expanded ? "chevron-down" : "chevron-right"} /></button>}</td>
    </tr>
    {(item.processingError || expanded) && <tr className="document-expanded-row"><td colSpan={6}>
      {item.processingError && <p className="error" role="alert" data-tone="alert"><Icon name="alert" />{item.processingError}</p>}
      {expanded && <div id={`document-text-${item.id}`} className="document-expanded-content">
        <ExtractedText documentId={item.id} onUnauthorized={onUnauthorized} />
      </div>}
    </td></tr>}
  </>;
}
