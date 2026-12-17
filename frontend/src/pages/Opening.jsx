import { useState } from "react";
import { Link, useLocation, useNavigate, useParams } from "react-router";

import ConfirmDialog from "../components/ConfirmDialog.jsx";
import CandidatesTab from "../components/opening/CandidatesTab.jsx";
import DashboardTab from "../components/opening/DashboardTab.jsx";
import JobDescriptionTab from "../components/opening/JobDescriptionTab.jsx";
import { useToast } from "../components/Toast.jsx";
import { Button, EmptyState, Select, StatusBadge } from "../components/ui.jsx";
import { useAuth } from "../hooks/useAuth.jsx";
import { useCandidates, useDashboard, useDeleteOpening, useUpdateOpening } from "../hooks/useOpenings.js";
import { plural } from "../lib/format.js";
import NotFound from "./NotFound.jsx";

// The key makes React start fresh for each opening, so search text or an unsaved edit never carries over
export default function Opening() {
  const { id } = useParams();
  return /^\d+$/.test(id) ? <OpeningPage key={id} id={Number(id)} /> : <NotFound />;
}

function OpeningPage({ id }) {
  const navigate = useNavigate();
  const { hash } = useLocation();
  const dashboard = useDashboard(id);
  const candidates = useCandidates(id);

  if (dashboard.error?.status === 404) return <NotFound />;
  if (!dashboard.data) {
    return (
      <div className="pt-[18px]">
        <EmptyState title={dashboard.error ? "Couldn't load this opening" : "Loading…"}>{dashboard.error?.message}</EmptyState>
      </div>
    );
  }

  const { opening } = dashboard.data;
  const count = candidates.data?.length;
  const tabs = [["dash", "Dashboard"], ["jd", "Job Description"], ["cands", count ? `Candidates (${count})` : "Candidates"]];
  // The tab is in the address (/openings/1#jd), so reloads and links open the right one
  const current = tabs.some(([key]) => `#${key}` === hash) ? hash.slice(1) : "dash";
  const showTab = (key) => navigate({ hash: key }, { replace: true });

  return (
    <div className="px-1">
      <title>{`${opening.title} · Beyond Hire`}</title>
      <Header opening={opening} candidateCount={dashboard.data.total} />
      <div role="tablist" aria-label="Opening sections" className="mb-[18px] inline-flex flex-wrap gap-1 rounded-[14px] border border-line bg-glass p-1">
        {tabs.map(([key, label]) => (
          <button
            key={key}
            type="button"
            role="tab"
            id={`tab-${key}`}
            aria-selected={current === key}
            aria-controls={`panel-${key}`}
            onClick={() => showTab(key)}
            className={`rounded-[10px] px-4 py-2 text-[13.5px] font-semibold ${current === key ? "bg-brand text-white" : "text-ink-3 hover:text-white"}`}
          >
            {label}
          </button>
        ))}
      </div>
      {/* Hidden tabs stay on the page, so switching tabs doesn't lose an unsaved edit or a search */}
      <TabPanel name="dash" current={current}><DashboardTab dashboard={dashboard.data} onViewAll={() => showTab("cands")} /></TabPanel>
      <TabPanel name="jd" current={current}><JobDescriptionTab opening={opening} /></TabPanel>
      <TabPanel name="cands" current={current}><CandidatesTab openingId={id} query={candidates} /></TabPanel>
    </div>
  );
}

const TabPanel = ({ name, current, children }) => (
  <section role="tabpanel" id={`panel-${name}`} aria-labelledby={`tab-${name}`} hidden={name !== current}>{children}</section>
);

function Header({ opening, candidateCount }) {
  const { isHR } = useAuth();
  return (
    <div className="flex flex-wrap items-end justify-between gap-4 py-[18px]">
      <div className="min-w-0">
        <div className="mb-1.5 text-[10.5px] font-semibold uppercase tracking-[.16em] text-ink-3 [overflow-wrap:anywhere]">
          <Link to="/" className="hover:text-white">Openings</Link> / {opening.title}
        </div>
        <div className="flex flex-wrap items-center gap-2.5">
          <h1 className="text-[32px] font-semibold leading-tight tracking-[-.035em] [overflow-wrap:anywhere]">{opening.title}</h1>
          <StatusBadge status={opening.status} />
        </div>
        <div className="mt-1 text-xs text-ink-3">
          {[opening.department, opening.location, opening.employment_type, opening.experience].filter(Boolean).join(" · ")}
        </div>
      </div>
      {isHR && <HeaderActions opening={opening} candidateCount={candidateCount} />}
    </div>
  );
}

function HeaderActions({ opening, candidateCount }) {
  const toast = useToast();
  const navigate = useNavigate();
  const update = useUpdateOpening(opening.id);
  const remove = useDeleteOpening(opening.id);
  const [deleting, setDeleting] = useState(false);

  function changeStatus(event) {
    update.mutate({ status: event.target.value }, {
      onSuccess: () => toast("Opening updated"),
      onError: (e) => toast(e.message, true),
    });
  }

  async function confirmDelete() {
    await remove.mutateAsync();
    toast("Opening deleted");
    navigate("/", { replace: true });
  }

  return (
    <div className="flex flex-wrap items-center gap-2">
      <Select
        aria-label="Opening status"
        value={update.isPending ? update.variables.status : opening.status}
        onChange={changeStatus}
        disabled={update.isPending}
        className="h-[38px]"
      >
        <option>Open</option><option>On hold</option><option>Closed</option>
      </Select>
      <Button kind="danger" onClick={() => setDeleting(true)}>Delete</Button>
      <Button as={Link} to={`/openings/${opening.id}/ranker`} kind="primary">✦ Resume Ranker</Button>
      {deleting && (
        <ConfirmDialog title="Delete this opening?" confirmLabel="Delete opening" onConfirm={confirmDelete} onClose={() => setDeleting(false)}>
          This deletes <b className="text-ink">{opening.title}</b>
          {candidateCount > 0 && <> and its <b className="text-ink">{plural(candidateCount, "candidate")}</b>, with their resumes, comments and history</>}. It can't be undone.
        </ConfirmDialog>
      )}
    </div>
  );
}
