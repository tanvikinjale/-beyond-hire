import { formatDateTime } from "../../lib/format.js";
import { STAGE_COLORS } from "../../lib/stages.js";
import { Panel } from "../ui.jsx";

const GREY = "#94a3b8";

// A note added while moving stage is saved twice: on the move and as a comment. Show it only on the move.
const isMoveNote = (comment, events) =>
  events.some(
    (e) => e.kind === "stage" && e.note && e.note === comment.body && Math.abs(new Date(e.created_at) - new Date(comment.created_at)) < 5000,
  );

/** Stage changes and comments together, newest first. */
export default function Timeline({ candidate }) {
  const { events, comments, opening } = candidate;
  const items = [
    ...events.map((event) => ({ key: `event-${event.id}`, at: event.created_at, event })),
    ...comments.filter((m) => !isMoveNote(m, events)).toReversed().map((comment) => ({ key: `comment-${comment.id}`, at: comment.created_at, comment })),
  ]
    .sort((a, b) => a.at.localeCompare(b.at))
    .reverse();

  return (
    <Panel title="Activity timeline" padded>
      <ol>
        {items.map(({ key, at, event, comment }) => {
          if (comment) {
            const { body } = comment;
            return (
              <Item key={key} at={at} colour={GREY} note={`“${body.length > 160 ? `${body.slice(0, 160)}…` : body}”`}>
                <b className="text-ink">{comment.author}</b> commented
              </Item>
            );
          }
          if (event.kind === "created") {
            return (
              <Item key={key} at={at} colour={STAGE_COLORS.New} note={event.note}>
                <b className="text-ink">Added to {opening.title}</b> by {event.actor || "—"}
              </Item>
            );
          }
          if (event.kind === "agent") {
            return <Item key={key} at={at} colour="#8b5cf6" note={event.note}><b className="text-ink">✦ {event.actor}</b></Item>;
          }
          if (event.kind === "interview") {
            return <Item key={key} at={at} colour={GREY} note={event.note}><b className="text-ink">{event.actor}</b></Item>;
          }
          return (
            <Item key={key} at={at} colour={STAGE_COLORS[event.to_stage] ?? GREY} note={event.note}>
              Moved {event.from_stage && <>from <b className="text-ink">{event.from_stage}</b> </>}to <b className="text-ink">{event.to_stage}</b>
              {event.actor && ` by ${event.actor}`}
            </Item>
          );
        })}
      </ol>
    </Panel>
  );
}

function Item({ at, colour, note, children }) {
  return (
    <li
      style={{ "--c": colour }}
      className="relative grid grid-cols-[14px_1fr] gap-x-4 pb-[18px] text-[13.5px] text-ink-2 before:absolute before:bottom-0 before:left-[6px] before:top-5 before:w-[1.5px] before:bg-white/8 last:before:hidden"
    >
      <i aria-hidden="true" className="mt-[3px] size-3.5 rounded-full border-2 border-(--c) bg-[color-mix(in_srgb,var(--c)_35%,transparent)]" />
      <div className="min-w-0 [overflow-wrap:anywhere]">
        {children}
        <div className="text-xs text-ink-3">{formatDateTime(at)}</div>
        {note && <div className="mt-1.5 rounded-[10px] border border-line bg-white/3 px-3 py-2">{note}</div>}
      </div>
    </li>
  );
}
