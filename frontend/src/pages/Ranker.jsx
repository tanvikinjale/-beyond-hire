import { useQueryClient } from "@tanstack/react-query";
import { useEffect, useEffectEvent, useState } from "react";
import { Link, useParams, useSearchParams } from "react-router";

import { MinimisedProgress, ProgressDialog } from "../components/ranker/Progress.jsx";
import RankerForm from "../components/ranker/RankerForm.jsx";
import RunResults from "../components/ranker/RunResults.jsx";
import { useToast } from "../components/Toast.jsx";
import { Button, EmptyState, Notice, PageLoading, SectionHeading, Select } from "../components/ui.jsx";
import { useAuth } from "../hooks/useAuth.jsx";
import { useDashboard } from "../hooks/useOpenings.js";
import { forgetJob, savedJob, useConfig, useJob, useStartRanking } from "../hooks/useRanker.js";
import { formatDateTime } from "../lib/format.js";
import NotFound from "./NotFound.jsx";

export default function Ranker() {
  const { id } = useParams();
  return /^\d+$/.test(id) ? <RankerPage key={id} id={Number(id)} /> : <NotFound />;
}

function RankerPage({ id }) {
  const { isHR } = useAuth();
  const dashboard = useDashboard(id);
  const config = useConfig();
  const [params, setParams] = useSearchParams();

  const error = dashboard.error ?? config.error;
  if (error?.status === 404) return <NotFound />;
  if (!dashboard.data || !config.data) return <PageLoading error={error} what="the Resume Ranker" />;

  const { opening, runs } = dashboard.data;
  // HR starts on the upload form; interviewers can't rank, so they start on the latest results
  const runId = params.get("run") ?? (isHR ? null : runs[0]?.id);
  const showRun = (run) => setParams({ run }, { replace: true });

  return (
    <div className="px-1">
      <title>{`Resume Ranker · ${opening.title} · Beyond Hire`}</title>
      <div className="flex flex-wrap items-end justify-between gap-4 py-[18px]">
        <div className="min-w-0">
          <div className="mb-1.5 text-[10.5px] font-semibold uppercase tracking-[.16em] text-ink-3 [overflow-wrap:anywhere]">
            <Link to="/" className="hover:text-white">Openings</Link> / <Link to={`/openings/${id}`} className="hover:text-white">{opening.title}</Link> / Resume Ranker
          </div>
          <h1 className="text-[32px] font-semibold leading-tight tracking-[-.035em]">Resume Ranker</h1>
          <div className="mt-1 text-xs text-ink-3">{opening.title} · {config.data.gemini ? `AI scoring with ${config.data.model}` : "Local scoring engine"}</div>
        </div>
        <Button as={Link} to={`/openings/${id}`}>← Back to opening</Button>
      </div>

      {!config.data.gemini && (
        <Notice>
          No <b>GEMINI_API_KEY</b> is configured, so ranking uses the local keyword and TF-IDF scorer. Add a key to <code>.env</code> for AI scoring.
        </Notice>
      )}
      {isHR ? (
        <RankingJob opening={opening} config={config.data} onFinished={showRun} />
      ) : (
        <EmptyState title="Resume ranking is run by HR">{runs.length ? "Pick a past run below to view its results." : "No ranking has been run for this opening yet."}</EmptyState>
      )}
      <PastRuns opening={opening} runs={runs} runId={runId} onPick={showRun} />
    </div>
  );
}

/** The upload form and the progress of the ranking it starts. */
function RankingJob({ opening, config, onFinished }) {
  const toast = useToast();
  const queryClient = useQueryClient();
  const [files, setFiles] = useState({ sheets: [], resumes: [] });
  const [jobId, setJobId] = useState(() => savedJob(opening.id)); // picks up a run started before a page refresh
  const [open, setOpen] = useState(false);
  const start = useStartRanking(opening.id);
  const { data: job, error } = useJob(jobId);

  const lost = error?.status === 404; // it failed, and the server has restarted since
  const running = start.isPending || Boolean(jobId && !lost && (!job || job.status === "running"));

  const onEnd = useEffectEvent(() => {
    forgetJob(opening.id);
    if (lost) {
      setJobId(null);
      setOpen(false);
      toast("The ranking stopped before it finished. Please run it again.", true);
    } else if (job.status === "error") {
      toast(job.error, true); // the files stay in the form, ready to try again
    } else {
      setFiles({ sheets: [], resumes: [] });
      queryClient.invalidateQueries({ queryKey: ["openings"] });
      queryClient.invalidateQueries({ queryKey: ["inbox"] }); // the top picks are there now
      toast("Ranking complete");
      onFinished(job.id);
    }
  });
  const ended = lost ? "lost" : job && job.status !== "running" ? job.status : null;
  useEffect(() => {
    if (ended) onEnd();
  }, [jobId, ended]);

  async function startRanking(form) {
    setJobId(null);
    setOpen(true);
    try {
      setJobId(await start.mutateAsync(form));
    } catch (e) {
      setOpen(false);
      toast(e.message, true);
    }
  }

  function viewResults() {
    setOpen(false);
    document.getElementById("results")?.scrollIntoView({ behavior: "smooth" });
  }

  return (
    <>
      <RankerForm opening={opening} config={config} files={files} onFiles={setFiles} onStart={startRanking} busy={running} />
      {running && !open && <MinimisedProgress job={job} onOpen={() => setOpen(true)} />}
      {open && <ProgressDialog job={job} onClose={() => setOpen(false)} onViewResults={viewResults} />}
    </>
  );
}

function PastRuns({ opening, runs, runId, onPick }) {
  if (!runs.length && !runId) return null;
  const selected = runs.find((run) => run.id === runId);
  return (
    <section id="results" className="scroll-mt-16">
      <SectionHeading>Results</SectionHeading>
      <Select aria-label="Past ranking runs" value={selected?.id ?? ""} onChange={(e) => onPick(e.target.value)} className="mb-4 h-[38px] max-w-full">
        {!selected && <option value="" disabled>{runId ? "Older run" : "Choose a past run…"}</option>}
        {runs.map((run) => (
          <option key={run.id} value={run.id}>{formatDateTime(run.created_at)} · {run.stats.scored} ranked of {run.stats.total}</option>
        ))}
      </Select>
      {runId && <RunResults openingId={opening.id} runId={runId} stats={selected?.stats} />}
    </section>
  );
}
