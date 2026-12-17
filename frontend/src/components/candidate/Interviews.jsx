import { useState } from "react";
import { Link } from "react-router";

import { useAuth } from "../../hooks/useAuth.jsx";
import { useCancelInterview, useSuggestTimes } from "../../hooks/useCandidate.js";
import { formatDateTime } from "../../lib/format.js";
import ConfirmDialog from "../ConfirmDialog.jsx";
import { useToast } from "../Toast.jsx";
import { Button, Panel } from "../ui.jsx";

/** Booked interviews. HR can ask the scheduler agent for times, and cancel a booking. */
export default function Interviews({ candidate: c }) {
  const { isHR } = useAuth();
  const toast = useToast();
  const suggest = useSuggestTimes(c.id);
  const coming = c.interviews.some((i) => !i.over);
  const canSuggest = isHR && !coming && !c.times_suggested && !["Hired", "Rejected"].includes(c.stage);

  const ask = () =>
    suggest.mutate(undefined, { onSuccess: () => toast("Suggested times are in the inbox"), onError: (e) => toast(e.message, true) });

  const button = canSuggest && (
    <Button size="sm" kind="ai" onClick={ask} disabled={suggest.isPending}>✦ {suggest.isPending ? "Looking…" : "Suggest times"}</Button>
  );

  return (
    <Panel title="Interviews" action={button} padded>
      {c.times_suggested && (
        <p className="mb-2 text-ink-2">
          {isHR ? <>Suggested times are waiting in the <Link to="/inbox" className="text-link hover:underline">inbox</Link>.</> : "HR is choosing a time."}
        </p>
      )}
      {c.interviews.length ? (
        <ul className="divide-y divide-line">{c.interviews.map((i) => <Interview key={i.id} interview={i} candidate={c} />)}</ul>
      ) : (
        !c.times_suggested && <p className="text-ink-3">Nothing booked yet.</p>
      )}
    </Panel>
  );
}

function Interview({ interview: i, candidate }) {
  const { isHR } = useAuth();
  const toast = useToast();
  const cancel = useCancelInterview(candidate.id);
  const [asking, setAsking] = useState(false);

  async function confirm() {
    await cancel.mutateAsync(i.id);
    toast("Interview cancelled");
  }

  return (
    <li className="flex flex-wrap items-start justify-between gap-2 py-2.5 first:pt-0 last:pb-0">
      <div className="min-w-0 [overflow-wrap:anywhere]">
        <b className={i.over ? "text-ink-3" : ""}>{formatDateTime(i.starts_at)}</b>
        <div className="text-xs text-ink-3">{i.over ? "Over" : `${i.minutes} minutes`} · with {i.interviewers.join(", ") || "nobody"}</div>
      </div>
      {isHR && !i.over && <Button size="sm" onClick={() => setAsking(true)}>Cancel</Button>}
      {asking && (
        <ConfirmDialog title="Cancel this interview?" confirmLabel="Cancel interview" cancelLabel="Keep it" onConfirm={confirm} onClose={() => setAsking(false)}>
          {candidate.name}, {formatDateTime(i.starts_at)}. The time becomes free again in the interviewers' calendars. Nobody is told automatically.
        </ConfirmDialog>
      )}
    </li>
  );
}
