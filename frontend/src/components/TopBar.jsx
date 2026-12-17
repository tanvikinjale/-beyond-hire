import { useEffect, useRef, useState } from "react";
import { Link, useNavigate } from "react-router";

import { useAuth } from "../hooks/useAuth.jsx";
import { useToast } from "./Toast.jsx";
import { Logo, Pill } from "./ui.jsx";

const initials = (name) => (name || "?").split(/\s+/).filter(Boolean).slice(0, 2).map((word) => word[0].toUpperCase()).join("");

export default function TopBar({ onToggleSidebar, onChangePassword }) {
  return (
    <header className="sticky top-0 z-40 flex h-14 items-center gap-3.5 bg-linear-to-b from-canvas/95 to-canvas/70 px-5 backdrop-blur-md">
      <button type="button" onClick={onToggleSidebar} aria-label="Toggle sidebar" className="rounded-lg p-1.5 text-lg leading-none text-ink-2 hover:bg-glass-2">☰</button>
      <Link to="/"><Logo /></Link>
      <span className="rounded-md border border-line bg-glass-2 px-[7px] py-0.5 text-[10px] font-semibold tracking-[.04em] text-ink-3">v1.0</span>
      <span className="flex-1" />
      <SearchBox />
      <UserMenu onChangePassword={onChangePassword} />
    </header>
  );
}

function SearchBox() {
  const input = useRef(null);
  const navigate = useNavigate();

  useEffect(() => {
    function onKeyDown(event) {
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "k") {
        event.preventDefault();
        input.current.focus();
      }
    }
    document.addEventListener("keydown", onKeyDown);
    return () => document.removeEventListener("keydown", onKeyDown);
  }, []);

  function submit(event) {
    event.preventDefault();
    const q = input.current.value.trim();
    navigate(q ? `/?q=${encodeURIComponent(q)}` : "/");
  }

  return (
    <form onSubmit={submit} role="search" className="relative hidden w-[260px] min-[901px]:block">
      <input
        ref={input}
        aria-label="Search openings"
        placeholder="Search openings, skills…"
        className="h-9 w-full rounded-full border border-line bg-glass-2 pl-4 pr-16 text-[13px] placeholder:text-ink-4 focus:border-brand focus:outline-none focus:ring-3 focus:ring-brand-soft"
      />
      <span className="pointer-events-none absolute right-2 top-2 rounded-md bg-white/8 px-[7px] py-0.5 text-[10.5px] font-semibold text-ink-3">Ctrl K</span>
    </form>
  );
}

function UserMenu({ onChangePassword }) {
  const { user, isHR, signOut } = useAuth();
  const toast = useToast();
  const [open, setOpen] = useState(false);
  const wrap = useRef(null);

  useEffect(() => {
    if (!open) return;
    const onClick = (event) => !wrap.current.contains(event.target) && setOpen(false);
    const onKeyDown = (event) => event.key === "Escape" && setOpen(false);
    document.addEventListener("click", onClick);
    document.addEventListener("keydown", onKeyDown);
    return () => {
      document.removeEventListener("click", onClick);
      document.removeEventListener("keydown", onKeyDown);
    };
  }, [open]);

  const item = "block w-full rounded-[10px] px-3 py-[9px] text-left font-medium text-ink-2 hover:bg-glass-2 hover:text-white";
  return (
    <div ref={wrap} className="relative">
      <button
        type="button"
        onClick={() => setOpen(!open)}
        aria-label="Your account"
        aria-expanded={open}
        title={`${user.name} · ${user.role}`}
        className="grid size-[34px] place-items-center rounded-full border-2 border-white/15 bg-linear-135 from-brand to-teal text-[13px] font-bold text-white"
      >
        {initials(user.name)}
      </button>
      {open && (
        <div className="absolute right-0 top-11 z-[70] w-[250px] rounded-2xl border border-line-2 bg-panel p-1.5 shadow-pop">
          <div className="mb-1.5 border-b border-line p-3">
            <div className="truncate font-bold">{user.name}</div>
            <div className="truncate text-xs text-ink-3">{user.email}</div>
            <Pill kind="blue" className="mt-2">{user.role}</Pill>
          </div>
          {isHR && <Link to="/team" onClick={() => setOpen(false)} className={item}>👥 Team & access</Link>}
          <button type="button" onClick={() => { setOpen(false); onChangePassword(); }} className={item}>🔑 Change password</button>
          <button type="button" onClick={() => signOut().catch((e) => toast(e.message, true))} className={item}>↩ Sign out</button>
        </div>
      )}
    </div>
  );
}
