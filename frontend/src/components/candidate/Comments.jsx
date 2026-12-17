import { useState } from "react";

import { useAuth } from "../../hooks/useAuth.jsx";
import { useAddComment, useDeleteComment } from "../../hooks/useCandidate.js";
import { formatDateTime, initials } from "../../lib/format.js";
import ConfirmDialog from "../ConfirmDialog.jsx";
import { useToast } from "../Toast.jsx";
import { Button, control, Panel, Pill } from "../ui.jsx";

const Avatar = ({ name, role }) => (
  <div
    aria-hidden="true"
    className={`grid size-[34px] flex-none place-items-center rounded-full border border-white/15 bg-linear-135 text-xs font-bold text-white ${
      role === "Interviewer" ? "from-[#8b5cf6] to-brand" : "from-brand to-teal"
    }`}
  >
    {initials(name)}
  </div>
);

export default function Comments({ candidate }) {
  const { user, isHR } = useAuth();
  const toast = useToast();
  const remove = useDeleteComment(candidate.id);
  const [deleting, setDeleting] = useState(null); // the comment being deleted
  const { comments } = candidate;

  async function confirmDelete() {
    await remove.mutateAsync(deleting.id);
    setDeleting(null);
    toast("Comment deleted");
  }

  return (
    <Panel title={<>Comments & feedback {comments.length > 0 && <span className="text-xs text-ink-3">({comments.length})</span>}</>} padded>
      <CommentForm candidateId={candidate.id} />
      <ul className="mt-[18px] divide-y divide-line">
        {comments.map((m) => (
          <li key={m.id} className="flex gap-3 py-3.5">
            <Avatar name={m.author} role={m.role} />
            <div className="min-w-0 flex-1">
              <div className="flex flex-wrap items-center gap-2">
                <b>{m.author}</b>
                {m.role && <Pill className="px-2! py-px! text-[10.5px]!">{m.role}</Pill>}
                {m.stage && <span className="text-xs text-ink-3">during {m.stage}</span>}
                <span className="ml-auto text-xs text-ink-3">{formatDateTime(m.created_at)}</span>
                {(isHR || m.user_id === user.id) && (
                  <Button kind="ghost" size="sm" className="h-6! px-2! opacity-50 hover:opacity-100 focus-visible:opacity-100" aria-label={`Delete comment by ${m.author}`} onClick={() => setDeleting(m)}>✕</Button>
                )}
              </div>
              <div className="mt-1.5 whitespace-pre-wrap leading-relaxed text-ink-2 [overflow-wrap:anywhere]">{m.body}</div>
            </div>
          </li>
        ))}
      </ul>
      {!comments.length && <p className="py-6 text-center text-ink-3">No comments yet. Be the first to add feedback.</p>}
      {deleting && (
        <ConfirmDialog title="Delete this comment?" confirmLabel="Delete comment" onConfirm={confirmDelete} onClose={() => setDeleting(null)}>
          This deletes the comment by <b className="text-ink">{deleting.author}</b>. It can't be undone.
        </ConfirmDialog>
      )}
    </Panel>
  );
}

function CommentForm({ candidateId }) {
  const { user } = useAuth();
  const toast = useToast();
  const add = useAddComment(candidateId);
  const [body, setBody] = useState("");

  async function submit(event) {
    event.preventDefault();
    if (!body.trim() || add.isPending) return;
    try {
      await add.mutateAsync(body.trim());
      setBody("");
      toast("Comment posted");
    } catch (e) {
      toast(e.message, true); // the text stays in the box, so nothing is lost
    }
  }

  return (
    <form onSubmit={submit} className="flex gap-3">
      <Avatar name={user.name} role={user.role} />
      <div className="min-w-0 flex-1">
        <textarea
          aria-label="New comment"
          rows={3}
          maxLength={5000}
          value={body}
          onChange={(e) => setBody(e.target.value)}
          onKeyDown={(e) => e.key === "Enter" && (e.ctrlKey || e.metaKey) && e.currentTarget.form.requestSubmit()}
          placeholder="Share interview feedback, observations or next steps…"
          className={`${control} min-h-[84px] resize-y leading-relaxed`}
        />
        <div className="mt-2 flex items-center justify-between gap-2">
          <span className="text-xs text-ink-3">Posting as {user.name} · {user.role}</span>
          <Button type="submit" kind="primary" size="sm" disabled={!body.trim() || add.isPending}>{add.isPending ? "Posting…" : "Post comment"}</Button>
        </div>
      </div>
    </form>
  );
}
