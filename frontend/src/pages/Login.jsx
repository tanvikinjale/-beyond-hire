import { useState } from "react";
import { Navigate, useSearchParams } from "react-router";

import { Button, Card, ErrorBox, Field, Logo } from "../components/ui.jsx";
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
    <main className="grid min-h-screen place-items-center p-6">
      <title>Sign in · Beyond Hire</title>
      <Card as="form" onSubmit={submit} className="w-[min(420px,100%)] px-8 pb-7 pt-[34px]">
        <div className="text-center"><Logo className="text-[26px]" /></div>
        <h1 className="mb-1 mt-[18px] text-center text-[22px] font-semibold tracking-[-.035em]">Welcome back!</h1>
        <p className="mb-[26px] text-center text-ink-3">Sign in to manage openings and candidates</p>
        {error && <ErrorBox>{error}</ErrorBox>}
        <Field label="Email" name="email" type="email" autoComplete="username" required autoFocus />
        <Field label="Password" name="password" type="password" autoComplete="current-password" required />
        <Button type="submit" kind="primary" disabled={busy} className="mt-1.5 h-11 w-full">{busy ? "Signing in…" : "Sign in"}</Button>
        <p className="mt-[18px] text-center text-xs text-ink-3">Forgot your password? Ask an HR admin to reset it.</p>
      </Card>
    </main>
  );
}
