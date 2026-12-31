import { useState } from "react";
import { attentionLabels, dateOnly, dueRelative, label, matterLabels, sinceRelative, waitingForLabel } from "./format";
import { currentStage } from "./caseOverview";
import { Icon } from "./Icon";
import { Skeleton } from "./Skeleton";
import type { AttentionItem, Dashboard as DashboardData, StageTemplate, Tracking } from "./types";
const PAGE_SIZE = 5;
export function Dashboard({ dashboard, navigate, openCases, registerResponse, responseLoadingCaseId,
  trackingByCase = {}, templates = [] }: {
  dashboard: DashboardData | null; navigate: (reference: string) => void; openCases: () => void;
  registerResponse: (item: AttentionItem) => void; responseLoadingCaseId: string | null;
  trackingByCase?: Record<string, Tracking>; templates?: StageTemplate[];
}) {
  const [page, setPage] = useState(0);
  if (dashboard === null) return <Skeleton label="Cargando el panel…" rows={5}/>;
  const milestones = [...dashboard.requiresAction].sort((a, b) =>
    (a.dueAt ? Date.parse(a.dueAt) : Infinity) - (b.dueAt ? Date.parse(b.dueAt) : Infinity));
  const pageCount = Math.max(1, Math.ceil(milestones.length / PAGE_SIZE));
  const current = Math.min(page, pageCount - 1);
  const visible = milestones.slice(current * PAGE_SIZE, (current + 1) * PAGE_SIZE);
  return <>
    <div className="page-heading dashboard-heading"><div><h1>Panel del despacho</h1><p>Qué requiere actuación y en qué expediente.</p></div>
      <button type="button" className="secondary-button" onClick={openCases}>Ver expedientes <Icon name="arrow-right"/></button></div>
    <p className="dashboard-summary" aria-label="Resumen del panel"><span><strong>{dashboard.requiresAction.length}</strong> {dashboard.requiresAction.length === 1 ? "requiere" : "requieren"} actuación</span>
      <span><strong>{dashboard.waiting.length}</strong> {dashboard.waiting.length === 1 ? "espera abierta" : "esperas abiertas"}</span><span><strong>{dashboard.withoutNextStep.length}</strong> sin siguiente actuación</span></p>
    <section className="dashboard-section" aria-labelledby="milestone-heading">
      <div className="dashboard-section-heading"><div><h2 id="milestone-heading">Próximos hitos</h2><p>Ordenados por fecha; las comunicaciones sin vencimiento aparecen al final.</p></div></div>
      {visible.length === 0 ? <div className="empty-state">No hay hitos pendientes. Consulta los expedientes para revisar su seguimiento.</div>
        : <table className="data-table hitos-table"><thead><tr><th scope="col">Fecha</th><th scope="col">Expediente</th><th scope="col">Actuación y trámite</th>
          <th scope="col">Estado</th><th scope="col"><span className="sr-only">Acciones</span></th></tr></thead><tbody>{visible.map((item, index) => {
          const overdue = item.category.endsWith("OVERDUE"), deadline = item.category.includes("DEADLINE"), client = item.category === "CLIENT_UNANSWERED";
          return <tr key={`${item.category}-${item.itemId ?? item.caseId}-${index}`}>
            <td data-label="Fecha"><span className={overdue ? "overdue" : item.dueAt ? "warning-text" : ""} data-tone={overdue ? "alert" : undefined}>{overdue && <Icon name="alert" />}{item.dueAt ? dueRelative(item.dueAt) : item.sinceAt ? sinceRelative(item.sinceAt) : "Sin fecha"}</span>
              {(item.dueAt || item.sinceAt) && <time className="exact-date" dateTime={item.dueAt ?? item.sinceAt!}>{dateOnly(item.dueAt ?? item.sinceAt!)}</time>}</td>
            <td data-label="Expediente"><button className="table-action work-reference" onClick={() => navigate(item.caseReference)}>{item.caseReference}</button></td>
            <td data-label="Actuación y trámite" className="wide-cell"><strong>{item.title}</strong><small>{currentStage(trackingByCase[item.caseId], templates)}</small></td>
            <td data-label="Estado"><span className={`row-state ${overdue ? "overdue" : item.dueAt || client ? "upcoming" : ""}`} data-tone={overdue ? "alert" : undefined}><Icon name={overdue ? "alert" : "clock"}/>{label(attentionLabels, item.category)}</span>
              {deadline && <span className={`verification ${item.verified ? "verified" : "unverified"}`} data-tone={!item.verified && overdue ? "alert" : undefined}><Icon name={item.verified ? "check" : "alert"}/>{item.verified ? "Plazo verificado" : "Plazo sin verificar"}</span>}</td>
            <td data-label="Acciones">{client ? <button type="button" className="quick-response-button" disabled={responseLoadingCaseId === item.caseId} onClick={() => registerResponse(item)}>
              {responseLoadingCaseId === item.caseId ? "Cargando…" : "Registrar respuesta"}</button> : <button className="table-action" onClick={() => navigate(item.caseReference)} aria-label={`Abrir ${item.caseReference}`}>Abrir expediente <Icon name="chevron-right"/></button>}</td>
          </tr>;
        })}</tbody></table>}
      {pageCount > 1 && <div className="pagination"><span>{current * PAGE_SIZE + 1}–{Math.min((current + 1) * PAGE_SIZE, milestones.length)} de {milestones.length}</span>
        <button className="secondary-button" disabled={current === 0} onClick={() => setPage(current - 1)} aria-label="Hitos anteriores"><Icon name="chevron-left"/></button>
        <button className="secondary-button" disabled={current + 1 >= pageCount} onClick={() => setPage(current + 1)} aria-label="Más hitos"><Icon name="chevron-right"/></button></div>}
    </section>
    <div className="dashboard-grid"><section className="dashboard-section"><div className="dashboard-section-heading"><h2>Esperando <span className="page-count">({dashboard.waiting.length})</span></h2></div>
      {dashboard.waiting.length === 0 ? <div className="empty-state">No hay esperas abiertas.</div> : dashboard.waiting.map((item) => <div className="dashboard-mini-row waiting-row" key={item.id}><div>
        <button className="table-action work-reference" onClick={() => navigate(item.caseReference)}>{item.caseReference}</button><p>{item.description}</p>
        <small>Se espera {waitingForLabel(item.waitingFor)} · desde {dateOnly(item.startedAt)}</small></div><div><span className={item.overdue ? "overdue row-state" : "row-state upcoming"} data-tone={item.overdue ? "alert" : undefined}>{item.overdue && <Icon name="alert"/>}
          {item.expectedAt ? item.overdue ? "Fecha superada" : "Respuesta pendiente" : "Sin fecha prevista"}</span>{item.expectedAt && <time className="exact-date" dateTime={item.expectedAt}>{dateOnly(item.expectedAt)}</time>}</div></div>)}
    </section><section className="dashboard-section"><div className="dashboard-section-heading"><h2>Sin siguiente actuación <span className="page-count">({dashboard.withoutNextStep.length})</span></h2></div>
      {dashboard.withoutNextStep.length === 0 ? <div className="empty-state">Todos los expedientes activos tienen una actuación, espera o plazo abierto.</div> : dashboard.withoutNextStep.map((item) => <div className="dashboard-mini-row" key={item.caseId}><div>
        <button className="table-action work-reference" onClick={() => navigate(item.caseReference)}>{item.caseReference}</button><p>{item.caseTitle}</p><small>{label(matterLabels, item.matter)}</small></div>
        <button className="table-action" onClick={() => navigate(item.caseReference)}>Revisar <Icon name="chevron-right"/></button></div>)}
    </section></div><p className="calculated-at">Información actualizada el {dateOnly(dashboard.calculatedAt)}.</p>
  </>;
}
