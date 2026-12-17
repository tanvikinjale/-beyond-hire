import { useState } from "react";

import { useAuth } from "../hooks/useAuth.jsx";
import Dialog from "./Dialog.jsx";
import { useToast } from "./Toast.jsx";
import { Button, ErrorBox, Field } from "./ui.jsx";

/** Change password. "forced" is for temporary passwords set by an admin: it can't be closed until it's done. */
export default function PasswordDialog({ forced = false, onClose }) {
  const { changePassword } = useAuth();
  const toast = useToast();
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);

  async function submit(event) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    if (form.get("new") !== form.get("confirm")) return setError("New passwords don't match");
    setError("");
    setSaving(true);
    try {
      await changePassword(form.get("current"), form.get("new"));
      toast("Password updated");
      onClose();
    } catch (e) {
      setError(e.message);
      setSaving(false);
    }
  }

  return (
    <Dialog title={forced ? "Set a new password" : "Change password"} onClose={forced ? undefined : onClose}>
      <form onSubmit={submit}>
        {forced && (
          <p className="mb-4 rounded-[14px] border border-warn/20 bg-warn-soft px-4 py-[11px] text-[13px] text-[#fde68a]">
            Your password was set by an admin. Choose your own password to continue.
          </p>
        )}
        {error && <ErrorBox>{error}</ErrorBox>}
        <Field label="Current password" name="current" type="password" autoComplete="current-password" required />
        <Field label="New password (min 8 characters)" name="new" type="password" minLength={8} autoComplete="new-password" required />
        <Field label="Confirm new password" name="confirm" type="password" minLength={8} autoComplete="new-password" required />
        <div className="flex justify-end gap-2">
          {!forced && <Button onClick={onClose}>Cancel</Button>}
          <Button type="submit" kind="primary" disabled={saving}>{saving ? "Saving…" : "Save password"}</Button>
        </div>
      </form>
    </Dialog>
  );
}
