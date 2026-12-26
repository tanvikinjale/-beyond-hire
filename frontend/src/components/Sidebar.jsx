import { NavLink } from "react-router";

import { useAuth } from "../hooks/useAuth.jsx";
import { useInbox } from "../hooks/useInbox.js";
import { useOpenings } from "../hooks/useOpenings.js";
import { needsPassword, useTeam } from "../hooks/useTeam.js";

function Item({ to, icon, count, end, onClick, children }) {
  return (
    <NavLink
      to={to}
      end={end}
      onClick={onClick}
      className={({ isActive }) =>
        `group mb-0.5 flex h-10 items-center gap-3 rounded-control px-3 font-medium ${
          isActive ? "active bg-brand text-white shadow-brand" : "text-ink-2 hover:bg-glass-2 hover:text-white"
        }`
      }
    >
      <span aria-hidden="true" className="w-[18px] flex-none text-center opacity-85">{icon}</span>
      <span className="truncate">{children}</span>
      <span className="ml-auto text-[11px] font-semibold text-ink-3 group-[.active]:text-[#dbe4ff]">{count}</span>
    </NavLink>
  );
}

/** A number that asks for attention. */
const Badge = ({ children, what = "waiting for a decision" }) => (
  <span className="inline-block min-w-5 rounded-full bg-brand px-1.5 py-0.5 text-center text-white group-[.active]:bg-white/25">
    {children}<span className="sr-only"> {what}</span>
  </span>
);

const heading = "flex items-center justify-between px-3 pb-2.5 pt-2 text-[11px] font-bold uppercase tracking-[.16em] text-slate-200";

/** collapsed hides it on wide screens; open shows it on small ones, where it floats above the page. */
export default function Sidebar({ collapsed, open, onNavigate }) {
  const { user, isAdmin, isHR } = useAuth();
  const { data: openings } = useOpenings();
  const { data: inbox } = useInbox();
  const { data: team } = useTeam();
  const forgot = team?.filter(needsPassword).length;
  const active = openings?.filter((o) => o.status !== "Closed") ?? [];

  return (
    <aside
      className={`${open ? "flex" : "hidden"} ${collapsed ? "min-[901px]:hidden" : "min-[901px]:flex"} fixed left-3 top-16 z-50 h-[calc(100vh-80px)] w-[290px] flex-col overflow-hidden rounded-panel bg-side shadow-inset ring-1 ring-line backdrop-blur-lg min-[901px]:sticky min-[901px]:left-auto min-[901px]:z-auto min-[901px]:w-[316px] min-[901px]:flex-none`}
    >
      <div className="flex-1 overflow-auto px-2 py-3.5">
        <div className={heading}>Workspace</div>
        <nav aria-label="Workspace" className="mb-3.5">
          <Item to="/" end icon="▦" count={openings?.length} onClick={onNavigate}>All openings</Item>
          {isHR && (
            <Item to="/inbox" icon="✉" count={inbox?.pending.length ? <Badge>{inbox.pending.length}</Badge> : ""} onClick={onNavigate}>Inbox</Item>
          )}
          {isAdmin && (
            <Item to="/team" icon="👥" count={forgot ? <Badge what="waiting for a new password">{forgot}</Badge> : ""} onClick={onNavigate}>Team & access</Item>
          )}
        </nav>
        <div className={heading}>Active roles {openings && <span className="font-semibold text-ink-3">· {active.length}</span>}</div>
        <nav aria-label="Active roles">
          {active.map((o) => (
            <Item key={o.id} to={`/openings/${o.id}`} icon="◇" count={o.candidates || ""} onClick={onNavigate}>{o.title}</Item>
          ))}
          {openings && !active.length && <div className="px-3 text-xs text-ink-3">No open roles</div>}
        </nav>
      </div>
      <div className="flex items-center gap-2.5 border-t border-line px-4 py-3">
        <span className="flex items-center gap-2 text-[13px] font-medium text-good">
          <span className="size-[7px] rounded-full bg-good shadow-[0_0_8px_var(--color-good)]" />Online
        </span>
        <span className="ml-auto min-w-0 text-right text-xs leading-tight text-ink-3">
          <span className="block truncate">{user.name}</span>{user.role}
        </span>
      </div>
    </aside>
  );
}
