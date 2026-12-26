import { useState } from "react";
import { Link } from "react-router";

import SignedOutPage from "../components/SignedOutPage.jsx";
import { Button, ErrorBox, Field } from "../components/ui.jsx";
import { api } from "../lib/api.js";

/** Ask for an email with a link to choose a new password. */
export default function ForgotPassword() {
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [sent, setSent] = useState(false);

  async function submit(event) {
    event.preventDefault();
    const email = new FormData(event.currentTarget).get("email");
    setError("");
    setBusy(true);
    try {
      await api("/api/auth/forgot", { method: "POST", json: { email } });
      setSent(true);
    } catch (e) {
      setError(e.message);
      setBusy(false);
    }
  }

  const back = <p className="mt-[18px] text-center text-xs"><Link to="/login" className="text-link hover:underline">Back to sign in</Link></p>;
  if (sent) {
    return (
      <SignedOutPage tab="Forgot password" title="Check your email" text="If that email has an account, a link to choose a new password is on its way. It works for 60 minutes. Nothing there? Check your spam folder.">
        {back}
      </SignedOutPage>
    );
  }
  return (
    <SignedOutPage tab="Forgot password" title="Forgot your password?" text="We'll email you a link to choose a new one">
      <form onSubmit={submit}>
        {error && <ErrorBox>{error}</ErrorBox>}
        <Field label="Email" name="email" type="email" autoComplete="username" required autoFocus />
        <Button type="submit" kind="primary" disabled={busy} className="mt-1.5 h-11 w-full">{busy ? "Sending…" : "Send link"}</Button>
      </form>
      {back}
    </SignedOutPage>
  );
}
