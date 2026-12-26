import { useState } from "react";
import { Link, useLocation } from "react-router";

import SignedOutPage from "../components/SignedOutPage.jsx";
import { Button, ErrorBox, Field } from "../components/ui.jsx";
import { api } from "../lib/api.js";

/** Opened from the link in the email. The link's secret is the part of the address after the #. */
export default function ResetPassword() {
  const token = useLocation().hash.slice(1);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState(false);

  async function submit(event) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    if (form.get("new") !== form.get("confirm")) return setError("The passwords don't match");
    setError("");
    setBusy(true);
    try {
      await api("/api/auth/reset", { method: "POST", json: { token, password: form.get("new") } });
      setDone(true);
    } catch (e) {
      setError(e.message);
      setBusy(false);
    }
  }

  if (done) {
    return (
      <SignedOutPage tab="Password changed" title="Password changed" text="You were signed out everywhere. Sign in with your new password.">
        {/* A normal link, not <Link>: the full page load forgets who was signed in before */}
        <Button as="a" href="/login" kind="primary" className="h-11 w-full">Go to sign in</Button>
      </SignedOutPage>
    );
  }
  return (
    <SignedOutPage tab="New password" title="Choose a new password" text="Use at least 8 characters">
      <form onSubmit={submit}>
        {error && <ErrorBox>{error}</ErrorBox>}
        <Field label="New password" name="new" type="password" minLength={8} autoComplete="new-password" required autoFocus />
        <Field label="Confirm new password" name="confirm" type="password" minLength={8} autoComplete="new-password" required />
        <Button type="submit" kind="primary" disabled={busy} className="mt-1.5 h-11 w-full">{busy ? "Saving…" : "Save password"}</Button>
      </form>
      <p className="mt-[18px] text-center text-xs"><Link to="/forgot-password" className="text-link hover:underline">Ask for a new link</Link></p>
    </SignedOutPage>
  );
}
