import { useState } from "react";

import { useAddUser } from "../../hooks/useTeam.js";
import { temporaryPassword } from "../../lib/password.js";
import Dialog from "../Dialog.jsx";
import { Button, ErrorBox, Field } from "../ui.jsx";

/** onAdded(user, password) is called once the account exists. */
export default function AddPersonDialog({ onAdded, onClose }) {
  const addUser = useAddUser();
  const [error, setError] = useState("");

  async function submit(event) {
    event.preventDefault();
    setError("");
    const password = temporaryPassword();
    try {
      const user = await addUser.mutateAsync({ ...Object.fromEntries(new FormData(event.currentTarget)), password });
      onAdded(user, password);
    } catch (e) {
      setError(e.message);
    }
  }

  return (
    <Dialog title="Add person" onClose={onClose} className="w-[min(520px,calc(100%-32px))]">
      <form onSubmit={submit} autoComplete="off">
        <Field label="Full name" name="name" required />
        <Field label="Work email" name="email" type="email" required />
        <Field label="Role" name="role" as="select"><option>Interviewer</option><option>HR</option><option>HR Admin</option></Field>
        <p className="mb-4 text-xs text-ink-3">A temporary password is generated. They'll choose their own when they first sign in.</p>
        {error && <ErrorBox>{error}</ErrorBox>}
        <div className="flex justify-end gap-2">
          <Button onClick={onClose}>Cancel</Button>
          <Button type="submit" kind="primary" disabled={addUser.isPending}>{addUser.isPending ? "Adding…" : "Add person"}</Button>
        </div>
      </form>
    </Dialog>
  );
}
