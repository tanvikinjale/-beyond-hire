import { Route, Routes } from "react-router";

import Layout from "./components/Layout.jsx";
import Candidate from "./pages/Candidate.jsx";
import ForgotPassword from "./pages/ForgotPassword.jsx";
import Inbox from "./pages/Inbox.jsx";
import Login from "./pages/Login.jsx";
import NotFound from "./pages/NotFound.jsx";
import Opening from "./pages/Opening.jsx";
import Openings from "./pages/Openings.jsx";
import Ranker from "./pages/Ranker.jsx";
import ResetPassword from "./pages/ResetPassword.jsx";
import Team from "./pages/Team.jsx";

// Which page shows for which address. Pages inside <Layout> need a signed-in user.
export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<Login />} />
      <Route path="/forgot-password" element={<ForgotPassword />} />
      <Route path="/reset-password" element={<ResetPassword />} />
      <Route element={<Layout />}>
        <Route path="/" element={<Openings />} />
        <Route path="/openings/:id" element={<Opening />} />
        <Route path="/openings/:id/ranker" element={<Ranker />} />
        <Route path="/candidates/:id" element={<Candidate />} />
        <Route path="/inbox" element={<Inbox />} />
        <Route path="/team" element={<Team />} />
        <Route path="*" element={<NotFound />} />
      </Route>
    </Routes>
  );
}
