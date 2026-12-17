import { useState } from "react";
import { Link, useNavigate } from "react-router";

import { STAGES } from "../../lib/stages.js";
import FairnessBadge from "../FairnessBadge.jsx";
import StageSelect from "../StageSelect.jsx";
import { Button, Card, clickableRow, EmptyState, ScorePill, SearchInput, Select, Tag, td, th } from "../ui.jsx";

const COLUMNS = ["#", "Candidate", "Score", "Skills", "Projects", "Semantic", "Matched skills", "Stage"];

export default function CandidatesTab({ openingId, query }) {
  const { data: candidates, error } = query;
  const [search, setSearch] = useState("");
  const [stage, setStage] = useState("");

  if (!candidates) return <EmptyState title={error ? "Couldn't load candidates" : "Loading candidates…"}>{error?.message}</EmptyState>;

  const wanted = search.toLowerCase().trim();
  const shown = candidates.filter(
    (c) =>
      (!stage || c.stage === stage) &&
      [c.name, c.email, c.branch, c.summary, ...c.matched_skills].join(" ").toLowerCase().includes(wanted),
  );

  return (
    <>
      <div className="mb-4 flex flex-wrap items-center gap-2.5">
        <SearchInput aria-label="Search candidates or skills" placeholder="Search candidates or skills" value={search} onChange={setSearch} />
        <Select aria-label="Show stage" value={stage} onChange={(e) => setStage(e.target.value)} className="h-[38px]">
          <option value="">All stages</option>
          {STAGES.map((s) => <option key={s}>{s}</option>)}
        </Select>
        <Button as="a" href={`/api/openings/${openingId}/export`} download className="ml-auto">⤓ Export Excel</Button>
      </div>
      {shown.length ? (
        <CandidateTable candidates={shown} />
      ) : candidates.length ? (
        <EmptyState title="No candidates match">Try a different search or stage.</EmptyState>
      ) : (
        <EmptyState title="No candidates yet">Run the Resume Ranker to import and score candidates.</EmptyState>
      )}
    </>
  );
}

function CandidateTable({ candidates }) {
  const navigate = useNavigate();
  return (
    <Card className="overflow-x-auto">
      <table className="w-full">
        <thead><tr>{COLUMNS.map((name) => <th key={name} className={th}>{name}</th>)}</tr></thead>
        <tbody>
          {candidates.map((c) => (
            <tr key={c.id} className={clickableRow} onClick={() => navigate(`/candidates/${c.id}`)}>
              <td className={`${td} text-ink-3`}>{c.rank ?? "—"}</td>
              <td className={td}>
                <Link to={`/candidates/${c.id}`} onClick={(e) => e.stopPropagation()} className="mr-2 font-bold">{c.name}</Link>
                <FairnessBadge check={c.fairness} onlyGaps />
                <div className="text-xs text-ink-3">{c.email || c.status}</div>
              </td>
              <td className={td}><ScorePill score={c.final_score} /></td>
              <td className={td}>{c.skills_score ?? "—"}</td>
              <td className={td}>{c.projects_score ?? "—"}</td>
              <td className={td}>{c.semantic_score ?? "—"}</td>
              <td className={td}>{c.matched_skills.slice(0, 3).map((skill, i) => <Tag key={i} kind="good">{skill}</Tag>)}</td>
              <td className={td} onClick={(e) => e.stopPropagation()}><StageSelect candidate={c} /></td>
            </tr>
          ))}
        </tbody>
      </table>
    </Card>
  );
}
