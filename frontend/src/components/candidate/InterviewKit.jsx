import { useAuth } from "../../hooks/useAuth.jsx";
import { useCreateKit } from "../../hooks/useCandidate.js";
import { formatDateTime } from "../../lib/format.js";
import { useToast } from "../Toast.jsx";
import { Button, Panel, Tag } from "../ui.jsx";

/** Interview questions written for this candidate. Everyone can read them; HR can ask for new ones. */
export default function InterviewKit({ candidate }) {
  const { isHR } = useAuth();
  const toast = useToast();
  const create = useCreateKit(candidate.id);
  const kit = candidate.interview_kit;

  const write = () =>
    create.mutate(undefined, { onSuccess: () => toast("Interview kit ready"), onError: (e) => toast(e.message, true) });

  const button = isHR && (
    <Button size="sm" kind="ai" onClick={write} disabled={create.isPending}>
      <span aria-hidden="true" className={create.isPending ? "animate-spin" : ""}>✦</span>
      {create.isPending ? "Writing…" : kit ? "Regenerate" : "Create interview kit"}
    </Button>
  );

  return (
    <Panel title="Interview kit" action={button} padded>
      <p role="status" className="text-xs text-ink-3">
        {create.isPending
          ? "Writing questions for this candidate. This can take up to a minute…"
          : kit && `${kit.engine === "template" ? "Standard questions from a template (AI wasn't available)" : `Written by AI (${kit.engine})`} · ${formatDateTime(kit.created_at)}. Use what helps, and skip the rest.`}
      </p>
      {kit ? (
        <ol className="mt-2 divide-y divide-line">
          {kit.questions.map((q, i) => (
            <li key={i} className="grid grid-cols-[22px_1fr] gap-x-2 py-3.5 [overflow-wrap:anywhere]">
              <span className="font-semibold text-ink-3">{i + 1}</span>
              <div>
                <p className="mb-2 font-medium leading-relaxed">{q.question}</p>
                <Tag>{q.skill}</Tag>
                <details className="mt-1">
                  <summary className="cursor-pointer text-[13px] font-semibold text-link">What a good answer looks like</summary>
                  <p className="mt-1.5 text-[13.5px] leading-relaxed text-ink-2">{q.good_answer}</p>
                </details>
              </div>
            </li>
          ))}
        </ol>
      ) : (
        !create.isPending && (
          <p className="py-6 text-center text-ink-3">
            No interview kit yet. {isHR ? "Create one to get questions based on this candidate's gaps and the job description." : "HR can create one."}
          </p>
        )
      )}
    </Panel>
  );
}
