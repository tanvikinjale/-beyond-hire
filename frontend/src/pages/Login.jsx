import { useState } from "react";
import { Link, Navigate, useSearchParams } from "react-router";

import SignedOutPage from "../components/SignedOutPage.jsx";
import { Button, ErrorBox, Field } from "../components/ui.jsx";
import { useAuth } from "../hooks/useAuth.jsx";

export default function Login() {
  const { user, signIn } = useAuth();
  const [params] = useSearchParams();
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  // Once signed in, go back to the page they wanted. Only addresses inside this app are allowed.
  const next = params.get("next") || "/";
  if (user) return <Navigate to={/^\/(?![/\\])/.test(next) ? next : "/"} replace />;

  async function submit(event) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    setError("");
    setBusy(true);
    try {
      await signIn(form.get("email"), form.get("password"));
    } catch (e) {
      setError(e.message);
      setBusy(false);
    }
  }

  return (
    <SignedOutPage tab="Sign in" title="Welcome back!" text="Sign in to manage openings and candidates">
      <form onSubmit={submit}>
        {error && <ErrorBox>{error}</ErrorBox>}
        <Field label="Email" name="email" type="email" autoComplete="username" required autoFocus />
        <Field label="Password" name="password" type="password" autoComplete="current-password" required />
        <Button type="submit" kind="primary" disabled={busy} className="mt-1.5 h-11 w-full">{busy ? "Signing in…" : "Sign in"}</Button>
        <p className="mt-[18px] text-center text-xs"><Link to="/forgot-password" className="text-link hover:underline">Forgot your password?</Link></p>
      </form>
    </SignedOutPage>
  );
}
