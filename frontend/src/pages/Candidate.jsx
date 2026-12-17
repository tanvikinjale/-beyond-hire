import { Link, useParams } from "react-router";

import Comments from "../components/candidate/Comments.jsx";
import Debrief from "../components/candidate/Debrief.jsx";
import Emails from "../components/candidate/Emails.jsx";
import HiringProgress from "../components/candidate/HiringProgress.jsx";
import InterviewKit from "../components/candidate/InterviewKit.jsx";
import Interviews from "../components/candidate/Interviews.jsx";
import ScorePanel from "../components/candidate/ScorePanel.jsx";
import Timeline from "../components/candidate/Timeline.jsx";
import FairnessBadge from "../components/FairnessBadge.jsx";
import { Button, DetailsList, PageLoading, Panel, Pill, StagePill } from "../components/ui.jsx";
import { useCandidate } from "../hooks/useCandidate.js";
import { formatDate } from "../lib/format.js";
import { resumeUrl } from "../lib/resume.js";
import NotFound from "./NotFound.jsx";

// The key makes React start fresh for each candidate, so a half-written comment never lands on the wrong person
export default function Candidate() {
  const { id } = useParams();
  return /^\d+$/.test(id) ? <CandidatePage key={id} id={Number(id)} /> : <NotFound />;
}

function CandidatePage({ id }) {
  const { data: c, error } = useCandidate(id);
  if (error?.status === 404) return <NotFound />;
  if (!c) return <PageLoading error={error} what="this candidate" />;
  return (
    <div className="px-1">
      <title>{`${c.name} · Beyond Hire`}</title>
      <Header candidate={c} />
      <HiringProgress candidate={c} />
      <div className="mt-3.5 grid items-start gap-3.5 min-[901px]:grid-cols-[1.5fr_1fr]">
        <div className="grid min-w-0 gap-3.5">
          <Comments candidate={c} />
          <Debrief candidate={c} />
          <InterviewKit candidate={c} />
          <Timeline candidate={c} />
        </div>
        <div className="grid min-w-0 gap-3.5">
          <Interviews candidate={c} />
          <Emails candidate={c} />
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
  const resume = resumeUrl(c);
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
          <FairnessBadge check={c.fairness} />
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
