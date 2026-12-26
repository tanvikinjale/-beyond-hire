import { useEffect, useRef, useState } from "react";

import { formatDuration, plural } from "../../lib/format.js";
import Dialog from "../Dialog.jsx";
import { Button, Card, eyebrow, Pill, ScorePill, tr } from "../ui.jsx";

const Spinner = ({ className = "size-4" }) => (
  <span aria-hidden="true" className={`inline-block flex-none animate-spin rounded-full border-2 border-white/15 border-t-brand ${className}`} />
);

const Bar = ({ percent, className = "" }) => (
  <div role="progressbar" aria-label="Ranking progress" aria-valuenow={percent} aria-valuemin={0} aria-valuemax={100} className={`h-1.5 overflow-hidden rounded-full bg-white/7 ${className}`}>
    <div className="h-full rounded-full bg-linear-to-r from-brand to-teal transition-[width] duration-400" style={{ width: `${percent}%` }} />
  </div>
);

/** The slim bar shown while the pop-up is minimised. job is undefined while files are still uploading. */
export function MinimisedProgress({ job, onOpen }) {
  return (
    <Card className="mt-4 flex items-center gap-3 px-[18px] py-3">
      <Spinner />
      <b>{job?.stage ?? "Uploading files…"}</b>
      <span className="text-ink-3">{job?.progress ?? 0}%</span>
      <Bar percent={job?.progress ?? 0} className="flex-1" />
      <Button size="sm" onClick={onOpen}>View progress</Button>
    </Card>
  );
}

const titleOf = (job) => {
  if (job?.status === "done") return "Ranking complete";
  if (job?.status === "error") return "Ranking failed";
  return job?.items.length ? `Ranking ${plural(job.items.length, "resume")}…` : "Ranking resumes";
};

export function ProgressDialog({ job, onClose, onViewResults }) {
  const [showLog, setShowLog] = useState(false);
  const running = !job || job.status === "running";

  return (
    <Dialog title={titleOf(job)} onClose={onClose} className="w-[min(980px,calc(100%-32px))]">
      <div className="mb-2 flex flex-wrap items-center gap-2">
        <b className="mr-auto [overflow-wrap:anywhere]">{!job ? "Uploading files…" : job.status === "error" ? `Error: ${job.error}` : job.stage}</b>
        {job && <span className="text-xs text-ink-3">Speed: {job.speed}{job.concurrency > 1 && ` · ${job.concurrency} reviews in parallel`}</span>}
        {job && <Pill>⏱ {formatDuration(job.elapsed)}</Pill>}
        {running && job?.eta > 0 && <Pill kind="blue">≈ {formatDuration(job.eta)} left</Pill>}
        <span className="text-ink-3">{job?.progress ?? 0}%</span>
      </div>
      <Bar percent={job?.progress ?? 0} />

      {job && (
        <>
          <ol className="mt-[18px] grid grid-cols-2 gap-2 min-[901px]:grid-cols-7">
            {job.stages.map((stage) => <StageBox key={stage.key} stage={stage} />)}
          </ol>
          <div className="mb-2.5 mt-[18px] flex gap-1.5">
            <Button size="sm" kind={showLog ? "default" : "primary"} aria-pressed={!showLog} onClick={() => setShowLog(false)}>
              Candidates{job.items.length > 0 && ` (${job.items.length})`}
            </Button>
            <Button size="sm" kind={showLog ? "primary" : "default"} aria-pressed={showLog} onClick={() => setShowLog(true)}>Processing log</Button>
          </div>
          {showLog ? <Log lines={job.logs} /> : <Items items={job.items} />}
        </>
      )}

      <div className="mt-[18px] flex flex-wrap items-center justify-end gap-2 border-t border-line pt-4">
        <span className="mr-auto text-xs text-ink-3">{footnote(job)}</span>
        <Button onClick={onClose}>{running ? "Minimise" : "Close"}</Button>
        {job?.status === "done" && <Button kind="primary" onClick={onViewResults}>View results →</Button>}
      </div>
    </Dialog>
  );
}

function footnote(job) {
  if (job?.status === "done") return `${job.stats.scored} ranked of ${job.stats.total} in ${formatDuration(job.elapsed)} · models: ${job.stats.model}`;
  if (job?.status === "error") return `${job.items.filter((it) => it.status === "error").length} unreadable · see processing log for details`;
  return "You can minimise this. Ranking keeps running in the background.";
}

const STAGE_LOOKS = {
  running: "border-brand/50 bg-brand-soft",
  done: "border-good/25 bg-white/2",
  error: "border-bad/40 bg-bad-soft",
};

function StageBox({ stage }) {
  return (
    <li className={`min-w-0 rounded-control border px-3 py-2.5 ${STAGE_LOOKS[stage.status] ?? "border-line bg-white/2"}`}>
      <div className="flex items-center gap-2 text-xs font-semibold text-ink-2">
        {stage.status === "running" && <Spinner />}
        {stage.status === "done" && <span className="text-good">✓</span>}
        {stage.status === "error" && <span className="text-bad">✕</span>}
        {stage.label}
      </div>
      <div className="mt-1 text-[11.5px] leading-snug text-ink-3 [overflow-wrap:anywhere]">{stage.detail || (stage.status === "pending" && "Waiting")}</div>
      {stage.secs != null && <div className="mt-1 text-[11px] tabular-nums text-ink-4">{formatDuration(stage.secs)}</div>}
    </li>
  );
}

const BUSY = "bg-brand-soft text-[#9db4f7]";
const READ = "bg-teal/12 text-teal";
const IDLE = "bg-glass-2 text-ink-3";
const ITEM_STATUS = {
  queued: ["Queued", IDLE], reading: ["Reading", BUSY], read: ["Text extracted", READ], error: ["Unreadable", "bg-bad-soft text-bad"],
  embedding: ["Embedding", BUSY], queued_review: ["Waiting for review", IDLE], reviewing: ["AI reviewing", BUSY],
  reviewed: ["Reviewed", READ], skipped: ["Below shortlist", "bg-warn-soft text-warn"],
  duplicate: ["Duplicate", IDLE], ranked: ["Ranked", "bg-good-soft text-good"],
};

function Items({ items }) {
  if (!items.length) return <div className="rounded-control border border-line p-6 text-center text-ink-3">Reading candidate files…</div>;
  const sorted = items.toSorted((a, b) => (b.score ?? -1) - (a.score ?? -1) || a.i - b.i);
  const cell = "px-3 py-2 align-middle";
  return (
    <div className="max-h-[340px] overflow-auto rounded-control border border-line">
      <table className="w-full text-[13px]">
        <thead className="sticky top-0 bg-[#0d1530]">
          <tr>{["#", "Candidate", "Status", "Semantic", "Model", "Time", "Score / detail"].map((name) => <th key={name} className={`px-3 py-[9px] text-left ${eyebrow}`}>{name}</th>)}</tr>
        </thead>
        <tbody>
          {sorted.map((it) => {
            const [label, look] = ITEM_STATUS[it.status] ?? [it.status, IDLE];
            return (
              <tr key={it.i} className={tr}>
                <td className={`${cell} text-ink-3`}>{it.i + 1}</td>
                <td className={cell}><b>{it.name}</b><div className="text-xs text-ink-3">{it.file}</div></td>
                <td className={cell}>
                  <span className={`inline-flex items-center gap-1.5 whitespace-nowrap rounded-full px-[9px] py-0.5 text-[11.5px] font-semibold ${look}`}>
                    {look === BUSY && <Spinner className="size-2.5" />}{label}
                  </span>
                </td>
                <td className={cell}>{it.semantic ?? "—"}</td>
                <td className={`${cell} text-xs`}>{it.model || "—"}</td>
                <td className={`${cell} text-ink-3`}>{it.secs != null && `${it.secs}s`}</td>
                <td className={cell}>{it.score != null && <ScorePill score={it.score} />} <span className="text-xs text-ink-3">{it.note}</span></td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

const LOG_COLOURS = { stage: "font-semibold text-[#9db4f7]", ok: "text-good", warn: "text-warn", error: "text-bad" };

function Log({ lines }) {
  const box = useRef(null);
  const follow = useRef(true); // stay at the newest line, unless the reader has scrolled up

  useEffect(() => {
    if (follow.current) box.current.scrollTop = box.current.scrollHeight;
  }, [lines]);

  return (
    <div
      ref={box}
      tabIndex={0}
      role="log"
      aria-label="Processing log"
      onScroll={({ currentTarget: el }) => (follow.current = el.scrollTop + el.clientHeight >= el.scrollHeight - 20)}
      className="h-[300px] overflow-auto rounded-control border border-line bg-canvas/70 px-3.5 py-3 font-mono text-xs text-ink-3"
    >
      {lines.map((line, i) => (
        <div key={i} className={`grid grid-cols-[64px_1fr] gap-2 py-px ${LOG_COLOURS[line.level] ?? ""}`}>
          <span className="font-normal text-ink-4">{line.t}</span>
          <span className="[overflow-wrap:anywhere]">{line.msg}</span>
        </div>
      ))}
    </div>
  );
}
