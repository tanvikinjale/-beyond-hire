import { useState } from "react";

import { useAuth } from "../../hooks/useAuth.jsx";
import { useMoveCandidate } from "../../hooks/useCandidate.js";
import { formatDate, formatDateTime, plural } from "../../lib/format.js";
import { FLOW, STAGES, STAGE_COLORS } from "../../lib/stages.js";
import { useToast } from "../Toast.jsx";
import { Button, Card, Field, Pill } from "../ui.jsx";
import ReasonDialog from "./ReasonDialog.jsx";

export default function HiringProgress({ candidate }) {
  const { events } = candidate;
  const first = events[0];
  const days = first ? Math.max(0, Math.floor((Date.now() - new Date(first.created_at)) / 86_400_000)) : 0;
  return (
    <Card>
      <div className="flex flex-wrap items-center justify-between gap-2.5 border-b border-line px-[22px] py-[18px]">
        <div>
          <h2 className="text-[15px] font-semibold">Hiring progress</h2>
          {first && <div className="text-xs text-ink-3">Added {formatDate(first.created_at)} · last update {formatDateTime(events.at(-1).created_at)}</div>}
        </div>
        <Pill>{plural(days, "day")} in process</Pill>
      </div>
      <div className="px-[22px] py-[18px]">
        <Steps stage={candidate.stage} events={events} />
        {/* The key resets the form after a move, so it suggests the next stage again */}
        <MoveForm key={candidate.stage} candidate={candidate} />
      </div>
    </Card>
  );
}

function Steps({ stage, events }) {
  const reached = {}; // the last time each stage was entered
  for (const event of events) if (event.to_stage) reached[event.to_stage] = event.created_at;

  const rejected = stage === "Rejected";
  const lastStep = rejected ? (events.findLast((e) => FLOW.includes(e.to_stage))?.to_stage ?? "New") : stage;
  const current = FLOW.indexOf(lastStep);

  return (
    <div className="overflow-x-auto py-1.5">
      <ol className="flex min-w-[520px] items-start">
        {FLOW.map((name, i) => {
          const state = i < current ? "done" : i > current ? "todo" : rejected ? "stopped" : "current";
          const date = state === "todo" ? "Pending" : reached[name] ? formatDate(reached[name]) : "—";
          return <Step key={name} name={name} state={state} icon={state === "done" ? "✓" : i + 1} date={date} />;
        })}
        {rejected && <Step name="Rejected" state="current" icon="✕" date={reached.Rejected && formatDate(reached.Rejected)} />}
      </ol>
    </div>
  );
}

const BUBBLES = {
  todo: "border-white/14 bg-white/5 text-ink-3",
  done: "border-(--c) bg-[color-mix(in_srgb,var(--c)_30%,transparent)] text-white",
  stopped: "border-(--c) bg-[color-mix(in_srgb,var(--c)_30%,transparent)] text-white",
  current: "border-(--c) bg-(--c) text-white shadow-[0_0_0_5px_color-mix(in_srgb,var(--c)_25%,transparent)]",
};

function Step({ name, state, icon, date }) {
  return (
    <li
      style={{ "--c": STAGE_COLORS[name] }}
      aria-current={state === "current" ? "step" : undefined}
      // "before" draws the line joining this step to the one on its left
      className={`relative flex-1 px-1.5 text-center before:absolute before:left-[calc(-50%+22px)] before:right-[calc(50%+22px)] before:top-[17px] before:h-0.5 before:rounded-full first:before:hidden ${
        state === "todo" ? "before:bg-white/10" : "before:bg-(--c)"
      }`}
    >
      <div className={`mx-auto grid size-9 place-items-center rounded-full border-[1.5px] text-[13px] font-semibold ${BUBBLES[state]}`}>{icon}</div>
      <div className={`mt-2.5 text-[10.5px] font-bold uppercase tracking-[.1em] ${state === "todo" ? "text-ink-4" : "text-ink-2"}`}>{name}</div>
      <div className={`mt-[3px] text-xs ${state === "current" ? "font-medium text-ink" : "text-ink-3"}`}>{date}</div>
    </li>
  );
}

function MoveForm({ candidate }) {
  const { isHR } = useAuth();
  const toast = useToast();
  const move = useMoveCandidate(candidate);
  // Suggest the next step. Hired and Rejected have none, so they suggest no change.
  const next = candidate.stage === "Rejected" ? undefined : FLOW[FLOW.indexOf(candidate.stage) + 1];
  const [stage, setStage] = useState(next ?? candidate.stage);
  const [note, setNote] = useState("");
  const [asking, setAsking] = useState(false); // why HR decides against the AI
  const view = candidate.ai_view;

  function submit(event) {
    event.preventDefault();
    if (isHR && view?.against.includes(stage)) setAsking(true);
    else moveNow({ note }).catch((e) => toast(e.message, true));
  }

  async function moveNow(change) {
    await move.mutateAsync({ stage, ...change });
    toast(`Moved to ${stage}`);
  }

  return (
    <>
      <form onSubmit={submit} className="mt-5 flex flex-wrap items-end gap-x-3 border-t border-line pt-[18px]">
        <div className="w-[190px]">
          <Field label="Move to stage" as="select" value={stage} onChange={(e) => setStage(e.target.value)}>
            {STAGES.map((s) => <option key={s}>{s}</option>)}
          </Field>
        </div>
        <div className="min-w-[220px] flex-1">
          <Field label="Note for this change (optional)" value={note} maxLength={2000} onChange={(e) => setNote(e.target.value)} placeholder="e.g. Cleared technical round with Panel A" />
        </div>
        <Button type="submit" kind="primary" className="mb-4 h-[41px]" disabled={move.isPending || stage === candidate.stage}>
          {move.isPending ? "Updating…" : "Update stage"}
        </Button>
      </form>
      {asking && <ReasonDialog view={view} stage={stage} note={note} onMove={moveNow} onClose={() => setAsking(false)} />}
    </>
  );
}
