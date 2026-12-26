import { useState } from "react";
import { Navigate, Outlet } from "react-router";

import { useAuth } from "../hooks/useAuth.jsx";
import { loginUrl } from "../lib/api.js";
import PasswordDialog from "./PasswordDialog.jsx";
import Sidebar from "./Sidebar.jsx";
import TopBar from "./TopBar.jsx";
import { FullPageMessage } from "./ui.jsx";

/** The frame around every signed-in page: top bar, sidebar, and the page itself in <Outlet />. */
export default function Layout() {
  const { user, isPending, error } = useAuth();
  const [collapsed, setCollapsed] = useState(() => localStorage.getItem("bh_side") === "0");
  const [mobileOpen, setMobileOpen] = useState(false);
  const [changingPassword, setChangingPassword] = useState(false);

  if (isPending) return <FullPageMessage>Loading…</FullPageMessage>;
  if (error) return <FullPageMessage title="Can't reach the server">Check that the backend is running, then reload this page.</FullPageMessage>;
  if (!user) return <Navigate to={loginUrl()} replace />;
  // The server refuses everything else until a temporary password is changed, so don't load the page yet
  if (user.must_change) return <PasswordDialog forced onClose={() => {}} />;

  function toggleSidebar() {
    if (window.innerWidth <= 900) return setMobileOpen(!mobileOpen);
    localStorage.setItem("bh_side", collapsed ? "1" : "0"); // remembered for next time
    setCollapsed(!collapsed);
  }

  return (
    <>
      <TopBar onToggleSidebar={toggleSidebar} onChangePassword={() => setChangingPassword(true)} />
      <div className="flex min-h-[calc(100vh-56px)] gap-[18px] px-3 pt-2 min-[901px]:px-[18px]">
        <Sidebar collapsed={collapsed} open={mobileOpen} onNavigate={() => setMobileOpen(false)} />
        <main className="min-w-0 flex-1 pb-[60px]"><Outlet /></main>
      </div>
      {changingPassword && <PasswordDialog onClose={() => setChangingPassword(false)} />}
    </>
  );
}
