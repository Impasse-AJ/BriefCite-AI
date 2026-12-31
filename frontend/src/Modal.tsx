import { useEffect, useId, useRef, type ReactNode } from "react";
import { Icon } from "./Icon";

export function Modal({ title, intro, children, onClose, wide = false,
  variant, footer }: {
  title: string;
  intro?: string;
  children: ReactNode;
  onClose: () => void;
  wide?: boolean;
  variant?: "citation";
  footer?: ReactNode;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const titleId = useId();
  const introId = useId();

  useEffect(() => {
    const trigger = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    const element = dialog.current;
    element?.showModal();
    document.body.classList.add("modal-open");
    return () => {
      element?.close();
      document.body.classList.remove("modal-open");
      if (trigger?.isConnected) trigger.focus({ preventScroll: true });
    };
  }, []);

  return <dialog ref={dialog} role="dialog"
    className={`modal-card${wide ? " modal-wide" : ""}${variant === "citation" ? " citation-dialog" : ""}`}
    aria-labelledby={titleId} aria-describedby={intro ? introId : undefined}
    onCancel={(event) => { event.preventDefault(); onClose(); }}
    onMouseDown={(event) => {
      if (event.target !== event.currentTarget) return;
      const bounds = event.currentTarget.getBoundingClientRect();
      if (event.clientX < bounds.left || event.clientX > bounds.right
        || event.clientY < bounds.top || event.clientY > bounds.bottom) onClose();
    }}>
    <div className="modal-heading">
      <h2 id={titleId}>{title}</h2>
      <button type="button" className="icon-button" onClick={onClose} aria-label="Cerrar ventana">
        <Icon name="close" />
      </button>
    </div>
    {intro && <p className="modal-intro" id={introId}>{intro}</p>}
    {variant === "citation" ? <div className="citation-dialog-body">{children}</div> : children}
    {footer && <div className="dialog-actions">{footer}</div>}
  </dialog>;
}
