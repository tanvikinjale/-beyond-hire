// Shared helpers for Beyond Hire pages.
const BH = (() => {
  const STAGE_COLORS = { New: "#64748b", Shortlisted: "#436ee5", Interview: "#8b5cf6", Offer: "#f59e0b", Hired: "#2dd4bf", Rejected: "#f43f5e" };
  const STAGES = Object.keys(STAGE_COLORS);

  async function api(path, opts = {}) {
    const o = { ...opts };
    if (o.json !== undefined) {
      o.body = JSON.stringify(o.json);
      o.headers = { "Content-Type": "application/json", ...(o.headers || {}) };
      delete o.json;
    }
    const r = await fetch(path, o);
    if (r.status === 401) { location.href = "/login?next=" + encodeURIComponent(location.pathname + location.search); throw new Error("Please sign in"); }
    const ct = r.headers.get("content-type") || "";
    const data = ct.includes("json") ? await r.json() : await r.text();
    if (!r.ok) throw new Error((data && data.detail) || r.statusText);
    return data;
  }

  // Signed-in user, loaded once before page scripts run (tiny same-origin request).
  const user = (() => {
    try {
      const x = new XMLHttpRequest();
      x.open("GET", "/api/me", false);
      x.send();
      if (x.status === 200) return JSON.parse(x.responseText);
    } catch (e) { /* fall through */ }
    location.href = "/login?next=" + encodeURIComponent(location.pathname + location.search);
    return { name: "", role: "Interviewer" };
  })();

  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const $ = (sel, root = document) => root.querySelector(sel);
  const $$ = (sel, root = document) => [...root.querySelectorAll(sel)];

  function toast(msg, err = false) {
    const t = document.createElement("div");
    t.className = "toast" + (err ? " err" : "");
    t.textContent = msg;
    document.body.appendChild(t);
    setTimeout(() => t.remove(), 3200);
  }

  // Role comes from the signed-in account (enforced on the server too).
  // HR: create/edit openings, run ranker, manage team. Interviewer: view, move stages, comment.
  const role = () => user.role;
  const me = () => user.name;
  const setMe = () => {};
  const initials = (n) => (n || "?").split(/\s+/).filter(Boolean).slice(0, 2).map((w) => w[0].toUpperCase()).join("");
  function applyRole() {
    const isHR = role() === "HR";
    $$("[data-hr]").forEach((el) => el.classList.toggle("hidden", !isHR));
    document.body.dataset.role = role();
  }

  // App chrome: top bar + floating glass sidebar (Beyond Assist layout)
  function shell(active) {
    const bar = document.createElement("header");
    bar.className = "appbar";
    bar.innerHTML = `
      <button class="burger" id="burger" title="Toggle sidebar">☰</button>
      <a class="logo" href="/">Beyond<b>Hire</b></a><span class="ver">v1.0</span>
      <span class="spacer"></span>
      <form class="gsearch" id="gsearch"><input placeholder="Search openings, skills…" id="gq"><span class="kbd">Ctrl K</span></form>
      <a class="icon-btn" href="/" title="Openings">▦</a>
      <div class="menu-wrap">
        <button class="avatar" id="avatar" title="${esc(user.name)} · ${esc(user.role)}">${esc(initials(user.name))}</button>
        <div class="menu hidden" id="userMenu">
          <div class="menu-h"><b>${esc(user.name)}</b><div class="small muted">${esc(user.email || "")}</div><span class="pill blue" style="margin-top:8px">${esc(user.role)}</span></div>
          ${user.role === "HR" ? `<a href="/team">👥 Team & access</a>` : ""}
          <a href="#" id="changePw">🔑 Change password</a>
          <a href="#" id="signOut">↩ Sign out</a>
        </div>
      </div>`;
    document.body.prepend(bar);

    const side = document.createElement("aside");
    side.className = "side";
    side.innerHTML = `
      <div class="side-scroll">
        <div class="nav-sec">Workspace</div>
        <nav class="nav">
          <a href="/" class="${active === "openings" ? "active" : ""}"><span class="ico">▦</span>All openings<span class="count" id="navTotal"></span></a>
          ${user.role === "HR" ? `<a href="/team" class="${active === "team" ? "active" : ""}"><span class="ico">👥</span>Team & access</a>` : ""}
        </nav>
        <div class="nav-sec">Active roles <span id="navOpenCount"></span></div>
        <nav class="nav" id="navOpenings"></nav>
      </div>
      <div class="side-foot">
        <span class="online">Online</span>
        <span class="small muted" style="margin-left:auto;text-align:right;line-height:1.3">${esc(user.name)}<br>${esc(user.role)}</span>
      </div>`;
    document.querySelector(".shell").prepend(side);
    applyRole();

    $("#avatar").onclick = (e) => { e.stopPropagation(); $("#userMenu").classList.toggle("hidden"); };
    document.addEventListener("click", (e) => { if (!e.target.closest(".menu-wrap")) $("#userMenu").classList.add("hidden"); });
    $("#signOut").onclick = async (e) => {
      e.preventDefault();
      await fetch("/api/auth/logout", { method: "POST" });
      location.href = "/login";
    };
    $("#changePw").onclick = (e) => { e.preventDefault(); passwordDialog(false); };
    if (user.must_change) passwordDialog(true);

    if (localStorage.getItem("bh_side") === "0") document.body.classList.add("side-collapsed");
    $("#burger").onclick = () => {
      if (innerWidth <= 900) return document.body.classList.toggle("side-open");
      const c = document.body.classList.toggle("side-collapsed");
      localStorage.setItem("bh_side", c ? "0" : "1");
    };
    $("#gsearch").onsubmit = (e) => { e.preventDefault(); location.href = "/?q=" + encodeURIComponent($("#gq").value.trim()); };
    document.addEventListener("keydown", (e) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") { e.preventDefault(); $("#gq").focus(); }
    });
    loadSideOpenings();
  }

  function passwordDialog(forced) {
    const wrap = document.createElement("div");
    wrap.className = "overlay";
    wrap.innerHTML = `<form class="card modal" style="width:min(440px,100%)">
      <div class="card-h"><h2>${forced ? "Set a new password" : "Change password"}</h2>${forced ? "" : '<button type="button" class="btn ghost" data-x>✕</button>'}</div>
      <div class="card-b">
        ${forced ? '<div class="notice">Your password was set by an admin. Choose your own password to continue.</div>' : ""}
        <div class="field"><label class="f">Current password</label><input type="password" name="current" autocomplete="current-password" required></div>
        <div class="field"><label class="f">New password (min 8 characters)</label><input type="password" name="new" minlength="8" autocomplete="new-password" required></div>
        <div class="field"><label class="f">Confirm new password</label><input type="password" name="confirm" minlength="8" autocomplete="new-password" required></div>
        <div style="display:flex;justify-content:flex-end;gap:8px">${forced ? "" : '<button type="button" class="btn" data-x>Cancel</button>'}<button class="btn primary">Save password</button></div>
      </div></form>`;
    document.body.appendChild(wrap);
    $$("[data-x]", wrap).forEach((b) => (b.onclick = () => wrap.remove()));
    $("form", wrap).onsubmit = async (e) => {
      e.preventDefault();
      const f = e.target;
      if (f.new.value !== f.confirm.value) return toast("New passwords don't match", true);
      try {
        await api("/api/me/password", { method: "POST", json: { current: f.current.value, new: f.new.value } });
        user.must_change = 0;
        wrap.remove();
        toast("Password updated");
      } catch (err) { toast(err.message, true); }
    };
  }

  async function loadSideOpenings() {
    try {
      const list = await api("/api/openings");
      const cur = location.pathname.startsWith("/openings/") ? openingId() : null;
      const open = list.filter((o) => o.status !== "Closed");
      $("#navTotal").textContent = list.length;
      $("#navOpenCount").textContent = "· " + open.length;
      $("#navOpenings").innerHTML = open.map((o) =>
        `<a href="/openings/${o.id}" class="${o.id === cur ? "active" : ""}" title="${esc(o.title)}"><span class="ico">◇</span>${esc(o.title)}<span class="count">${o.candidates || ""}</span></a>`).join("")
        || `<div class="small muted" style="padding:0 12px">No open roles</div>`;
    } catch (e) { /* sidebar is non-critical */ }
  }

  // Big-number hero with stage strip, as on the Beyond Assist dashboard
  function hero({ label, big, sub, mini = [], stripTitle, stripSub, pipeline, foot = "" }) {
    const total = STAGES.reduce((a, s) => a + (pipeline[s] || 0), 0);
    return `<div class="card hero">
      <div class="hero-l">
        <div class="eyebrow">${label}</div>
        <div class="bignum">${big}</div><div class="accent"></div>
        <div class="hero-sub">${sub}</div>
        <div class="mini">${mini.map(([k, v, d]) => `<div><div class="eyebrow">${k}</div><div class="v">${v}</div>${d ? `<div class="d">${d}</div>` : ""}</div>`).join("")}</div>
      </div>
      <div class="hero-r">
        <h2>${stripTitle}</h2><div class="small muted">${stripSub}</div>
        <div class="strip">${STAGES.map((s) => `<div class="stg" style="--c:${STAGE_COLORS[s]}"><div class="t">${s}</div>
          <div class="n">${pipeline[s] || 0}</div><div class="track"><i class="${pipeline[s] ? "" : "zero"}"></i></div>
          <div class="p">${total ? Math.round((100 * (pipeline[s] || 0)) / total) + "%" : "—"}</div></div>`).join("")}</div>
      </div>
      ${foot ? `<div class="hero-foot">${foot}</div>` : ""}
    </div>`;
  }

  const scoreCls = (s) => (s >= 70 ? "s-hi" : s >= 50 ? "s-mid" : "s-lo");
  const pill = (s) => (s == null ? '<span class="muted">—</span>' : `<span class="score-pill ${scoreCls(s)}">${Math.round(s)}</span>`);
  const statusBadge = (s) => `<span class="badge ${s === "Open" ? "open" : s === "On hold" ? "hold" : "closed"}">${esc(s)}</span>`;
  const fmtDate = (iso) => (iso ? new Date(iso).toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" }) : "");
  const ago = (iso) => {
    const d = Math.floor((Date.now() - new Date(iso)) / 86400000);
    return d <= 0 ? "today" : d === 1 ? "1 day ago" : `${d} days ago`;
  };
  const openingId = () => Number(location.pathname.split("/")[2]);

  function ring(score, size = 72) {
    const r = size / 2 - 6, c = 2 * Math.PI * r, v = Math.max(0, Math.min(100, score || 0));
    const col = v >= 70 ? "var(--good)" : v >= 50 ? "var(--warn)" : "var(--bad)";
    return `<div class="ring" style="width:${size}px;height:${size}px">
      <svg width="${size}" height="${size}"><circle cx="${size / 2}" cy="${size / 2}" r="${r}" fill="none" stroke="rgba(255,255,255,.08)" stroke-width="6"/>
      <circle cx="${size / 2}" cy="${size / 2}" r="${r}" fill="none" stroke="${col}" stroke-width="6" stroke-linecap="round"
        stroke-dasharray="${c}" stroke-dashoffset="${c * (1 - v / 100)}"/></svg>
      <div class="lbl"><div><b>${Math.round(v)}</b><br><span>Score</span></div></div></div>`;
  }

  function stageSelect(c) {
    return `<select data-stage="${c.id}">${STAGES.map((s) => `<option ${s === c.stage ? "selected" : ""}>${s}</option>`).join("")}</select>`;
  }

  // Candidate detail drawer (shared by opening + ranker pages)
  function candidateDrawer(c, onChange) {
    const wrap = document.createElement("div");
    wrap.className = "drawer-wrap";
    wrap.innerHTML = `<div class="drawer">
      <div class="card-h"><div><div class="rankno">${c.rank ? "Rank #" + c.rank : "Unranked"}</div><h2>${esc(c.name)}</h2></div>
        <button class="btn ghost" data-x>✕</button></div>
      <div class="card-b">
        <div style="display:flex;gap:16px;align-items:center;margin-bottom:12px">${c.final_score != null ? ring(c.final_score) : ""}
          <div class="small">${[c.email, c.phone, c.branch, c.cgpa ? "CGPA " + c.cgpa : ""].filter(Boolean).map(esc).join("<br>")}</div></div>
        ${c.summary ? `<p>${esc(c.summary)}</p>` : ""}
        ${c.final_score != null ? `<div class="subs"><span>Skills <b>${c.skills_score ?? "—"}</b></span><span>Projects <b>${c.projects_score ?? "—"}</b></span>
          <span>Education <b>${c.education_score ?? "—"}</b></span><span>Semantic <b>${c.semantic_score ?? "—"}</b></span><span>AI fit <b>${c.llm_score ?? "—"}</b></span></div>` : `<div class="notice">${esc(c.status || "Not scored")}</div>`}
        ${c.matched_skills.length ? `<h3 style="margin-top:12px">Matched skills</h3><div style="margin-top:6px">${c.matched_skills.map((s) => `<span class="tag good">${esc(s)}</span>`).join("")}</div>` : ""}
        ${c.missing_skills.length ? `<h3 style="margin-top:10px">Missing skills</h3><div style="margin-top:6px">${c.missing_skills.map((s) => `<span class="tag bad">${esc(s)}</span>`).join("")}</div>` : ""}
        ${c.strengths ? `<h3 style="margin-top:12px">Strengths</h3><p style="margin:4px 0">${esc(c.strengths)}</p>` : ""}
        ${c.concerns ? `<h3 style="margin-top:8px">Concerns</h3><p style="margin:4px 0">${esc(c.concerns)}</p>` : ""}
        <div style="margin:14px 0;display:flex;gap:8px">
          ${c.has_resume ? `<a class="btn sm" target="_blank" href="/api/candidates/${c.id}/resume">Open resume</a>` : ""}
          ${c.resume_link && c.resume_link.startsWith("http") ? `<a class="btn sm" target="_blank" rel="noopener" href="${esc(c.resume_link)}">Resume link</a>` : ""}
        </div>
        <div class="field"><label class="f">Stage</label>${stageSelect(c)}</div>
        <div class="field"><label class="f">Interview notes / feedback</label><textarea data-notes rows="6" placeholder="Add feedback for HR and other interviewers...">${esc(c.notes || "")}</textarea></div>
        <button class="btn primary" data-save>Save</button>
        <div class="small muted" style="margin-top:14px">Scored by ${esc(c.scored_by || "—")} · ${esc(c.source_file || "")}</div>
      </div></div>`;
    document.body.appendChild(wrap);
    const close = () => wrap.remove();
    wrap.addEventListener("click", (e) => { if (e.target === wrap || e.target.closest("[data-x]")) close(); });
    $("[data-save]", wrap).onclick = async () => {
      try {
        const upd = await api(`/api/candidates/${c.id}`, { method: "PATCH", json: { stage: $("[data-stage]", wrap).value, notes: $("[data-notes]", wrap).value } });
        toast("Saved");
        close();
        onChange && onChange(upd);
      } catch (e) { toast(e.message, true); }
    };
  }

  return { api, esc, $, $$, toast, shell, hero, loadSideOpenings, role, me, setMe, user, initials, applyRole, pill, statusBadge, fmtDate, ago, openingId, ring, stageSelect, candidateDrawer, STAGES, STAGE_COLORS };
})();
