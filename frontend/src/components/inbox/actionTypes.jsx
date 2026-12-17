import { STAGES } from "../../lib/stages.js";
import { Field, StagePill } from "../ui.jsx";

/**
 * How each kind of suggestion looks in the inbox. Add an entry here for every kind in app/agents/actions.py.
 *   Title       one line saying what will happen. "who" is the candidate's name, as a link.
 *   EditFields  form fields HR can change. Their names must match the payload.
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
};
