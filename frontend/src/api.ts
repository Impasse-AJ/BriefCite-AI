import type { OpenItem } from "./types";

const local = ["localhost", "127.0.0.1"].includes(location.hostname) && location.port === "8110";
export const apiOrigin = local ? `${location.protocol}//${location.hostname}:8111` : "";

type ErrorPayload = {
  code?: string;
  message?: string;
  openItems?: OpenItem[];
};

export class ApiError extends Error {
  constructor(readonly status: number, readonly payload: ErrorPayload = {}) {
    super(payload.message || `HTTP ${status}`);
  }

  get code() { return this.payload.code; }
  get openItems() { return this.payload.openItems ?? []; }
}

export async function api<T>(path: string, options: RequestInit = {}): Promise<T> {
  const headers = new Headers(options.headers);
  if (options.body && !(options.body instanceof FormData) && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  const response = await fetch(`${apiOrigin}${path}`, {
    ...options,
    credentials: "include",
    headers,
  });
  if (!response.ok) {
    const payload = await response.clone().json().catch(() => ({})) as ErrorPayload;
    throw new ApiError(response.status, payload);
  }
  return response.status === 204 ? (undefined as T) : await response.json() as T;
}

const errorMessages: Record<string, string> = {
  case_not_found: "El expediente no existe o no está disponible.",
  tracking_item_not_found: "Este elemento ya no está disponible.",
  case_not_active: "El expediente ya no está activo.",
  case_already_closed: "El expediente ya estaba cerrado.",
  invalid_stage_transition: "Este trámite ya no admite esa acción.",
  previous_stage_not_active: "El trámite anterior ya no está activo.",
  missing_review_date: "Indica una fecha de revisión para suspender el trámite.",
  action_not_open: "La actuación ya no está abierta.",
  deadline_not_open: "El vencimiento ya no está abierto.",
  deadline_not_verifiable: "El vencimiento ya estaba verificado o ya no está abierto.",
  wait_not_open: "La espera ya no está abierta.",
  communication_already_answered: "Alguna comunicación ya figura como atendida.",
  response_already_undone: "Este registro de respuesta ya estaba deshecho.",
  invalid_response: "Selecciona al menos una comunicación y el canal de respuesta.",
  invalid_outcome: "Revisa la valoración y la forma de terminación.",
  file_too_large: "El fichero supera el tamaño máximo permitido.",
  duplicate_document: "Este documento ya existe en el expediente.",
  invalid_pdf: "El fichero no contiene un PDF válido.",
  summary_already_running: "Ya hay un resumen en proceso para este expediente.",
  summary_not_found: "Todavía no hay un resumen para este expediente.",
};

export function friendlyError(cause: unknown, fallback: string): string {
  if (cause instanceof ApiError) {
    if (cause.status === 401) return "La sesión ha caducado. Vuelve a iniciar sesión.";
    if (cause.code && errorMessages[cause.code]) return errorMessages[cause.code];
  }
  return fallback;
}
