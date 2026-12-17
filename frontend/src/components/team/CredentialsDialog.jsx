import { useState } from "react";

import Dialog from "../Dialog.jsx";
import { Button, DetailsList, ErrorBox } from "../ui.jsx";

/** Shows a new temporary password. This is the only time it can be seen: the server keeps just a scrambled copy. */
export default function CredentialsDialog({ title, user, password, onClose }) {
  const [copied, setCopied] = useState(null); // null, "yes" or "failed"
  const signInPage = `${window.location.origin}/login`;

  async function copy() {
    try {
      await navigator.clipboard.writeText(`Beyond Hire sign-in\n${signInPage}\nEmail: ${user.email}\nTemporary password: ${password}`);
      setCopied("yes");
    } catch {
      setCopied("failed"); // the browser can refuse, for example when the site isn't on https
    }
  }

  return (
    <Dialog title={title} onClose={onClose} className="w-[min(500px,calc(100%-32px))]">
      <p className="mb-4 text-ink-2 [overflow-wrap:anywhere]">
        Share these sign-in details with <b className="text-ink">{user.name}</b> privately. They'll be asked to choose their own password
        when they sign in. This temporary password won't be shown again.
      </p>
      <DetailsList
        rows={[["Sign-in page", signInPage], ["Email", user.email], ["Temporary password", <code key="password" className="select-all text-sm">{password}</code>]]}
      />
      <div className="mt-[18px]">
        {copied === "failed" && <ErrorBox>Couldn't copy. Select the details above and copy them yourself.</ErrorBox>}
        <div className="flex justify-end gap-2">
          <Button onClick={copy}>{copied === "yes" ? "✓ Copied" : "Copy details"}</Button>
          <Button kind="primary" onClick={onClose}>Done</Button>
        </div>
      </div>
    </Dialog>
  );
}
