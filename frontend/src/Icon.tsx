import type { CSSProperties, ReactNode } from "react";

export type IconName = "alert" | "check" | "close" | "chevron-right" | "chevron-left"
  | "chevron-down" | "file" | "upload" | "external" | "clock" | "info"
  | "calendar" | "search" | "log-out" | "menu" | "arrow-right";
const paths: Record<IconName, ReactNode> = {
  alert: <><path d="m12 3 10 18H2L12 3Z"/><path d="M12 9v4m0 3h.01"/></>,
  check: <path d="m5 12 4 4L19 6"/>, close: <path d="m6 6 12 12M6 18 18 6"/>,
  "chevron-right": <path d="m9 5 7 7-7 7"/>, "chevron-left": <path d="m15 5-7 7 7 7"/>,
  "chevron-down": <path d="m5 9 7 7 7-7"/>, "arrow-right": <path d="M4 12h16m-6-6 6 6-6 6"/>,
  file: <><path d="M14 2H5v20h14V7l-5-5Z"/><path d="M14 2v6h5M8 12h8m-8 4h8"/></>,
  upload: <><path d="M12 16V3m-5 5 5-5 5 5M4 15v6h16v-6"/></>,
  external: <><path d="M14 3h7v7m0-7L10 14M10 3H3v18h18v-7"/></>,
  clock: <><circle cx="12" cy="12" r="9"/><path d="M12 6v6l4 2"/></>,
  info: <><circle cx="12" cy="12" r="9"/><path d="M12 11v6m0-10h.01"/></>,
  calendar: <><rect x="3" y="5" width="18" height="16" rx="1"/><path d="M7 2v6m10-6v6M3 11h18"/></>,
  search: <><circle cx="10" cy="10" r="6"/><path d="m15 15 6 6"/></>,
  "log-out": <><path d="M9 3H3v18h6m5-15 6 6-6 6m-7-6h13"/></>,
  menu: <path d="M3 6h18M3 12h18M3 18h18"/>,
};
export function Icon({ name, className = "", style }: {
  name: IconName; className?: string; style?: CSSProperties;
}) {
  return <svg className={`icon ${className}`} style={style} width="18" height="18" viewBox="0 0 24 24"
    fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round"
    aria-hidden="true" focusable="false">{paths[name]}</svg>;
}
