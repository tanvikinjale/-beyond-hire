import { useState } from "react";

import Dialog from "./Dialog.jsx";
import { Button, ErrorBox } from "./ui.jsx";

/** "Are you sure?" for things that can't be undone. onConfirm does the work; if it fails, the error shows here. */
export default function ConfirmDialog({ title, confirmLabel, cancelLabel = "Cancel", onConfirm, onClose, children }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function confirm() {
    setBusy(true);
    setError("");
    try {
      await onConfirm();
    } catch (e) {
      setError(e.message);
      setBusy(false);
    }
  }

  return (
    <Dialog title={title} onClose={onClose}>
      <div className="mb-5 text-ink-2 [overflow-wrap:anywhere]">{children}</div>
      {error && <ErrorBox>{error}</ErrorBox>}
      <div className="flex justify-end gap-2">
        <Button onClick={onClose}>{cancelLabel}</Button>
        <Button kind="danger" onClick={confirm} disabled={busy}>{busy ? "Working…" : confirmLabel}</Button>
      </div>
    </Dialog>
  );
}
