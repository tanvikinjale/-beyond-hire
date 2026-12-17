import { useEffect, useRef, useState } from "react";

import { useAuth } from "../hooks/useAuth.jsx";
import { useToast } from "./Toast.jsx";
import { Button, ErrorBox, Field } from "./ui.jsx";

/** Change password. "forced" is for temporary passwords set by an admin: it can't be closed until it's done. */
export default function PasswordDialog({ forced = false, onClose }) {
  const { changePassword } = useAuth();
  const toast = useToast();
  const dialog = useRef(null);
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);

  // showModal() makes the browser block the page behind and keep the keyboard inside the dialog
  useEffect(() => {
    const el = dialog.current;
    el.showModal();
    el.querySelector("input").focus(); // otherwise the browser picks the close button
    return () => el.close();
  }, []);

  async function submit(event) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    if (form.get("new") !== form.get("confirm")) return setError("New passwords don't match");
    setError("");
    setSaving(true);
    try {
      await changePassword(form.get("current"), form.get("new"));
      toast("Password updated");
      onClose?.();
    } catch (e) {
      setError(e.message);
      setSaving(false);
    }
  }

  return (
    <dialog
      ref={dialog}
      aria-labelledby="password-title"
      onCancel={(e) => {
        e.preventDefault(); // Escape key
        if (!forced) onClose();
      }}
      onKeyDown={(e) => forced && e.key === "Escape" && e.preventDefault()}
      className="mx-auto mt-12 w-[min(440px,calc(100%-32px))] rounded-card border border-line bg-panel text-ink backdrop:bg-canvas/70 backdrop:backdrop-blur-[6px]"
    >
      <div className="flex min-h-[63px] items-center justify-between border-b border-line px-[22px] py-3">
        <h2 id="password-title" className="text-[15px] font-semibold">{forced ? "Set a new password" : "Change password"}</h2>
        {!forced && <Button kind="ghost" onClick={onClose} aria-label="Close">✕</Button>}
      </div>
      <form onSubmit={submit} className="px-[22px] py-[18px]">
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
    </dialog>
  );
}
