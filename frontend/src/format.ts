import type { StageTemplate } from "./types";

const madrid = "Europe/Madrid";

export const matterLabels: Record<string, string> = {
  BANK_FRAUD: "Fraude bancario digital",
  ONLINE_FRAUD: "Estafa en línea",
  CRYPTO_FRAUD: "Criptoestafa",
  BROKER_TRADING: "Broker o plataforma de trading",
  DATA_BREACH: "Brecha de seguridad",
  CYBERCRIME_CRIMINAL: "Defensa penal tecnológica",
  CONTENT_REMOVAL: "Retirada de contenido",
  SMART_CONTRACT: "Contrato inteligente",
  NATIONAL_LITIGATION: "Litigación nacional",
  INTERNATIONAL_LITIGATION: "Litigación internacional",
};

export const statusLabels: Record<string, string> = {
  ACTIVE: "En trámite",
  CLOSED: "Finalizado",
  OPEN: "Abierta",
  COMPLETED: "Terminada",
  CANCELLED: "Anulada",
  RECEIVED: "Recibida",
  IN_PROGRESS: "En curso",
  PLANNED: "Prevista",
  SUSPENDED: "Suspendida",
  PROCESSING: "Procesando",
  PROCESSED: "Procesado",
  ERROR: "Con error",
  PENDING: "Pendiente",
  NOT_REQUIRED: "No requiere OCR",
};

export const actionKindLabels: Record<string, string> = {
  FILING: "Escrito o presentación",
  CLIENT_CONTACT: "Contacto con el cliente",
  EVIDENCE: "Prueba o documentación",
  HEARING: "Vista o comparecencia",
  INTERNAL: "Gestión interna",
  OTHER: "Otra actuación",
};

export const deadlineTypeLabels: Record<string, string> = {
  PRECLUSIVE: "Plazo preclusivo",
  LIMITATION: "Prescripción o caducidad",
  OTHER_LEGAL: "Otro vencimiento jurídico",
};

export const waitingForLabels: Record<string, string> = {
  CLIENT: "el cliente",
  BANK: "el banco",
  COURT: "el juzgado",
  COUNTERPARTY: "la otra parte",
  AUTHORITY: "el organismo",
  PLATFORM: "la plataforma",
  EXPERT: "el perito",
  OTHER: "un tercero",
};

export const channelLabels: Record<string, string> = {
  EMAIL: "Correo electrónico",
  PHONE: "Teléfono",
  WHATSAPP: "WhatsApp",
  PORTAL: "Portal",
  IN_PERSON: "En persona",
  OTHER: "Otro canal",
};

export const assessmentLabels: Record<string, string> = {
  FAVORABLE: "Favorable",
  PARTIALLY_FAVORABLE: "Parcialmente favorable",
  UNFAVORABLE: "Desfavorable",
  NO_DECISION_ON_MERITS: "Sin pronunciamiento sobre el fondo",
};

export const terminationLabels: Record<string, string> = {
  RESOLUTION: "Resolución",
  SETTLEMENT: "Acuerdo",
  ENTITY_RECTIFICATION: "Rectificación de la entidad",
  WITHDRAWAL: "Desistimiento",
  OTHER: "Otra forma",
};

export const attentionLabels: Record<string, string> = {
  LEGAL_DEADLINE_OVERDUE: "Plazo legal vencido",
  LEGAL_DEADLINE_UPCOMING: "Plazo legal próximo",
  CLIENT_UNANSWERED: "Cliente pendiente de respuesta",
  ACTION_OVERDUE: "Actuación vencida",
  ACTION_UPCOMING: "Actuación próxima",
  OTHER_DEADLINE_OVERDUE: "Vencimiento jurídico vencido",
  OTHER_DEADLINE_UPCOMING: "Vencimiento jurídico próximo",
};

export const directionLabels: Record<string, string> = {
  INBOUND: "Entrante", OUTBOUND: "Saliente",
};

export const documentSourceLabels: Record<string, string> = {
  EMAIL: "Correo electrónico", PORTAL: "Portal", MANUAL: "Carga manual", API: "Integración",
};

export const extractionMethodLabels: Record<string, string> = {
  NATIVE: "Texto nativo", OCR: "Reconocimiento óptico", VISION: "Lectura visual",
};

export const ocrReasonLabels: Record<string, string> = {
  NO_NATIVE_TEXT: "Sin texto nativo suficiente",
  IMAGE_WITHOUT_NATIVE_TEXT: "Imagen sin texto nativo superpuesto",
};

export const roleLabels: Record<string, string> = {
  ADMIN: "Administrador", LAWYER: "Abogado",
};

export const sourceKindLabels: Record<string, string> = {
  CASE: "Datos del expediente", CLIENT: "Datos del cliente", STAGE: "Trámite",
  ACTION: "Actuación", DEADLINE: "Vencimiento", WAIT: "Espera",
  COMMUNICATION: "Comunicación", RESPONSE: "Respuesta registrada",
  DOCUMENT: "Documento", TEXT_BLOCK: "Texto del documento",
};

export const statementKindLabels: Record<string, string> = {
  FACT: "Hecho", FOUND: "Dato localizado", MISSING: "Dato no localizado",
  CONTRADICTION: "Diferencia entre fuentes", EMPTY: "Sin datos registrados",
};

export const citationStatusLabels: Record<string, string> = {
  VERIFIED: "Fuente verificada", UNVERIFIED: "Fuente no verificada", MISSING: "Sin fuente comprobable",
};

// Stage type/route/step labels are served by the backend, their single source.
export function stageLabels(templates: StageTemplate[], field: "type" | "route" | "step") {
  return Object.fromEntries(templates.map((template) => [template[field],
    field === "type" ? template.label : template[`${field}Label`]]));
}

export function label(values: Record<string, string>, value: string | null | undefined) {
  return value ? values[value] ?? "Sin clasificar" : "Sin especificar";
}

export function waitingForLabel(value: string, preposition: "a" | "de" = "a") {
  const recipient = label(waitingForLabels, value);
  return recipient.startsWith("el ")
    ? `${preposition === "a" ? "al" : "del"} ${recipient.slice(3)}`
    : `${preposition} ${recipient}`;
}

export function dateTime(value: string) {
  if (!Number.isFinite(new Date(value).getTime())) return "Fecha no disponible";
  return new Intl.DateTimeFormat("es-ES", {
    dateStyle: "medium",
    timeStyle: "short",
    timeZone: madrid,
  }).format(new Date(value));
}

export function dateOnly(value: string) {
  if (!Number.isFinite(new Date(value).getTime())) return "Fecha no disponible";
  return new Intl.DateTimeFormat("es-ES", {
    day: "numeric",
    month: "short",
    year: "numeric",
    timeZone: madrid,
  }).format(new Date(value));
}

export function trackingDate(value: string) {
  // Legacy tracking dates use exact UTC midnight to represent a calendar day.
  // Do not turn that convention into an invented 01:00/02:00 Madrid time.
  // Known timestamps (communications, receipts and timed deadlines) still use
  // dateTime directly, including when a real event happened at UTC midnight.
  const instant = new Date(value);
  const fraction = /T\d{2}:\d{2}(?::\d{2})?\.(\d+)/.exec(value)?.[1] ?? "";
  const midnight = Number.isFinite(instant.getTime())
    && instant.getUTCHours() === 0 && instant.getUTCMinutes() === 0
    && instant.getUTCSeconds() === 0 && instant.getUTCMilliseconds() === 0
    && !/[1-9]/.test(fraction);
  return midnight ? dateOnly(value) : dateTime(value);
}

function madridDay(value: string | Date) {
  const parts = new Intl.DateTimeFormat("en-CA", {
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    timeZone: madrid,
  }).formatToParts(new Date(value));
  const part = (type: string) => Number(parts.find((item) => item.type === type)?.value);
  return Date.UTC(part("year"), part("month") - 1, part("day"));
}

function dayDifference(value: string) {
  return Math.round((madridDay(value) - madridDay(new Date())) / 86_400_000);
}

export function dueRelative(value: string) {
  const days = dayDifference(value);
  if (days === 0) return "vence hoy";
  if (days === 1) return "vence mañana";
  if (days === -1) return "venció ayer";
  if (days > 1) return `vence en ${days} días`;
  return `venció hace ${Math.abs(days)} días`;
}

export function sinceRelative(value: string) {
  const days = Math.abs(Math.min(0, dayDifference(value)));
  if (days === 0) return "desde hoy";
  if (days === 1) return "desde ayer";
  return `desde hace ${days} días`;
}

export function fileSize(value: number) {
  if (value < 1024) return `${value} B`;
  if (value < 1024 * 1024) return `${(value / 1024).toFixed(1)} KB`;
  return `${(value / (1024 * 1024)).toFixed(1)} MB`;
}

export class MadridDateError extends Error {}

export function toIso(localValue: string): string | null {
  if (!localValue) return null;
  // datetime-local has no zone. Interpret the entered wall clock in Madrid,
  // independently of the browser's location, including the summer offset.
  const match = /^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2})(?::(\d{2}))?$/.exec(localValue);
  if (!match) throw new MadridDateError("Indique una fecha y hora válidas de Madrid.");
  const [, year, month, day, hour, minute, second = "00"] = match;
  const wallClock = Date.UTC(+year, +month - 1, +day, +hour, +minute, +second);
  const formatter = new Intl.DateTimeFormat("en-CA", {
    timeZone: madrid, year: "numeric", month: "2-digit", day: "2-digit",
    hour: "2-digit", minute: "2-digit", second: "2-digit", hourCycle: "h23",
  });
  const madridClock = (candidate: number) => {
    const parts = formatter.formatToParts(new Date(candidate));
    const part = (name: string) => Number(parts.find((value) => value.type === name)?.value);
    return Date.UTC(part("year"), part("month") - 1, part("day"),
      part("hour"), part("minute"), part("second"));
  };
  // Check the two possible seasonal offsets explicitly. Gaps and repeated hours
  // require an unambiguous time, rather than silently changing a legal deadline.
  const candidates = [wallClock - 3_600_000, wallClock - 7_200_000]
    .filter((candidate) => madridClock(candidate) === wallClock);
  if (candidates.length !== 1) throw new MadridDateError(
    "Esa hora no existe o se repite por el cambio horario de Madrid. Indique otra hora sin ambigüedad.");
  return new Date(candidates[0]).toISOString();
}
