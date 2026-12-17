import { useState } from "react";
import { Link } from "react-router";

import { useDecide } from "../../hooks/useInbox.js";
import { formatDateTime } from "../../lib/format.js";
import { useToast } from "../Toast.jsx";
import { Button, Card, Field, Pill } from "../ui.jsx";
import { ACTION_TYPES } from "./actionTypes.jsx";
import DecisionDialog from "./DecisionDialog.jsx";

const LABELS = { approve: "Approve", edit: "Edit", editTitle: "Edit suggestion", editSubmit: "Approve with changes", done: "Approved and done", reject: "Reject" };

/** One line saying what the suggestion would do, with a link to the candidate. */
export function SuggestionTitle({ action }) {
  const { Title } = ACTION_TYPES[action.action_type];
  return <Title action={action} who={<Link to={`/candidates/${action.candidate_id}`} className="font-bold text-ink hover:underline">{action.candidate_name}</Link>} />;
}

/** A suggestion waiting for HR. Nothing has happened yet. */
export default function SuggestionCard({ action }) {
  const toast = useToast();
  const decide = useDecide();
  const [dialog, setDialog] = useState(null); // "edit", "reject" or null
  const { EditFields, Preview, toPayload = (fields) => fields, labels: ownLabels } = ACTION_TYPES[action.action_type];
  const labels = { ...LABELS, ...ownLabels };

  async function approve(payload) {
    const result = await decide.mutateAsync({ id: action.id, decision: "approve", payload });
    // "failed" means HR said yes, but it couldn't be carried out
    if (result.status === "failed") toast(`Couldn't do it: ${result.note}`, true);
    else toast(labels.done);
  }

  async function reject({ reason }) {
    await decide.mutateAsync({ id: action.id, decision: "reject", reason });
    toast("Suggestion rejected");
  }

  return (
    <Card as="li" className="flex flex-wrap items-center justify-between gap-x-6 gap-y-3.5 px-[22px] py-[18px]">
      <div className="min-w-0 flex-1 basis-[320px] [overflow-wrap:anywhere]">
        <div className="mb-2 flex flex-wrap items-center gap-2 text-xs text-ink-3">
          <Pill kind="blue">✦ {action.agent}</Pill> {action.opening_title} · {formatDateTime(action.created_at)}
        </div>
        <div className="text-[15px] leading-7 text-ink-2"><SuggestionTitle action={action} /></div>
        {action.reason && <p className="mt-1.5 text-[13.5px] text-ink-2"><span className="text-ink-3">Why:</span> {action.reason}</p>}
        {action.payload.note && <p className="mt-1.5 text-[13.5px] text-ink-2"><span className="text-ink-3">Note:</span> {action.payload.note}</p>}
        {Preview && <Preview payload={action.payload} />}
      </div>
      <div className="flex gap-2">
        {labels.approve && <Button kind="primary" disabled={decide.isPending} onClick={() => approve().catch((e) => toast(e.message, true))}>{labels.approve}</Button>}
        <Button kind={labels.approve ? "default" : "primary"} disabled={decide.isPending} onClick={() => setDialog("edit")}>{labels.edit}</Button>
        {labels.reject && <Button kind="danger" disabled={decide.isPending} onClick={() => setDialog("reject")}>{labels.reject}</Button>}
      </div>

      {dialog === "edit" && (
        <DecisionDialog title={labels.editTitle} submitLabel={labels.editSubmit} onDecide={(fields) => approve({ ...action.payload, ...toPayload(fields) })} onClose={() => setDialog(null)}>
          <p className="mb-4 text-ink-2">For <b className="text-ink">{action.candidate_name}</b>, now in {action.candidate_stage}.</p>
          <EditFields payload={action.payload} />
        </DecisionDialog>
      )}
      {dialog === "reject" && (
        <DecisionDialog title="Reject suggestion" submitLabel="Reject" kind="danger" onDecide={reject} onClose={() => setDialog(null)}>
          <p className="mb-4 text-ink-2">Nothing will change for <b className="text-ink">{action.candidate_name}</b>.</p>
          <Field label="Reason (optional)" name="reason" as="textarea" rows={3} maxLength={2000} placeholder="e.g. Needs another technical round first" />
        </DecisionDialog>
      )}
    </Card>
  );
}
