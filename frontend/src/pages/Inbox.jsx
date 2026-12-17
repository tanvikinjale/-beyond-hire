import { Link, Navigate } from "react-router";

import { ACTION_TYPES } from "../components/inbox/actionTypes.jsx";
import SuggestionCard, { SuggestionTitle } from "../components/inbox/SuggestionCard.jsx";
import { Card, EmptyState, PageLoading, Pill, SectionHeading } from "../components/ui.jsx";
import { useAuth } from "../hooks/useAuth.jsx";
import { useInbox } from "../hooks/useInbox.js";
import { formatDateTime } from "../lib/format.js";

export default function Inbox() {
  const { isHR } = useAuth();
  return isHR ? <InboxPage /> : <Navigate to="/" replace />; // the server refuses interviewers too
}

function InboxPage() {
  const { data, error } = useInbox();
  if (!data) return <PageLoading error={error} what="the inbox" />;
  const { pending, recent } = data;

  return (
    <div className="px-1">
      <title>{`${pending.length ? `(${pending.length}) ` : ""}Inbox · Beyond Hire`}</title>
      <div className="py-[18px]">
        <div className="mb-1.5 text-[10.5px] font-semibold uppercase tracking-[.16em] text-ink-3"><Link to="/" className="hover:text-white">Beyond Hire</Link> / Inbox</div>
        <h1 className="text-[32px] font-semibold leading-tight tracking-[-.035em]">Inbox, <span className="text-ink-3">suggestions waiting for you</span></h1>
        <p className="mt-1.5 text-[13px] text-ink-3">The AI agents only suggest. Nothing happens until someone in HR approves it.</p>
      </div>

      {pending.length ? (
        <ul className="grid gap-3">{pending.map((action) => <SuggestionCard key={action.id} action={action} />)}</ul>
      ) : (
        <EmptyState title="You're all caught up">New suggestions from the agents will show up here.</EmptyState>
      )}

      {recent.length > 0 && (
        <>
          <SectionHeading note={recent.length === 20 ? "Last 20" : undefined}>Recent decisions</SectionHeading>
          <Card as="ul" className="divide-y divide-line">{recent.map((action) => <Decision key={action.id} action={action} />)}</Card>
        </>
      )}
    </div>
  );
}

const OUTCOMES = { done: ["Approved", "green"], rejected: ["Rejected", "default"], failed: ["Failed", "amber"] };

function Decision({ action }) {
  const [label, kind] = OUTCOMES[action.status] ?? [action.status, "default"];
  const { reviewOnly } = ACTION_TYPES[action.action_type];
  // A review has nothing to edit, so what HR wrote says more than "edited before approval"
  const note = reviewOnly && action.status === "done" ? action.payload.note : action.note;
  return (
    <li className="flex flex-wrap items-start gap-x-4 gap-y-1.5 px-[22px] py-3.5 text-[13.5px] text-ink-2">
      <div className="w-[92px]"><Pill kind={kind}>{reviewOnly && action.status === "done" ? "Reviewed" : label}</Pill></div>
      <div className="min-w-0 flex-1 basis-[260px] [overflow-wrap:anywhere]">
        <SuggestionTitle action={action} />
        {note && <div className="mt-1 text-ink-3">{note}</div>}
      </div>
      <div className="text-xs text-ink-3">{action.agent} · {action.decided_by}, {formatDateTime(action.decided_at)}</div>
    </li>
  );
}
