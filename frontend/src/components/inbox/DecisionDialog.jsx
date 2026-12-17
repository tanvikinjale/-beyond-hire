import { useState } from "react";

import Dialog from "../Dialog.jsx";
import { Button, ErrorBox } from "../ui.jsx";

/** A pop-up form for a decision. onDecide receives the filled-in fields; if it fails, the error shows here. */
export default function DecisionDialog({ title, submitLabel, kind = "primary", onDecide, onClose, children }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function submit(event) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      await onDecide(Object.fromEntries(new FormData(event.currentTarget)));
      onClose();
    } catch (e) {
      setError(e.message);
      setBusy(false);
    }
  }

  return (
    <Dialog title={title} onClose={onClose} className="w-[min(520px,calc(100%-32px))]">
      <form onSubmit={submit}>
        {children}
        {error && <ErrorBox>{error}</ErrorBox>}
        <div className="flex justify-end gap-2">
          <Button onClick={onClose}>Cancel</Button>
          <Button type="submit" kind={kind} disabled={busy}>{busy ? "Working…" : submitLabel}</Button>
        </div>
      </form>
    </Dialog>
  );
}
