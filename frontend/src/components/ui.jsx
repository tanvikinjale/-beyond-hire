// Small building blocks shared by every page.
import { useId } from "react";

import { initials } from "../lib/format.js";
import { STAGE_COLORS } from "../lib/stages.js";

const BUTTON_KINDS = {
  default: "border-line-2 bg-glass-2 text-ink hover:bg-white/10 hover:text-white",
  primary: "border-transparent bg-brand text-white shadow-brand hover:bg-brand-600",
  ghost: "border-transparent bg-transparent text-ink hover:bg-white/10",
  danger: "border-line-2 bg-glass-2 text-bad hover:bg-bad-soft",
  upload: "border-dashed border-brand/55 bg-brand-soft text-[#c7d4fb] hover:border-brand hover:bg-brand/26",
  ai: "border-[#8b5cf6]/50 bg-linear-135 from-[#8b5cf6]/22 to-teal/14 text-[#e4dcff] hover:border-[#8b5cf6]",
};
const BUTTON_SIZES = { md: "h-[38px] rounded-control px-4 text-[13.5px]", sm: "h-[30px] rounded-[10px] px-3 text-xs" };

/** For a link that looks like a button, use as={Link} or as="a". */
export function Button({ as: Tag = "button", kind = "default", size = "md", className = "", ...props }) {
  return (
    <Tag
      type={Tag === "button" ? "button" : undefined}
      className={`inline-flex items-center justify-center gap-2 whitespace-nowrap border font-semibold transition-colors disabled:cursor-not-allowed disabled:opacity-50 ${BUTTON_SIZES[size]} ${BUTTON_KINDS[kind]} ${className}`}
      {...props}
    />
  );
}

export function Card({ as: Tag = "div", className = "", ...props }) {
  return <Tag className={`rounded-card border border-line bg-glass shadow-inset backdrop-blur-[10px] ${className}`} {...props} />;
}

export const eyebrow = "text-[10.5px] font-semibold uppercase tracking-[.14em] text-ink-3";

export const control =
  "w-full rounded-control border border-line-2 bg-canvas/50 px-3 py-[9px] text-ink placeholder:text-ink-4 focus:border-brand focus:outline-none focus:ring-3 focus:ring-brand-soft";

/** A label with its input. For a dropdown use as="select" and put the <option>s inside. */
export function Field({ label, as: Tag = "input", ...props }) {
  const id = useId();
  return (
    <div className="mb-4">
      <label htmlFor={id} className={`mb-[7px] block ${eyebrow}`}>{label}</label>
      <Tag id={id} className={`${control} ${Tag === "select" ? "h-[41px] [&>option]:bg-[#0f172a]" : ""}`} {...props} />
    </div>
  );
}

const PILL_KINDS = {
  default: "border-line bg-glass-2 text-ink-2",
  green: "border-good/20 bg-good-soft text-good before:size-1.5 before:rounded-full before:bg-good",
  amber: "border-warn/20 bg-warn-soft text-warn",
  blue: "border-brand/25 bg-brand-soft text-[#9db4f7]",
};

export function Pill({ kind = "default", className = "", ...props }) {
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-[3px] text-[11.5px] font-semibold ${PILL_KINDS[kind]} ${className}`}
      {...props}
    />
  );
}

/** A hiring stage, in its own colour. */
export const StagePill = ({ stage }) => (
  <span
    style={{ "--c": STAGE_COLORS[stage] }}
    className="rounded-full border border-[color-mix(in_srgb,var(--c)_30%,transparent)] bg-[color-mix(in_srgb,var(--c)_18%,transparent)] px-2.5 py-[3px] text-[11.5px] font-semibold text-[color-mix(in_srgb,var(--c)_70%,white)]"
  >
    {stage}
  </span>
);

export function Logo({ className = "text-lg" }) {
  return <span className={`font-bold tracking-[-.03em] text-white ${className}`}>Beyond<span className="text-[#6d8ff0]">Hire</span></span>;
}

/** The small heading with a line that runs across the page. */
export function SectionHeading({ note, children }) {
  return (
    <div className="mb-3.5 mt-[30px] flex items-center gap-3.5">
      <h2 className={eyebrow}>{children}</h2>
      <span className="h-px flex-1 bg-line" />
      {note && <span className="text-[12.5px] text-ink-3">{note}</span>}
    </div>
  );
}

/** Rounded search box used above lists. */
export const SearchInput = ({ onChange, ...props }) => (
  <input type="search" onChange={(e) => onChange(e.target.value)} className={`${control} h-[38px] min-w-[220px] max-w-[340px] flex-1 rounded-full! bg-glass-2! px-4!`} {...props} />
);

/** Dropdown without a label above it. Give it an aria-label. */
export const Select = ({ className = "", ...props }) => (
  <select className={`rounded-[10px] border border-line-2 bg-canvas/50 px-2.5 text-ink focus:border-brand focus:outline-none focus:ring-3 focus:ring-brand-soft disabled:opacity-50 [&>option]:bg-[#0f172a] ${className}`} {...props} />
);

export function FullPageMessage({ title, children }) {
  return (
    <div className="grid min-h-screen place-items-center p-6 text-center">
      <div>
        {title && <h1 className="mb-1.5 text-base font-semibold">{title}</h1>}
        <div className="text-ink-3">{children}</div>
      </div>
    </div>
  );
}

export function ErrorBox({ children }) {
  return (
    <div role="alert" className="mb-3.5 rounded-control border border-bad/30 bg-bad-soft px-3.5 py-2.5 text-[13px] text-[#fecdd3]">
      {children}
    </div>
  );
}

/** A yellow "please note" box. */
export const Notice = ({ children }) => (
  <p className="mb-4 rounded-[14px] border border-warn/20 bg-warn-soft px-4 py-[11px] text-[13px] text-[#fde68a]">{children}</p>
);

/** Initials in a circle. Interviewers are purple, HR is teal. */
export const Avatar = ({ name, role }) => (
  <div
    aria-hidden="true"
    className={`grid size-[34px] flex-none place-items-center rounded-full border border-white/15 bg-linear-135 text-xs font-bold text-white ${
      role === "Interviewer" ? "from-[#8b5cf6] to-brand" : "from-brand to-teal"
    }`}
  >
    {initials(name)}
  </div>
);

/** A row of big numbers: tiles={[["Interviewers", 4], ...]} */
export const StatTiles = ({ tiles }) => (
  <dl className="mb-[18px] grid grid-cols-2 gap-3.5 min-[901px]:grid-cols-4">
    {tiles.map(([label, value]) => (
      <Card key={label} className="px-5 py-[18px]">
        <dt className={eyebrow}>{label}</dt>
        <dd className="mt-1.5 text-[34px] font-light leading-normal tracking-[-.03em]">{value}</dd>
      </Card>
    ))}
  </dl>
);

const STATUS_KINDS = { Open: "green", "On hold": "amber" };

export const StatusBadge = ({ status }) => <Pill kind={STATUS_KINDS[status]} className="whitespace-nowrap">{status}</Pill>;

/** "Nothing here" message. Use plain inside a card or panel, which already draws the box. */
export function EmptyState({ title, plain = false, children }) {
  const Box = plain ? "div" : Card;
  return (
    <Box className="px-5 py-14 text-center text-ink-3">
      <div className="mb-1.5 text-base font-semibold text-ink">{title}</div>
      {children}
    </Box>
  );
}

/** Shown in place of a page until its data arrives, or if it can't be loaded. */
export const PageLoading = ({ error, what }) => (
  <div className="pt-[18px]">
    <EmptyState title={error ? `Couldn't load ${what}` : "Loading…"}>{error?.message}</EmptyState>
  </div>
);

/** A card with a title row. "action" is an optional button on the right. */
export function Panel({ title, action, padded = false, className = "", children }) {
  return (
    <Card className={`min-w-0 ${className}`}>
      <div className="flex min-h-[63px] items-center justify-between gap-2.5 border-b border-line px-[22px] py-3">
        <h2 className="text-[15px] font-semibold">{title}</h2>
        {action}
      </div>
      {padded ? <div className="px-[22px] py-[18px]">{children}</div> : children}
    </Card>
  );
}

/** Label and value pairs: rows={[["Phone", "98..."], ...]} */
export const DetailsList = ({ rows }) => (
  <dl className="grid grid-cols-[130px_1fr] gap-3 text-[13.5px]">
    {rows.map(([label, value]) => (
      <div key={label} className="contents">
        <dt className="text-ink-3">{label}</dt>
        <dd className="font-medium [overflow-wrap:anywhere]">{value || "—"}</dd>
      </div>
    ))}
  </dl>
);

const TAG_KINDS = { default: "bg-brand-soft text-[#a9bdf8]", good: "bg-good-soft text-good", bad: "bg-bad-soft text-bad" };

export const Tag = ({ kind = "default", children }) => (
  <span className={`mb-[5px] mr-[5px] inline-block rounded-lg px-2.5 py-[3px] text-xs font-medium ${TAG_KINDS[kind]}`}>{children}</span>
);

/** A score out of 100: green from 70, amber from 50, red below. */
export function ScorePill({ score }) {
  if (score == null) return <span className="text-ink-3">—</span>;
  const colour = score >= 70 ? "bg-good-soft text-good" : score >= 50 ? "bg-warn-soft text-warn" : "bg-bad-soft text-bad";
  return <span className={`inline-block min-w-11 rounded-lg px-[9px] py-[3px] text-center font-semibold ${colour}`}>{Math.round(score)}</span>;
}

// Table cells
export const th = `px-[18px] py-3 text-left border-b border-line ${eyebrow}`;
export const td = "px-[18px] py-[13px] align-middle";
export const tr = "border-b border-line last:border-b-0";
export const clickableRow = `${tr} cursor-pointer hover:bg-white/[.025]`;
