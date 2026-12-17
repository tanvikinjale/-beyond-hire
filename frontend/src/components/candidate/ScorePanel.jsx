import ScoreRing from "../ScoreRing.jsx";
import { eyebrow, Panel, Tag } from "../ui.jsx";

/** What the resume ranker thought: the score, how it breaks down, and why. */
export default function ScorePanel({ candidate: c }) {
  if (c.final_score == null) {
    return (
      <Panel title="Resume ranker" padded>
        <p className="rounded-[14px] border border-warn/20 bg-warn-soft px-4 py-[11px] text-[13px] text-[#fde68a]">{c.status || "Not scored"}</p>
      </Panel>
    );
  }
  const bars = [
    ["Skills", c.skills_score], ["Projects / Exp", c.projects_score], ["Education", c.education_score],
    ["Semantic", c.semantic_score], ["AI fit", c.llm_score],
  ];
  return (
    <Panel title="Resume ranker" action={<span className="text-xs text-ink-3">{c.scored_by}</span>} padded>
      <div className="flex items-center gap-[18px]">
        <ScoreRing score={c.final_score} size={84} />
        <p className="text-ink-2">{c.summary}</p>
      </div>
      <dl className="mt-[18px] grid gap-2.5 text-[12.5px]">
        {bars.map(([label, value]) => (
          <div key={label} className="grid grid-cols-[100px_1fr_38px] items-center gap-3">
            <dt className="text-ink-3">{label}</dt>
            <dd className="order-last text-right font-semibold">{value ?? "—"}</dd>
            <div aria-hidden="true" className="h-1.5 overflow-hidden rounded-full bg-white/7">
              <div className="h-full rounded-full bg-linear-to-r from-brand to-teal" style={{ width: `${value ?? 0}%` }} />
            </div>
          </div>
        ))}
      </dl>
      {c.matched_skills.length > 0 && <Section title="Matched skills">{c.matched_skills.map((s, i) => <Tag key={i} kind="good">{s}</Tag>)}</Section>}
      {c.missing_skills.length > 0 && <Section title="Missing skills">{c.missing_skills.map((s, i) => <Tag key={i} kind="bad">{s}</Tag>)}</Section>}
      {c.strengths && <Section title="Strengths">{c.strengths}</Section>}
      {c.concerns && <Section title="Concerns">{c.concerns}</Section>}
    </Panel>
  );
}

const Section = ({ title, children }) => (
  <section className="mt-3.5 text-ink-2">
    <h3 className={`mb-[7px] ${eyebrow}`}>{title}</h3>
    {children}
  </section>
);
