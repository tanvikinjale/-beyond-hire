import { useState } from "react";
import { useSearchParams } from "react-router";

import AddOpeningDialog from "../components/AddOpeningDialog.jsx";
import Hero from "../components/Hero.jsx";
import OpeningCard from "../components/OpeningCard.jsx";
import { Button, control, EmptyState, eyebrow, Pill } from "../components/ui.jsx";
import { useAuth } from "../hooks/useAuth.jsx";
import { useOpenings } from "../hooks/useOpenings.js";
import { plural } from "../lib/format.js";
import { STAGES } from "../lib/stages.js";

const FILTERS = ["All", "Open", "On hold", "Closed"];

export default function Openings() {
  const { isHR } = useAuth();
  const { data: openings, error } = useOpenings();
  const [adding, setAdding] = useState(false);
  const openCount = openings?.filter((o) => o.status === "Open").length;

  return (
    <div className="px-1">
      <title>Openings · Beyond Hire</title>
      <div className="flex flex-wrap items-end justify-between gap-4 py-[18px]">
        <div>
          <div className="mb-1.5 flex items-center gap-2.5 text-[10.5px] font-semibold uppercase tracking-[.16em] text-ink-3">
            {new Date().toLocaleDateString("en-GB", { weekday: "long", day: "numeric", month: "long" })}
            {openings && <Pill kind="green" className="normal-case tracking-normal">{plural(openCount, "open role")}</Pill>}
          </div>
          <h1 className="text-[32px] font-semibold leading-tight tracking-[-.035em]">
            Hiring at Beyond, <span className="text-ink-3">at a glance</span>
          </h1>
        </div>
        {isHR && <Button kind="primary" onClick={() => setAdding(true)}>＋ Add opening</Button>}
      </div>

      {openings ? (
        <>
          <Summary openings={openings} />
          <OpeningList openings={openings} isHR={isHR} />
        </>
      ) : (
        <EmptyState title={error ? "Couldn't load openings" : "Loading openings…"}>{error?.message}</EmptyState>
      )}
      {adding && <AddOpeningDialog onClose={() => setAdding(false)} />}
    </div>
  );
}

function Summary({ openings }) {
  const withStatus = (status) => openings.filter((o) => o.status === status);
  const open = withStatus("Open");
  const onHold = withStatus("On hold").length;
  const closed = withStatus("Closed").length;
  const sum = (list, value) => list.reduce((total, o) => total + value(o), 0);
  const pipeline = Object.fromEntries(STAGES.map((stage) => [stage, sum(openings, (o) => o.pipeline[stage])]));
  const candidates = sum(openings, (o) => o.candidates);

  return (
    <Hero
      label="Active candidates"
      value={(candidates - pipeline.Hired - pipeline.Rejected).toLocaleString()}
      subtitle={<>In the pipeline right now, spread across <b className="text-ink">{open.length}</b> open role{open.length === 1 ? "" : "s"}</>}
      mini={[
        { label: "Positions to fill", value: sum(open, (o) => o.positions), note: `${pipeline.Hired} hired so far` },
        { label: "In interview", value: pipeline.Interview + pipeline.Offer, note: `${pipeline.Offer} at offer stage` },
      ]}
      stripTitle={`Where the ${plural(candidates, "candidate")} ${candidates === 1 ? "is" : "are"}`}
      stripSubtitle="From first screen to hire, across every opening"
      pipeline={pipeline}
      footer={
        <>
          <Pill kind="green">{open.length} open</Pill>
          {onHold > 0 && <Pill kind="amber">{onHold} on hold</Pill>}
          {closed > 0 && <Pill>{closed} closed</Pill>}
          <span>{pipeline.Shortlisted} waiting on shortlist review</span>
          <span className="ml-auto">Ranker: resume-ranker pipeline</span>
        </>
      }
    />
  );
}

function OpeningList({ openings, isHR }) {
  const [filter, setFilter] = useState("All");
  // The search text lives in the address (/?q=python), so the top bar's search box and links can set it too
  const [params, setParams] = useSearchParams();
  const search = params.get("q") ?? "";
  const wanted = search.toLowerCase().trim();

  const shown = openings.filter(
    (o) =>
      (filter === "All" || o.status === filter) &&
      [o.title, o.department, o.location, o.skills].join(" ").toLowerCase().includes(wanted),
  );

  return (
    <>
      <div className="mb-3.5 mt-[30px] flex items-center gap-3.5">
        <h2 className={eyebrow}>All openings</h2>
        <span className="h-px flex-1 bg-line" />
        <span className="text-[12.5px] text-ink-3">{openings.length} total</span>
      </div>
      <div className="mb-4 flex flex-wrap items-center gap-2.5">
        <input
          type="search"
          aria-label="Search openings by title, department, location or skill"
          placeholder="Search by title, department, location"
          value={search}
          onChange={(e) => setParams(e.target.value ? { q: e.target.value } : {}, { replace: true })}
          className={`${control} h-[38px] max-w-[340px] flex-1 rounded-full! bg-glass-2! px-4!`}
        />
        <div role="group" aria-label="Filter by status" className="flex flex-wrap gap-1.5">
          {FILTERS.map((name) => (
            <button
              key={name}
              type="button"
              aria-pressed={filter === name}
              onClick={() => setFilter(name)}
              className={`rounded-full border px-3.5 py-1.5 text-[12.5px] font-semibold ${
                filter === name ? "border-transparent bg-brand text-white" : "border-line-2 bg-glass text-ink-2 hover:bg-glass-2"
              }`}
            >
              {name}
            </button>
          ))}
        </div>
      </div>
      {shown.length ? (
        <div className="grid grid-cols-[repeat(auto-fill,minmax(min(330px,100%),1fr))] gap-3.5">
          {shown.map((o) => <OpeningCard key={o.id} opening={o} />)}
        </div>
      ) : openings.length ? (
        <EmptyState title="No openings match">Try a different search or filter.</EmptyState>
      ) : (
        <EmptyState title="No openings yet">
          {isHR ? <>Click <b>Add opening</b> to create your first role.</> : "HR hasn't posted any roles yet."}
        </EmptyState>
      )}
    </>
  );
}
