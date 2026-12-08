const { api, esc, $, $$, toast, fmtDate, ago } = BH;
if (BH.role() !== "HR") location.href = "/";
BH.shell("team");

let users = [];

function tempPassword() {
  const chars = "ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnpqrstuvwxyz23456789";
  const a = new Uint32Array(12);
  crypto.getRandomValues(a);
  return [...a].map((n) => chars[n % chars.length]).join("");
}

async function load() {
  users = await api("/api/users");
  const active = users.filter((u) => u.active);
  $("#stats").innerHTML = [
    ["People with access", active.length],
    ["HR", active.filter((u) => u.role === "HR").length],
    ["Interviewers", active.filter((u) => u.role === "Interviewer").length],
    ["Deactivated", users.length - active.length],
  ].map(([k, v]) => `<div class="card stat"><div class="k">${k}</div><div class="v">${v}</div></div>`).join("");
  $("#list").innerHTML = `<table class="t"><thead><tr><th>Person</th><th>Role</th><th>Status</th><th>Last sign-in</th><th>Added</th><th></th></tr></thead><tbody>
    ${users.map((u) => `<tr style="${u.active ? "" : "opacity:.5"}">
      <td><div style="display:flex;gap:12px;align-items:center"><div class="avatar sm">${esc(BH.initials(u.name))}</div>
        <div><b>${esc(u.name)}</b>${u.id === BH.user.id ? ' <span class="small muted">(you)</span>' : ""}<div class="small muted">${esc(u.email)}</div></div></div></td>
      <td><select data-role="${u.id}" ${u.id === BH.user.id ? "disabled" : ""}><option ${u.role === "HR" ? "selected" : ""}>HR</option><option ${u.role === "Interviewer" ? "selected" : ""}>Interviewer</option></select></td>
      <td>${u.active ? (u.must_change ? '<span class="pill amber">Must set password</span>' : '<span class="pill green">Active</span>') : '<span class="pill">Deactivated</span>'}</td>
      <td class="small muted">${u.last_login ? ago(u.last_login) : "Never"}</td>
      <td class="small muted">${fmtDate(u.created_at)}</td>
      <td style="text-align:right;white-space:nowrap">
        ${u.id === BH.user.id ? "" : `<button class="btn sm" data-reset="${u.id}">Reset password</button>
        <button class="btn sm ${u.active ? "danger" : ""}" data-active="${u.id}">${u.active ? "Deactivate" : "Reactivate"}</button>`}
      </td></tr>`).join("")}</tbody></table>`;

  $$("[data-role]").forEach((s) => (s.onchange = () => patch(s.dataset.role, { role: s.value }, `Role changed to ${s.value}`)));
  $$("[data-active]").forEach((b) => (b.onclick = () => {
    const u = users.find((x) => x.id === Number(b.dataset.active));
    patch(u.id, { active: !u.active }, u.active ? `${u.name} can no longer sign in` : `${u.name} reactivated`);
  }));
  $$("[data-reset]").forEach((b) => (b.onclick = async () => {
    const u = users.find((x) => x.id === Number(b.dataset.reset));
    const pw = tempPassword();
    await patch(u.id, { password: pw }, null);
    showCredentials(u.name, u.email, pw, "Password reset");
  }));
}

async function patch(id, body, msg) {
  try {
    await api(`/api/users/${id}`, { method: "PATCH", json: body });
    if (msg) toast(msg);
  } catch (e) { toast(e.message, true); }
  load();
}

function showCredentials(name, email, pw, title) {
  const wrap = document.createElement("div");
  wrap.className = "overlay";
  wrap.innerHTML = `<div class="card modal" style="width:min(480px,100%)">
    <div class="card-h"><h2>${esc(title)}</h2><button class="btn ghost" data-x>✕</button></div>
    <div class="card-b">
      <p style="margin-top:0;color:var(--ink-2)">Share these sign-in details with <b>${esc(name)}</b> privately. They'll be asked to choose their own password when they first sign in. This temporary password won't be shown again.</p>
      <dl class="kv"><dt>Sign-in page</dt><dd>${esc(location.origin)}/login</dd><dt>Email</dt><dd>${esc(email)}</dd>
        <dt>Temporary password</dt><dd><code style="font-size:14px">${esc(pw)}</code></dd></dl>
      <div style="display:flex;justify-content:flex-end;gap:8px;margin-top:18px">
        <button class="btn" data-copy>Copy details</button><button class="btn primary" data-x>Done</button></div>
    </div></div>`;
  document.body.appendChild(wrap);
  $$("[data-x]", wrap).forEach((b) => (b.onclick = () => wrap.remove()));
  $("[data-copy]", wrap).onclick = async () => {
    await navigator.clipboard.writeText(`Beyond Hire sign-in\n${location.origin}/login\nEmail: ${email}\nTemporary password: ${pw}`);
    toast("Copied");
  };
}

$("#addBtn").onclick = () => {
  const wrap = document.createElement("div");
  wrap.className = "overlay";
  wrap.innerHTML = `<form class="card modal" style="width:min(520px,100%)">
    <div class="card-h"><h2>Add person</h2><button type="button" class="btn ghost" data-x>✕</button></div>
    <div class="card-b">
      <div class="field"><label class="f">Full name</label><input name="name" required></div>
      <div class="field"><label class="f">Work email</label><input name="email" type="email" required></div>
      <div class="field"><label class="f">Role</label><select name="role"><option>Interviewer</option><option>HR</option></select></div>
      <div class="small muted" style="margin-bottom:14px">A temporary password is generated. They'll choose their own when they first sign in.</div>
      <div style="display:flex;justify-content:flex-end;gap:8px"><button type="button" class="btn" data-x>Cancel</button><button class="btn primary">Add person</button></div>
    </div></form>`;
  document.body.appendChild(wrap);
  $$("[data-x]", wrap).forEach((b) => (b.onclick = () => wrap.remove()));
  const f = $("form", wrap);
  f.name.focus();
  f.onsubmit = async (e) => {
    e.preventDefault();
    const pw = tempPassword();
    try {
      await api("/api/users", { method: "POST", json: { name: f.name.value, email: f.email.value, role: f.role.value, password: pw } });
      wrap.remove();
      showCredentials(f.name.value, f.email.value, pw, "Person added");
      load();
    } catch (err) { toast(err.message, true); }
  };
};

load().catch((e) => toast(e.message, true));
