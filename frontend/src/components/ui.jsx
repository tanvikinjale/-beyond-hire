// Small building blocks shared by every page.
import { useId } from "react";

const BUTTON_KINDS = {
  default: "border-line-2 bg-glass-2 text-ink hover:bg-white/10 hover:text-white",
  primary: "border-transparent bg-brand text-white shadow-brand hover:bg-brand-600",
  ghost: "border-transparent bg-transparent text-ink hover:bg-white/10",
  upload: "border-dashed border-brand/55 bg-brand-soft text-[#c7d4fb] hover:border-brand hover:bg-brand/26",
  ai: "border-[#8b5cf6]/50 bg-linear-135 from-[#8b5cf6]/22 to-teal/14 text-[#e4dcff] hover:border-[#8b5cf6]",
};
const BUTTON_SIZES = { md: "h-[38px] rounded-control px-4 text-[13.5px]", sm: "h-[30px] rounded-[10px] px-3 text-xs" };

export function Button({ kind = "default", size = "md", type = "button", className = "", ...props }) {
  return (
    <button
      type={type}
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

export function Logo({ className = "text-lg" }) {
  return <span className={`font-bold tracking-[-.03em] text-white ${className}`}>Beyond<span className="text-[#6d8ff0]">Hire</span></span>;
}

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

const STATUS_KINDS = { Open: "green", "On hold": "amber" };

export const StatusBadge = ({ status }) => <Pill kind={STATUS_KINDS[status]} className="whitespace-nowrap">{status}</Pill>;

export function EmptyState({ title, children }) {
  return (
    <Card className="px-5 py-14 text-center text-ink-3">
      <div className="mb-1.5 text-base font-semibold text-ink">{title}</div>
      {children}
    </Card>
  );
}
