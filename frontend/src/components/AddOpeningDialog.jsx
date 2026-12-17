import { useId, useRef, useState } from "react";
import { useNavigate } from "react-router";

import { useCreateOpening } from "../hooks/useOpenings.js";
import { api } from "../lib/api.js";
import Dialog from "./Dialog.jsx";
import { useToast } from "./Toast.jsx";
import { Button, control, ErrorBox, eyebrow, Field } from "./ui.jsx";

/** Reads the form as the object the API expects. */
function readForm(form) {
  const values = Object.fromEntries(new FormData(form));
  return { ...values, positions: Number(values.positions) || 1 };
}

export default function AddOpeningDialog({ onClose }) {
  const navigate = useNavigate();
  const toast = useToast();
  const createOpening = useCreateOpening();
  const form = useRef(null);
  const [error, setError] = useState("");

  async function submit(event) {
    event.preventDefault();
    setError("");
    try {
      const opening = await createOpening.mutateAsync(readForm(form.current));
      toast("Opening created");
      onClose();
      navigate(`/openings/${opening.id}`);
    } catch (e) {
      setError(e.message);
    }
  }

  return (
    <Dialog title="Add opening" onClose={onClose} className="w-[min(740px,calc(100%-32px))]">
      <form ref={form} onSubmit={submit} autoComplete="off">
        <Field label="Job title *" name="title" required placeholder="e.g. Senior Backend Engineer" />
        <div className="grid gap-x-3.5 min-[901px]:grid-cols-3">
          <Field label="Department" name="department" placeholder="Engineering" />
          <Field label="Location" name="location" placeholder="Pune · Hybrid" />
          <Field label="Employment type" name="employment_type" as="select">
            <option>Full-time</option><option>Part-time</option><option>Contract</option><option>Internship</option>
          </Field>
          <Field label="Experience" name="experience" placeholder="3–5 years" />
          <Field label="Positions" name="positions" type="number" min="1" max="9999" defaultValue="1" />
          <Field label="Status" name="status" as="select">
            <option>Open</option><option>On hold</option><option>Closed</option>
          </Field>
        </div>
        <div className="grid gap-x-3.5 min-[901px]:grid-cols-2">
          <Field label="Hiring manager" name="hiring_manager" />
          <Field label="Interviewers" name="interviewers" placeholder="Comma separated" />
        </div>
        <Field label="Key skills" name="skills" placeholder="Python, FastAPI, PostgreSQL, AWS" />
        <JobDescription form={form} onError={setError} />
        {error && <ErrorBox>{error}</ErrorBox>}
        <div className="flex justify-end gap-2">
          <Button onClick={onClose}>Cancel</Button>
          <Button type="submit" kind="primary" disabled={createOpening.isPending}>
            {createOpening.isPending ? "Creating…" : "Create opening"}
          </Button>
        </div>
      </form>
    </Dialog>
  );
}

/** The job description box, which can also be filled from a file or written by AI. */
function JobDescription({ form, onError }) {
  const id = useId();
  const fileInput = useRef(null);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(null); // "upload", "generate" or null
  const [note, setNote] = useState("");
  const [previous, setPrevious] = useState(null); // what Undo puts back

  // Shared by upload and generate: replace the text, and remember the old text for Undo
  async function fill(kind, request) {
    onError("");
    setBusy(kind);
    try {
      const result = await request();
      setPrevious(text.trim() ? text : null);
      setText(result.text);
      setNote(result.note);
    } catch (e) {
      onError(e.message);
    } finally {
      setBusy(null);
    }
  }

  function upload(event) {
    const file = event.target.files[0];
    event.target.value = ""; // lets the same file be picked again
    if (!file) return;
    fill("upload", async () => {
      const body = new FormData();
      body.append("file", file);
      const result = await api("/api/extract-text", { method: "POST", body });
      return { text: result.text, note: `✓ ${file.name}` };
    });
  }

  function generate() {
    const title = form.current.elements.title;
    title.value = title.value.trim();
    if (!title.reportValidity()) return; // the browser points at the empty job title
    fill("generate", async () => {
      const result = await api("/api/generate-jd", { method: "POST", json: readForm(form.current) });
      const source = result.engine === "template" ? "Drafted from a template (AI unavailable)" : "Generated with AI";
      return { text: result.text, note: `✓ ${source}. Check it before saving.` };
    });
  }

  function undo() {
    setText(previous);
    setPrevious(null);
    setNote("");
  }

  const icon = "grid size-[18px] place-items-center rounded-md text-[11px] text-white";
  return (
    <div className="mb-4">
      <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
        <label htmlFor={id} className={eyebrow}>Job description</label>
        <div className="flex flex-wrap items-center gap-2.5">
          <input ref={fileInput} type="file" accept=".pdf,.docx,.txt,.md" onChange={upload} className="hidden" aria-label="Job description file" />
          <Button
            size="sm"
            kind="ai"
            onClick={generate}
            disabled={Boolean(busy)}
            title="Write a JD from the details above. Anything already in the box is used as notes."
          >
            <span aria-hidden="true" className={`${icon} bg-linear-135 from-[#8b5cf6] to-teal ${busy === "generate" ? "animate-spin" : ""}`}>✦</span>
            {busy === "generate" ? "Generating…" : "Generate with AI"}
          </Button>
          <Button size="sm" kind="upload" onClick={() => fileInput.current.click()} disabled={Boolean(busy)}>
            <span aria-hidden="true" className={`${icon} bg-brand`}>⤒</span>
            {busy === "upload" ? "Reading…" : <>Upload JD <span className="font-medium text-ink-3">PDF · DOCX · TXT</span></>}
          </Button>
        </div>
      </div>
      <textarea
        id={id}
        name="description"
        rows={10}
        value={text}
        onChange={(e) => setText(e.target.value)}
        readOnly={Boolean(busy)}
        placeholder="Paste the full job description. The resume ranker scores candidates against it."
        className={`${control} min-h-[120px] resize-y leading-relaxed read-only:opacity-50`}
      />
      <div role="status" className="text-xs text-ink-3">
        {busy === "generate" ? "Writing the job description. This can take up to a minute…" : note}
        {!busy && previous !== null && <> <button type="button" onClick={undo} className="text-link hover:underline">Undo</button></>}
      </div>
    </div>
  );
}
