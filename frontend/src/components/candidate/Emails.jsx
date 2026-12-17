import { Link } from "react-router";

import { useAuth } from "../../hooks/useAuth.jsx";
import { useDraftEmail } from "../../hooks/useCandidate.js";
import { EMAIL_KINDS } from "../../lib/emails.js";
import { formatDateTime } from "../../lib/format.js";
import { useToast } from "../Toast.jsx";
import { Button, Panel } from "../ui.jsx";

/** Emails HR approved. HR can also ask the outreach agent for the one that fits now. */
export default function Emails({ candidate: c }) {
  const { isHR } = useAuth();
  const toast = useToast();
  const draft = useDraftEmail(c.id);
  const { next, waiting } = c.outreach;
  const writing = draft.isPending || c.outreach.writing;

  const ask = () =>
    draft.mutate(undefined, { onSuccess: () => toast("The draft is in the inbox"), onError: (e) => toast(e.message, true) });

  const button = isHR && next && !waiting && (
    <Button size="sm" kind="ai" onClick={ask} disabled={writing}>✦ {writing ? "Writing…" : "Draft email"}</Button>
  );

  return (
    <Panel title="Emails" action={button} padded>
      {isHR && waiting && (
        <p className="mb-2 text-ink-2">A draft is waiting in the <Link to="/inbox" className="text-link hover:underline">inbox</Link>.</p>
      )}
      {c.emails.length > 0 && (
        <>
          <p className="mb-1 text-xs text-ink-3">Test mode: these were approved and saved, but not really sent.</p>
          <ul className="divide-y divide-line">{c.emails.map((email) => <Email key={email.id} email={email} />)}</ul>
        </>
      )}
      {!c.emails.length && !(isHR && waiting) && <p className="text-ink-3">No emails yet.</p>}
    </Panel>
  );
}

function Email({ email }) {
  return (
    <li className="py-2.5 last:pb-0 [overflow-wrap:anywhere]">
      <details>
        <summary className="cursor-pointer font-semibold">{email.subject}</summary>
        <p className="mt-2 whitespace-pre-line text-[13.5px] leading-relaxed text-ink-2">{email.body}</p>
      </details>
      <div className="mt-0.5 text-xs text-ink-3">
        {EMAIL_KINDS[email.kind]} to {email.to_address} · approved by {email.approved_by}, {formatDateTime(email.created_at)}
      </div>
    </li>
  );
}
