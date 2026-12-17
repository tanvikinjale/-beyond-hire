import { Link, useNavigate } from "react-router";

import { useAuth } from "../../hooks/useAuth.jsx";
import { ago, plural } from "../../lib/format.js";
import Hero from "../Hero.jsx";
import { Button, clickableRow, EmptyState, Panel, Pill, ScorePill, SectionHeading, StatusBadge, td, th, tr } from "../ui.jsx";

export default function DashboardTab({ dashboard, onViewAll }) {
  const { opening, total, scored, avg_score, days_open, pipeline, top, runs, fairness } = dashboard;
  return (
    <>
      <Hero
        label="Candidates"
        value={total.toLocaleString()}
        subtitle={<><b className="text-ink">{scored}</b> ranked by the resume ranker · open for <b className="text-ink">{plural(days_open, "day")}</b></>}
        mini={[
          { label: "Average score", value: avg_score ?? "—", note: "across ranked candidates" },
          { label: "Positions filled", value: `${pipeline.Hired} / ${opening.positions}`, note: `${pipeline.Offer} at offer stage` },
        ]}
        stripTitle={`Where the ${plural(total, "candidate")} ${total === 1 ? "is" : "are"}`}
        stripSubtitle="From first screen to hire, for this opening"
        pipeline={pipeline}
        footer={
          <>
            <StatusBadge status={opening.status} />
            <Pill kind="blue">{pipeline.Shortlisted} shortlisted</Pill>
            <Pill>{pipeline.Interview} interviewing</Pill>
            {fairness.checked > 0 && (
              <Pill kind={fairness.to_review ? "amber" : "default"}>
                {fairness.passed} of {plural(fairness.checked, "candidate")} passed the fairness check
                {fairness.to_review > 0 && ` · ${fairness.to_review} to review`}
              </Pill>
            )}
            <span>{runs.length ? `Last ranked ${ago(runs[0].created_at)}` : "Not ranked yet"}</span>
            {opening.hiring_manager && <span className="ml-auto">Hiring manager: {opening.hiring_manager}</span>}
          </>
        }
      />
      <SectionHeading>Shortlist & activity</SectionHeading>
      <div className="grid items-start gap-3.5 min-[901px]:grid-cols-[1.6fr_1fr]">
        <Panel title="Top candidates" action={<Button size="sm" onClick={onViewAll}>View all</Button>}>
          <TopCandidates candidates={top} openingId={opening.id} />
        </Panel>
        <Panel title="Ranking runs">
          <Runs runs={runs} openingId={opening.id} />
        </Panel>
      </div>
    </>
  );
}

function TopCandidates({ candidates, openingId }) {
  const { isHR } = useAuth();
  const navigate = useNavigate();
  if (!candidates.length) {
    return (
      <EmptyState plain title="No ranked candidates yet">
        {isHR ? (
          <Button as={Link} to={`/openings/${openingId}/ranker`} kind="primary" className="mt-2.5">Open Resume Ranker</Button>
        ) : (
          "Waiting for HR to run the ranker."
        )}
      </EmptyState>
    );
  }
  return (
    <div className="overflow-x-auto">
      <table className="w-full">
        <thead><tr><th className={th}>Candidate</th><th className={th}>Score</th><th className={th}>Stage</th></tr></thead>
        <tbody>
          {candidates.map((c) => (
            <tr key={c.id} className={clickableRow} onClick={() => navigate(`/candidates/${c.id}`)}>
              <td className={td}>
                <Link to={`/candidates/${c.id}`} onClick={(e) => e.stopPropagation()} className="font-bold">{c.name}</Link>
                <div className="text-xs text-ink-3">{c.summary}</div>
              </td>
              <td className={td}><ScorePill score={c.final_score} /></td>
              <td className={td}>{c.stage}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function Runs({ runs, openingId }) {
  if (!runs.length) return <div className="px-5 py-14 text-center text-ink-3">No runs yet</div>;
  return (
    <table className="w-full">
      <tbody>
        {runs.map((run) => (
          <tr key={run.id} className={tr}>
            <td className={td}>
              <b>{run.stats.scored}</b> ranked of {run.stats.total}
              <div className="text-xs text-ink-3">{run.stats.model} · {ago(run.created_at)}</div>
            </td>
            <td className={`${td} text-right`}>
              <Button as={Link} to={`/openings/${openingId}/ranker?run=${run.id}`} size="sm">Results</Button>
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
