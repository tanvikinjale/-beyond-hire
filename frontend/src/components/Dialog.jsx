import { useEffect, useId, useRef } from "react";

import { Button } from "./ui.jsx";

/** A pop-up window. Leave out onClose for one that can't be dismissed. */
export default function Dialog({ title, onClose, className = "w-[min(440px,calc(100%-32px))]", children }) {
  const ref = useRef(null);
  const titleId = useId();

  // showModal() makes the browser block the page behind and keep the keyboard inside the dialog
  useEffect(() => {
    const el = ref.current;
    el.showModal();
    el.querySelector("input, select, textarea")?.focus(); // otherwise the browser picks the close button
    return () => el.close();
  }, []);

  return (
    <dialog
      ref={ref}
      aria-labelledby={titleId}
      onCancel={(e) => {
        if (e.target !== ref.current) return; // a file picker inside the dialog was cancelled, not the dialog
        e.preventDefault(); // Escape key
        onClose?.();
      }}
      onKeyDown={(e) => !onClose && e.key === "Escape" && e.preventDefault()}
      className={`mx-auto my-12 max-h-[calc(100vh-96px)] overflow-auto rounded-card border border-line bg-panel text-ink backdrop:bg-canvas/70 backdrop:backdrop-blur-[6px] ${className}`}
    >
      <div className="flex min-h-[63px] items-center justify-between border-b border-line px-[22px] py-3">
        <h2 id={titleId} className="text-[15px] font-semibold">{title}</h2>
        {onClose && <Button kind="ghost" onClick={onClose} aria-label="Close">✕</Button>}
      </div>
      <div className="px-[22px] py-[18px]">{children}</div>
    </dialog>
  );
}
