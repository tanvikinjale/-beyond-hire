import { useState } from "react";

import { EMAIL_KINDS } from "../../lib/emails.js";
import { formatDateTime } from "../../lib/format.js";
import { STAGES } from "../../lib/stages.js";
import { Field, StagePill } from "../ui.jsx";

/** The suggested times to choose from, or a time of HR's own. */
function TimeFields({ payload }) {
  const [choice, setChoice] = useState(payload.start);
  return (
    <>
      <fieldset className="mb-4 grid gap-2.5">
        <legend className="mb-2.5 text-ink-2">{payload.minutes} minutes with {payload.interviewers.map((p) => p.name).join(", ")}, in your own time zone:</legend>
        {[...payload.slots, "other"].map((slot) => (
          <label key={slot} className="flex cursor-pointer items-center gap-2.5">
            <input type="radio" name="slot" value={slot} checked={choice === slot} onChange={() => setChoice(slot)} className="accent-brand" />
            {slot === "other" ? "Another time" : formatSlot(slot)}
          </label>
        ))}
      </fieldset>
      {choice === "other" && <Field label="Date and time" name="other" type="datetime-local" required style={{ colorScheme: "dark" }} />}
      <Field label="Note for the timeline (optional)" name="note" as="textarea" rows={2} maxLength={2000} defaultValue={payload.note} />
    </>
  );
}

const formatSlot = (iso) => `${new Date(iso).toLocaleDateString(undefined, { weekday: "long" })}, ${formatDateTime(iso)}`;

/**
 * How each kind of suggestion looks in the inbox. Add an entry here for every kind in app/agents/actions.py.
 *   Title       one line saying what will happen. "who" is the candidate's name, as a link.
 *   EditFields  form fields HR can change. Their names must match the payload.
 *   Preview     optional: more to read before deciding, shown while the suggestion is waiting.
 *   reviewOnly  optional: HR only confirms having looked at it, and nothing is carried out.
 *   toPayload   optional: turns the form's fields into payload fields, when their names don't match.
 *   labels      optional: other words for the buttons. approve or reject: null leaves that button out.
 */
export const ACTION_TYPES = {
  change_stage: {
    Title: ({ action, who }) => (
      <>
        Move {who}
        {action.status === "pending" && <> from <StagePill stage={action.candidate_stage} /></>} to <StagePill stage={action.payload.stage} />
      </>
    ),
    EditFields: ({ payload }) => (
      <>
        <Field label="Move to stage" name="stage" as="select" defaultValue={payload.stage}>
          {STAGES.map((stage) => <option key={stage}>{stage}</option>)}
        </Field>
        <Field label="Note for the timeline (optional)" name="note" as="textarea" rows={3} maxLength={2000} defaultValue={payload.note} />
      </>
    ),
  },
  review_fairness: {
    Title: ({ who }) => <>Check the AI score of {who}</>,
    EditFields: ({ payload }) => (
      <Field label="What did you find? (added to the timeline)" name="note" as="textarea" rows={3} maxLength={2000} defaultValue={payload.note} placeholder="e.g. The score is fair: the projects match the role" />
    ),
    reviewOnly: true,
    labels: { approve: "Mark as reviewed", edit: "Add a note", editTitle: "Add a note", editSubmit: "Mark as reviewed", done: "Marked as reviewed", reject: null },
  },
  schedule_interview: {
    Title: ({ action, who }) => (
      <>
        Book an interview with {who}
        {action.status === "done" && <> on <b className="text-ink">{formatDateTime(action.payload.start)}</b></>}
        {action.status === "pending" && <span className="block text-[13.5px]">{action.payload.slots.map(formatSlot).join("  ·  ")}</span>}
      </>
    ),
    EditFields: TimeFields,
    toPayload: ({ slot, other, note }) => ({ start: slot === "other" ? new Date(other).toISOString() : slot, note }),
    labels: { approve: null, edit: "Choose a time", editTitle: "Book an interview", editSubmit: "Book interview", done: "Interview booked" },
  },
  send_email: {
    Title: ({ action, who }) => <>Send {who} the {EMAIL_KINDS[action.payload.kind]}</>,
    Preview: ({ payload }) => (
      <div className="mt-3 rounded-[10px] border border-line bg-white/3 px-4 py-3 text-[13.5px] leading-relaxed text-ink-2">
        <p>
          <span className="text-ink-3">To:</span> {payload.to || <b className="text-warn">No email address. Click Edit to add one.</b>}
          <br /><span className="text-ink-3">Subject:</span> <b className="text-ink">{payload.subject}</b>
        </p>
        <p className="mt-2.5 whitespace-pre-line border-t border-line pt-2.5">{payload.body}</p>
      </div>
    ),
    EditFields: ({ payload }) => (
      <>
        <Field label="To" name="to" type="email" required maxLength={320} defaultValue={payload.to} />
        <Field label="Subject" name="subject" required maxLength={200} defaultValue={payload.subject} />
        <Field label="Message" name="body" as="textarea" rows={12} required maxLength={5000} defaultValue={payload.body} />
      </>
    ),
    labels: { editTitle: "Edit email", done: "Approved and saved. Test mode: not really sent" },
  },
};
