import { useRef, useState } from "react";
import { Link } from "react-router";

import { useToast } from "../Toast.jsx";
import { Button, control, eyebrow, Field, Panel } from "../ui.jsx";
import DropZone from "./DropZone.jsx";

const SPEEDS = { fast: "⚡ Fast", balanced: "◐ Balanced", accurate: "◎ Accurate" };

function speedHint(speed, config) {
  if (!config.gemini) return "Local scorer is used (no Gemini key), so speed settings don't apply.";
  if (speed === "fast") return `${config.lite_model} reviews 6 resumes at a time. About 2–5 s per resume. Lighter judgement.`;
  if (speed === "balanced") return `${config.model} with low thinking reviews 4 at a time. If it's busy, it falls back to ${config.lite_model}. Recommended.`;
  return `${config.model} with full thinking reviews 3 at a time. Deepest review, about 30–60 s per resume when Gemini is busy.`;
}

/** files is { sheets: [], resumes: [] }. onStart receives everything, ready to send. */
export default function RankerForm({ opening, config, files, onFiles, onStart, busy }) {
  const toast = useToast();
  const advanced = useRef(null);
  const [speed, setSpeed] = useState(() => {
    const saved = localStorage.getItem("bh_speed");
    return saved in SPEEDS ? saved : "balanced";
  });

  function chooseSpeed(name) {
    localStorage.setItem("bh_speed", name); // remembered for next time
    setSpeed(name);
  }

  function submit(event) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    if (!files.sheets.length && !files.resumes.length) return toast("Add a candidate sheet or resumes first", true);
    if (form.get("jd_text").trim().length < 50) return toast("Job description must be at least 50 characters", true);
    files.sheets.forEach((file) => form.append("sheet_files", file));
    files.resumes.forEach((file) => form.append("resume_files", file));
    form.append("speed", speed);
    onStart(form);
  }

  const [wAi, wSemantic, wAcademic] = config.weights;
  return (
    <form onSubmit={submit} className="grid items-start gap-3.5 min-[901px]:grid-cols-[1.6fr_1fr]">
      <Panel title="1 · Candidates" action={<span className="text-xs text-ink-3">Upload a sheet, resumes, or both</span>} padded>
        <DropZone
          label="Candidate sheet (.xlsx / .csv, Google Form export)"
          prompt="Drop sheet(s) here or click to browse"
          hint="Columns detected automatically: Name, Email, Phone, Branch, CGPA, BE %, Resume link"
          accept={[".xlsx", ".csv"]}
          files={files.sheets}
          onChange={(sheets) => onFiles({ ...files, sheets })}
        />
        <DropZone
          label="Resumes (.pdf / .docx / .txt)"
          prompt="Drop resumes here or click to browse"
          hint="Files are matched to sheet rows by name or email; the rest are added as new candidates"
          accept={[".pdf", ".docx", ".txt", ".md"]}
          files={files.resumes}
          onChange={(resumes) => onFiles({ ...files, resumes })}
        />
        <p className="text-xs text-ink-3">Resume links in the sheet must be Google Drive files shared as <i>Anyone with the link</i>.</p>
      </Panel>

      <Panel title="2 · Job description" action={<Link to={`/openings/${opening.id}#jd`} className="text-xs text-link hover:underline">Edit on opening</Link>} padded>
        <textarea name="jd_text" aria-label="Job description" rows={10} defaultValue={opening.description} placeholder="Job description to score against" className={`${control} resize-y leading-relaxed`} />
        <p className="mt-1 text-xs text-ink-3">Pre-filled from the opening. Changes here apply to this run only.</p>

        {/* If a number in here is wrong, open the section so the browser can point at it */}
        <details ref={advanced} onInvalidCapture={() => (advanced.current.open = true)} className="mt-3">
          <summary className="cursor-pointer text-[13px] font-semibold text-link">Advanced scoring weights</summary>
          <div className="mt-2.5 grid grid-cols-2 items-end gap-x-3.5">
            <Field label="Top K to show" name="top_k" type="number" min="1" max="50" defaultValue="10" required />
            <Field label="Detailed-review shortlist" name="shortlist" type="number" min="1" max="200" defaultValue="30" required />
          </div>
          <div className="grid grid-cols-3 items-end gap-x-3.5">
            <Field label="AI review weight" name="w_llm" type="number" min="0" step="0.01" defaultValue={wAi} required />
            <Field label="Semantic weight" name="w_embed" type="number" min="0" step="0.01" defaultValue={wSemantic} required />
            <Field label="Academic weight" name="w_academic" type="number" min="0" step="0.01" defaultValue={wAcademic} required />
          </div>
          <p className="text-xs text-ink-3">
            Final = AI review × w1 + semantic similarity × w2 + academics (CGPA×10 or BE%) × w3. Weights are adjusted to add up to 1.
          </p>
        </details>

        <div className={`mb-[7px] mt-4 ${eyebrow}`}>Speed</div>
        <div role="group" aria-label="Speed" className="grid grid-cols-3 gap-1 rounded-control border border-line-2 bg-canvas/50 p-1">
          {Object.entries(SPEEDS).map(([name, label]) => (
            <button
              key={name}
              type="button"
              aria-pressed={speed === name}
              onClick={() => chooseSpeed(name)}
              className={`rounded-[9px] px-2 py-[7px] text-[13px] font-semibold ${speed === name ? "bg-brand text-white" : "text-ink-3 hover:text-white"}`}
            >
              {label}
            </button>
          ))}
        </div>
        <p className="mt-1.5 text-xs text-ink-3">{speedHint(speed, config)}</p>
        <Button type="submit" kind="primary" disabled={busy} className="mt-4 h-11! w-full">{busy ? "Ranking…" : "✦ Rank resumes"}</Button>
      </Panel>
    </form>
  );
}
