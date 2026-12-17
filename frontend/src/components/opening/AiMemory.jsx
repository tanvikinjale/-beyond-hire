import { useState } from "react";

import { useAuth } from "../../hooks/useAuth.jsx";
import { useDeleteReason, useReasons } from "../../hooks/useOpenings.js";
import { formatDate } from "../../lib/format.js";
import ConfirmDialog from "../ConfirmDialog.jsx";
import { useToast } from "../Toast.jsx";
import { Button, Panel } from "../ui.jsx";

/** The reasons HR gave for deciding against the AI, as the AI sees them. HR only. */
export default function AiMemory({ openingId }) {
  const { isHR } = useAuth();
  const { data } = useReasons(openingId, isHR);
  const remove = useDeleteReason(openingId);
  const toast = useToast();
  const [deleting, setDeleting] = useState(null); // the reason being deleted
  if (!data?.reasons.length) return null;

  async function confirm() {
    await remove.mutateAsync(deleting.id);
    setDeleting(null);
    toast("Reason deleted");
  }

  return (
    <Panel title="What the AI learned from HR" padded>
      <p className="mb-1 text-[13px] text-ink-3">
        When you rank resumes for this opening, the AI sees {data.used < data.reasons.length ? `the newest ${data.used}` : "these reasons"}. They can move a score by 10 points at most. Delete any that are unfair or out of date. Scores that already exist don't change.
      </p>
      <ul className="divide-y divide-line">
        {data.reasons.map((r, i) => (
          <li key={r.id} className="flex items-start justify-between gap-3 py-3 last:pb-0">
            <div className={`min-w-0 [overflow-wrap:anywhere] ${i >= data.used ? "opacity-50" : ""}`}>
              <p className="leading-relaxed">“{r.reason}”</p>
              <p className="mt-0.5 text-xs text-ink-3">{r.ai_view}. {r.decision} · {r.created_by}, {formatDate(r.created_at)}{i >= data.used && " · no longer used"}</p>
            </div>
            <Button size="sm" onClick={() => setDeleting(r)} aria-label={`Delete reason: ${r.reason}`}>Delete</Button>
          </li>
        ))}
      </ul>
      {deleting && (
        <ConfirmDialog title="Delete this reason?" confirmLabel="Delete reason" onConfirm={confirm} onClose={() => setDeleting(null)}>
          “{deleting.reason}” The AI won't see it in future rankings.
        </ConfirmDialog>
      )}
    </Panel>
  );
}
