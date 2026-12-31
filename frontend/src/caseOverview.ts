import { label, stageLabels } from "./format";
import type { StageTemplate, Tracking } from "./types";
export function currentStage(tracking: Tracking | undefined, templates: StageTemplate[]): string {
  if (!tracking) return "Consultar ficha";
  const active = tracking.stages.filter((stage) => ["IN_PROGRESS", "SUSPENDED"].includes(stage.status));
  if (active.length) return active.map((stage) => label(stageLabels(templates, "type"), stage.stageType)).join(" · ");
  return tracking.stages.length ? "Sin trámite activo" : "Sin trámite registrado";
}
export function nextMilestone(tracking: Tracking | undefined): { title: string; date: string | null } | null {
  if (!tracking) return null;
  const candidates = [
    ...tracking.actions.filter((item) => item.status === "OPEN").map((item) => ({ title: item.title, date: item.dueAt })),
    ...tracking.deadlines.filter((item) => item.status === "OPEN").map((item) => ({ title: item.title, date: item.dueAt })),
    ...tracking.waits.filter((item) => item.status === "OPEN").map((item) => ({ title: item.description, date: item.expectedAt })),
  ];
  candidates.sort((a, b) => (a.date ? Date.parse(a.date) : Infinity) - (b.date ? Date.parse(b.date) : Infinity));
  return candidates[0] ?? null;
}
