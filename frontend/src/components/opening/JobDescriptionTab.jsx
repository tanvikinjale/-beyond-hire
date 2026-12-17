import { useState } from "react";

import { useAuth } from "../../hooks/useAuth.jsx";
import { useUpdateOpening } from "../../hooks/useOpenings.js";
import { formatDate } from "../../lib/format.js";
import Dialog from "../Dialog.jsx";
import { useToast } from "../Toast.jsx";
import { Button, control, EmptyState, ErrorBox, Field, Panel, Tag } from "../ui.jsx";

export default function JobDescriptionTab({ opening }) {
  return (
    <div className="grid items-start gap-3.5 min-[901px]:grid-cols-[1.6fr_1fr]">
      <Description opening={opening} />
      <Details opening={opening} />
    </div>
  );
}

function Description({ opening }) {
  const { isHR } = useAuth();
  const toast = useToast();
  const update = useUpdateOpening(opening.id);
  const [draft, setDraft] = useState(null); // the text being edited, or null when just reading

  async function save() {
    try {
      await update.mutateAsync({ description: draft });
      setDraft(null);
      toast("Opening updated");
    } catch (e) {
      toast(e.message, true);
    }
  }

  const editing = draft !== null;
  return (
    <Panel
      title="Job description"
      padded
      action={isHR && !editing && <Button size="sm" onClick={() => setDraft(opening.description ?? "")} aria-label="Edit job description">Edit</Button>}
    >
      {editing ? (
        <>
          <textarea aria-label="Job description" autoFocus rows={22} value={draft} onChange={(e) => setDraft(e.target.value)} className={`${control} resize-y leading-relaxed`} />
          <div className="mt-2.5 flex justify-end gap-2">
            <Button onClick={() => setDraft(null)}>Cancel</Button>
            <Button kind="primary" onClick={save} disabled={update.isPending}>{update.isPending ? "Saving…" : "Save"}</Button>
          </div>
        </>
      ) : opening.description ? (
        <div className="whitespace-pre-wrap text-[14.5px] leading-[1.75] text-ink-2 [overflow-wrap:anywhere]">{opening.description}</div>
      ) : (
        <EmptyState plain title="No job description yet">The resume ranker needs a JD to score candidates.</EmptyState>
      )}
    </Panel>
  );
}

function Details({ opening: o }) {
  const { isHR } = useAuth();
  const [editing, setEditing] = useState(false);
  const skills = (o.skills ?? "").split(",").map((s) => s.trim()).filter(Boolean);
  const rows = [
    ["Department", o.department], ["Location", o.location], ["Type", o.employment_type], ["Experience", o.experience],
    ["Positions", o.positions], ["Hiring manager", o.hiring_manager], ["Interviewers", o.interviewers],
    ["Posted", formatDate(o.created_at)], ["Updated", formatDate(o.updated_at)],
  ];
  return (
    <Panel title="Role details" padded action={isHR && <Button size="sm" onClick={() => setEditing(true)} aria-label="Edit role details">Edit</Button>}>
      <dl className="grid grid-cols-[130px_1fr] gap-3 text-[13.5px]">
        {rows.map(([label, value]) => (
          <div key={label} className="contents">
            <dt className="text-ink-3">{label}</dt>
            <dd className="font-medium [overflow-wrap:anywhere]">{value || "—"}</dd>
          </div>
        ))}
      </dl>
      {skills.length > 0 && (
        <>
          <h3 className="mb-2 mt-[18px] text-[13px] font-semibold text-ink-2">Key skills</h3>
          {skills.map((skill, i) => <Tag key={i}>{skill}</Tag>)}
        </>
      )}
      {editing && <DetailsDialog opening={o} onClose={() => setEditing(false)} />}
    </Panel>
  );
}

function DetailsDialog({ opening: o, onClose }) {
  const toast = useToast();
  const update = useUpdateOpening(o.id);

  async function submit(event) {
    event.preventDefault();
    const values = Object.fromEntries(new FormData(event.currentTarget));
    try {
      await update.mutateAsync({ ...values, positions: Number(values.positions) || 1 });
      toast("Opening updated");
      onClose();
    } catch {
      // the error is shown in the form below
    }
  }

  return (
    <Dialog title="Edit role details" onClose={onClose} className="w-[min(740px,calc(100%-32px))]">
      <form onSubmit={submit} autoComplete="off">
        <Field label="Job title" name="title" defaultValue={o.title} required pattern=".*\S.*" title="Enter a job title" />
        <div className="grid gap-x-3.5 min-[901px]:grid-cols-2">
          <Field label="Department" name="department" defaultValue={o.department} />
          <Field label="Location" name="location" defaultValue={o.location} />
          <Field label="Employment type" name="employment_type" defaultValue={o.employment_type} />
          <Field label="Experience" name="experience" defaultValue={o.experience} />
          <Field label="Positions" name="positions" type="number" min="1" max="9999" defaultValue={o.positions} />
          <Field label="Hiring manager" name="hiring_manager" defaultValue={o.hiring_manager} />
        </div>
        <Field label="Interviewers" name="interviewers" defaultValue={o.interviewers} />
        <Field label="Key skills (comma separated)" name="skills" defaultValue={o.skills} />
        {update.error && <ErrorBox>{update.error.message}</ErrorBox>}
        <div className="flex justify-end gap-2">
          <Button onClick={onClose}>Cancel</Button>
          <Button type="submit" kind="primary" disabled={update.isPending}>{update.isPending ? "Saving…" : "Save"}</Button>
        </div>
      </form>
    </Dialog>
  );
}
