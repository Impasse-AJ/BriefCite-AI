import { useEffect, useMemo, useState, type FormEvent } from "react";
import { api, ApiError, friendlyError } from "./api";
import { DocumentsSection } from "./DocumentsSection";
import { Modal } from "./Modal";
import { Icon } from "./Icon";
import { Skeleton } from "./Skeleton";
import "./case-detail.css";
import { SummarySection } from "./SummarySection";
import {
  actionKindLabels,
  assessmentLabels,
  channelLabels,
  dateOnly,
  dateTime,
  deadlineTypeLabels,
  dueRelative,
  label,
  matterLabels,
  MadridDateError,
  sinceRelative,
  statusLabels,
  terminationLabels,
  toIso,
  waitingForLabel,
  waitingForLabels,
} from "./format";
import type {
  Action,
  Case,
  Client,
  Communication,
  Deadline,
  Document,
  OpenItem,
  ResponseRegistration,
  Stage,
  StageTemplate,
  Tracking,
  User,
  Wait,
} from "./types";

type Mutation = (path: string, body?: unknown) => Promise<void>;

function FormError({ message }: { message: string }) {
  return message ? <p className="error" role="alert" data-tone="alert"><Icon name="alert" />{message}</p> : null;
}

function DialogActions({ children }: { children: React.ReactNode }) {
  return <div className="dialog-actions">{children}</div>;
}

function ChangeStageDialog({ caseId, stages, templates, mutate, close }: {
  caseId: string;
  stages: Stage[];
  templates: StageTemplate[];
  mutate: Mutation;
  close: () => void;
}) {
  const active = stages.filter((stage) => ["IN_PROGRESS", "SUSPENDED"].includes(stage.status));
  const [stageType, setStageType] = useState(templates[0]?.type ?? "");
  const [previousStageId, setPreviousStageId] = useState(active[0]?.id ?? "");
  const [result, setResult] = useState("");
  const [notes, setNotes] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      await mutate(`/api/cases/${caseId}/stages`, {
        stageType,
        status: "IN_PROGRESS",
        reviewAt: null,
        notes: notes || null,
        previousStageId: previousStageId || null,
        previousResult: previousStageId ? result : null,
      });
      close();
    } catch (cause) {
      setError(friendlyError(cause, "No se pudo cambiar el trámite."));
    } finally {
      setBusy(false);
    }
  }

  return <Modal title="Cambiar de trámite" onClose={close}
    intro="Cierra el trámite anterior y abre el siguiente en una sola operación. También puedes abrir una vía paralela.">
    <form className="dialog-form" onSubmit={submit}>
      <label>Nuevo trámite<select value={stageType} onChange={(event) => setStageType(event.target.value)} required>
        {templates.map((template) => <option value={template.type} key={template.type}>
          {template.label}</option>)}
      </select></label>
      <label>Trámite que termina<select value={previousStageId}
        onChange={(event) => setPreviousStageId(event.target.value)}>
        <option value="">Ninguno — abrir una vía paralela</option>
        {active.map((stage) => <option value={stage.id} key={stage.id}>
          {templates.find((template) => template.type === stage.stageType)?.label ?? stage.authority}
        </option>)}
      </select></label>
      {previousStageId && <label>Resultado del trámite anterior<textarea value={result}
        onChange={(event) => setResult(event.target.value)} required rows={3}
        placeholder="Qué ocurrió y por qué se da por terminado" /></label>}
      <label>Nota del nuevo trámite <span className="optional">opcional</span>
        <textarea value={notes} onChange={(event) => setNotes(event.target.value)} rows={2} /></label>
      <FormError message={error} />
      <DialogActions><button type="button" className="secondary-button" onClick={close}>Volver</button>
        <button type="submit" disabled={busy || !stageType}>{busy ? "Guardando…" : "Cambiar de trámite"}</button>
      </DialogActions>
    </form>
  </Modal>;
}

export function ResponseDialog({ caseId, pending, mutate, close }: {
  caseId: string;
  pending: Communication[];
  mutate: Mutation;
  close: () => void;
}) {
  const [selected, setSelected] = useState(() => pending.map((item) => item.id));
  const [channel, setChannel] = useState("EMAIL");
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  function toggle(id: string) {
    setSelected((current) => current.includes(id)
      ? current.filter((item) => item !== id) : [...current, id]);
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      await mutate(`/api/cases/${caseId}/responses`, {
        respondedAt: null,
        channel,
        communicationIds: selected,
        note: note || null,
      });
      close();
    } catch (cause) {
      setError(friendlyError(cause, "No se pudo registrar la respuesta."));
    } finally {
      setBusy(false);
    }
  }

  return <Modal title="Registrar respuesta" onClose={close}
    intro="Esta marca sirve para organizar el expediente. No crea ni envía un correo.">
    <form className="dialog-form" onSubmit={submit}>
      <fieldset><legend>Comunicaciones atendidas</legend>
        <div className="checkbox-list">{pending.map((item) => <label className="check-row" key={item.id}>
          <input type="checkbox" checked={selected.includes(item.id)} onChange={() => toggle(item.id)} />
          <span><strong>{item.subject || "Comunicación sin asunto"}</strong>
            <small>{dateTime(item.occurredAt)} · {item.sender || "Remitente no indicado"}</small></span>
        </label>)}</div>
      </fieldset>
      <label>Canal de la respuesta<select value={channel} onChange={(event) => setChannel(event.target.value)}>
        {Object.entries(channelLabels).map(([value, text]) => <option value={value} key={value}>{text}</option>)}
      </select></label>
      <label>Nota <span className="optional">opcional</span><textarea value={note}
        onChange={(event) => setNote(event.target.value)} rows={3}
        placeholder="Qué se comunicó al cliente" /></label>
      <FormError message={error} />
      <DialogActions><button type="button" className="secondary-button" onClick={close}>Volver</button>
        <button type="submit" disabled={busy || selected.length === 0}>
          {busy ? "Guardando…" : "Registrar respuesta"}</button></DialogActions>
    </form>
  </Modal>;
}

function CloseCaseDialog({ caseItem, mutate, close }: {
  caseItem: Case;
  mutate: Mutation;
  close: () => void;
}) {
  const [assessment, setAssessment] = useState("FAVORABLE");
  const [terminationType, setTerminationType] = useState("RESOLUTION");
  const [reason, setReason] = useState("");
  const [otherExplanation, setOtherExplanation] = useState("");
  const [step, setStep] = useState<"form" | "confirm" | "pending">("form");
  const [openItems, setOpenItems] = useState<OpenItem[]>([]);
  const [acceptCancellation, setAcceptCancellation] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const payload = (cancelOpenItems: boolean) => ({
    assessment,
    terminationType,
    reason,
    otherExplanation: terminationType === "OTHER" ? otherExplanation : null,
    cancelOpenItems,
  });

  async function finish(cancelOpenItems: boolean) {
    setBusy(true);
    setError("");
    try {
      await mutate(`/api/cases/${caseItem.id}/close`, payload(cancelOpenItems));
      close();
    } catch (cause) {
      if (cause instanceof ApiError && cause.code === "case_has_open_items") {
        setOpenItems(cause.openItems);
        setStep("pending");
      } else setError(friendlyError(cause, "No se pudo cerrar el expediente."));
    } finally {
      setBusy(false);
    }
  }

  function review(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError("");
    setStep("confirm");
  }

  const itemType: Record<string, string> = {
    ACTION: "Actuación",
    DEADLINE: "Vencimiento",
    WAIT: "Espera",
  };

  return <Modal title="Cerrar expediente" onClose={close} wide>
    {step === "form" && <form className="dialog-form" onSubmit={review}>
      <div className="form-grid">
        <label>Valoración<select value={assessment} onChange={(event) => setAssessment(event.target.value)}>
          {Object.entries(assessmentLabels).map(([value, text]) => <option value={value} key={value}>{text}</option>)}
        </select></label>
        <label>Forma de terminación<select value={terminationType}
          onChange={(event) => setTerminationType(event.target.value)}>
          {Object.entries(terminationLabels).map(([value, text]) => <option value={value} key={value}>{text}</option>)}
        </select></label>
      </div>
      {terminationType === "OTHER" && <label>Explica la forma de terminación<textarea
        value={otherExplanation} onChange={(event) => setOtherExplanation(event.target.value)}
        required rows={2} /></label>}
      <label>¿Por qué terminó así?<textarea value={reason} onChange={(event) => setReason(event.target.value)}
        required rows={5} placeholder="Conclusión del asunto y razones del resultado" /></label>
      <p className="form-help">Este motivo quedará visible en el resultado del expediente.</p>
      <DialogActions><button type="button" className="secondary-button" onClick={close}>Cancelar</button>
        <button type="submit" className="danger-button">Revisar cierre</button></DialogActions>
    </form>}

    {step === "confirm" && <div className="confirmation-step">
      <div className="warning-panel"><strong>Confirma que quieres cerrar este expediente</strong>
        <p>Después del cierre no se podrán añadir nuevas actuaciones ni trámites.</p></div>
      <dl className="result-summary"><div><dt>Valoración</dt><dd>{label(assessmentLabels, assessment)}</dd></div>
        <div><dt>Terminación</dt><dd>{label(terminationLabels, terminationType)}</dd></div>
        <div><dt>Motivo</dt><dd>{reason}</dd></div></dl>
      <FormError message={error} />
      <DialogActions><button type="button" className="secondary-button" onClick={() => setStep("form")}>Corregir</button>
        <button type="button" className="danger-button" disabled={busy} onClick={() => finish(false)}>
          {busy ? "Cerrando…" : "Confirmar cierre"}</button></DialogActions>
    </div>}

    {step === "pending" && <div className="confirmation-step">
      <div className="warning-panel strong-warning" data-tone="alert"><strong><Icon name="alert" /> El expediente todavía tiene elementos pendientes</strong>
        <p>Revísalos antes de decidir. El expediente sigue en trámite y no se ha cambiado nada.</p></div>
      <ul className="open-items-list">{openItems.map((item) => <li key={item.id}>
        <span><strong>{itemType[item.type] ?? "Pendiente"}</strong>{item.title}</span>
        <span>{item.dueAt ? <>{dueRelative(item.dueAt)}<small>{dateOnly(item.dueAt)}</small></> : "Sin fecha"}</span>
      </li>)}</ul>
      <label className="destructive-check"><input type="checkbox" checked={acceptCancellation}
        onChange={(event) => setAcceptCancellation(event.target.checked)} />
        <span>Entiendo que todas estas actuaciones, esperas y vencimientos se marcarán como anulados.</span>
      </label>
      <FormError message={error} />
      <DialogActions><button type="button" className="secondary-button" onClick={close}>Mantener en trámite</button>
        <button type="button" className="danger-button" disabled={busy || !acceptCancellation}
          onClick={() => finish(true)}>{busy ? "Cerrando…" : "Cancelar lo pendiente y cerrar"}</button>
      </DialogActions>
    </div>}
  </Modal>;
}

function AddWorkDialog({ mode, caseId, user, mutate, close }: {
  mode: "action" | "deadline" | "wait";
  caseId: string;
  user: User;
  mutate: Mutation;
  close: () => void;
}) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const titles = { action: "Nueva actuación", deadline: "Nuevo vencimiento", wait: "Nueva espera" };

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    setBusy(true);
    setError("");
    try {
      if (mode === "action") {
        await mutate(`/api/cases/${caseId}/actions`, {
          title: data.get("title"),
          kind: data.get("kind"),
          assigneeId: data.get("assigned") ? user.id : null,
          dueAt: toIso(String(data.get("dueAt") || "")),
          sourceDocumentId: null,
          notes: data.get("notes") || null,
        });
      } else if (mode === "deadline") {
        await mutate(`/api/cases/${caseId}/deadlines`, {
          title: data.get("title"),
          deadlineType: data.get("deadlineType"),
          dueAt: toIso(String(data.get("dueAt"))),
          source: data.get("source"),
          calculationExplanation: data.get("calculationExplanation"),
          sourceDocumentId: null,
          verified: Boolean(data.get("verified")),
        });
      } else {
        await mutate(`/api/cases/${caseId}/waits`, {
          waitingFor: data.get("waitingFor"),
          description: data.get("description"),
          startedAt: null,
          expectedAt: toIso(String(data.get("expectedAt") || "")),
          sourceActionId: null,
          notes: data.get("notes") || null,
        });
      }
      close();
    } catch (cause) {
      setError(cause instanceof MadridDateError ? cause.message
        : friendlyError(cause, `No se pudo guardar ${mode === "wait" ? "la espera" : "el elemento"}.`));
    } finally {
      setBusy(false);
    }
  }

  return <Modal title={titles[mode]} onClose={close}>
    <form className="dialog-form" onSubmit={submit}>
      {mode === "action" && <>
        <label>Actuación<input name="title" required placeholder="Ej.: Preparar escrito de alegaciones" /></label>
        <div className="form-grid"><label>Tipo<select name="kind" defaultValue="FILING">
          {Object.entries(actionKindLabels).map(([value, text]) => <option value={value} key={value}>{text}</option>)}
        </select></label><label>Vencimiento <span className="optional">opcional</span>
          <input name="dueAt" type="datetime-local" /><small>Hora de Madrid</small></label></div>
        <label className="inline-check"><input name="assigned" type="checkbox" defaultChecked />
          Asignarme esta actuación</label>
        <label>Nota <span className="optional">opcional</span><textarea name="notes" rows={2} /></label>
      </>}
      {mode === "deadline" && <>
        <label>Vencimiento<input name="title" required placeholder="Ej.: Plazo para presentar alegaciones" /></label>
        <div className="form-grid"><label>Tipo<select name="deadlineType" defaultValue="PRECLUSIVE">
          {Object.entries(deadlineTypeLabels).map(([value, text]) => <option value={value} key={value}>{text}</option>)}
        </select></label><label>Fecha y hora<input name="dueAt" type="datetime-local" required /><small>Hora de Madrid</small></label></div>
        <label>Fuente<input name="source" required placeholder="Resolución o comunicación que fija el plazo" /></label>
        <label>Explicación del cálculo<textarea name="calculationExplanation" rows={3} required
          placeholder="Cómo se ha obtenido esta fecha" /></label>
        <label className="inline-check"><input name="verified" type="checkbox" />
          He comprobado personalmente este vencimiento</label>
      </>}
      {mode === "wait" && <>
        <label>Quién debe responder<select name="waitingFor" defaultValue="CLIENT">
          {Object.entries(waitingForLabels).map(([value, text]) => <option value={value} key={value}>
            {text.charAt(0).toUpperCase() + text.slice(1)}</option>)}
        </select></label>
        <label>Qué se espera<textarea name="description" rows={3} required
          placeholder="Ej.: Documentación solicitada al cliente" /></label>
        <label>Fecha prevista <span className="optional">opcional</span>
          <input name="expectedAt" type="datetime-local" /><small>Hora de Madrid</small></label>
        <label>Nota <span className="optional">opcional</span><textarea name="notes" rows={2} /></label>
      </>}
      <FormError message={error} />
      <DialogActions><button type="button" className="secondary-button" onClick={close}>Cancelar</button>
        <button type="submit" disabled={busy}>{busy ? "Guardando…" : "Guardar"}</button></DialogActions>
    </form>
  </Modal>;
}

function elapsedMilliseconds(startedAt: string | null, endedAt: string | null, ongoing: boolean) {
  if (!startedAt || (!endedAt && !ongoing)) return null;
  const start = new Date(startedAt).getTime();
  const end = endedAt ? new Date(endedAt).getTime() : Date.now();
  return Number.isFinite(start) && Number.isFinite(end) && end >= start ? end - start : null;
}

function DurationBar({ milliseconds, maximum, ongoing = false }: {
  milliseconds: number | null;
  maximum: number;
  ongoing?: boolean;
}) {
  if (milliseconds === null) return null;
  const days = Math.floor(milliseconds / 86_400_000);
  const duration = days === 0 ? "Menos de un día" : `${days} ${days === 1 ? "día" : "días"}`;
  return <div className="duration-measure">
    <span>{duration}{ongoing ? days <= 1 ? " transcurrido" : " transcurridos" : " de duración"}</span>
    <div className="duration-track" aria-hidden="true"><span style={{
      width: `${maximum > 0 ? Math.max(1, milliseconds / maximum * 100) : 1}%`,
    }} /></div>
  </div>;
}

function Timeline({ stages, templates, canEdit, mutate }: {
  stages: Stage[];
  templates: StageTemplate[];
  canEdit: boolean;
  mutate: Mutation;
}) {
  const [error, setError] = useState("");
  async function transition(stage: Stage, action: "start" | "resume") {
    setError("");
    try {
      await mutate(`/api/stages/${stage.id}/${action}`);
    } catch (cause) {
      setError(friendlyError(cause, "No se pudo actualizar el trámite."));
    }
  }
  if (stages.length === 0) return <div className="empty-inline">Todavía no hay trámites registrados. Añade el trámite actual para situar el expediente.</div>;
  const maximumDuration = Math.max(0, ...stages.map((stage) => elapsedMilliseconds(
    stage.startedAt, stage.endedAt, ["IN_PROGRESS", "SUSPENDED"].includes(stage.status)) ?? 0));
  return <><p className="timeline-scale-note">Las barras comparan la duración registrada de los trámites; los abiertos, hasta hoy.</p><div className="timeline">{stages.map((stage) => {
    const template = templates.find((item) => item.type === stage.stageType);
    return <article className={`timeline-item timeline-${stage.status.toLowerCase()}`} key={stage.id}>
      <span className="timeline-dot" aria-hidden="true" />
      <div className="timeline-card"><div className="timeline-title"><div>
        <span className="status-label">{label(statusLabels, stage.status)}</span>
        <h3>{template?.label ?? stage.authority}</h3></div>
        {canEdit && stage.status === "PLANNED" && <button type="button" className="small-button"
          onClick={() => transition(stage, "start")}>Iniciar</button>}
        {canEdit && stage.status === "SUSPENDED" && <button type="button" className="small-button"
          onClick={() => transition(stage, "resume")}>Reanudar</button>}
      </div>
      <p className="timeline-meta">{template?.routeLabel ?? "Vía jurídica"} · {stage.authority}</p>
      {["COMPLETED", "CANCELLED"].includes(stage.status) && stage.startedAt && stage.endedAt
        ? <p><strong>Periodo:</strong> del {dateOnly(stage.startedAt)} al {dateOnly(stage.endedAt)}</p>
        : stage.startedAt && <p>{sinceRelative(stage.startedAt)} · {dateOnly(stage.startedAt)}</p>}
      <DurationBar milliseconds={elapsedMilliseconds(stage.startedAt, stage.endedAt,
        ["IN_PROGRESS", "SUSPENDED"].includes(stage.status))} maximum={maximumDuration}
        ongoing={!stage.endedAt && ["IN_PROGRESS", "SUSPENDED"].includes(stage.status)} />
      {stage.reviewAt && <p className="warning-text">Revisar {dueRelative(stage.reviewAt)} · {dateOnly(stage.reviewAt)}</p>}
      {stage.result && <blockquote>{stage.result}</blockquote>}
      {stage.notes && <p className="muted">{stage.notes}</p>}
      </div>
    </article>;
  })}</div><FormError message={error} /></>;
}

function ClosedItems({ count, children }: { count: number; children: React.ReactNode }) {
  if (count === 0) return null;
  return <details className="closed-items">
    <summary>Cerradas ({count})</summary>
    <div className="item-list">{children}</div>
  </details>;
}

function ClosedItemState({ status, closedAt }: { status: string; closedAt: string | null }) {
  return <p className="closed-item-status">{label(statusLabels, status)}
    {closedAt && <> el <time dateTime={closedAt}>{dateOnly(closedAt)}</time></>}</p>;
}

function ActionsList({ actions, user, canEdit, mutate }: {
  actions: Action[];
  user: User;
  canEdit: boolean;
  mutate: Mutation;
}) {
  const [error, setError] = useState("");
  async function finish(item: Action, cancel: boolean) {
    const prompt = cancel ? "¿Anular esta actuación?" : "¿Marcar esta actuación como terminada?";
    if (!window.confirm(prompt)) return;
    setError("");
    try { await mutate(`/api/actions/${item.id}/${cancel ? "cancel" : "complete"}`); }
    catch (cause) { setError(friendlyError(cause, "No se pudo actualizar la actuación.")); }
  }
  const open = actions.filter((item) => item.status === "OPEN");
  const closed = actions.filter((item) => item.status !== "OPEN");
  const renderItem = (item: Action) => <article className={`tracking-item${item.status !== "OPEN" ? " is-closed" : ""}`} key={item.id}>
    <div className="tracking-item-main"><div className="item-title-line"><strong>{item.title}</strong></div>
      {item.status !== "OPEN" && <ClosedItemState status={item.status} closedAt={item.completedAt} />}
      <p>{label(actionKindLabels, item.kind)} · {item.assigneeId === user.id ? `Responsable: ${user.name}`
        : item.assigneeId ? "Responsable asignado" : "Sin responsable"}</p>
      {item.dueAt && (item.status === "OPEN"
        ? <p className={item.overdue ? "danger-text" : "warning-text"} data-tone={item.overdue ? "alert" : undefined}>{item.overdue && <Icon name="alert" />}<strong>{dueRelative(item.dueAt)}</strong>
          <span className="exact-date">{dateOnly(item.dueAt)}</span></p>
        : <p>Vencimiento previsto: {dateOnly(item.dueAt)}</p>)}
      {item.notes && <p className="muted">{item.notes}</p>}
    </div>
    {canEdit && item.status === "OPEN" && <div className="item-actions">
      <button type="button" className="secondary-button" onClick={() => finish(item, false)}>Marcar terminada</button>
      <button type="button" className="text-action" onClick={() => finish(item, true)}>Anular</button>
    </div>}
  </article>;
  return <>{open.length > 0 ? <div className="item-list">{open.map(renderItem)}</div>
    : <div className="empty-inline">No hay actuaciones pendientes. Añade lo próximo que deba hacer el despacho.</div>}
    <ClosedItems count={closed.length}>{closed.map(renderItem)}</ClosedItems><FormError message={error} /></>;
}

function DeadlinesList({ deadlines, canEdit, mutate }: {
  deadlines: Deadline[];
  canEdit: boolean;
  mutate: Mutation;
}) {
  const [error, setError] = useState("");
  async function operation(item: Deadline, action: "verify" | "complete" | "cancel") {
    if (action === "verify" && !window.confirm(
      "¿Confirmas que has comprobado personalmente la fecha y su cálculo?")) return;
    if (action !== "verify" && !window.confirm(action === "cancel"
      ? "¿Anular este vencimiento?" : "¿Marcar este vencimiento como terminado?")) return;
    setError("");
    try { await mutate(`/api/deadlines/${item.id}/${action}`); }
    catch (cause) { setError(friendlyError(cause, "No se pudo actualizar el vencimiento.")); }
  }
  const open = deadlines.filter((item) => item.status === "OPEN");
  const closed = deadlines.filter((item) => item.status !== "OPEN");
  const renderItem = (item: Deadline) => <article className={`tracking-item deadline-item${item.status !== "OPEN" ? " is-closed" : ""}`} key={item.id}>
    <div className="tracking-item-main"><div className="item-title-line"><strong>{item.title}</strong></div>
      {item.status === "OPEN" ? <p><span className={`verification ${item.verified ? "verified" : "unverified"}`} data-tone={!item.verified && item.overdue ? "alert" : undefined}>
        <Icon name={item.verified ? "check" : "alert"} />{item.verified ? "Plazo verificado" : "Plazo sin verificar"}</span></p>
        : <ClosedItemState status={item.status} closedAt={item.completedAt} />}
      <p>{label(deadlineTypeLabels, item.deadlineType)} · {item.source}</p>
      {item.status === "OPEN" ? <p className={item.overdue ? "danger-text" : "warning-text"} data-tone={item.overdue ? "alert" : undefined}>{item.overdue && <Icon name="alert" />}<strong>{dueRelative(item.dueAt)}</strong>
        <span className="exact-date">{dateTime(item.dueAt)}</span></p>
        : <p>Vencimiento previsto: {dateTime(item.dueAt)}</p>}
      <details><summary>Ver cálculo del vencimiento</summary><p>{item.calculationExplanation}</p></details>
    </div>
    {canEdit && item.status === "OPEN" && <div className="item-actions">
      {!item.verified && <button type="button" className="secondary-button"
        onClick={() => operation(item, "verify")}>Verificar fecha</button>}
      <button type="button" className="secondary-button" onClick={() => operation(item, "complete")}>Terminar</button>
      <button type="button" className="text-action" onClick={() => operation(item, "cancel")}>Anular</button>
    </div>}
  </article>;
  return <>{open.length > 0 ? <div className="item-list">{open.map(renderItem)}</div>
    : <div className="empty-inline">No hay vencimientos pendientes. Añade cada plazo con su fuente y comprueba su cálculo.</div>}
    <ClosedItems count={closed.length}>{closed.map(renderItem)}</ClosedItems><FormError message={error} /></>;
}

function WaitsList({ waits, canEdit, mutate }: {
  waits: Wait[];
  canEdit: boolean;
  mutate: Mutation;
}) {
  const [error, setError] = useState("");
  async function finish(item: Wait, cancel: boolean) {
    if (!window.confirm(cancel ? "¿Anular esta espera?" : "¿Confirmar que se ha recibido la respuesta?")) return;
    setError("");
    try { await mutate(`/api/waits/${item.id}/${cancel ? "cancel" : "received"}`); }
    catch (cause) { setError(friendlyError(cause, "No se pudo actualizar la espera.")); }
  }
  const open = waits.filter((item) => item.status === "OPEN");
  const closed = waits.filter((item) => item.status !== "OPEN");
  const maximumDuration = Math.max(0, ...waits.map((item) => elapsedMilliseconds(
    item.startedAt, item.closedAt, item.status === "OPEN") ?? 0));
  const renderItem = (item: Wait) => <article className={`tracking-item wait-item${item.status !== "OPEN" ? " is-closed" : ""}`} key={item.id}>
    <div className="tracking-item-main"><div className="item-title-line"><strong>{item.description}</strong></div>
      {item.status !== "OPEN" && <ClosedItemState status={item.status} closedAt={item.closedAt} />}
      <p>{item.status === "OPEN" ? "Esperando" : "Espera"} {waitingForLabel(item.waitingFor, item.status === "OPEN" ? "a" : "de")}
        {item.status === "OPEN" ? ` · ${sinceRelative(item.startedAt)}` : item.closedAt
          ? ` · del ${dateOnly(item.startedAt)} al ${dateOnly(item.closedAt)}` : ""}</p>
      <DurationBar milliseconds={elapsedMilliseconds(item.startedAt, item.closedAt, item.status === "OPEN")}
        maximum={maximumDuration} ongoing={item.status === "OPEN"} />
      {item.expectedAt && (item.status === "OPEN"
        ? <p className={item.overdue ? "danger-text" : "warning-text"} data-tone={item.overdue ? "alert" : undefined}>{item.overdue && <Icon name="alert" />}<strong>{dueRelative(item.expectedAt)}</strong>
          <span className="exact-date">{dateOnly(item.expectedAt)}</span></p>
        : <p>Respuesta prevista: {dateOnly(item.expectedAt)}</p>)}
      {item.notes && <p className="muted">{item.notes}</p>}
    </div>
    {canEdit && item.status === "OPEN" && <div className="item-actions">
      <button type="button" className="secondary-button" onClick={() => finish(item, false)}>Respuesta recibida</button>
      <button type="button" className="text-action" onClick={() => finish(item, true)}>Anular</button>
    </div>}
  </article>;
  return <>{open.length > 0 ? <div className="item-list">{open.map(renderItem)}</div>
    : <div className="empty-inline">No hay esperas pendientes. Anota una espera cuando falte una respuesta ajena al despacho.</div>}
    <ClosedItems count={closed.length}>{closed.map(renderItem)}</ClosedItems><FormError message={error} /></>;
}

type HistoryEvent =
  | { type: "communication"; at: string; value: Communication }
  | { type: "response"; at: string; value: ResponseRegistration };

function HistorySubject({ text }: { text: string }) {
  return <>{text.split(/\b(BC-[A-Z0-9]+-\d+)\b/g).map((part, index) =>
    /^BC-[A-Z0-9]+-\d+$/.test(part)
      ? <span className="reference-tag" key={index}>{part}</span> : part)}</>;
}

function History({ tracking, canEdit, mutate }: {
  tracking: Tracking;
  canEdit: boolean;
  mutate: Mutation;
}) {
  const [error, setError] = useState("");
  const answered = new Set(tracking.responses.filter((item) => !item.undoneAt)
    .flatMap((item) => item.communicationIds));
  const events: HistoryEvent[] = [
    ...tracking.communications.map((value): HistoryEvent => ({ type: "communication", at: value.occurredAt, value })),
    ...tracking.responses.map((value): HistoryEvent => ({ type: "response", at: value.respondedAt, value })),
  ].sort((left, right) => new Date(right.at).getTime() - new Date(left.at).getTime());

  async function undo(item: ResponseRegistration) {
    if (!window.confirm("¿Deshacer esta marca de respuesta? Las comunicaciones volverán a aparecer como pendientes.")) return;
    setError("");
    try { await mutate(`/api/responses/${item.id}/undo`, { note: "Deshecho desde la ficha del expediente" }); }
    catch (cause) { setError(friendlyError(cause, "No se pudo deshacer el registro.")); }
  }

  if (events.length === 0) return <div className="empty-inline">Todavía no hay comunicaciones.</div>;
  return <><div className="history-list">{events.map((event) => event.type === "communication"
    ? <article className="history-entry" key={`communication-${event.value.id}`}>
      <span className="history-icon" aria-hidden="true"><Icon name="file" /></span>
      <div><div className="history-title"><strong><HistorySubject text={event.value.subject || "Comunicación sin asunto"} /></strong>
        {event.value.direction === "INBOUND" && <span className={`response-state ${answered.has(event.value.id) ? "answered" : "pending-response"}`}>
          {answered.has(event.value.id) ? "Atendida" : "Pendiente de respuesta"}</span>}</div>
        <p>{event.value.direction === "INBOUND" ? "Recibida" : "Enviada"} por {label(channelLabels, event.value.channel)}
          {event.value.sender && ` · ${event.value.sender}`}</p>
        {event.value.summary && <p className="muted">{event.value.summary}</p>}
        <time>{dateTime(event.value.occurredAt)}</time></div>
    </article>
    : <article className={`history-entry response-entry${event.value.undoneAt ? " undone-entry" : ""}`}
      key={`response-${event.value.id}`}>
      <span className="history-icon response-icon" aria-hidden="true"><Icon name="check" /></span>
      <div><div className="history-title"><strong>Respuesta registrada</strong>
        {event.value.undoneAt && <span className="status-label status-cancelled">Deshecha</span>}</div>
        <p>{label(channelLabels, event.value.channel)} · {event.value.communicationIds.length}
          {event.value.communicationIds.length === 1 ? " comunicación atendida" : " comunicaciones atendidas"}</p>
        {event.value.note && <p className="muted">{event.value.note}</p>}
        <time>{dateTime(event.value.respondedAt)}</time>
        {canEdit && !event.value.undoneAt && <button type="button" className="text-action"
          onClick={() => undo(event.value)}>Deshacer marca</button>}</div>
    </article>)}</div><FormError message={error} /></>;
}

export function CaseDetail({ caseItem, client, documents, tracking, templates, user,
  onRefresh, onUnauthorized }: {
  caseItem: Case;
  client: Client | null;
  documents: Document[] | null;
  tracking: Tracking | null;
  templates: StageTemplate[];
  user: User;
  onRefresh: () => void;
  onUnauthorized: () => void;
}) {
  const [dialog, setDialog] = useState<"stage" | "response" | "close" | "action" | "deadline" | "wait" | null>(null);
  const [activeView, setActiveView] = useState<"summary" | "documents" | "tracking">("summary");
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");
  const canEdit = caseItem.status === "ACTIVE";

  useEffect(() => setActiveView("summary"), [caseItem.id]);

  const activeStages = tracking?.stages.filter((stage) => ["IN_PROGRESS", "SUSPENDED"].includes(stage.status)) ?? [];
  const openActions = tracking?.actions.filter((item) => item.status === "OPEN") ?? [];
  const nextAction = [...openActions].sort((left, right) => {
    if (!left.dueAt) return 1;
    if (!right.dueAt) return -1;
    return new Date(left.dueAt).getTime() - new Date(right.dueAt).getTime();
  })[0];
  const openWaits = tracking?.waits.filter((item) => item.status === "OPEN") ?? [];
  const answeredIds = useMemo(() => new Set((tracking?.responses ?? [])
    .filter((item) => !item.undoneAt).flatMap((item) => item.communicationIds)), [tracking]);
  const pendingCommunications = (tracking?.communications ?? [])
    .filter((item) => item.direction === "INBOUND" && !answeredIds.has(item.id));

  async function mutate(path: string, body?: unknown) {
    setError("");
    try {
      await api(path, { method: "POST", body: body === undefined ? undefined : JSON.stringify(body) });
      setNotice("Cambio guardado correctamente.");
      onRefresh();
    } catch (cause) {
      if (cause instanceof ApiError && cause.status === 401) onUnauthorized();
      throw cause;
    }
  }

  const stageName = (stage: Stage) => templates.find((item) => item.type === stage.stageType)?.label
    ?? "Trámite jurídico";

  const views = ["summary", "documents", "tracking"] as const;
  function moveTab(event: React.KeyboardEvent<HTMLButtonElement>) {
    if (!["ArrowLeft", "ArrowRight", "Home", "End"].includes(event.key)) return;
    event.preventDefault();
    const index = views.indexOf(activeView);
    const next = event.key === "Home" ? views[0] : event.key === "End" ? views[2]
      : views[(index + (event.key === "ArrowRight" ? 1 : -1) + views.length) % views.length];
    setActiveView(next);
    window.requestAnimationFrame(() => document.getElementById(`${next}-tab`)?.focus());
  }

  return <div className="case-workspace">
    <header className="case-hero">
      <div className="case-hero-main">
        <h1>{client ? `${client.firstName} ${client.lastName}` : caseItem.title}</h1>
        <p className="case-metadata">
          <span className="reference-tag">{caseItem.reference}</span>
          <span>{label(matterLabels, caseItem.caseType)}</span>
          <span>{activeStages.length ? activeStages.map(stageName).join(" · ") : "Sin trámite en curso"}</span>
          <span>Contraparte no registrada</span>
          <span className={`case-status case-${caseItem.status.toLowerCase()}`}>
            {label(statusLabels, caseItem.status)}</span>
        </p>
        <p className="case-next-milestone"><strong>Próximo hito:</strong> {nextAction?.title ?? "Sin actuación abierta"}
          {nextAction?.dueAt && <> · <span className={nextAction.overdue ? "danger-text" : "warning-text"} data-tone={nextAction.overdue ? "alert" : undefined}>{nextAction.overdue && <Icon name="alert" />} {dueRelative(nextAction.dueAt)} · {dateOnly(nextAction.dueAt)}</span></>}</p>
      </div>
      {canEdit && <div className="hero-actions">
        <button type="button" className="secondary-button" onClick={() => setDialog("stage")}>Cambiar de trámite</button>
        <button type="button" className="secondary-button" onClick={() => setDialog("close")}>Cerrar expediente</button>
      </div>}
    </header>
    {notice && <p className="success-message" role="status"><Icon name="check" />{notice}<button type="button"
      aria-label="Cerrar aviso" className="icon-button" onClick={() => setNotice("")}><Icon name="close" /></button></p>}
    {error && <p className="error" role="alert" data-tone="alert"><Icon name="alert" />{error}</p>}

    <div className="case-tabs" role="tablist" aria-label="Vista del expediente">
      {views.map((view) => <button type="button" role="tab" key={view} id={`${view}-tab`}
        aria-controls={view === "summary" ? "resumen" : `${view}-panel`}
        aria-selected={activeView === view} tabIndex={activeView === view ? 0 : -1}
        className={activeView === view ? "case-tab-active" : ""}
        onKeyDown={moveTab} onClick={() => setActiveView(view)}>
        {view === "summary" ? "Resumen" : view === "documents" ? `Documentos${documents ? ` (${documents.length})` : ""}` : "Seguimiento"}
      </button>)}
    </div>

    {activeView === "summary" && <SummarySection caseItem={caseItem} client={client}
      tracking={tracking} documents={documents} templates={templates} role={user.role} onUnauthorized={onUnauthorized} />}
    {activeView === "documents" && <div id="documents-panel" role="tabpanel" aria-labelledby="documents-tab">
      <DocumentsSection caseId={caseItem.id} documents={documents} canEdit={canEdit}
        onRefresh={onRefresh} onUnauthorized={onUnauthorized} />
    </div>}
    {activeView === "tracking" && <div id="tracking-panel" role="tabpanel" aria-labelledby="tracking-tab">
    <div className="tracking-overview">
      <p className="tracking-case-title"><strong>Asunto:</strong> {caseItem.title}</p>
      <p><strong>Se espera:</strong> {openWaits.length
        ? openWaits.map((item) => waitingForLabel(item.waitingFor)).join(" · ") : "Nadie; no hay esperas abiertas"}</p>
      {client?.email && <p><strong>Correo del cliente:</strong> <a href={`mailto:${client.email}`}>{client.email}</a></p>}
      {client?.phone && <p><strong>Teléfono:</strong> <a href={`tel:${client.phone}`}>{client.phone}</a></p>}
      {caseItem.description && <p>{caseItem.description}</p>}
    </div>
    <nav className="section-nav" aria-label="Secciones del seguimiento">
      <a href="#tramitacion">Tramitación</a><a href="#actuaciones">Actuaciones</a>
      <a href="#vencimientos">Vencimientos</a><a href="#esperas">Esperas</a>
      <a href="#historial">Comunicaciones</a>
    </nav>

    {caseItem.status === "CLOSED" && <section className="result-panel">
      <h2>Resultado del expediente</h2><p><strong>{label(assessmentLabels, caseItem.outcomeAssessment)}</strong></p>
      <p><strong>{label(terminationLabels, caseItem.terminationType)}</strong>
        {caseItem.closedAt && ` · ${dateOnly(caseItem.closedAt)}`}</p>
      <blockquote>{caseItem.outcomeReason}</blockquote>
      {caseItem.terminationOtherExplanation && <p>{caseItem.terminationOtherExplanation}</p>}
    </section>}

    <section className="panel detail-section" id="tramitacion">
      <div className="section-heading"><div><h2>Tramitación</h2></div>
        {canEdit && <button type="button" className="secondary-button" onClick={() => setDialog("stage")}>
          Cambiar o añadir trámite</button>}</div>
      {tracking ? <Timeline stages={tracking.stages} templates={templates} canEdit={canEdit} mutate={mutate} />
        : <Skeleton rows={3} label="Cargando tramitación" />}
    </section>

    <div className="detail-columns">
      <section className="panel detail-section" id="actuaciones">
        <div className="section-heading"><div><h2>Próximas actuaciones</h2></div>
          {canEdit && <button type="button" className="secondary-button" onClick={() => setDialog("action")}>Añadir</button>}</div>
        {tracking ? <ActionsList actions={tracking.actions} user={user} canEdit={canEdit} mutate={mutate} />
          : <Skeleton rows={3} label="Cargando actuaciones" />}
      </section>

      <section className="panel detail-section" id="vencimientos">
        <div className="section-heading"><div><h2>Vencimientos</h2></div>
          {canEdit && <button type="button" className="secondary-button" onClick={() => setDialog("deadline")}>Añadir</button>}</div>
        {tracking ? <DeadlinesList deadlines={tracking.deadlines} canEdit={canEdit} mutate={mutate} />
          : <Skeleton rows={3} label="Cargando vencimientos" />}
      </section>
    </div>

    <section className="panel detail-section" id="esperas">
      <div className="section-heading"><div><h2>Esperas</h2></div>
        {canEdit && <button type="button" className="secondary-button" onClick={() => setDialog("wait")}>Añadir espera</button>}</div>
      {tracking ? <WaitsList waits={tracking.waits} canEdit={canEdit} mutate={mutate} />
        : <Skeleton rows={3} label="Cargando esperas" />}
    </section>

    <section className="panel detail-section" id="historial">
      <div className="section-heading"><div><h2>Historial de comunicaciones</h2></div>
        {canEdit && pendingCommunications.length > 0 && <button type="button"
          onClick={() => setDialog("response")}>Registrar respuesta</button>}</div>
      {tracking ? <History tracking={tracking} canEdit={canEdit} mutate={mutate} />
        : <Skeleton rows={3} label="Cargando historial" />}
    </section>

    </div>}

    {dialog === "stage" && <ChangeStageDialog caseId={caseItem.id} stages={tracking?.stages ?? []}
      templates={templates} mutate={mutate} close={() => setDialog(null)} />}
    {dialog === "response" && <ResponseDialog caseId={caseItem.id} pending={pendingCommunications}
      mutate={mutate} close={() => setDialog(null)} />}
    {dialog === "close" && <CloseCaseDialog caseItem={caseItem} mutate={mutate}
      close={() => setDialog(null)} />}
    {(dialog === "action" || dialog === "deadline" || dialog === "wait") && <AddWorkDialog
      mode={dialog} caseId={caseItem.id} user={user} mutate={mutate} close={() => setDialog(null)} />}
  </div>;
}
