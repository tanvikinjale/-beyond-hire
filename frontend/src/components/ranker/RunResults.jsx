import { Link } from "react-router";

import { useInbox } from "../../hooks/useInbox.js";
import { useRunCandidates } from "../../hooks/useRanker.js";
import { plural } from "../../lib/format.js";
import { resumeUrl } from "../../lib/resume.js";
import FairnessBadge from "../FairnessBadge.jsx";
import ScoreRing from "../ScoreRing.jsx";
import { Button, Card, EmptyState, Notice, Pill, StatTiles, Tag, td, tr } from "../ui.jsx";

/** What one ranking run found. stats is the run's summary, saved when it finished. */
export default function RunResults({ openingId, runId, stats = {} }) {
  const { data: candidates, error } = useRunCandidates(openingId, runId);
  const { data: inbox } = useInbox(); // empty for interviewers
  if (!candidates) return <EmptyState title={error ? "Couldn't load the results" : "Loading results…"}>{error?.message}</EmptyState>;
  if (!candidates.length) return <EmptyState title="No results for this run">Its candidates were ranked again later or deleted.</EmptyState>;

  const ranked = candidates.filter((c) => c.final_score != null);
  const unranked = candidates.filter((c) => c.final_score == null);
  const topK = stats.top_k ?? 10;
  const waiting = (inbox?.pending ?? []).filter((a) => a.agent === "Resume Ranker" && candidates.some((c) => c.id === a.candidate_id)).length;
  const missing = (stats.total ?? candidates.length) - candidates.length;
  const top = ranked.slice(0, topK);
  const more = ranked.slice(topK);
  const tiles = [
    ["Candidates parsed", stats.total ?? candidates.length], ["Resumes read", stats.fetched ?? "—"],
    ["AI evaluated", stats.scored ?? ranked.length], ["Top picks", top.length],
  ];

  return (
    <>
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <div className="text-xs text-ink-3">Scored by {stats.model ?? "—"} · semantic: {stats.embedding ?? "—"}{stats.ai_calls > 0 && ` · ${plural(stats.ai_calls, "AI call")}`}</div>
        <div className="flex flex-wrap gap-2">
          <Button as="a" href={`/api/openings/${openingId}/export?run=${encodeURIComponent(runId)}`} download>⤓ Download Excel</Button>
          <Button as={Link} to={`/openings/${openingId}#cands`}>Manage in pipeline →</Button>
        </div>
      </div>
      <StatTiles tiles={tiles} />
      {waiting > 0 && (
        <Notice>
          {plural(waiting, "top pick")} suggested for <b>Shortlisted</b>. Nobody moves until HR approves it in the <Link to="/inbox" className="text-link hover:underline">Inbox</Link>.
        </Notice>
      )}
      {missing > 0 && (
        <p className="mb-3 text-xs text-ink-3">
          {plural(missing, "candidate")} from this run not shown: they appear with another ranking, or were deleted.
        </p>
      )}
      <div className="grid gap-3">
        {top.map((c) => <ResultCard key={c.id} candidate={c} />)}
        {more.length > 0 && (
          <More summary={`Show ${more.length} more ranked`}>
            <div className="grid gap-3">{more.map((c) => <ResultCard key={c.id} candidate={c} />)}</div>
          </More>
        )}
        {unranked.length > 0 && (
          <More summary={`${unranked.length} not ranked (unreadable, missing or below shortlist)`}>
            <table className="w-full">
              <tbody>
                {unranked.map((c) => (
                  <tr key={c.id} className={tr}>
                    <td className={td}><Link to={`/candidates/${c.id}`} className="hover:underline">{c.name}</Link></td>
                    <td className={`${td} text-ink-3`}>{c.status}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </More>
        )}
      </div>
    </>
  );
}

const More = ({ summary, children }) => (
  <Card as="details" className="px-[22px] py-[18px]">
    <summary className="cursor-pointer text-[13px] font-semibold text-link">{summary}</summary>
    <div className="mt-3">{children}</div>
  </Card>
);

function ResultCard({ candidate: c }) {
  const resume = resumeUrl(c);
  const scores = [["Skills", c.skills_score], ["Projects", c.projects_score], ["Education", c.education_score], ["Semantic", c.semantic_score]];
  return (
    <Card as="article" className="grid gap-5 px-[22px] py-5 min-[600px]:grid-cols-[76px_1fr]">
      <ScoreRing score={c.final_score} />
      <div className="min-w-0">
        <div className="flex flex-wrap items-start justify-between gap-2.5">
          <div className="min-w-0">
            <h3 className="[overflow-wrap:anywhere]">
              <span className="text-[11px] font-bold tracking-[.12em] text-link">#{c.rank}</span>{" "}
              <Link to={`/candidates/${c.id}`} className="text-base font-bold">{c.name}</Link>
            </h3>
            <div className="text-xs text-ink-3 [overflow-wrap:anywhere]">{[c.branch, c.cgpa && `CGPA ${c.cgpa}`, c.email, c.phone].filter(Boolean).join(" · ")}</div>
          </div>
          <div className="flex flex-wrap items-center gap-1.5">
            <FairnessBadge check={c.fairness} />
            <Pill kind="blue">{c.stage}</Pill>
            <Button as={Link} to={`/candidates/${c.id}`} size="sm">View profile →</Button>
          </div>
        </div>
        <p className="mt-2">{c.summary}</p>
        <div className="my-3 flex flex-wrap gap-x-[18px] text-[12.5px] text-ink-3">
          {scores.map(([label, value]) => <span key={label}>{label} <b className="text-ink">{value ?? "—"}</b></span>)}
        </div>
        <div>
          {c.matched_skills.map((s, i) => <Tag key={i} kind="good">{s}</Tag>)}
          {c.missing_skills.map((s, i) => <Tag key={i} kind="bad">{s}</Tag>)}
        </div>
        <details className="mt-1.5">
          <summary className="cursor-pointer text-[13px] font-semibold text-link">Why this rank</summary>
          <p className="my-1.5"><b>Strengths:</b> {c.strengths || "—"}</p>
          <p className="my-1.5"><b>Concerns:</b> {c.concerns || "—"}</p>
          {resume && <a href={resume} target="_blank" rel="noopener noreferrer" className="text-link hover:underline">Open resume ↗</a>}
        </details>
      </div>
    </Card>
  );
}
