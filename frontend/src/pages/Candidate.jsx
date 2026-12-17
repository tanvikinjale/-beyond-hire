import { Link, useParams } from "react-router";

import Comments from "../components/candidate/Comments.jsx";
import HiringProgress from "../components/candidate/HiringProgress.jsx";
import ScorePanel from "../components/candidate/ScorePanel.jsx";
import Timeline from "../components/candidate/Timeline.jsx";
import { Button, DetailsList, EmptyState, Panel, Pill } from "../components/ui.jsx";
import { useCandidate } from "../hooks/useCandidate.js";
import { formatDate } from "../lib/format.js";
import { STAGE_COLORS } from "../lib/stages.js";
import NotFound from "./NotFound.jsx";

// The key makes React start fresh for each candidate, so a half-written comment never lands on the wrong person
export default function Candidate() {
  const { id } = useParams();
  return /^\d+$/.test(id) ? <CandidatePage key={id} id={Number(id)} /> : <NotFound />;
}

function CandidatePage({ id }) {
  const { data: c, error } = useCandidate(id);
  if (error?.status === 404) return <NotFound />;
  if (!c) {
    return (
      <div className="pt-[18px]">
        <EmptyState title={error ? "Couldn't load this candidate" : "Loading…"}>{error?.message}</EmptyState>
      </div>
    );
  }
  return (
    <div className="px-1">
      <title>{`${c.name} · Beyond Hire`}</title>
      <Header candidate={c} />
      <HiringProgress candidate={c} />
      <div className="mt-3.5 grid items-start gap-3.5 min-[901px]:grid-cols-[1.5fr_1fr]">
        <div className="grid min-w-0 gap-3.5">
          <Comments candidate={c} />
          <Timeline candidate={c} />
        </div>
        <div className="grid min-w-0 gap-3.5">
          <ScorePanel candidate={c} />
          <Panel title="Details" padded>
            <DetailsList
              rows={[
                ["Email", c.email], ["Phone", c.phone], ["Branch", c.branch], ["CGPA", c.cgpa], ["BE %", c.be_percent],
                ["Opening", c.opening.title], ["Source file", c.source_file], ["Added", formatDate(c.created_at)],
              ].filter(([, value]) => value != null && value !== "")}
            />
          </Panel>
        </div>
      </div>
    </div>
  );
}

function Header({ candidate: c }) {
  // resume_link comes from an uploaded sheet, so only real web addresses become links
  const resume = c.has_resume ? `/api/candidates/${c.id}/resume` : /^https?:\/\//i.test(c.resume_link ?? "") ? c.resume_link : null;
  const contact = [c.email && `✉ ${c.email}`, c.phone && `☏ ${c.phone}`, c.branch, c.cgpa && `CGPA ${c.cgpa}`].filter(Boolean);
  return (
    <div className="flex flex-wrap items-end justify-between gap-4 py-[18px]">
      <div className="min-w-0">
        <div className="mb-1.5 text-[10.5px] font-semibold uppercase tracking-[.16em] text-ink-3 [overflow-wrap:anywhere]">
          <Link to="/" className="hover:text-white">Openings</Link> / <Link to={`/openings/${c.opening_id}#cands`} className="hover:text-white">{c.opening.title}</Link> / Candidate
        </div>
        <div className="flex flex-wrap items-center gap-3">
          <h1 className="text-[32px] font-semibold leading-tight tracking-[-.035em] [overflow-wrap:anywhere]">{c.name}</h1>
          <StagePill stage={c.stage} />
          {c.rank && <Pill kind="blue">Rank #{c.rank}</Pill>}
        </div>
        <div className="mt-1.5 text-xs text-ink-3 [overflow-wrap:anywhere]">{contact.join("  ·  ")}</div>
      </div>
      <div className="flex items-center gap-2">
        {c.prev_id && <Button as={Link} to={`/candidates/${c.prev_id}`} size="sm" aria-label="Previous candidate">‹</Button>}
        <span className="whitespace-nowrap text-xs text-ink-3">{c.position} of {c.of}</span>
        {c.next_id && <Button as={Link} to={`/candidates/${c.next_id}`} size="sm" aria-label="Next candidate">›</Button>}
        {resume && <Button as="a" href={resume} target="_blank" rel="noopener noreferrer">Open resume ↗</Button>}
      </div>
    </div>
  );
}

const StagePill = ({ stage }) => (
  <span
    style={{ "--c": STAGE_COLORS[stage] }}
    className="rounded-full border border-[color-mix(in_srgb,var(--c)_30%,transparent)] bg-[color-mix(in_srgb,var(--c)_18%,transparent)] px-2.5 py-[3px] text-[11.5px] font-semibold text-[color-mix(in_srgb,var(--c)_70%,white)]"
  >
    {stage}
  </span>
);
