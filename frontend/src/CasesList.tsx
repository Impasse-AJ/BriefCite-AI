import { useMemo, useState } from "react";
import { dateOnly, label, matterLabels, statusLabels } from "./format";
import { currentStage, nextMilestone } from "./caseOverview";
import type { Case, Client, StageTemplate, Tracking } from "./types";
export function CasesList({ cases, navigate, clients = [], trackingByCase = {}, templates = [] }: {
  cases: Case[]; navigate: (reference: string) => void; clients?: Client[];
  trackingByCase?: Record<string, Tracking>; templates?: StageTemplate[];
}) {
  const [query, setQuery] = useState("");
  const [filter, setFilter] = useState<"ALL" | "ACTIVE" | "CLOSED">("ALL");
  const clientById = useMemo(() => new Map(clients.map((client) => [client.id, `${client.firstName} ${client.lastName}`])), [clients]);
  const visible = useMemo(() => {
    const needle = query.trim().toLocaleLowerCase("es");
    return cases.filter((item) => (filter === "ALL" || item.status === filter) && (!needle || `${item.reference} ${item.title} ${clientById.get(item.clientId) ?? ""} ${label(matterLabels, item.caseType)}`.toLocaleLowerCase("es").includes(needle)));
  }, [cases, filter, query, clientById]);
  return <><div className="page-heading"><div><h1>Expedientes</h1><p>Asuntos a los que tienes acceso.</p></div><span className="page-count">{cases.length} {cases.length === 1 ? "expediente" : "expedientes"}</span></div>
    <div className="case-tools"><label className="search-field"><span>Buscar expediente</span><input type="search" value={query} placeholder="Referencia, cliente o materia" onChange={(event) => setQuery(event.target.value)}/></label>
      <label className="filter-field"><span>Situación</span><select value={filter} onChange={(event) => setFilter(event.target.value as typeof filter)}><option value="ALL">Todos</option><option value="ACTIVE">En trámite</option><option value="CLOSED">Finalizados</option></select></label></div>
    {visible.length === 0 ? <div className="empty-state"><h2>{cases.length ? "Ningún expediente coincide" : "No tienes expedientes asignados"}</h2><p>{cases.length ? "Prueba otra referencia, cliente o materia, o cambia el filtro de situación." : "Pide al administrador que te conceda acceso a los expedientes del despacho."}</p>
      {cases.length > 0 && <button className="secondary-button" onClick={() => { setQuery(""); setFilter("ALL"); }}>Limpiar filtros</button>}</div>
      : <table className="data-table cases-table"><thead><tr><th scope="col">Referencia</th><th scope="col">Cliente</th><th scope="col">Materia</th><th scope="col">Fase</th><th scope="col">Próximo hito</th></tr></thead><tbody>{visible.map((item) => {
        const tracking = trackingByCase[item.id], next = nextMilestone(tracking);
        return <tr key={item.id}><td data-label="Referencia"><button className="table-action work-reference" onClick={() => navigate(item.reference)}>{item.reference}</button><small>{label(statusLabels, item.status)}</small></td>
          <td data-label="Cliente"><span className="case-client">{clientById.get(item.clientId) ?? "Cliente no disponible"}</span></td><td data-label="Materia">{label(matterLabels, item.caseType)}</td>
          <td data-label="Fase">{currentStage(tracking, templates)}</td><td data-label="Próximo hito" className="wide-cell">{next ? <><span className="action-title">{next.title}</span>{next.date && <time className="exact-date" dateTime={next.date}>{dateOnly(next.date)}</time>}</> : tracking ? "Sin siguiente actuación definida" : "Consultar ficha"}</td></tr>;
      })}</tbody></table>}</>;
}
