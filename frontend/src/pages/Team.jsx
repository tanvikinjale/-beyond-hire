import { useState } from "react";
import { Link, Navigate } from "react-router";

import ConfirmDialog from "../components/ConfirmDialog.jsx";
import AddPersonDialog from "../components/team/AddPersonDialog.jsx";
import CredentialsDialog from "../components/team/CredentialsDialog.jsx";
import { useToast } from "../components/Toast.jsx";
import { Avatar, Button, Card, PageLoading, Pill, Select, StatTiles, td, th, tr } from "../components/ui.jsx";
import { useAuth } from "../hooks/useAuth.jsx";
import { needsPassword, useTeam, useUpdateUser } from "../hooks/useTeam.js";
import { ago, formatDate } from "../lib/format.js";
import { temporaryPassword } from "../lib/password.js";

export default function Team() {
  const { isAdmin } = useAuth();
  return isAdmin ? <TeamPage /> : <Navigate to="/" replace />; // the server refuses everyone else too
}

function TeamPage() {
  const toast = useToast();
  const { data: users, error } = useTeam();
  const update = useUpdateUser();
  // Which pop-up is open: { type: "add" | "reset" | "deactivate" | "credentials", user, ... } or null
  const [dialog, setDialog] = useState(null);
  const close = () => setDialog(null);

  if (!users) return <PageLoading error={error} what="the team" />;

  async function resetPassword() {
    const password = temporaryPassword();
    const user = await update.mutateAsync({ id: dialog.user.id, password });
    setDialog({ type: "credentials", title: "Password reset", user, password });
  }

  async function deactivate() {
    const user = await update.mutateAsync({ id: dialog.user.id, active: false });
    close();
    toast(`${user.name} can no longer sign in`);
  }

  const active = users.filter((u) => u.active);
  const tiles = [
    ["People with access", active.length], ["HR", active.filter((u) => u.role !== "Interviewer").length],
    ["Interviewers", active.filter((u) => u.role === "Interviewer").length], ["Deactivated", users.length - active.length],
  ];

  return (
    <div className="px-1">
      <title>Team · Beyond Hire</title>
      <div className="flex flex-wrap items-end justify-between gap-4 py-[18px]">
        <div>
          <div className="mb-1.5 text-[10.5px] font-semibold uppercase tracking-[.16em] text-ink-3"><Link to="/" className="hover:text-white">Beyond Hire</Link> / Team</div>
          <h1 className="text-[32px] font-semibold leading-tight tracking-[-.035em]">Team & access, <span className="text-ink-3">who can sign in</span></h1>
        </div>
        <Button kind="primary" onClick={() => setDialog({ type: "add" })}>＋ Add person</Button>
      </div>

      <StatTiles tiles={tiles} />
      <Card className="overflow-x-auto">
        <table className="w-full">
          <thead>
            <tr>{["Person", "Role", "Status", "Last sign-in", "Added"].map((name) => <th key={name} className={th}>{name}</th>)}<th className={th}><span className="sr-only">Actions</span></th></tr>
          </thead>
          <tbody>
            {users.map((u) => (
              <PersonRow key={u.id} person={u} onReset={() => setDialog({ type: "reset", user: u })} onDeactivate={() => setDialog({ type: "deactivate", user: u })} />
            ))}
          </tbody>
        </table>
      </Card>
      <p className="mt-3.5 text-xs text-ink-3">
        <b>HR</b> can create and edit openings, run the resume ranker and generate JDs. <b>HR Admins</b> can also manage this team. <b>Interviewers</b> can view openings
        and candidates, move candidates between stages and add feedback.
      </p>

      {dialog?.type === "add" && (
        <AddPersonDialog onClose={close} onAdded={(user, password) => setDialog({ type: "credentials", title: "Person added", user, password })} />
      )}
      {dialog?.type === "credentials" && <CredentialsDialog {...dialog} onClose={close} />}
      {dialog?.type === "reset" && (
        <ConfirmDialog title="Reset password?" confirmLabel="Reset password" onConfirm={resetPassword} onClose={close}>
          <b className="text-ink">{dialog.user.name}</b> will be signed out everywhere, and their current password will stop working. You'll get a temporary one to share with them.
          {needsPassword(dialog.user) && " Anyone can send a request with this email, so first check with them that it was really them."}
        </ConfirmDialog>
      )}
      {dialog?.type === "deactivate" && (
        <ConfirmDialog title="Deactivate this person?" confirmLabel="Deactivate" onConfirm={deactivate} onClose={close}>
          <b className="text-ink">{dialog.user.name}</b> will be signed out and won't be able to sign in. Their comments and history stay, and you can reactivate them later.
        </ConfirmDialog>
      )}
    </div>
  );
}

function PersonRow({ person, onReset, onDeactivate }) {
  const { user: me } = useAuth();
  const toast = useToast();
  const update = useUpdateUser();
  const isMe = person.id === me.id; // you can't remove your own access, so there is always an HR Admin

  const save = (changes, message) =>
    update.mutate({ id: person.id, ...changes }, { onSuccess: () => toast(message), onError: (e) => toast(e.message, true) });

  const dim = person.active ? "" : "opacity-50";
  return (
    <tr className={tr}>
      <td className={`${td} ${dim}`}>
        <div className="flex items-center gap-3">
          <Avatar name={person.name} role={person.role} />
          <div>
            <b>{person.name}</b>{isMe && <span className="text-xs text-ink-3"> (you)</span>}
            <div className="text-xs text-ink-3">{person.email}</div>
          </div>
        </div>
      </td>
      <td className={`${td} ${dim}`}>
        <Select
          aria-label={`Role for ${person.name}`}
          value={update.variables?.role && update.isPending ? update.variables.role : person.role}
          onChange={(e) => save({ role: e.target.value }, `${person.name} is now ${{ "HR Admin": "an HR Admin", HR: "HR", Interviewer: "an interviewer" }[e.target.value]}`)}
          disabled={isMe || update.isPending}
          className="h-8 text-[12.5px]"
        >
          <option>HR Admin</option><option>HR</option><option>Interviewer</option>
        </Select>
      </td>
      <td className={`${td} ${dim} whitespace-nowrap`}><AccountStatus person={person} /></td>
      <td className={`${td} ${dim} whitespace-nowrap text-xs text-ink-3`}>{person.last_login ? ago(person.last_login) : "Never"}</td>
      <td className={`${td} ${dim} whitespace-nowrap text-xs text-ink-3`}>{formatDate(person.created_at)}</td>
      <td className={`${td} whitespace-nowrap text-right`}>
        {!isMe && (person.active ? (
          <div className="flex justify-end gap-1.5">
            <Button size="sm" kind={needsPassword(person) ? "primary" : "default"} onClick={onReset}>Reset password</Button>
            <Button size="sm" kind="danger" onClick={onDeactivate}>Deactivate</Button>
          </div>
        ) : (
          <Button size="sm" disabled={update.isPending} onClick={() => save({ active: true }, `${person.name} reactivated`)}>Reactivate</Button>
        ))}
      </td>
    </tr>
  );
}

function AccountStatus({ person }) {
  if (!person.active) return <Pill>Deactivated</Pill>;
  if (needsPassword(person)) return <Pill kind="amber">Forgot password · {ago(person.reset_requested_at)}</Pill>;
  return person.must_change ? <Pill kind="amber">Must set password</Pill> : <Pill kind="green">Active</Pill>;
}
