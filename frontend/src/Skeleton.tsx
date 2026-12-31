export function Skeleton({ rows = 3, label = "Cargando información…", className = "" }: {
  rows?: number; label?: string; className?: string;
}) {
  return <div className={`skeleton ${className}`} role="status" aria-live="polite" aria-label={label}>
    <span className="sr-only">{label}</span>
    {Array.from({ length: rows }, (_, index) => <span className="skeleton-line" aria-hidden="true" key={index}/>)}
  </div>;
}
