const labels = {
  instagram: "Instagram",
  facebook: "Facebook",
  linkedin: "LinkedIn",
  x: "X",
  youtube: "YouTube",
};

const $ = (selector) => document.querySelector(selector);
const $$ = (selector) => [...document.querySelectorAll(selector)];

let policy = null;
let overview = null;
let productionJobs = [];
let r2Ready = false;
let uploadCount = 0;
let automationControl = null;
let automationBusy = false;

async function api(path, opts = {}) {
  const response = await fetch(path, {
    headers: { "content-type": "application/json", ...(opts.headers || {}) },
    ...opts,
  });
  const data = await response.json();
  if (!response.ok) throw new Error(data.error || "Request failed");
  return data;
}

function esc(value) {
  return String(value ?? "").replace(/[&<>"']/g, (char) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#039;",
  }[char]));
}

function escAttr(value) {
  return esc(value).replace(/\n/g, "");
}

function pretty(value) {
  return String(value || "")
    .replaceAll("_", " ")
    .replaceAll("-", " ")
    .replace(/\b\w/g, (char) => char.toUpperCase());
}

function money(value) {
  return new Intl.NumberFormat("en", {
    style: "currency",
    currency: "USD",
    minimumFractionDigits: 2,
  }).format(Number(value || 0));
}

// Dates read like "Tue 6 Oct, 13:00" in the viewer's time zone.
function when(value) {
  const d = new Date(value);
  if (Number.isNaN(d.valueOf())) return "";
  return d.toLocaleString("en-GB", { weekday: "short", day: "numeric", month: "short", hour: "2-digit", minute: "2-digit", hour12: false });
}

const STATUS_LABELS = {
  waiting_owner_link: "Needs your link",
  waiting_owner_voice: "Needs your recording",
  queued: "Queued",
  claimed: "Starting",
  running: "In production",
  paused_funds: "Paused: add API credit",
  failed: "Failed",
  release_ready: "Ready",
  scheduled: "Scheduled",
  completed: "Done",
  published: "Published",
  partial: "Partly published",
  publishing: "Publishing",
  draft: "Draft",
  topic_rejected: "Topic skipped",
  skipped: "Skipped",
  dismissed: "Dismissed",
};
// Chapter headings ("[02 · WHERE IT HIDES]") are shown, not read aloud.
function scriptHtml(script) {
  return String(script).split("\n").map((row) => {
    const text = row.trim();
    if (/^\[.+\]$/.test(text)) return '<span class="script-chapter">' + esc(text.slice(1, -1)) + '</span>';
    return esc(row);
  }).join("\n");
}

// ---- YouTube numbers (2026-10-24): what the engine collects each morning. ----
let ytDays = 28;
let ytOpen = false;
const fmtNum = (n) => Number(n || 0) >= 1e6 ? (n / 1e6).toFixed(1) + "M" : Number(n || 0) >= 1e4 ? Math.round(n / 1e3) + "K"
  : Number(n || 0).toLocaleString();

function ytChange(now, before) {
  if (!before) return "";
  const pct = Math.round(((now - before) / Math.abs(before)) * 100);
  if (!isFinite(pct) || pct === 0) return "";
  return '<em class="' + (pct > 0 ? "up" : "down") + '">' + (pct > 0 ? "+" : "") + pct + "%</em>";
}

function ytChart(daily) {
  if (!daily.length) return "";
  const max = Math.max(1, ...daily.map((d) => d.views));
  const w = 100 / daily.length;
  const bars = daily.map((d, i) => {
    const h = Math.max(1.5, (d.views / max) * 80);
    return '<rect x="' + (i * w + w * 0.12).toFixed(2) + '" y="' + (82 - h).toFixed(2) + '" width="' + (w * 0.76).toFixed(2)
      + '" height="' + h.toFixed(2) + '" rx="0.6"><title>' + esc(d.day) + ": " + esc(Number(d.views).toLocaleString()) + " views</title></rect>";
  }).join("");
  return '<svg class="yt-chart" viewBox="0 0 100 84" preserveAspectRatio="none" role="img" aria-label="Daily views">' + bars + "</svg>";
}

// 2026-11-21 (owner): what Stickman storyboards asked for that the library cannot draw yet; batches come from this.
async function loadWishes() {
  const body = $("#wishes-body");
  if (!body) return;
  let data;
  try { data = await api("/api/stickman/wishes"); }
  catch (error) { body.className = "empty-state"; body.textContent = "Could not load the list: " + error.message; return; }
  const open = (data.wishes || []).filter((w) => !w.done);
  if (!open.length) {
    body.className = "empty-state";
    body.textContent = "Nothing missing yet. Every Stickman storyboard adds what it could not get.";
    return;
  }
  body.className = "";
  body.innerHTML = '<table class="yt-table"><thead><tr><th>What</th><th>Kind</th><th>Videos</th><th>Last asked by</th><th></th></tr></thead><tbody>'
    + open.map((w) => "<tr><td><b>" + esc(w.name) + "</b></td><td>" + esc(w.kind) + "</td><td>" + esc(w.times) + "</td><td>"
      + esc(w.last_title) + '</td><td><button type="button" class="ghost" data-wish-kind="' + escAttr(w.kind)
      + '" data-wish-name="' + escAttr(w.name) + '">Drawn</button></td></tr>').join("") + "</tbody></table>";
  body.querySelectorAll("[data-wish-name]").forEach((button) => button.addEventListener("click", async () => {
    button.disabled = true;
    try {
      await api("/api/stickman/wishes/done", { method: "POST", body: JSON.stringify({ kind: button.dataset.wishKind, name: button.dataset.wishName }) });
    } finally { loadWishes(); }
  }));
}

async function loadYouTube() {
  const body = $("#yt-body");
  if (!body) return;
  let report;
  try { report = await api("/api/youtube-analytics?days=" + ytDays); }
  catch (error) { body.className = "empty-state"; body.textContent = "Could not load YouTube numbers: " + error.message; return; }
  if (report.status !== "ok") {
    body.className = "empty-state";
    body.textContent = "No YouTube numbers yet. They arrive with the morning analytics sync.";
    return;
  }
  const t = report.totals, p = report.previous || {};
  $("#yt-range").textContent = report.from + " to " + report.to + " (YouTube reports 2 to 3 days late)";
  const kpis = [
    ["Views", fmtNum(t.views), ytChange(t.views, p.views)],
    ["Watch hours", fmtNum(t.watch_hours), ytChange(t.watch_hours, p.watch_hours)],
    ["Subscribers", (t.subscribers_net > 0 ? "+" : "") + fmtNum(t.subscribers_net), ""],
    ["Likes", fmtNum(t.likes), ytChange(t.likes, p.likes)],
    ["Comments", fmtNum(t.comments), ytChange(t.comments, p.comments)],
  ];
  const rows = report.videos.map((v) => '<tr><td><a href="https://www.youtube.com/watch?v=' + escAttr(v.video_id)
    + '" target="_blank" rel="noopener">' + esc(v.title || v.video_id) + "</a>"
    + '<span class="yt-tag">' + esc(v.format === "short" ? "Short" : "Long") + "</span>"
    + (v.is_golide ? '<span class="yt-tag g">Engine</span>' : "") + "</td>"
    + '<td class="n">' + esc(Number(v.views).toLocaleString()) + "</td>"
    + '<td class="n hide-s">' + esc(v.avg_pct) + "%</td>"
    + '<td class="n hide-s">' + esc(v.likes) + "</td>"
    + '<td class="n hide-s">' + esc(v.comments) + "</td>"
    + '<td class="n hide-s">' + esc(v.subs) + "</td></tr>").join("");
  body.className = "";
  body.innerHTML = '<div class="yt-kpis">' + kpis.map(([label, value, change]) =>
      '<div class="yt-kpi"><b>' + esc(value) + change + "</b><span>" + esc(label) + "</span></div>").join("") + "</div>"
    + ytChart(report.daily)
    + (rows ? '<button type="button" class="btn btn-quiet yt-toggle" aria-expanded="' + ytOpen + '">'
      + (ytOpen ? "Hide videos" : "Show videos (" + report.videos.length + ")") + "</button>"
      + '<div class="yt-scroll"' + (ytOpen ? "" : " hidden") + '><table class="yt-table"><thead><tr><th>Video</th><th class="n">Views</th>'
      + '<th class="n hide-s">Watched</th><th class="n hide-s">Likes</th><th class="n hide-s">Comments</th>'
      + '<th class="n hide-s">Subs</th></tr></thead><tbody>' + rows + "</tbody></table></div>"
      : '<p class="empty-state">No video had views in this period.</p>');
  // 2026-10-24: the numbers show at a glance; the video list opens only when asked for.
  const toggle = body.querySelector(".yt-toggle");
  if (toggle) toggle.onclick = () => {
    ytOpen = !ytOpen;
    toggle.setAttribute("aria-expanded", String(ytOpen));
    toggle.textContent = ytOpen ? "Hide videos" : "Show videos (" + report.videos.length + ")";
    body.querySelector(".yt-scroll").hidden = !ytOpen;
  };
}

$$(".yt-span button").forEach((button) => {
  button.onclick = () => {
    ytDays = Number(button.dataset.days);
    $$(".yt-span button").forEach((b) => b.classList.toggle("on", b === button));
    loadYouTube();
  };
});

async function loadAttention() {
  const panel = $("#attention-panel");
  let items = [];
  try { items = (await api("/api/attention")).items || []; } catch {}
  panel.hidden = !items.length;
  $("#attention-list").innerHTML = items.map((item) => {
    const failed = item.failed.map((f) => (labels[f.platform] || f.platform) + (f.error ? ": " + f.error : "")).join(" · ");
    const ok = item.published.map((p) => labels[p] || p).join(", ");
    return '<div class="item attention-item"><div class="item-main"><strong>' + esc(item.title || item.id) + '</strong>' +
      '<small>' + esc(pretty(item.content_class)) + (item.scheduled_at ? ", " + esc(when(item.scheduled_at)) : "") +
      (ok ? ". Reached " + esc(ok) : "") + '</small><small class="attention-error">Did not reach ' + esc(failed) + '</small></div>' +
      '<div class="attention-actions"><button class="btn btn-quiet" data-attention="retry" data-id="' + escAttr(item.id) + '">Try again</button>' +
      '<button class="btn btn-quiet" data-attention="dismiss" data-id="' + escAttr(item.id) + '">Dismiss</button></div></div>';
  }).join("");
  $$("[data-attention]").forEach((button) => {
    button.onclick = async () => {
      button.disabled = true;
      await api("/api/posts/" + encodeURIComponent(button.dataset.id) + "/" + button.dataset.attention, { method: "POST" });
      await loadOverview();
    };
  });
}

function statusLabel(value) { return STATUS_LABELS[value] || pretty(value); }
// 2026-12-09 (owner): the GOLIDE dots breathe in a diagonal wave on anything at work
const WORKING = new Set(["queued", "claimed", "running", "publishing"]);
const GOLIDE_LOADER = '<svg class="gl-load" viewBox="0 0 64 64" aria-hidden="true"><circle cx="48.85" cy="17.86" r="2.2" style="animation-delay:0.52s"/><circle cx="53.6" cy="27.8" r="2.42" style="animation-delay:0.68s"/><circle cx="52.92" cy="38.8" r="2.64" style="animation-delay:0.8s"/><circle cx="47.0" cy="48.09" r="2.86" style="animation-delay:0.83s"/><circle cx="37.32" cy="53.35" r="3.08" style="animation-delay:0.79s"/><circle cx="26.31" cy="53.25" r="3.3000000000000003" style="animation-delay:0.66s"/><circle cx="16.72" cy="47.83" r="3.52" style="animation-delay:0.49s"/><circle cx="10.96" cy="38.43" r="3.74" style="animation-delay:0.33s"/><circle cx="10.48" cy="27.43" r="3.96" style="animation-delay:0.2s"/><circle cx="15.4" cy="17.57" r="4.18" style="animation-delay:0.14s"/><circle cx="24.48" cy="11.33" r="4.3999999999999995" style="animation-delay:0.18s"/><circle cx="36" cy="32" r="2.6" style="animation-delay:0.53s"/><circle class="gl-gold" cx="44" cy="32" r="4" style="animation-delay:0.62s"/></svg>';
function workingMark(status) { return WORKING.has(status) ? GOLIDE_LOADER : ""; }

// A video handed to YouTube as "scheduled" goes live on its own at that time;
// nothing reports back, so after the time passes it is shown as published.
function jobStatus(job) {
  if (job.status === "scheduled" && job.scheduled_at && new Date(job.scheduled_at) <= new Date()) return "published";
  // 2026-11-25 (owner): a video uploaded with no slot (a trial) is out on YouTube too: it can be removed from the list
  if (job.status === "scheduled" && !job.scheduled_at && job.stage === "youtube-scheduled") return "published";
  return job.status;
}

const VIEWS = ["dashboard", "create", "schedule", "inbox", "connections"];

function switchView(name) {
  if (!VIEWS.includes(name)) name = "dashboard";
  // Keep the current page in the address bar so a refresh lands back here.
  if (!window.location.hash.startsWith("#job-") && window.location.hash !== "#" + name) {
    window.history.replaceState({}, "", window.location.pathname + window.location.search + "#" + name);
  }
  $$(".view").forEach((view) => view.classList.toggle("active", view.id === name));
  $$(".nav").forEach((button) => button.classList.toggle("active", button.dataset.view === name));
  const titles = {
    dashboard: "Dashboard",
    create: "Automation",
    schedule: "Schedule",
    inbox: "Inbox",
    connections: "Connections",
  };
  $("#view-title").textContent = titles[name] || pretty(name);
  if (name === "create") loadProductionJobs();
  if (name === "schedule") loadSchedule();
  if (name === "inbox") loadInbox();
  if (name === "connections") loadConnections();
}

$$(".nav[data-view]").forEach((button) => {
  button.onclick = () => switchView(button.dataset.view);
});
$$("[data-open-automation]").forEach((button) => {
  button.onclick = () => switchView("create");
});
$$("[data-view-link]").forEach((link) => {
  link.onclick = (event) => {
    event.preventDefault();
    switchView(link.dataset.viewLink);
  };
});

async function loadHealth() {
  try {
    await api("/api/health");
    $("#health").textContent = "Engine online";
    $("#health").style.color = "var(--ok)";
  } catch {
    $("#health").textContent = "Engine offline";
    $("#health").style.color = "var(--danger)";
  }
}

async function loadPolicy() {
  try {
    policy = await api("/api/policy");
  } catch {
    policy = null;
  }
  renderCadence();
}

function renderAutomationControl() {
  const enabled = Boolean(automationControl?.enabled);
  const panel = $("#automation-control");
  const button = $("#automation-toggle");
  if (panel) {
    panel.classList.toggle("running", enabled);
    panel.classList.toggle("paused", !enabled);
  }
  if ($("#automation-control-title")) {
    $("#automation-control-title").textContent = enabled ? "Automation running" : "Automation paused";
  }
  if ($("#automation-control-copy")) {
    $("#automation-control-copy").textContent = enabled
      ? "Posts and videos are made and published at their scheduled times."
      : "Nothing paid runs and nothing publishes until you start automation.";
  }
  if ($("#automation-control-meta")) {
    const stamp = automationControl?.updated_at ? when(automationControl.updated_at) : "not changed yet";
    $("#automation-control-meta").textContent = enabled
      ? "Running since " + stamp + "."
      : "Paused since " + stamp + ". Your schedule and content are kept.";
  }
  if (button) {
    button.disabled = automationBusy;
    button.textContent = automationBusy
      ? "Updating..."
      : (enabled ? "Pause automation" : "Start automation");
  }
  if ($("#autopilot-label")) {
    $("#autopilot-label").textContent = enabled ? "Automation running" : "Automation paused";
  }
  if ($("#autopilot-state")) {
    $("#autopilot-state").classList.toggle("running", enabled);
    $("#autopilot-state").classList.toggle("paused", !enabled);
  }
  renderSections();
}

// 2026-11-17 (owner): each section switches on and off by itself (the master button still pauses everything)
const SECTIONS = [["static", "Static posts"], ["shorts", "Shorts"], ["long", "Long videos"], ["cover", "Cover emails"]];
let sectionBusy = null;

function renderSections() {
  const on = automationControl?.sections || {};
  // 2026-11-17 (owner): a section switched off shows only its title and "Off"
  document.querySelectorAll(".lane[data-section]").forEach((lane) => {
    lane.classList.toggle("lane-off", automationControl?.sections ? !on[lane.dataset.section] : false);
  });
  const box = $("#automation-sections");
  if (!box) return;
  box.innerHTML = SECTIONS.map(([key, name]) =>
    '<button type="button" class="section-switch' + (on[key] ? " on" : "") + '" data-section="' + key + '"' +
    (sectionBusy ? " disabled" : "") + ' title="' + name + (on[key] ? ' on: tap to switch off' : ' off: tap to switch on') + '">' +
    '<span class="dot"></span>' + name + ': ' + (on[key] ? "on" : "off") + '</button>').join("");
  box.querySelectorAll(".section-switch").forEach((button) => {
    button.onclick = async () => {
      if (sectionBusy) return;
      const key = button.dataset.section;
      sectionBusy = key;
      renderSections();
      try {
        automationControl = await api("/api/automation-control", {
          method: "POST", body: JSON.stringify({ section: key, enabled: !Boolean((automationControl?.sections || {})[key]) }),
        });
      } catch (error) {
        alert(error.message);
      } finally {
        sectionBusy = null;
        renderAutomationControl();
      }
    };
  });
}

async function loadAutomationControl() {
  try {
    automationControl = await api("/api/automation-control");
  } catch {
    automationControl = { enabled: false, state: "paused" };
  }
  renderAutomationControl();
}

async function toggleAutomation() {
  if (automationBusy) return;
  automationBusy = true;
  renderAutomationControl();
  try {
    automationControl = await api("/api/automation-control", {
      method: "POST",
      body: JSON.stringify({ enabled: !Boolean(automationControl?.enabled) }),
    });
  } catch (error) {
    alert(error.message);
  } finally {
    automationBusy = false;
    renderAutomationControl();
  }
}

async function loadOverview() {
  overview = await api("/api/overview");
  r2Ready = Boolean(overview.r2_ready);

  const stats = [
    ["Waiting on you", overview.waiting_voice],
    ["In production", overview.production_running],
    ["Scheduled", overview.scheduled],
    ["Published", overview.published],
    ["Need attention", overview.failed],
    ["Temporary files", overview.temporary_media],
  ];
  $("#stats").innerHTML = stats.map(([label, value]) =>
    label === "Need attention" && Number(value) > 0
      ? '<a class="stat stat-alert" href="#attention-panel"><b>' + esc(value) + '</b><span>' + esc(label) + '</span></a>'
      : '<div class="stat"><b>' + esc(value) + '</b><span>' + esc(label) + '</span></div>'
  ).join("");
  loadAttention();

  const upcoming = await loadUpcoming();
  const now = new Date();
  renderUpcoming($("#upcoming"), upcoming.filter((item) => item.at >= now).slice(0, 4), { grouped: false });

  renderBudget();
}

function renderBudget() {
  if (!overview) return;
  const budget = policy?.budget || {
    openai_deposit_target_usd: 10,
    scheduled_video_guard_usd: 7,
    static_post_guard_usd: 3.5,
    x_opening_credit_usd: 5,
  };
  const video = Number(overview.video_openai_spend_usd || 0);
  const staticEstimate = Number(overview.static_openai_estimate_usd || 0);
  // 2026-11-21 (owner): the voice is shown as characters of the plan, not dollars (a flat monthly plan)
  const voiceUsed = Number(overview.voice_month_characters || 0), voiceCap = Number(overview.voice_month_limit || 115000);
  const cards = [
    [money(budget.openai_deposit_target_usd), "OpenAI API opening balance", "One prepaid API balance"],
    [money(video), "OpenAI on videos this month", "Guard: " + money(budget.scheduled_video_guard_usd)],
    [voiceUsed.toLocaleString("en-US"), "Voice characters this month", "of " + voiceCap.toLocaleString("en-US") + " in the ElevenLabs plan"],
    [money(staticEstimate), "Static estimate this month", "Guard: " + money(budget.static_post_guard_usd)],
    [money(budget.x_opening_credit_usd), "X opening credits", "Separate pay-per-use balance"],
  ];
  $("#budget-strip").innerHTML = cards.map(([amount, label, note]) =>
    '<div class="budget-card"><strong>' + esc(amount) + '</strong><span>' +
    esc(label) + '</span><small>' + esc(note) + '</small></div>'
  ).join("");
}

function renderThreads(root, threads) {
  if (!threads.length) {
    root.innerHTML = "No conversations yet. Emails you send, and replies to hello@golidee.com, appear here.";
    root.className = "stack empty-state";
    return;
  }
  root.className = "mail-list";
  root.innerHTML = threads.map((thread) => {
    const messages = thread.messages || [];
    const last = messages[messages.length - 1];
    const unread = Number(thread.unread) === 1;
    const bubbles = messages.map((m) =>
      '<div class="mail-msg ' + (m.direction === "outbound" ? "out" : "in") + '"><small>' +
      (m.direction === "outbound" ? "GOLIDE" : esc(thread.participant_ref)) + " · " + esc(when(m.created_at)) +
      '</small><p>' + esc(m.body) + '</p></div>').join("");
    const subject = thread.subject || "";
    const re = /^re:/i.test(subject) ? subject : "Re: " + subject;
    const preview = last ? (last.direction === "outbound" ? "You: " : "") + last.body.replace(/\s+/g, " ").slice(0, 110) : "";
    return '<details class="mail-thread' + (unread ? " unread" : "") + '" data-id="' + escAttr(thread.id) + '">' +
      '<summary><span class="mail-dot" aria-hidden="true"></span><div class="item-main"><strong>' +
      esc(thread.participant_ref || "Conversation") + '</strong>' + triageChip(thread) + '<span class="mail-subject">' + esc(subject) +
      '</span><small>' + esc(preview) + '</small></div><span class="micro mail-time">' + esc(when(thread.last_message_at)) +
      '</span></summary>' +
      '<div class="mail-msgs">' + bubbles + '</div>' +
      (thread.platform === "email"
        ? '<form class="mail-reply" data-to="' + escAttr(thread.participant_ref) + '" data-subject="' + escAttr(re) + '">' +
          '<textarea rows="4" placeholder="Write a reply" required></textarea>' +
          '<div class="mail-actions"><button type="button" class="btn btn-quiet mail-delete" data-id="' + escAttr(thread.id) + '">Delete</button>' +
          '<button class="btn btn-gold" type="submit">Reply</button></div></form>'
        : '') + '</details>';
  }).join("");
  $$(".mail-thread").forEach((item) => {
    item.addEventListener("toggle", async () => {
      if (!item.open || !item.classList.contains("unread")) return;
      item.classList.remove("unread");
      try { await api("/api/inbox/" + encodeURIComponent(item.dataset.id) + "/read", { method: "POST" }); } catch {}
      refreshInboxBadge();
    });
  });
  $$(".mail-reply").forEach((form) => {
    form.onsubmit = async (event) => {
      event.preventDefault();
      const button = form.querySelector("button[type=submit]");
      button.disabled = true; button.textContent = "Sending…";
      try {
        await api("/api/inbox/send", { method: "POST", body: JSON.stringify({
          to: form.dataset.to, subject: form.dataset.subject, body: form.querySelector("textarea").value }) });
        await loadInbox();
      } catch (error) { alert(error.message); button.disabled = false; button.textContent = "Reply"; }
    };
  });
  $$(".mail-delete").forEach((button) => {
    button.onclick = async () => {
      if (button.dataset.confirm !== "1") {  // two taps: no accidental deletes
        button.dataset.confirm = "1"; button.textContent = "Tap again to delete"; button.classList.add("danger");
        setTimeout(() => { button.dataset.confirm = ""; button.textContent = "Delete"; button.classList.remove("danger"); }, 3500);
        return;
      }
      button.disabled = true;
      await api("/api/inbox/" + encodeURIComponent(button.dataset.id) + "/delete", { method: "POST" });
      const row = button.closest(".mail-thread");
      row.classList.add("leaving");
      setTimeout(() => { loadInbox(); refreshInboxBadge(); }, 260);
    };
  });
}

// 2026-10-31: every thread carries a label so garbage sinks and real offers rise.
const TRIAGE = { opportunity: "Opportunity", message: "Message", pitch: "Pitch", spam: "Spam" };
function triageChip(thread) {
  const label = TRIAGE[thread.label];
  if (!label) return "";
  return '<span class="triage triage-' + escAttr(thread.label) + '" title="' + escAttr(thread.label_reason || "") + '">' +
    esc(label) + '</span>' + (thread.label_reason ? '<span class="triage-why">' + esc(thread.label_reason) + '</span>' : "");
}

async function refreshInboxBadge() {
  try {
    const { count } = await api("/api/inbox/unread");
    const badge = $("#inbox-badge");
    badge.hidden = !count;
    badge.textContent = count > 9 ? "9+" : String(count);
  } catch {}
}

function openCompose(open) {
  const sheet = $("#compose");
  sheet.classList.toggle("open", open);
  sheet.setAttribute("aria-hidden", open ? "false" : "true");
  document.body.classList.toggle("sheet-open", open);
  if (open) setTimeout(() => $("#mail-to").focus(), 260);
}

function renderCadence() {
  if (!policy?.calendar) return;
  const calendar = policy.calendar;
  const days = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"];
  const shorts = Object.fromEntries(calendar.shorts.map((item) => [item.day, item.time]));
  const longs = Object.fromEntries(calendar.long_videos.map((item) => [item.day, item.time]));
  $("#cadence-grid").innerHTML =
    '<div class="cadence-head"><span>Day</span><span>08:30</span><span>13:00</span><span>19:30</span></div>' +
    days.map((day) =>
      '<div class="cadence-row"><strong>' + day[0].toUpperCase() + day.slice(1, 3) + '</strong>' +
      '<span class="slot post">' + (day === "wednesday" ? "Pro post" : "Post") + '</span>' +
      '<span class="slot ' + (shorts[day] ? "short" : "") + '">' + (shorts[day] ? "Short" : "") + '</span>' +
      '<span class="slot ' + (longs[day] ? "long" : "") + '">' + (longs[day] ? "Long" : "") + '</span></div>'
    ).join("");
}

function stageProgress(job) {
  const stage = String(job.stage || "").toLowerCase();
  const status = String(job.status || "").toLowerCase();
  if (["scheduled", "completed", "release_ready"].includes(status)) return 5;
  if (stage.includes("release") || stage.includes("qa") || stage.includes("upload")) return 5;
  // 2026-11-14: the Goli engine's steps (edit-plan, captures, demos, voice) are part of "Illustrate and check"
  if (stage.includes("render") || stage.includes("storyboard") || stage.includes("asset") || stage.includes("thumbnail") ||
      stage.includes("edit") || stage.includes("capture") || stage.includes("demo") || stage.includes("voice")) return 4;
  if (status === "waiting_owner_voice" || stage.includes("script")) return 3;
  if (stage.includes("research") || stage.includes("trend") || stage.includes("demand")) return 2;
  if (status === "claimed" || status === "running") return 1;
  return 0;
}

function stageBars(job) {
  const progress = stageProgress(job);
  return '<div class="stage-track">' +
    [1, 2, 3, 4, 5].map((step) =>
      '<span class="stage-node ' + (step < progress ? "done" : step === progress ? "current" : "") + '"></span>'
    ).join("") + '</div>';
}

function jobSecondary(job) {
  const pieces = [];
  if (job.format) pieces.push(job.format === "long" ? "Long video" : "Short");
  if (job.stage) pieces.push(pretty(job.stage));
  if (job.scheduled_at) pieces.push(when(job.scheduled_at));
  return pieces.join(", ");
}

// 2026-11-25 (owner: "these buttons have to correspond with the backend"): a finished video says what the engine
// REALLY used, next to what he chose, so a button that did nothing shows the same day
const PLATFORM_NAMES = { youtube: "YouTube", instagram: "Instagram", facebook: "Facebook", linkedin: "LinkedIn" };
const STYLE_NAMES = { goli: "Goli", illustration: "Illustration", stickman: "Stickman", stickman_goli: "Stickman + Goli" };
function madeWithLine(job) {
  let m = job.made_with;
  try { m = typeof m === "string" ? JSON.parse(m) : m; } catch { m = null; }
  if (!m || typeof m !== "object") return "";
  const parts = [STYLE_NAMES[m.style] || m.style];
  const blocks = Object.entries(m.blocks || {}).slice(0, 6).map(([k, n]) => n + " " + k);
  if (blocks.length) parts.push(blocks.join(", "));
  const recipes = Object.keys(m.recipes || {});
  if (recipes.length) parts.push("styles: " + recipes.join(", "));
  parts.push("posted to " + ((m.platforms || []).map((p) => PLATFORM_NAMES[p] || p).join(", ") || "nowhere (emailed)"));
  if (m.kit) parts.push("kit: " + m.kit);
  const fixed = Object.values(m.doctor_fixed || {}).reduce((a, b) => a + b, 0);
  parts.push(fixed ? "doctor fixed " + fixed : "doctor: clean");
  return '<small class="job-made">Made with: ' + esc(parts.join(" · ")) + '</small>';
}

function renderJobList() {
  const root = $("#job-list");
  if (!productionJobs.length) {
    root.className = "job-list empty-state";
    root.innerHTML = "No videos in production. New jobs appear here at the scheduled times.";
    return;
  }
  root.className = "job-list";
  root.innerHTML = productionJobs.map((job) => {
    const retry = ["failed", "paused_funds"].includes(job.status)
      ? '<button class="ghost retry-job" data-job="' + escAttr(job.job_id) + '">Retry</button>'
      : "";
    const finished = ["published", "failed", "topic_rejected", "completed", "skipped"].includes(jobStatus(job));
    // 2026-12-02 (owner): a script he does not like ("YouTube recap") is swapped for another topic before he records
    const skip = job.status === "waiting_owner_voice"
      ? '<button class="ghost find-topic" data-job="' + escAttr(job.job_id) + '" title="Throw this topic away and find another">Another topic</button>' +
        '<button class="ghost skip-job" data-job="' + escAttr(job.job_id) + '" title="Not recording this one">Skip</button>'
      : "";
    const remove = finished
      ? '<button class="ghost archive-job" data-job="' + escAttr(job.job_id) + '" title="Remove from this list">Remove</button>'
      : "";
    // 2026-11-21 (owner): real spend only: OpenAI in dollars, the voice in characters of the monthly plan
    const spent = [];
    if (Number(job.openai_cost_usd) > 0) spent.push("OpenAI " + money(Number(job.openai_cost_usd)));
    if (Number(job.voice_characters) > 0) spent.push("Voice " + Number(job.voice_characters).toLocaleString("en-US") + " characters");
    return '<div class="job-card"><div class="job-title"><strong>' +
      esc(job.title || "Engine planning job") + '</strong><small>' +
      esc(jobSecondary(job)) + '</small>' + (spent.length ? '<small class="job-spend">' + esc(spent.join(" · ")) + '</small>' : '') +
      madeWithLine(job) + '</div>' +
      stageBars(job) +
      '<div><span class="status-pill ' + escAttr(jobStatus(job)) + '">' + workingMark(jobStatus(job)) +
      esc(statusLabel(jobStatus(job))) + '</span>' + retry + skip + remove + '</div></div>';
  }).join("");

  $$(".archive-job").forEach((button) => {
    button.onclick = async () => {
      button.disabled = true;
      await api("/api/production-jobs/" + encodeURIComponent(button.dataset.job) + "/archive", { method: "POST" });
      await loadProductionJobs();
    };
  });
  $$(".skip-job").forEach((button) => {
    button.onclick = async () => {
      if (button.dataset.confirm !== "1") {  // two taps: no accidental skips
        button.dataset.confirm = "1"; button.textContent = "Tap again to skip"; button.classList.add("danger");
        setTimeout(() => { button.dataset.confirm = ""; button.textContent = "Skip"; button.classList.remove("danger"); }, 3500);
        return;
      }
      button.disabled = true;
      await api("/api/production-jobs/" + encodeURIComponent(button.dataset.job) + "/skip", { method: "POST" });
      await loadProductionJobs();
    };
  });
  $$(".retry-job").forEach((button) => {
    button.onclick = () => retryJob(button.dataset.job);
  });
}

// Locked 2026-10-04: recordings outside these windows are refused before upload.
const RECORDING_WINDOWS = { short: [45, 75], long: [150, 780] };   // 2026-11-18 (owner): Shorts are 45-75 s, no two ways

function clock(seconds) {
  const whole = Math.round(seconds);
  return Math.floor(whole / 60) + ":" + String(whole % 60).padStart(2, "0");
}

function audioDuration(file) {
  return new Promise((resolve, reject) => {
    const url = URL.createObjectURL(file);
    const audio = new Audio();
    audio.preload = "metadata";
    audio.onloadedmetadata = () => {
      URL.revokeObjectURL(url);
      if (Number.isFinite(audio.duration) && audio.duration > 0) resolve(audio.duration);
      else reject(new Error("Could not read the length of this recording. Try exporting it as MP3 or M4A."));
    };
    audio.onerror = () => {
      URL.revokeObjectURL(url);
      reject(new Error("This file could not be read as audio. Try exporting it as MP3 or M4A."));
    };
    audio.src = url;
  });
}

function recordingLengthProblem(format, seconds) {
  const key = format === "long" ? "long" : "short";
  const [low, high] = RECORDING_WINDOWS[key];
  const label = key === "long" ? "Long video" : "Short";
  seconds = Math.round(seconds);
  if (seconds < low) return label + " recording is " + clock(seconds) + ", too short. Allowed: " + clock(low) + " to " + clock(high) + ". Please re-record and upload again.";
  if (seconds > high) return label + " recording is " + clock(seconds) + ", too long. Allowed: " + clock(low) + " to " + clock(high) + ". Please re-record and upload again.";
  return "";
}

// 2026-11-04 (owner): pick where the video goes in the same step as the upload. All on by default.
const POST_TO = [["youtube", "YouTube"], ["instagram", "Instagram"], ["facebook", "Facebook"], ["linkedin", "LinkedIn"]];

// 2026-11-21 (owner): a platform he disconnected is shown as "Off" and is never ticked or sent
let connectedNow = null;     // set by loadConnections(); null = not known yet (then nothing is hidden)

// 2026-11-22 (owner): only connected platforms appear at all; the list is filled once Connections has loaded
function postToHtml(chosen) {
  const on = Array.isArray(chosen) ? new Set(chosen) : null;
  return '<div class="post-to" data-chosen="' + escAttr(on ? [...on].join(",") : "") + '"><span class="post-to-label">Post to</span>' + POST_TO.map(([key, name]) => {
    if (!connectedNow || !connectedNow.has(key)) return "";
    return '<label class="post-chip"><input type="checkbox" value="' + key + '"' + (!on || on.has(key) ? " checked" : "") + '><span>' + name + '</span></label>';
  }).join("") + '</div>';
}

function jobPlatforms(job) {
  try {
    const list = typeof job.platforms === "string" ? JSON.parse(job.platforms) : job.platforms;
    return Array.isArray(list) ? list : null;
  } catch (e) { return null; }
}

function refreshPostTo() {
  // 2026-12-05 (owner: "Post to shows 3 times, no format choice"): only the real platform lists are refreshed, never
  // the format and visual choices that share the chip look
  $$(".post-to:not(.choice-row)").forEach((box) => {
    const chosen = box.dataset.chosen ? box.dataset.chosen.split(",") : null;
    const fresh = document.createElement("div");
    fresh.innerHTML = postToHtml(chosen);
    box.innerHTML = fresh.firstChild.innerHTML;    // keeps the box itself (and its id, e.g. #ext-post-to)
  });
}

// 2026-11-22 (owner): the script card names the video it was modelled on, with its channel and link
function modelledHtml(job) {
  let m = null;
  try { m = typeof job.modelled_on === "string" ? JSON.parse(job.modelled_on) : job.modelled_on; } catch (e) { m = null; }
  if (!m || !m.url) return "";
  const views = m.views ? Number(m.views).toLocaleString() + " views" : "";
  return '<div class="engine-pick"><span class="kicker">Modelled on</span><p><b>' + esc(m.title || m.url) + '</b><br>' +
    esc(m.channel || "") + (views ? ' · ' + esc(views) : "") + '</p><div class="script-tools">' +
    '<a class="action-button" href="' + escAttr(m.url) + '" target="_blank" rel="noopener">Open</a></div></div>';
}

function pickedPlatforms(scope) {
  if (!connectedNow) return null;   // connections not known yet: the job keeps its own platforms
  return [...(scope?.querySelectorAll(".post-to input:checked") || [])].map((input) => input.value);
}

// 2026-11-11 (owner): he picks each video's style. Goli (the edit engine) is the default; the
// illustration engine stays available as an option.
// The choice comes up right after "Use AI voice" or after the recording uploads; the build starts on the tap.
// 2026-11-17 (owner): the illustration style is called Inkee
// 2026-11-17 (owner): Stickman is the third style (Shorts: the 3D Shorts engine since 2026-11-22; long: ReachMora)
const VIDEO_STYLES = [["goli", "Goli"], ["illustration", "Inkee"], ["stickman", "Stickman"], ["stickman_goli", "Stickman + Goli"]];
let styleAsking = null;

// 2026-11-17 (owner): when Goli is picked, the styles for that video. Free ones (no model call) are on by default;
// paid ones (a model writes the scene, about $0.30 each) start at 0 and he raises the count by choice.
const FREE_LOOKS = [["puppets", "Puppets (people)"], ["white", "White Model"], ["layers", "Layer Stack"], ["circuit", "Circuit City"], ["glass", "Glass and Light"], ["xray", "X-Ray"], ["blueprint", "Blueprint"]];
const PAID_LOOKS = [];   // 2026-11-18: every style is a free kit now
const PAID_EACH = 0.30;
const pickedLooks = {};

function looksHtml() {
  return '<div class="looks"><span class="post-to-label">Styles in this video</span>' +
    '<div class="looks-row"><span class="looks-kind">Free</span>' + FREE_LOOKS.map(([key, name]) =>
      '<label class="post-chip"><input type="checkbox" class="look-free" value="' + key + '" checked><span>' + name + '</span></label>').join("") + '</div>' +
    (PAID_LOOKS.length ? '<div class="looks-row"><span class="looks-kind">Paid, about $' + PAID_EACH.toFixed(2) + ' a scene</span>' + PAID_LOOKS.map(([key, name]) =>
      '<label class="look-paid"><span>' + name + '</span><input type="number" class="look-count" data-look="' + key + '" min="0" max="20" step="1" value="0" inputmode="numeric"></label>').join("") + '</div>' +
    '<span class="looks-cost">Extra cost: $0.00</span>' : '') +
    // owner 2026-11-26: the living studio, free, a TRIAL until he approves it
    '<div class="looks-row"><span class="looks-kind">TRIAL</span><label class="post-chip"><input type="checkbox" class="look-live">' +
    '<span>Living studio (Goli moves in 3D)</span></label></div></div>';
}

function readLooks(root) {
  const paid = {};
  root.querySelectorAll(".look-count").forEach((input) => {
    const n = Math.max(0, Math.min(20, Math.round(Number(input.value) || 0)));
    if (n) paid[input.dataset.look] = n;
  });
  const live = root.querySelector(".look-live:checked") ? { live: true } : {};
  return Object.assign({ free: [...root.querySelectorAll(".look-free:checked")].map((input) => input.value), paid }, live);
}

function bindLooks(root) {
  const cost = root.querySelector(".looks-cost");
  const update = () => {
    const n = Object.values(readLooks(root).paid).reduce((a, b) => a + b, 0);
    if (cost) cost.textContent = "Extra cost: up to $" + (n * PAID_EACH).toFixed(2) + (n ? " (" + n + " paid scene" + (n > 1 ? "s" : "") + ", only where the words fit)" : "");
  };
  root.querySelectorAll("input").forEach((input) => { input.oninput = update; input.onchange = update; });
  update();
}

function askStyle(jobId) {
  return new Promise((resolve) => {
    const card = document.getElementById("job-" + jobId);
    const row = document.createElement("div");
    row.className = "style-ask";
    // 2026-11-17 (owner): Stickman + Goli is for long videos; a Short in Stickman runs without Goli
    const isLong = (productionJobs.find((item) => item.job_id === jobId) || {}).format === "long";
    // 2026-11-18 (owner): Stickman is on Shorts again; Stickman + Goli is long videos only
    row.innerHTML = '<span class="post-to-label">Video type</span>' + VIDEO_STYLES.filter(([key]) => isLong || key !== "stickman_goli").map(([key, name]) =>
      '<button class="action-button style-go' + (key === "goli" ? " primary" : "") + '" data-style="' + key + '">' + name + '</button>').join("") +
      '<button class="action-button style-cancel">Cancel</button>';
    styleAsking = jobId;
    (card?.querySelector(".action-controls") || card || document.body).prepend(row);
    const done = (style) => { styleAsking = null; row.remove(); resolve(style); };
    row.querySelectorAll("button").forEach((button) => {
      button.onclick = () => {
        const style = button.dataset.style || null;
        if (style !== "goli") { delete pickedLooks[jobId]; return done(style); }
        // Goli: choose the styles for this video, then start
        row.innerHTML = looksHtml() + '<button class="action-button style-go primary looks-start">Start</button>' +
          '<button class="action-button looks-back">Back</button>';
        bindLooks(row);
        row.querySelector(".looks-start").onclick = () => { pickedLooks[jobId] = readLooks(row); done("goli"); };
        row.querySelector(".looks-back").onclick = () => { delete pickedLooks[jobId]; done(null); };
      };
    });
  });
}

function actionCard(job) {
  const script = job.script || "The engine is finishing the approved script.";
  const windowRange = RECORDING_WINDOWS[job.format === "long" ? "long" : "short"];
  const rejected = job.stage === "recording-rejected" && job.error
    ? '<p class="voice-rejected">Last upload was rejected: ' + esc(job.error) + '</p>'
    : "";
  return '<article class="action-card" id="job-' + escAttr(job.job_id) + '"><div><span class="kicker">' +
    (job.format === "long" ? "Long video" : "Short") + ', record ' + clock(windowRange[0]) + ' to ' + clock(windowRange[1]) + '</span><h4>' +
    esc(job.title || "Script ready") + '</h4><p>Read the script below in your own voice. The engine picks it up automatically after you upload.</p>' + rejected +
    modelledHtml(job) +
    '<div class="script-box" id="script-box-' + escAttr(job.job_id) + '">' + scriptHtml(script) + '</div>' +
    '<div class="script-tools"><button class="action-button edit-script" data-job="' + escAttr(job.job_id) + '">Edit script</button>' +
      '<button class="action-button replace-script" data-job="' + escAttr(job.job_id) + '">Replace script</button></div>' +
    '<div class="replace-row" id="replace-row-' + escAttr(job.job_id) + '" hidden>' +
      '<input class="replace-link" type="url" inputmode="url" placeholder="Paste the YouTube link to model" data-job="' + escAttr(job.job_id) + '">' +
      '<textarea class="replace-transcript" rows="3" placeholder="Optional: paste its transcript (from any free transcript site). The script then follows it closely." data-job="' + escAttr(job.job_id) + '"></textarea>' +
      '<button class="action-button replace-go" data-job="' + escAttr(job.job_id) + '">Write a new script</button>' +
      '<button class="action-button replace-cancel" data-job="' + escAttr(job.job_id) + '">Cancel</button>' +
      '<p class="replace-note">Paste the link, then tap <b>Write a new script</b>. The engine treats that video as today\'s title: it researches the subject from other sources and writes a new script here (a few cents).</p></div>' +
    '<span class="voice-status script-status" id="script-status-' + escAttr(job.job_id) + '"></span></div>' +
    '<div class="action-controls">' + postToHtml(jobPlatforms(job)) +
      '<button class="ai-voice-button" data-job="' + escAttr(job.job_id) + '">Use AI voice</button>' +
      '<label class="upload-button">Upload my recording<input class="voice-input" type="file" accept="audio/*,video/*,.m4a,.mp3,.wav,.aac,.caf,.ogg,.opus,.webm,.mp4,.mov" data-job="' + escAttr(job.job_id) + '"></label>' +
      '<button class="action-button copy-script" data-job="' + escAttr(job.job_id) + '">Copy script</button>' +
      '<button class="action-button email-script" data-job="' + escAttr(job.job_id) + '">Email me the script</button>' +
      '<span class="voice-status" id="voice-status-' + escAttr(job.job_id) + '"></span>' +
    '</div></article>';
}

// 2026-11-14 (owner): every slot waits for the video he wants to model. No link by the slot's time
// (Short 13:00, long 19:30): the engine picks the topic itself and reads it with the AI voice.
function linkCard(job) {
  const id = escAttr(job.job_id);
  const by = job.format === "long" ? "19:30" : "13:00";
  return '<article class="action-card" id="job-' + id + '"><div><span class="kicker">' +
    (job.format === "long" ? "Long video" : "Short") + ', link by ' + by + '</span><h4>Paste today\'s video</h4>' +
    '<p>Paste the YouTube video to model. The engine writes the script from it (with the voice tags) and waits for your recording. ' +
    'No video in mind? Tap Find a topic: the engine researches one now and writes the script. ' +
    'Nothing by ' + by + ': the engine picks a topic itself, records with the AI voice and publishes 30 minutes after it is built.</p>' +
    pickHtml(job) +
    '<div class="replace-row" id="replace-row-' + id + '">' +
      '<input class="replace-link" type="url" inputmode="url" placeholder="Paste the YouTube link" data-job="' + id + '">' +
      '<textarea class="replace-transcript" rows="3" placeholder="Optional: paste its transcript (from any free transcript site). The script then follows it closely." data-job="' + id + '"></textarea>' +
      '<button class="action-button replace-go" data-job="' + id + '">Write the script</button></div>' +
    '<span class="voice-status script-status" id="script-status-' + id + '"></span></div>' +
    '<div class="action-controls"><button class="action-button find-topic" data-job="' + id + '">Find a topic</button>' +
    '<button class="action-button skip-slot" data-job="' + id + '">Skip this slot</button></div></article>';
}

// 2026-11-22 (owner): the engine's morning pick on a slot. He copies the link, gets its transcript from a free
// site and pastes both below; nothing pasted by the slot's time and the slot makes this same video.
function suggestedPick(job) {
  try {
    const pick = typeof job.suggested_model === "string" ? JSON.parse(job.suggested_model) : job.suggested_model;
    return pick && pick.url ? pick : null;
  } catch (e) { return null; }
}

function pickHtml(job) {
  const pick = suggestedPick(job);
  if (!pick) return "";
  const id = escAttr(job.job_id);
  const views = pick.views ? Number(pick.views).toLocaleString() + " views" : "";
  const style = pick.style === "stickman_goli" ? "Stickman + Goli" : pick.style === "goli" ? "Goli" : "";
  return '<div class="engine-pick"><span class="kicker">Engine\'s pick</span>' +
    '<p><b>' + esc(pick.title || pick.url) + '</b><br>' + esc(pick.channel || "") + (views ? ' · ' + esc(views) : "") +
    (style ? ' · suggests ' + esc(style) : "") + '</p>' +
    '<div class="script-tools"><button class="action-button copy-pick" data-job="' + id + '">Copy link</button>' +
    '<button class="action-button use-pick" data-job="' + id + '">Use this link</button>' +
    '<a class="action-button" href="' + escAttr(pick.url) + '" target="_blank" rel="noopener">Open</a></div>' +
    '<p class="replace-note">Get its transcript from any free transcript site, tap <b>Use this link</b>, paste the transcript ' +
    'below and tap <b>Write the script</b>: it is cut to our length in their own words. Nothing by the slot\'s time: ' +
    'this video is made the normal way.</p></div>';
}

// 2026-10-18: a recording can be replaced until the video is released (a wrong
// file was uploaded and there was no way to swap it).
const REPLACEABLE = new Set(["queued", "claimed", "running", "failed", "paused_funds"]);

function replaceCard(job) {
  return '<article class="action-card" id="job-' + escAttr(job.job_id) + '"><div><span class="kicker">' +
    (job.format === "long" ? "Long video" : "Short") + ', recording received</span><h4>' +
    esc(job.title || "Video in production") + '</h4><p>Your recording is being built into the video. ' +
    'Uploaded the wrong file? Replace it: the build restarts with the new recording.</p></div>' +
    '<div class="action-controls">' +
      '<label class="upload-button">Replace recording<input class="voice-input" type="file" accept="audio/*,video/*,.m4a,.mp3,.wav,.aac,.caf,.ogg,.opus,.webm,.mp4,.mov" data-job="' + escAttr(job.job_id) + '"></label>' +
      '<span class="voice-status" id="voice-status-' + escAttr(job.job_id) + '"></span>' +
    '</div></article>';
}

// 2026-11-10 (owner): while he edits a script, the page never redraws over his typing.
let scriptEditing = null;
// a message that survives the cards being redrawn (e.g. after Replace script starts)
let studioNotice = "";

function renderActionQueues() {
  if (scriptEditing || styleAsking) return;
  const waiting = productionJobs.filter((job) => job.status === "waiting_owner_voice");
  const linking = productionJobs.filter((job) => job.status === "waiting_owner_link" && !job.archived_at);
  const replaceable = productionJobs.filter((job) => job.owner_voice_media_ref && REPLACEABLE.has(job.status));
  const root = $("#action-queue");
  const dashboard = $("#dashboard-actions");

  if (!waiting.length && !replaceable.length && !linking.length) {
    root.className = "action-queue empty-state";
    root.innerHTML = studioNotice ? esc(studioNotice) : "No recordings needed right now. You'll get an email when a script is ready.";
    dashboard.className = "stack empty-state";
    dashboard.innerHTML = "Nothing needs you right now.";
    return;
  }

  root.className = "action-queue";
  root.innerHTML = linking.map(linkCard).join("") + waiting.map(actionCard).join("") + replaceable.map(replaceCard).join("");
  const needs = linking.length + waiting.length;
  dashboard.className = needs ? "stack" : "stack empty-state";
  dashboard.innerHTML = needs ? "" : "Nothing needs you right now.";
  if (needs) dashboard.innerHTML = linking.map((job) =>
    '<div class="item"><div class="item-main"><strong>Paste today\'s video</strong><small>' +
    (job.format === "long" ? "Long video, link by 19:30" : "Short, link by 13:00") +
    '</small></div><span class="pill">Link</span></div>'
  ).join("") + waiting.slice(0, 4).map((job) =>
    '<div class="item"><div class="item-main"><strong>' +
    esc(job.title || "Video script ready") + '</strong><small>' +
    (job.format === "long" ? "Long video" : "Short") +
    ', waiting for your recording</small></div><span class="pill">Record</span></div>'
  ).join("");
  $$(".skip-slot").forEach((button) => {
    button.onclick = async () => {
      button.disabled = true;
      await api("/api/production-jobs/" + encodeURIComponent(button.dataset.job) + "/skip", { method: "POST" });
      await loadProductionJobs();
    };
  });

  // 2026-11-06 (owner); bound here 2026-11-10: it was bound before the cards were redrawn, so taps did nothing.: the AI voice reads this script instead of his recording. Two taps: it spends credits.
  $$(".ai-voice-button").forEach((button) => {
    button.onclick = async () => {
      if (styleAsking) return;
      button.disabled = true;
      const style = await askStyle(button.dataset.job);       // the tap on Goli / Illustration starts it (it spends credits)
      if (!style) { button.disabled = false; return; }
      button.textContent = "Starting...";
      const card = button.closest(".action-card");
      const picked = card?.querySelector(".post-to") ? pickedPlatforms(card) : null;
      await api("/api/production-jobs/" + encodeURIComponent(button.dataset.job) + "/ai-voice",
        { method: "POST", body: JSON.stringify(Object.assign({ style }, pickedLooks[button.dataset.job] ? { looks: pickedLooks[button.dataset.job] } : {}, picked ? { platforms: picked } : {})) });
      await loadProductionJobs();
    };
  });
  $$(".voice-input").forEach((input) => {
    input.onchange = () => {
      uploadVoice(input.dataset.job, input.files?.[0]);
      input.value = "";
    };
  });
  $$(".email-script").forEach((button) => {
    button.onclick = async () => {
      button.disabled = true; button.textContent = "Sending…";
      try {
        const sent = await api("/api/production-jobs/" + encodeURIComponent(button.dataset.job) + "/email-script", { method: "POST" });
        button.textContent = "Sent to " + sent.to;
      } catch (error) { button.textContent = error.message; }
      setTimeout(() => { button.disabled = false; button.textContent = "Email me the script"; }, 4000);
    };
  });
  // 2026-11-10 (owner): edit the script in Studio and tap Done before the voice is made.
  $$(".edit-script").forEach((button) => {
    button.onclick = () => {
      const job = productionJobs.find((item) => item.job_id === button.dataset.job);
      const box = document.getElementById("script-box-" + button.dataset.job);
      if (!job || !box || scriptEditing) return;
      scriptEditing = job.job_id;
      box.classList.add("editing");
      box.innerHTML = '<textarea class="script-editor" spellcheck="true" aria-label="Edit the script"></textarea>' +
        '<div class="editor-bar"><button class="action-button editor-done">Done</button>' +
        '<button class="action-button editor-cancel">Cancel</button>' +
        '<span class="editor-hint">Headings in [brackets] are chapters and are not read aloud.</span></div>';
      const area = box.querySelector(".script-editor");
      area.value = job.script || "";
      area.focus();
      const status = document.getElementById("script-status-" + job.job_id);
      const close = () => { scriptEditing = null; renderActionQueues(); };
      box.querySelector(".editor-cancel").onclick = close;
      box.querySelector(".editor-done").onclick = async (event) => {
        const done = event.currentTarget;
        done.disabled = true; done.textContent = "Saving...";
        try {
          const saved = await api(`/api/production-jobs/${encodeURIComponent(job.job_id)}/script`, {
            method: "POST", body: JSON.stringify({ script: area.value }),
          });
          job.script = saved.script;
          close();
          const after = document.getElementById("script-status-" + job.job_id);
          if (after) after.textContent = "Saved. The voice will read your edited script.";
        } catch (error) {
          done.disabled = false; done.textContent = "Done";
          if (status) status.textContent = error.message;
        }
      };
    };
  });
  // 2026-11-10 (owner): replace the day's script with one modelled on a video he pastes.
  $$(".replace-script").forEach((button) => {
    button.onclick = () => {
      const row = document.getElementById("replace-row-" + button.dataset.job);
      if (!row) return;
      row.hidden = !row.hidden;
      if (!row.hidden) row.querySelector(".replace-link").focus();
    };
  });
  $$(".replace-cancel").forEach((button) => {
    button.onclick = () => { const row = document.getElementById("replace-row-" + button.dataset.job); if (row) row.hidden = true; };
  });
  // a pasted link is ready to go: the button lights up, and Enter starts it
  $$(".replace-link").forEach((input) => {
    const go = () => input.closest(".replace-row")?.querySelector(".replace-go");
    input.oninput = () => go()?.classList.toggle("ready", /youtu\.?be/.test(input.value));
    input.onkeydown = (event) => { if (event.key === "Enter") { event.preventDefault(); go()?.click(); } };
  });
  $$(".replace-go").forEach((button) => {
    button.onclick = async () => {
      const id = button.dataset.job;
      const row = document.getElementById("replace-row-" + id);
      const link = row?.querySelector(".replace-link")?.value.trim() || "";
      const transcript = row?.querySelector(".replace-transcript")?.value.trim() || "";
      const status = document.getElementById("script-status-" + id);
      button.disabled = true; button.textContent = "Starting...";
      try {
        await api(`/api/production-jobs/${encodeURIComponent(id)}/replace-script`, {
          method: "POST", body: JSON.stringify(transcript ? { link, transcript } : { link }),
        });
        studioNotice = "New script on its way, modelled on the video you pasted. It appears in Automation when it is ready (a few minutes); you get the usual email.";
        await loadProductionJobs();
      } catch (error) {
        button.disabled = false; button.textContent = "Write a new script";
        if (status) status.textContent = error.message;
      }
    };
  });
  // 2026-11-18 (owner): no video in mind, the engine researches a topic now and writes the script as usual
  $$(".find-topic").forEach((button) => {
    button.onclick = async () => {
      const id = button.dataset.job, status = document.getElementById("script-status-" + id);
      button.disabled = true; button.textContent = "Starting...";
      try {
        await api(`/api/production-jobs/${encodeURIComponent(id)}/find-topic`, { method: "POST", body: "{}" });
        studioNotice = "Looking for today's topic. The script appears in Automation when it is ready; you get the usual email.";
        await loadProductionJobs();
      } catch (error) {
        button.disabled = false; button.textContent = "Find a topic";
        if (status) status.textContent = error.message;
      }
    };
  });
  $$(".copy-pick").forEach((button) => {
    button.onclick = async () => {
      const pick = suggestedPick(productionJobs.find((item) => item.job_id === button.dataset.job) || {});
      if (!pick) return;
      await navigator.clipboard.writeText(pick.url);
      button.textContent = "Copied";
      setTimeout(() => { button.textContent = "Copy link"; }, 1200);
    };
  });
  $$(".use-pick").forEach((button) => {
    button.onclick = () => {
      const pick = suggestedPick(productionJobs.find((item) => item.job_id === button.dataset.job) || {});
      const input = document.querySelector('#replace-row-' + CSS.escape(button.dataset.job) + ' .replace-link');
      if (pick && input) { input.value = pick.url; input.focus(); }
    };
  });
  $$(".copy-script").forEach((button) => {
    button.onclick = async () => {
      const job = productionJobs.find((item) => item.job_id === button.dataset.job);
      if (!job?.script) return;
      await navigator.clipboard.writeText(job.script);
      button.textContent = "Copied";
      setTimeout(() => { button.textContent = "Copy script"; }, 1200);
    };
  });
}

async function prepareUpload(file) {
  if (!file) throw new Error("Choose an audio recording.");
  if (!r2Ready) throw new Error("Temporary R2 storage is not ready.");
  const prepared = await api("/api/media/prepare", {
    method: "POST",
    body: JSON.stringify({
      filename: file.name,
      // iPhone voice notes often arrive as video/mp4 or with no type; the
      // engine extracts the sound track either way.
      media_kind: "audio",
    }),
  });
  // Upload through Studio itself (same origin), not straight to the bucket. 2026-12-05 (owner, 408 on mobile data):
  // a timeout, a server error or a dropped connection is tried again, 3 tries in all.
  let uploaded = null;
  for (let attempt = 0; attempt < 3; attempt++) {
    if (attempt) await new Promise((r) => setTimeout(r, attempt * 3000));
    try {
      uploaded = await fetch("/api/media/upload?ref=" + encodeURIComponent(prepared.media_ref), {
        method: "PUT",
        headers: { "Content-Type": file.type || "application/octet-stream" },
        body: file,
      });
    } catch (e) {
      if (attempt === 2) throw new Error("Upload failed: the connection dropped. Check your network and try again.");
      continue;
    }
    if (uploaded.ok || (uploaded.status !== 408 && uploaded.status < 500)) break;
  }
  if (!uploaded.ok) {
    let reason = "";
    try { reason = (await uploaded.json()).error || ""; } catch {}
    if (uploaded.status === 408) throw new Error("Upload timed out 3 times (408): the connection is too slow right now. Try again on Wi-Fi or a stronger signal.");
    throw new Error("Upload failed (" + uploaded.status + ")" + (reason ? ": " + reason : ""));
  }
  return prepared.media_ref;
}

async function uploadVoice(jobId, file) {
  if (!jobId || !file || uploadCount) return;
  const status = $("#voice-status-" + CSS.escape(jobId));
  const job = productionJobs.find((item) => item.job_id === jobId);
  const card = document.getElementById("job-" + jobId);
  try {
    if (status) status.textContent = "Checking length...";
    const seconds = await audioDuration(file);
    const problem = recordingLengthProblem(job?.format, seconds);
    if (problem) {
      if (status) status.textContent = problem;
      alert(problem);
      return;
    }
  } catch (error) {
    // Some phone formats hide their length from the browser. Upload anyway;
    // the engine measures it and emails you if it is outside the window.
    if (status) status.textContent = "Couldn't read the length here; the engine will check it.";
  }
  uploadCount += 1;
  if (status) status.textContent = "Uploading " + file.name + "...";
  try {
    const mediaRef = await prepareUpload(file);
    if (status) status.textContent = "Uploaded. Choose the video type:";
    const style = await askStyle(jobId);
    if (!style) { if (status) status.textContent = "Upload kept here; upload again when you are ready."; return; }
    await api("/api/production-jobs/" + encodeURIComponent(jobId) + "/voice", {
      method: "POST",
      body: JSON.stringify(Object.assign({ media_ref: mediaRef, style }, pickedLooks[jobId] ? { looks: pickedLooks[jobId] } : {},
        card?.querySelector(".post-to") && pickedPlatforms(card) ? { platforms: pickedPlatforms(card) } : {})),
    });
    if (status) status.textContent = "Uploaded. Production has started; the video is ready in about 20 to 30 minutes.";
    await loadProductionJobs();
    await loadOverview();
  } catch (error) {
    if (status) status.textContent = error.message;
  } finally {
    uploadCount -= 1;
  }
}

async function retryJob(jobId) {
  if (!jobId) return;
  try {
    await api("/api/production-jobs/" + encodeURIComponent(jobId) + "/retry", {
      method: "POST",
      body: "{}",
    });
    await loadProductionJobs();
  } catch (error) {
    alert(error.message);
  }
}

async function loadProductionJobs() {
  try {
    const data = await api("/api/production-jobs");
    // 2026-11-17 (owner): a slot waiting for his link shows on its own day (Lusaka), never the day before
    const today = new Date(Date.now() + LUSAKA_OFFSET_MS).toISOString().slice(0, 10);
    productionJobs = (data.jobs || []).filter((job) => !(job.status === "waiting_owner_link" && job.scheduled_at &&
      new Date(new Date(job.scheduled_at).getTime() + LUSAKA_OFFSET_MS).toISOString().slice(0, 10) > today));
  } catch {
    productionJobs = [];
  }
  renderJobList();
  renderActionQueues();
}

// Lusaka is UTC+2 all year (no daylight saving).
const LUSAKA_OFFSET_MS = 2 * 3600 * 1000;
const DAY_NAMES = ["sunday", "monday", "tuesday", "wednesday", "thursday", "friday", "saturday"];

function lusakaDayStart(now) {
  const local = new Date(now.getTime() + LUSAKA_OFFSET_MS);
  return Date.UTC(local.getUTCFullYear(), local.getUTCMonth(), local.getUTCDate()) - LUSAKA_OFFSET_MS;
}

function slotsForWeek(calendar, now) {
  const start = lusakaDayStart(now), slots = [];
  const at = (dayStart, time) => { const [h, m] = time.split(":").map(Number); return new Date(dayStart + (h * 60 + m) * 60000); };
  for (let i = 0; i < 7; i++) {
    const dayStart = start + i * 86400000;
    const day = DAY_NAMES[new Date(dayStart + LUSAKA_OFFSET_MS).getUTCDay()];
    for (const post of calendar.daily_posts || []) if (post.days.includes(day))
      slots.push({ kind: "post", label: post.slot === "post-a" ? "Post A" : "Post B", note: post.slot === "post-a" ? "Trending idea" : "Marketplace product", at: at(dayStart, post.time) });
    for (const s of calendar.shorts || []) if (s.day === day) slots.push({ kind: "short", label: "Short", note: "YouTube, Instagram, Facebook", at: at(dayStart, s.time) });
    for (const l of calendar.long_videos || []) if (l.day === day) slots.push({ kind: "long", label: "Long video", note: "YouTube", at: at(dayStart, l.time) });
  }
  return slots;
}

function buildUpcoming(calendar, posts, jobs, now = new Date()) {
  const near = (a, b, hours) => a && Math.abs(new Date(a) - b) < hours * 3600000;
  const used = new Set();
  const items = slotsForWeek(calendar, now).map((slot) => {
    let record = null;
    if (slot.kind === "post") record = posts.find((p) => !used.has(p.id) && (p.content_class || "post") === "post" && near(p.scheduled_at, slot.at, 3));
    else {
      const job = jobs.find((j) => !used.has(j.job_id) && (j.format === "long") === (slot.kind === "long") && near(j.scheduled_at, slot.at, 6));
      if (job) record = { id: job.job_id, title: job.title || job.selected_topic, status: jobStatus(job), job: true };
    }
    if (record) used.add(record.id);
    const status = record ? record.status : (slot.at < now ? "not_run" : "planned");
    return { ...slot, title: record?.title || "", status, platforms: (record?.variants || []).map((v) => labels[v.platform] || v.platform) };
  });
  // Anything scheduled this week outside the rhythm (a one-off release) still shows.
  const start = lusakaDayStart(now), end = start + 7 * 86400000;
  const inWeek = (value) => { const t = new Date(value).getTime(); return t >= start && t < end; };
  for (const p of posts) if (!used.has(p.id) && p.scheduled_at && inWeek(p.scheduled_at))
    items.push({ kind: p.content_class === "short" ? "short" : "post", label: p.content_class === "short" ? "Reels" : "Post", at: new Date(p.scheduled_at), title: p.title || "", status: p.status, platforms: (p.variants || []).map((v) => labels[v.platform] || v.platform) });
  for (const j of jobs) if (!used.has(j.job_id) && j.scheduled_at && inWeek(j.scheduled_at))
    items.push({ kind: j.format === "long" ? "long" : "short", label: j.format === "long" ? "Long video" : "Short", at: new Date(j.scheduled_at), title: j.title || "", status: jobStatus(j), platforms: [] });
  return items.sort((a, b) => a.at - b.at);
}

const UPCOMING_LABELS = { planned: "Planned", not_run: "Did not run" };

function dayHeading(date, now) {
  const diff = Math.round((lusakaDayStart(date) - lusakaDayStart(now)) / 86400000);
  if (diff === 0) return "Today";
  if (diff === 1) return "Tomorrow";
  return date.toLocaleDateString("en-GB", { weekday: "long", day: "numeric", month: "short", timeZone: "Africa/Lusaka" });
}

function renderUpcoming(root, items, { grouped = true } = {}) {
  if (!items.length) {
    root.className = "stack empty-state";
    root.innerHTML = "Nothing coming up this week.";
    return;
  }
  const now = new Date();
  let lastDay = "", html = "";
  for (const item of items) {
    const day = dayHeading(item.at, now);
    if (grouped && day !== lastDay) { html += '<h4 class="day-head">' + esc(day) + '</h4>'; lastDay = day; }
    const time = item.at.toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit", hour12: false, timeZone: "Africa/Lusaka" });
    const label = UPCOMING_LABELS[item.status] || statusLabel(item.status);
    const sub = [grouped ? "" : day, item.title ? item.label : "", item.platforms.length ? item.platforms.join(", ") : (item.note || "")].filter(Boolean).join(", ");
    html += '<div class="item upcoming ' + escAttr(item.kind) + (item.at < now ? " past" : "") + '">' +
      '<span class="up-time">' + esc(time) + '</span>' +
      '<div class="item-main"><strong>' + esc(item.title || item.label) + '</strong>' +
      (sub ? '<small>' + esc(sub) + '</small>' : '') + '</div>' +
      '<span class="pill status-pill ' + escAttr(item.status) + '">' + workingMark(item.status) + esc(label) + '</span></div>';
  }
  root.className = "stack";
  root.innerHTML = html;
}

async function loadUpcoming() {
  if (!policy) await loadPolicy();
  const [postData, jobData] = await Promise.all([api("/api/posts"), api("/api/production-jobs").catch(() => ({ jobs: [] }))]);
  return buildUpcoming(policy?.calendar || {}, postData.posts || [], jobData.jobs || []);
}

async function loadSchedule() {
  if (!policy) await loadPolicy();
  renderCadence();
  renderUpcoming($("#schedule-list"), await loadUpcoming());
}

async function loadInbox() {
  const [data, mail] = await Promise.all([api("/api/inbox"), api("/api/inbox/status").catch(() => ({}))]);
  renderThreads($("#inbox-list"), data.threads || []);
  if (mail && mail.sending === false) {
    $("#mail-status").textContent = "Sending switches on once the GOLIDE email setup is finished.";
  }
  refreshInboxBadge();
}

document.addEventListener("click", (event) => {
  if (event.target.closest("#compose-open")) openCompose(true);
  if (event.target.closest("[data-close-compose]")) openCompose(false);
});
document.addEventListener("keydown", (event) => {
  if (event.key === "Escape" && $("#compose")?.classList.contains("open")) openCompose(false);
});

document.addEventListener("submit", async (event) => {
  if (event.target.id !== "mail-form") return;
  event.preventDefault();
  const button = $("#mail-send");
  button.disabled = true; button.textContent = "Sending…";
  try {
    const sent = await api("/api/inbox/send", { method: "POST", body: JSON.stringify({
      to: $("#mail-to").value, subject: $("#mail-subject").value, body: $("#mail-body").value }) });
    $("#mail-status").textContent = "Sent to " + sent.to + ".";
    event.target.reset();
    setTimeout(() => openCompose(false), 700);
    await loadInbox();
  } catch (error) {
    $("#mail-status").textContent = error.message;
  } finally {
    button.disabled = false; button.textContent = "Send";
  }
});

// 2026-12-16 (owner): TikTok, Whop forum, Telegram, Threads, Bluesky and Pinterest post with keys, pasted here once.
async function loadKeyed() {
  const grid = $("#keyed-grid");
  if (!grid) return;
  let rows = [];
  try { rows = (await api("/api/keyed")).platforms || []; }
  catch { grid.innerHTML = '<p class="micro">Couldn\'t load key platforms.</p>'; return; }
  grid.innerHTML = rows.map((p) => {
    if (p.upcoming) return '<div class="connection upcoming" data-platform="' + esc(p.platform) + '"><strong>' + esc(p.label) +
      '</strong><small>' + esc(p.note) + '</small><div class="state">Upcoming</div></div>';
    const state = p.saved ? "Connected" : "Not connected";
    const fields = p.fields.map((f) => '<label class="key-field"><span>' + esc(f.label) + '</span><input type="password" autocomplete="off" data-key="' + esc(f.name) + '" placeholder="' + (p.saved ? "Saved" : "Paste here") + '"></label>').join("");
    return '<div class="connection ' + (p.saved ? "connected" : "attention") + '" data-platform="' + esc(p.platform) + '"><strong>' + esc(p.label) +
      '</strong><small>' + esc(p.note) + '</small>' + (p.updated_at ? '<small class="verified-at">Saved ' + esc(when(p.updated_at)) + '</small>' : "") +
      '<div class="state">' + state + '</div>' + fields +
      '<div class="connection-actions"><button type="button" class="connection-action key-save">' + (p.saved ? "Replace keys" : "Save keys") + '</button>' +
      (p.saved ? '<button type="button" class="connection-action disconnect key-remove">Remove</button>' : "") + '</div></div>';
  }).join("");
  $$("#keyed-grid .key-save").forEach((button) => {
    button.onclick = async () => {
      const card = button.closest(".connection"), values = {};
      card.querySelectorAll("input[data-key]").forEach((i) => { values[i.dataset.key] = i.value.trim(); });
      button.disabled = true; button.textContent = "Saving...";
      try { await api("/api/keyed/" + card.dataset.platform, { method: "POST", body: JSON.stringify({ values }) }); await loadKeyed(); }
      catch (error) { button.disabled = false; button.textContent = "Save keys"; button.insertAdjacentHTML("afterend", '<small class="micro">' + esc(error.message) + "</small>"); }
    };
  });
  $$("#keyed-grid .key-remove").forEach((button) => {
    let armed = null;
    button.onclick = async () => {
      if (!armed) { button.textContent = "Tap again"; armed = setTimeout(() => { armed = null; button.textContent = "Remove"; }, 4000); return; }
      clearTimeout(armed); button.disabled = true;
      try { await api("/api/keyed/" + button.closest(".connection").dataset.platform + "/remove", { method: "POST", body: "{}" }); } finally { await loadKeyed(); }
    };
  });
}

async function loadConnections() {
  loadKeyed();
  let connections = [];
  try {
    const data = await api("/api/connections");
    connections = data.connections || [];
  } catch {
    // Never claim credentials are missing just because the request failed.
    $("#connection-grid").innerHTML =
      '<p class="micro">Couldn\'t load connections. <a href="#connections" id="retry-connections">Try again</a></p>';
    const retry = $("#retry-connections");
    if (retry) retry.onclick = (event) => { event.preventDefault(); loadConnections(); };
    return;
  }

  // 2026-12-16 (owner: "multiple accounts like GoClip"): every platform card lists its accounts. The main one is where
  // the engine's daily videos post; extra accounts (shared with GoClip) are added here with "+ Add another".
  let extras = [];
  try { extras = ((await api("/api/goclip/state")).accounts || []).filter((a) => String(a.id).startsWith("acct:")); } catch { extras = []; }
  const MULTI = new Set(["youtube", "instagram", "linkedin"]);
  const byPlatform = Object.fromEntries(connections.map((item) => [item.platform, item]));
  connectedNow = new Set(connections.filter((item) => item.connected || item.status === "connected").map((item) => item.platform));
  refreshPostTo();
  $("#connection-grid").innerHTML = ["instagram", "facebook", "linkedin", "x", "youtube"].map((platform) => {
    const item = byPlatform[platform] || {};
    const connected = Boolean(item.connected || item.status === "connected");
    // Owner 2026-12-16: X's API costs money, so X is upcoming (greyed like TikTok and Pinterest) unless already connected.
    if (platform === "x" && !connected) return '<div class="connection upcoming"><strong>X</strong><small>Upcoming. X\'s posting API is paid; connected later.</small><div class="state">Upcoming</div></div>';
    const configured = Boolean(item.configured);
    const stateClass = connected ? "connected" : "attention";
    const state = connected ? "Connected" : (configured ? "Ready to connect" : "App credentials needed");
    const account = item.account_label || item.external_account_id || "";
    const detail = account || (configured
      ? "Authorize this account directly from Studio"
      : "Add this provider's OAuth Client ID and Secret to Studio");
    const verified = item.synced_at
      ? "Checked " + when(item.synced_at)
      : (configured ? "Not connected yet" : "OAuth app not configured");
    // 2026-11-18 (owner): a connected account can be disconnected here (two taps, so a slip never does it)
    const action = configured
      ? '<div class="connection-actions"><a class="connection-action" href="/api/' + platform + '/connect">' +
        (connected ? "Reconnect" : "Connect " + esc(labels[platform])) + "</a>" +
        (connected ? '<button type="button" class="connection-action disconnect" data-platform="' + platform + '">Disconnect</button>' : "") +
        "</div>"
      : "";

    const mine = extras.filter((a) => a.platform === platform);
    const more = MULTI.has(platform) && configured
      ? '<div class="acct-list">' + (connected ? '<div class="acct-row"><span>' + esc(account || labels[platform]) + '</span><em>Main</em></div>' : "") +
        mine.map((a) => '<div class="acct-row"><span>' + esc(a.label) + '</span><button type="button" class="acct-x" data-acct="' + esc(a.id) + '">Remove</button></div>').join("") +
        '<a class="acct-add" href="/api/goclip/oauth/' + platform + '?from=studio">+ Add another account</a></div>'
      : "";
    return '<div class="connection ' + stateClass + '"><strong>' +
      esc(labels[platform]) + '</strong><small>' + esc(detail) +
      '</small><small class="verified-at">' + esc(verified) +
      '</small><div class="state">' + esc(state) + '</div>' + action + more + '</div>';
  }).join("");
  $$("#connection-grid .acct-x").forEach((button) => {
    let armed = null;
    button.onclick = async () => {
      if (!armed) { button.textContent = "Tap again"; armed = setTimeout(() => { armed = null; button.textContent = "Remove"; }, 4000); return; }
      clearTimeout(armed); button.disabled = true;
      try { await api("/api/goclip/accounts/remove", { method: "POST", body: JSON.stringify({ id: button.dataset.acct }) }); }
      finally { await loadConnections(); }
    };
  });
  $$("#connection-grid .disconnect").forEach((button) => {
    let armed = null;
    button.onclick = async () => {
      if (!armed) {
        button.textContent = "Tap again to disconnect"; button.classList.add("armed");
        armed = setTimeout(() => { armed = null; button.textContent = "Disconnect"; button.classList.remove("armed"); }, 4000);
        return;
      }
      clearTimeout(armed); button.disabled = true; button.textContent = "Disconnecting...";
      try {
        await api("/api/" + button.dataset.platform + "/disconnect", { method: "POST", body: "{}" });
        await loadConnections();
      } catch (error) {
        button.disabled = false; button.textContent = "Disconnect"; button.classList.remove("armed"); armed = null;
        button.insertAdjacentHTML("afterend", '<small class="micro">' + esc(error.message) + "</small>");
      }
    };
  });
}

$("#refresh-jobs").onclick = loadProductionJobs;

// 2026-11-03: the owner's own video, any time: his recording and the script he read.
async function prepareImageUpload(file) {
  const prepared = await api("/api/media/prepare", {
    method: "POST",
    body: JSON.stringify({ filename: file.name, media_kind: "image" }),
  });
  const uploaded = await fetch("/api/media/upload?ref=" + encodeURIComponent(prepared.media_ref), {
    method: "PUT",
    headers: { "Content-Type": file.type || "application/octet-stream" },
    body: file,
  });
  if (!uploaded.ok) throw new Error("Picture upload failed (" + uploaded.status + ")");
  return prepared.media_ref;
}

function showPicked(input, nameId) {
  const file = input.files?.[0];
  $(nameId).textContent = file ? file.name : "No file yet";
  input.closest(".file-pick").classList.toggle("has-file", !!file);
}

// 2026-11-04 (owner): folded by default so the page stays short; tap the heading to open.
$("#external-toggle").onclick = () => {
  const form = $("#external-form"), open = form.hidden;
  form.hidden = !open;
  $("#external-toggle").setAttribute("aria-expanded", String(open));
  $("#external-panel").classList.toggle("open", open);
};
$("#ext-voice").onchange = (e) => showPicked(e.target, "#ext-voice-name");
$("#ext-ref").onchange = (e) => showPicked(e.target, "#ext-ref-name");

// 2026-11-17 (owner): his own video can be a Short or a long video, in Goli or Inkee
// 2026-12-05 (owner): no default format, he picks Short or Long video every time
function extFormat() { return document.querySelector('input[name="ext-format"]:checked')?.value || ""; }
// Stickman + Goli only for a long video (owner 2026-11-17: on a Short, Goli would distract)
function syncExtStyles() {
  // 2026-11-18 (owner): Stickman is on Shorts again; Stickman + Goli is long videos only
  const long = extFormat() === "long";
  document.querySelectorAll('input[name="ext-style"][value="stickman_goli"]').forEach((box) => {
    box.closest("label").hidden = !long;
    if (!long && box.checked) document.querySelector('input[name="ext-style"][value="goli"]').checked = true;
  });
}
document.querySelectorAll('input[name="ext-format"]').forEach((input) => { input.onchange = syncExtStyles; });
syncExtStyles();
// the styles row shows under the visual when Goli is picked (2026-11-17)
function syncExtLooks() {
  const box = $("#ext-looks");
  if (!box) return;
  if (!box.dataset.ready) { box.innerHTML = looksHtml(); bindLooks(box); box.dataset.ready = "1"; }
  box.hidden = (document.querySelector('input[name="ext-style"]:checked')?.value || "goli") !== "goli";
}
document.querySelectorAll('input[name="ext-style"]').forEach((input) => { input.addEventListener("change", syncExtLooks); });
syncExtLooks();

$("#external-form").onsubmit = async (event) => {
  event.preventDefault();
  const status = $("#ext-status");
  const button = $("#ext-submit");
  const say = (text, bad = false) => { status.textContent = text; status.classList.toggle("bad", bad); };
  const script = $("#ext-script").value.trim();
  const voice = $("#ext-voice").files?.[0];
  const picture = $("#ext-ref").files?.[0];
  if (script.split(/\s+/).filter(Boolean).length < 8) return say("Paste the script you recorded.", true);
  if (!voice) return say("Choose your recording.", true);
  if (!extFormat()) return say("Choose the format: Short or Long video.", true);
  try {
    const problem = recordingLengthProblem(extFormat(), await audioDuration(voice));
    if (problem) return say(problem, true);
  } catch {}
  button.disabled = true;
  try {
    say("Uploading your recording...");
    const voiceRef = await prepareUpload(voice);
    let referenceRef = "";
    if (picture) { say("Uploading the picture..."); referenceRef = await prepareImageUpload(picture); }
    say("Starting the build...");
    await api("/api/external-videos", {
      method: "POST",
      body: JSON.stringify({
        title: $("#ext-title").value.trim(), script, voice_ref: voiceRef, reference_ref: referenceRef,
        link: $("#ext-link").value.trim(), reference_link: $("#ext-ref-link").value.trim(),
        platforms: pickedPlatforms($("#ext-post-to")),
        format: extFormat(), video_style: document.querySelector('input[name="ext-style"]:checked')?.value || "goli",
        looks: readLooks($("#ext-looks")),
      }),
    });
    say("Building now. It publishes when it is ready; follow it under Production below.");
    $("#external-form").reset();
    showPicked($("#ext-voice"), "#ext-voice-name");
    showPicked($("#ext-ref"), "#ext-ref-name");
    await loadProductionJobs();
  } catch (error) {
    say(error.message, true);
  } finally {
    button.disabled = false;
  }
};
$("#automation-toggle").onclick = toggleAutomation;

async function boot() {
  // Restore the page before any data loads, so refresh and OAuth returns are instant.
  const earlyParams = new URLSearchParams(window.location.search);
  const startHash = window.location.hash.slice(1);
  if (earlyParams.get("provider") || earlyParams.get("oauth") || earlyParams.get("x")) {
    switchView("connections");
  } else if (VIEWS.includes(startHash)) {
    switchView(startHash);
  }
  // Load everything at once; the page you are on fills in as soon as its own data arrives.
  await Promise.allSettled([
    loadHealth(), loadPolicy(), loadAutomationControl(), refreshInboxBadge(),
    loadOverview(), loadProductionJobs(), loadConnections(), loadYouTube(), loadWishes(),
  ]);
  renderBudget();

  // Links from the "record needed" email land on the exact job card.
  if (window.location.hash.startsWith("#job-")) {
    switchView("create");
    await loadProductionJobs();
    const card = document.getElementById(decodeURIComponent(window.location.hash.slice(1)));
    if (card) card.scrollIntoView({ behavior: "smooth", block: "start" });
  }

  const params = new URLSearchParams(window.location.search);
  const legacyX = params.get("x");
  const provider = params.get("provider") || (legacyX ? "x" : "");
  const oauthResult = params.get("oauth") || legacyX;
  if (provider && oauthResult) {
    switchView("connections");
    const health = $("#health");
    const name = labels[provider] || pretty(provider);
    if (oauthResult === "connected") { health.textContent = name + " connected"; health.style.color = "var(--ok)"; }
    else if (oauthResult === "cancelled") { health.textContent = name + " authorization cancelled"; health.style.color = "var(--gold)"; }
    else if (oauthResult === "expired") { health.textContent = name + " authorization expired — connect again"; health.style.color = "var(--gold)"; }
    else { health.textContent = name + " authorization failed — reconnect"; health.style.color = "var(--danger)"; }
    window.history.replaceState({}, "", window.location.pathname + "#connections");
    await loadConnections();
  }
}

// Theme: dark by default; the choice is remembered on this device.
function applyThemeLabel() {
  const dark = document.documentElement.dataset.theme !== "light";
  const toggle = $("#theme-toggle");
  if (toggle) toggle.setAttribute("aria-label", dark ? "Switch to light theme" : "Switch to dark theme");
  const meta = document.querySelector('meta[name="theme-color"]');
  if (meta) meta.setAttribute("content", dark ? "#0b0c10" : "#f3f4f6");
}
$("#theme-toggle").onclick = () => {
  const next = document.documentElement.dataset.theme === "light" ? "dark" : "light";
  document.documentElement.dataset.theme = next;
  try { localStorage.setItem("golide-theme", next); } catch {}
  if (window.GolideLoader && window.GolideLoader.retheme) window.GolideLoader.retheme();
  applyThemeLabel();
};
applyThemeLabel();

boot().finally(() => {
  if (window.GolideLoader) {
    window.GolideLoader.finish();
    setTimeout(() => window.GolideLoader.formOnce($("#hero-mark")), 900);
  }
});

// New mail shows on the Inbox button without reloading Studio.
setInterval(() => { if (!document.hidden) refreshInboxBadge(); }, 60000);
document.addEventListener("visibilitychange", () => { if (!document.hidden) refreshInboxBadge(); });

// 2026-12-08 (owner): phone menu drawer like golidee.com, and the signed-in account line ("Admin · Esiah").
(function studioMenu(){
  const shell = document.querySelector(".shell"), toggle = document.getElementById("menu-toggle"), scrim = document.getElementById("menu-scrim");
  if (!shell || !toggle || !scrim) return;
  const set = (open) => {
    shell.classList.toggle("menu-open", open);
    scrim.hidden = !open;
    toggle.setAttribute("aria-expanded", String(open));
    toggle.setAttribute("aria-label", open ? "Close menu" : "Open menu");
    document.body.style.overflow = open ? "hidden" : "";
  };
  toggle.addEventListener("click", () => set(!shell.classList.contains("menu-open")));
  scrim.addEventListener("click", () => set(false));
  document.addEventListener("keydown", (e) => { if (e.key === "Escape") set(false); });
  document.querySelectorAll("#studio-menu .nav, #studio-menu a").forEach((el) => el.addEventListener("click", () => set(false)));
  fetch("/api/me", {credentials:"same-origin", cache:"no-store"}).then((r) => r.ok ? r.json() : null).then((u) => {
    const el = document.getElementById("account-identity");
    if (!u || !el) return;
    const first = (u.displayName || "").split(/\s+/)[0] || u.email;
    el.textContent = (u.isAdmin ? "Admin" : "Account") + " · " + first;
    el.title = u.displayName || u.email;
  }).catch(() => {});
})();

// Marks the page as scrolled so the sticky top bar turns from clear to glass, like golidee.com (owner 2026-12-15).
(function scrollState(){
  const root = document.documentElement; let tick = 0;
  const set = () => { tick = 0; if (window.scrollY > 8) root.dataset.scrolled = ""; else delete root.dataset.scrolled; };
  window.addEventListener("scroll", () => { if (!tick) tick = requestAnimationFrame(set); }, { passive: true });
  set();
})();
