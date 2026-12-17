import { STAGES, STAGE_COLORS } from "../lib/stages.js";
import { Card, eyebrow } from "./ui.jsx";

/**
 * The big summary at the top of a page: one large number, two small ones, and how many people are in each stage.
 * mini: [{ label, value, note }]   pipeline: { New: 3, Shortlisted: 1, ... }   footer: optional row underneath
 */
export default function Hero({ label, value, subtitle, mini, stripTitle, stripSubtitle, pipeline, footer }) {
  const total = STAGES.reduce((sum, stage) => sum + pipeline[stage], 0);
  return (
    <Card className="grid min-[1101px]:grid-cols-[400px_1fr]">
      <div className="border-line px-[26px] py-6 max-[1100px]:border-b min-[1101px]:border-r">
        <div className={eyebrow}>{label}</div>
        <div className="mb-3 mt-3.5 text-[56px] font-light leading-[1.05] tracking-[-.04em] min-[901px]:text-[76px]">{value}</div>
        <div className="mb-3 h-[3px] w-[34px] rounded-full bg-[#f59e0b]" />
        <div className="text-[13px] text-ink-3">{subtitle}</div>
        <div className="mt-[26px] grid grid-cols-2 gap-[18px]">
          {mini.map((m) => (
            <div key={m.label}>
              <div className={eyebrow}>{m.label}</div>
              <div className="mt-1.5 text-[26px] font-semibold tracking-[-.02em]">{m.value}</div>
              <div className="text-xs text-ink-3">{m.note}</div>
            </div>
          ))}
        </div>
      </div>
      <div className="flex min-w-0 flex-col px-[26px] py-6">
        <h2 className="text-[15px] font-semibold">{stripTitle}</h2>
        <div className="text-xs text-ink-3">{stripSubtitle}</div>
        <div className="my-auto grid grid-cols-2 gap-2 pt-[18px] min-[480px]:grid-cols-3 min-[901px]:grid-cols-6">
          {STAGES.map((stage) => (
            <StageTile key={stage} stage={stage} count={pipeline[stage]} total={total} />
          ))}
        </div>
      </div>
      {footer && (
        <div className="col-span-full flex flex-wrap items-center gap-2.5 border-t border-line px-[26px] py-3 text-[12.5px] text-ink-3">{footer}</div>
      )}
    </Card>
  );
}

function StageTile({ stage, count, total }) {
  return (
    <div
      style={{ "--c": STAGE_COLORS[stage] }}
      className="group min-w-0 rounded-[14px] border border-[color-mix(in_srgb,var(--c)_22%,transparent)] bg-[color-mix(in_srgb,var(--c)_13%,transparent)] px-2.5 pb-3.5 pt-3"
    >
      <div className="truncate text-[10px] font-bold uppercase tracking-[.04em] text-ink-2" title={stage}>{stage}</div>
      <div className="mb-2.5 mt-1.5 text-[30px] font-light leading-normal tracking-[-.02em]">{count}</div>
      {/* the dotted line joining the stages */}
      <div aria-hidden="true" className="relative hidden h-2.5 before:absolute before:-inset-x-2.5 before:top-1 before:h-[1.5px] before:bg-white/18 group-first:before:left-1/2 group-last:before:right-1/2 min-[901px]:block">
        <i
          className={`absolute left-1/2 top-0 -ml-[5px] size-2.5 rounded-full ${
            count ? "bg-white shadow-[0_0_0_3px_color-mix(in_srgb,var(--c)_35%,transparent)]" : "border-[1.5px] border-white/35"
          }`}
        />
      </div>
      <div className="mt-1.5 text-center text-[11px] text-ink-3">{total ? `${Math.round((100 * count) / total)}%` : "—"}</div>
    </div>
  );
}
