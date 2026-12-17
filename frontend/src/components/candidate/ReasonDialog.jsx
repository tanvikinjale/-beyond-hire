import { useState } from "react";

import Dialog from "../Dialog.jsx";
import { Button, ErrorBox, Field } from "../ui.jsx";

/** Asks HR why they decide against the AI. onMove({ note, remember }) does the move; if it fails, the error shows here. */
export default function ReasonDialog({ view, stage, note, onMove, onClose }) {
  const [reason, setReason] = useState(note);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function move(change) {
    setBusy(true);
    setError("");
    try {
      await onMove(change);
    } catch (e) {
      setError(e.message);
      setBusy(false);
    }
  }

  function submit(event) {
    event.preventDefault();
    move({ note: reason.trim(), remember: true });
  }

  return (
    <Dialog title="You see it differently from the AI" onClose={onClose} className="w-[min(520px,calc(100%-32px))]">
      <form onSubmit={submit}>
        <p className="mb-4 leading-relaxed text-ink-2">
          {view.text}, and you're moving them to <b className="text-ink">{stage}</b>. Why? The AI will use your reason in future resume reviews for this opening.
        </p>
        <Field label="Reason" as="textarea" rows={3} required maxLength={300} value={reason} onChange={(e) => setReason(e.target.value)} placeholder="e.g. We need someone who has run Docker in production, not only in courses" />
        <p className="mb-4 text-xs text-ink-3">Only write about the job, nothing personal. It's also added to the comments. You can delete it later on the opening's Job Description tab.</p>
        {error && <ErrorBox>{error}</ErrorBox>}
        <div className="flex flex-wrap justify-end gap-2">
          <Button onClick={() => move({ note, remember: false })} disabled={busy}>Move without teaching the AI</Button>
          <Button type="submit" kind="primary" disabled={busy || !reason.trim()}>{busy ? "Moving…" : "Save reason and move"}</Button>
        </div>
      </form>
    </Dialog>
  );
}
