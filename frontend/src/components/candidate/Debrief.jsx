import { useAuth } from "../../hooks/useAuth.jsx";
import { useCreateDebrief } from "../../hooks/useCandidate.js";
import { formatDateTime } from "../../lib/format.js";
import { useToast } from "../Toast.jsx";
import { Button, eyebrow, Panel, Pill } from "../ui.jsx";

const SUGGESTIONS = {
  advance: ["Move forward", "green"],
  more_info: ["Find out more first", "amber"],
  reject: ["Don't move forward", "default"],
};

/** The interviewers' comments, summed up. Every point links to the comments it came from. */
export default function Debrief({ candidate }) {
  const { isHR } = useAuth();
  const toast = useToast();
  const create = useCreateDebrief(candidate.id);
  const { debrief: d, comments } = candidate;
  if (!d && !comments.length) return null; // nothing to sum up yet

  const write = () =>
    create.mutate(undefined, { onSuccess: () => toast("Debrief ready"), onError: (e) => toast(e.message, true) });

  // With the same comments the AI would only give the same answer
  const canWrite = isHR && comments.length > 0 && (!d || d.outdated || d.engine === "template");
  const button = canWrite && (
    <Button size="sm" kind="ai" onClick={write} disabled={create.isPending}>
      <span aria-hidden="true" className={create.isPending ? "animate-spin" : ""}>✦</span>
      {create.isPending ? "Reading…" : d ? "Update debrief" : "Create debrief"}
    </Button>
  );
  const [label, kind] = SUGGESTIONS[d?.suggestion] ?? [];

  return (
    <Panel title="Debrief" action={button} padded>
      <p role="status" className="text-xs text-ink-3">{create.isPending && "Reading the comments. This can take up to a minute…"}</p>
      {!d && !create.isPending && (
        <p className="text-ink-3">{isHR ? "When the interviewers have left their feedback, create a summary of it here." : "HR can create a summary of the comments here."}</p>
      )}
      {d && (
        <div className="grid gap-4">
          {d.outdated && <p className="text-[13.5px] text-warn">The comments changed after this was written.</p>}
          {label && (
            <div>
              <div className="flex flex-wrap items-center gap-2.5"><span className={eyebrow}>Suggestion</span><Pill kind={kind}>{label}</Pill></div>
              <p className="mt-2 leading-relaxed text-ink-2 [overflow-wrap:anywhere]">{d.reason}</p>
              <p className="mt-1 text-xs text-ink-3">Only a suggestion. Read the comments, then decide yourself.</p>
            </div>
          )}
          <Points title="For" points={d.points_for} comments={comments} empty="No clear points for." />
          <Points title="Against" points={d.points_against} comments={comments} empty="No clear points against." />
          {d.disagreements.length > 0 && <Points title="Where they disagree" points={d.disagreements} comments={comments} />}
          <p className="text-xs text-ink-3">
            {d.engine === "template"
              ? "AI wasn't available, so these are sentences picked by simple words. Many may be missing, and there is no suggestion"
              : `Written by AI (${d.engine})`} · {formatDateTime(d.created_at)}
          </p>
        </div>
      )}
    </Panel>
  );
}

function Points({ title, points, comments, empty }) {
  return (
    <section>
      <h3 className={eyebrow}>{title}</h3>
      {points.length ? (
        <ul className="mt-1 divide-y divide-line">
          {points.map((p, i) => (
            <li key={i} className="py-2.5 leading-relaxed text-ink-2 [overflow-wrap:anywhere]">
              {p.point}
              <span className="mt-0.5 flex flex-wrap gap-x-3 text-xs">
                {p.comment_ids.map((id) => (
                  <a key={id} href={`#comment-${id}`} className="text-link hover:underline">{comments.find((m) => m.id === id)?.author}’s comment ↑</a>
                ))}
              </span>
            </li>
          ))}
        </ul>
      ) : (
        <p className="mt-1.5 text-[13.5px] text-ink-3">{empty}</p>
      )}
    </section>
  );
}
