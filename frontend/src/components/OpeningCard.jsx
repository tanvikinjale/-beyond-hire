import { Link } from "react-router";

import { ago, plural } from "../lib/format.js";
import { STAGES, STAGE_COLORS } from "../lib/stages.js";
import { Card, StatusBadge } from "./ui.jsx";

export default function OpeningCard({ opening: o }) {
  return (
    <Card as={Link} to={`/openings/${o.id}`} className="flex flex-col gap-3.5 px-[22px] py-5 transition hover:-translate-y-0.5 hover:border-line-2 hover:bg-white/[.055]">
      <div className="flex items-start gap-3">
        <div aria-hidden="true" className="grid size-[38px] flex-none place-items-center rounded-[11px] bg-teal/14 text-base uppercase text-teal">
          {(o.department || o.title).trim()[0] || "•"}
        </div>
        <div className="min-w-0 flex-1">
          <h3 className="text-[15px] font-semibold leading-tight [overflow-wrap:anywhere]">{o.title}</h3>
          <div className="text-xs text-ink-3">{o.department || "—"}</div>
        </div>
        <StatusBadge status={o.status} />
      </div>
      <div className="flex flex-wrap gap-x-3.5 gap-y-1.5 text-[12.5px] text-ink-3">
        {o.location && <span>📍 {o.location}</span>}
        <span>💼 {o.employment_type}</span>
        {o.experience && <span>⏱ {o.experience}</span>}
        <span>👥 {plural(o.positions, "position")}</span>
      </div>
      <div>
        <div className="flex h-[5px] gap-0.5 overflow-hidden rounded-full bg-white/6">
          {STAGES.filter((stage) => o.pipeline[stage]).map((stage) => (
            <span
              key={stage}
              title={`${stage}: ${o.pipeline[stage]}`}
              className="h-full rounded-full"
              style={{ width: `${(100 * o.pipeline[stage]) / o.candidates}%`, background: STAGE_COLORS[stage] }}
            />
          ))}
        </div>
        <div className="mt-1.5 text-xs text-ink-3">
          {plural(o.candidates, "candidate")} · {o.pipeline.Shortlisted} shortlisted · {o.pipeline.Interview} interviewing
        </div>
      </div>
      <div className="mt-auto flex items-center justify-between border-t border-line pt-3 text-xs">
        <span className="text-ink-3">Posted {ago(o.created_at)}</span>
        <span className="font-semibold text-brand">View →</span>
      </div>
    </Card>
  );
}
