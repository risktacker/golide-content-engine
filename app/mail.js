// The GOLIDE inbox (owner 2026-12-23: "a well inbox structure the way gmail works"). Loaded before app.js; uses its api().
// Every address on the left, folders, tabs, search, one reader, one composer. Phone: the list is the page, the reader and the
// composer cover it, swipe right archives, swipe left deletes. Everything that moves mail can be undone.
(function () {
  const $ = (s, r = document) => r.querySelector(s), $$ = (s, r = document) => [...r.querySelectorAll(s)];
  const E = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#039;" }[c]));
  const PATHS = {
    pen: "M4.5 19.5l1-4L16 5l3 3L8.5 18.5zM14 7l3 3",
    inbox: "M4 13l2.5-8h11L20 13v6H4zM4 13h5l1.5 2.5h3L15 13h5", star: "M12 4l2.5 5.2 5.7.8-4.1 4 1 5.7L12 17l-5.1 2.7 1-5.7-4.1-4 5.7-.8z", clock: "M12 7.5V12l3 2M12 3.5a8.5 8.5 0 1 0 0 17 8.5 8.5 0 0 0 0-17z",
    sent: "M4 12l16-7-6 15-3-6.5zM11 13.5l4-4", draft: "M14 4H6v16h12V8zM14 4v4h4M9 13h6M9 16.5h4", archive: "M4 5h16v4H4zM5.5 9v10h13V9M10 13h4", spam: "M8.5 3.5h7l5 5v7l-5 5h-7l-5-5v-7zM12 8v5M12 16v.1",
    trash: "M5 7h14M10 7V4.5h4V7M7 7l1 13h8l1-13M10.5 11v5M13.5 11v5", all: "M4 6h16v12H4zM4 7l8 6 8-6", back: "M15 5l-7 7 7 7", more: "M12 5.5v.1M12 12v.1M12 18.5v.1", reply: "M10 6L4 12l6 6M4.5 12H15a5 5 0 0 1 5 5v1",
    replyall: "M12 6l-6 6 6 6M7 6l-6 6 6 6M6.5 12H16a5 5 0 0 1 5 5v1", forward: "M14 6l6 6-6 6M19.5 12H9a5 5 0 0 0-5 5v1", clip: "M19 11.5l-7.5 7.5a4.5 4.5 0 0 1-6.4-6.4l8-8a3 3 0 0 1 4.3 4.3l-8 8a1.5 1.5 0 0 1-2.1-2.1L14.5 7",
    close: "M6 6l12 12M18 6L6 18", plus: "M12 5v14M5 12h14", search: "M10.5 4.5a6 6 0 1 0 0 12 6 6 0 0 0 0-12zM15 15l5 5", unread: "M4 6h16v12H4zM4 7l8 6 8-6", menu: "M4 7h16M4 12h16M4 17h10", refresh: "M19.5 12a7.5 7.5 0 1 1-2.3-5.4M19.5 4v4h-4",
    gear: "M12 9a3 3 0 1 0 0 6 3 3 0 0 0 0-6zM12 3.5v2M12 18.5v2M3.5 12h2M18.5 12h2M6 6l1.4 1.4M16.6 16.6L18 18M18 6l-1.4 1.4M7.4 16.6L6 18", down: "M12 4v11M7 11l5 5 5-5M5 20h14", check: "M5 12.5l4.5 4.5L19 7.5", spark: "M12 4l1.800 5.2L19 11l-5.2 1.800L12 18l-1.800-5.2L5 11l5.2-1.800zM19 16v4M17 18h4",
    bold: "M8 5h5a3.2 3.2 0 0 1 0 6.5H8zM8 11.5h6a3.5 3.5 0 0 1 0 7H8z", italic: "M11 5h6M7 19h6M14 5l-4 14", link: "M9.5 14.5l5-5M11 7l1.5-1.5a3.9 3.9 0 0 1 5.5 5.5L16.5 12.5M13 17l-1.5 1.5A3.9 3.9 0 0 1 6 13l1.5-1.5", list: "M9 7h11M9 12h11M9 17h11M4.5 7v.1M4.5 12v.1M4.5 17v.1",
    chev: "M7 10l5 5 5-5", block: "M12 3.5a8.5 8.5 0 1 0 0 17 8.5 8.5 0 0 0 0-17zM6 6l12 12", min: "M6 18h12", file: "M14 4H6v16h12V8zM14 4v4h4",
  };
  const icon = (n) => `<svg viewBox="0 0 24 24" aria-hidden="true"><path d="${PATHS[n]}"/></svg>`;
  const btn = (act, ic, label, extra = "") => `<button type="button" class="mx-i ${extra}" data-do="${act}" title="${label}" aria-label="${label}">${icon(ic)}</button>`;
  const FOLDERS = [["inbox", "Inbox", "inbox"], ["starred", "Starred", "star"], ["snoozed", "Snoozed", "clock"], ["sent", "Sent", "sent"], ["drafts", "Drafts", "draft"], ["scheduled", "Scheduled", "clock"],
    ["archive", "Archive", "archive"], ["all", "All mail", "all"], ["spam", "Spam", "spam"], ["trash", "Trash", "trash"]];
  const TABS = [["primary", "Primary", "mine"], ["updates", "Updates", "updates"], ["pitches", "Sales pitches", "pitches"]];
  const S = { place: "inbox", tab: "primary", box: "", q: "", page: 0, rows: [], more: false, sum: null, picked: new Set(), open: null, data: null, cursor: -1, token: 0, started: false };
  const cache = new Map();
  let root, pending = null, draft = null, saveTimer = 0, saving = Promise.resolve();
  const call = (path, method, body) => api("/api/mail/" + path, method ? { method, body: JSON.stringify(body || {}) } : {});
  const phone = () => window.matchMedia("(max-width:900px)").matches;

  // ------------------------------------------------------------------ words ---
  const day = (d) => d.toDateString();
  function short(iso) {
    const d = new Date(iso), n = new Date();
    if (Number.isNaN(+d)) return "";
    if (day(d) === day(n)) return d.toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit" });
    return d.toLocaleDateString("en-GB", { day: "numeric", month: "short", ...(d.getFullYear() === n.getFullYear() ? {} : { year: "2-digit" }) });
  }
  const full = (iso) => new Date(iso).toLocaleString("en-GB", { weekday: "short", day: "numeric", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit" });
  const size = (n) => n > 1048576 ? (n / 1048576).toFixed(1) + " MB" : Math.max(1, Math.round(n / 1024)) + " KB";
  const nameOf = (t) => t.sender_name || String(t.participant_ref || "").split("@")[0] || "Unknown";
  const hue = (s) => [...String(s)].reduce((h, c) => (h * 31 + c.charCodeAt(0)) % 360, 7);
  const face = (name, mail) => `<span class="mx-face" style="--h:${hue(mail || name)}" aria-hidden="true">${E(([...String(name).replace(/[^\p{L}\p{N}]/gu, "")][0] || "?").toUpperCase())}</span>`;
  const links = (text) => E(text).replace(/\bhttps?:\/\/[^\s<]+[^\s<.,;:!?)\]'"&]/g, (u) => `<a href="${u}" target="_blank" rel="noopener noreferrer">${u}</a>`).replace(/\n/g, "<br>");

  // ------------------------------------------------------------------ frame ---
  function build() {
    root = $("#mx");
    root.innerHTML = `<div class="mx-shade" data-do="rail-close"></div>
      <aside class="mx-rail" id="mx-rail" aria-label="Mail folders"></aside>
      <section class="mx-list" aria-label="Conversations">
        <div class="mx-top">
          ${btn("rail", "menu", "Folders and addresses", "mx-only-narrow")}
          <form class="mx-search" role="search">${icon("search")}<input id="mx-q" type="search" placeholder="Search mail" aria-label="Search mail" autocomplete="off" enterkeyhint="search"><button type="button" class="mx-clear" data-do="clear" aria-label="Clear search" hidden>${icon("close")}</button></form>
          ${btn("refresh", "refresh", "Check for new mail")}
        </div>
        <div class="mx-bar" id="mx-bar"></div>
        <div class="mx-rows" id="mx-rows" role="list"></div>
      </section>
      <section class="mx-read" id="mx-read" aria-label="Conversation"></section>
      <button type="button" class="mx-fab" data-do="compose">${icon("pen")}<span>Compose</span></button>`;
    document.body.insertAdjacentHTML("beforeend", `<div class="mx-write" id="mx-write" hidden></div><div class="mx-sheet" id="mx-sheet" hidden></div><div class="mx-toast" id="mx-toast" role="status" hidden></div>`);
    root.addEventListener("click", onClick);
    $("#mx-write").addEventListener("click", onClick);
    $("#mx-sheet").addEventListener("click", onClick);
    $("#mx-toast").addEventListener("click", onClick);
    $(".mx-search", root).addEventListener("submit", (e) => { e.preventDefault(); search($("#mx-q").value); $("#mx-q").blur(); });
    let typing = 0;
    $("#mx-q").addEventListener("input", () => { $(".mx-clear", root).hidden = !$("#mx-q").value; clearTimeout(typing); typing = setTimeout(() => search($("#mx-q").value), 350); });
    swipes($("#mx-rows"));
    reader();
  }

  function rail() {
    const sum = S.sum, u = (name, key = "mine") => Number(sum?.unread?.[name]?.[key] || 0);
    const total = (key) => (sum?.boxes || []).reduce((n, b) => n + u(b.name, key), 0);
    const n = (x) => x ? `<b>${x > 99 ? "99+" : x}</b>` : "";
    const boxes = (sum?.boxes || []).filter((b) => b.active);
    const counts = { inbox: S.box ? u(S.box) : total("mine"), drafts: sum?.drafts, scheduled: sum?.scheduled, spam: sum?.spam };
    $("#mx-rail").innerHTML = `<button type="button" class="btn btn-gold mx-new" data-do="compose">${icon("pen")}Compose</button>
      <nav class="mx-nav" aria-label="Folders">${FOLDERS.map(([id, label, ic]) => `<button type="button" data-do="place" data-v="${id}" class="${S.place === id ? "on" : ""}">${icon(ic)}<span>${label}</span>${n(counts[id])}</button>`).join("")}</nav>
      <div class="mx-label"><span>Addresses</span>${btn("boxes", "gear", "Manage addresses")}</div>
      <nav class="mx-nav" aria-label="Addresses"><button type="button" data-do="box" data-v="" class="${S.box ? "" : "on"}"><i class="mx-dot all"></i><span>All addresses</span>${n(total("mine"))}</button>
      ${boxes.map((b) => `<button type="button" data-do="box" data-v="${E(b.name)}" class="${S.box === b.name ? "on" : ""}" title="${E(b.purpose)}"><i class="mx-dot" style="--h:${hue(b.name + "@")}"></i><span>${E(b.name)}@</span>${n(u(b.name))}</button>`).join("")}</nav>`;
    const tabs = $("#mx-bar .mx-tabs");
    if (tabs) $$("[data-v]", tabs).forEach((b) => { const t = TABS.find((x) => x[0] === b.dataset.v), c = S.box ? u(S.box, t[2]) : total(t[2]); $("b", b)?.remove(); if (c) b.insertAdjacentHTML("beforeend", `<b>${c > 99 ? "99+" : c}</b>`); });
    const badge = $("#inbox-badge"), mine = total("mine");
    if (badge) { badge.hidden = !mine; badge.textContent = mine > 99 ? "99+" : String(mine); }
  }

  function bar() {
    const el = $("#mx-bar"), title = S.q ? "Search results" : FOLDERS.find((f) => f[0] === S.place)[1];
    if (S.picked.size) {
      const T = S.place === "trash", P = S.place === "spam";
      el.innerHTML = `<div class="mx-bulk">${btn("unpick", "close", "Clear selection")}<strong>${S.picked.size}</strong><button type="button" class="mx-t" data-do="pickall">Select all</button><span class="mx-gap"></span>
        ${T || P ? btn("many", P ? "check" : "inbox", P ? "Not spam" : "Move to Inbox", P ? "k-notspam" : "k-inbox") + btn("many", "trash", "Delete for good", "k-delete") : (S.place === "archive" ? btn("many", "inbox", "Move to Inbox", "k-inbox") : btn("many", "archive", "Archive", "k-archive")) + btn("many", "trash", "Delete", "k-trash") + btn("many", "unread", "Mark unread", "k-unread") + btn("many", "check", "Mark read", "k-read") + btn("many", "spam", "Spam", "k-spam mx-wide")}</div>`;
      return;
    }
    const tabs = S.place === "inbox" && !S.q;
    el.innerHTML = `<div class="mx-where"><strong>${E(title)}</strong><span>${E(S.box ? S.box + "@golidee.com" : "All addresses")}</span>${(S.place === "trash" || S.place === "spam") && S.rows.length && !S.q ? `<button type="button" class="mx-t" data-do="empty">Empty ${S.place === "spam" ? "Spam" : "Trash"}</button>` : ""}</div>`
      + (tabs ? `<div class="mx-tabs" role="tablist">${TABS.map(([id, label]) => `<button type="button" role="tab" aria-selected="${S.tab === id}" data-do="tab" data-v="${id}" class="${S.tab === id ? "on" : ""}">${label}</button>`).join("")}</div>` : "");
  }

  // ------------------------------------------------------------------- list ---
  const key = () => [S.place, S.tab, S.box, S.q].join("|");
  async function load({ quiet = false, more = false } = {}) {
    const token = ++S.token, k = key();
    if (!more && !quiet) {
      const old = cache.get(k);
      S.page = 0; S.rows = old?.rows || []; S.more = old?.more || false;
      bar(); old ? rows() : ($("#mx-rows").innerHTML = '<div class="mx-ghost"></div>'.repeat(7));
    }
    try {
      let list, next = false;
      if (S.place === "drafts" || S.place === "scheduled") list = (await call(`drafts?state=${S.place === "scheduled" ? "scheduled" : "draft"}`)).drafts.filter((d) => !S.box || d.mailbox === S.box);
      else {
        const page = more ? S.page + 1 : 0;
        const r = await call("threads?" + new URLSearchParams({ place: S.place, tab: S.tab, box: S.box, q: S.q, page }));
        if (token !== S.token) return;
        list = more ? [...S.rows, ...r.threads.filter((t) => !S.rows.some((x) => x.id === t.id))] : quiet && S.page ? [...r.threads, ...S.rows.filter((x) => !r.threads.some((t) => t.id === x.id))] : r.threads;
        next = quiet && S.page ? S.more : r.more;
        if (more) S.page = page;
      }
      if (token !== S.token) return;
      const same = quiet && JSON.stringify(list) === JSON.stringify(S.rows);
      S.rows = list; S.more = next; cache.set(k, { rows: list, more: next });
      if (!same) { if (!S.picked.size) bar(); rows(); rail(); }
    } catch (e) {
      if (token === S.token && !quiet) $("#mx-rows").innerHTML = `<div class="mx-none"><p>${E(e.message)}</p><button type="button" class="btn btn-quiet" data-do="refresh">Try again</button></div>`;
    }
  }
  async function counts() { try { S.sum = await call("summary"); rail(); } catch {} }

  const EMPTY = { inbox: ["You're all caught up", "New mail to any golidee.com address lands here."], starred: ["No starred mail", "Star a conversation to find it here."], snoozed: ["Nothing snoozed", "Snoozed mail comes back on the day you choose."], sent: ["Nothing sent yet", ""], drafts: ["No drafts", "Emails save themselves here while you write."],
    scheduled: ["Nothing scheduled", ""], archive: ["Archive is empty", ""], all: ["No mail yet", ""], spam: ["No spam", "Deleted by itself after 30 days."], trash: ["Trash is empty", "Deleted by itself after 30 days."] };
  function rows() {
    const el = $("#mx-rows");
    if (!S.rows.length) { const [a, b] = S.q ? ["Nothing found", "Try a name, a word, or has:attachment, is:unread, from:ann."] : S.place === "inbox" && S.tab !== "primary" ? ["Nothing here", ""] : EMPTY[S.place]; el.innerHTML = `<div class="mx-none">${icon(FOLDERS.find((f) => f[0] === S.place)[2])}<p>${a}</p><small>${b}</small></div>`; return; }
    if (S.place === "drafts" || S.place === "scheduled") {
      el.innerHTML = S.rows.map((d) => `<div class="mx-row" role="listitem" data-draft="${E(d.id)}"><span class="mx-face draft">${icon(S.place === "drafts" ? "draft" : "clock")}</span><div class="mx-main"><div class="mx-l1"><strong>${E(d.to || "No one yet")}</strong><time>${E(short(d.state === "scheduled" ? d.send_at : d.updated_at))}</time></div><div class="mx-l2"><span class="mx-sub">${E(d.subject || "(no subject)")}</span></div>
        <div class="mx-l3"><span class="mx-snip">${E(d.error ? "Not sent: " + d.error : words(d.html))}</span><span class="mx-tag">${E(d.mailbox)}@</span></div></div></div>`).join("");
      return;
    }
    el.innerHTML = S.rows.map((t, i) => {
      const out = S.place === "sent" || t.status === "sent";
      return `<div class="mx-row${t.unread ? " unread" : ""}${S.open === t.id ? " open" : ""}${S.picked.has(t.id) ? " picked" : ""}${S.cursor === i ? " cursor" : ""}" role="listitem" tabindex="0" data-id="${E(t.id)}">
        <button type="button" class="mx-pick" data-do="pick" aria-label="Select this conversation">${face(nameOf(t), t.participant_ref)}<span class="mx-tick">${icon("check")}</span></button>
        <div class="mx-main"><div class="mx-l1"><strong>${out ? "To: " : ""}${E(nameOf(t))}</strong>${t.msg_count > 1 ? `<em>${t.msg_count}</em>` : ""}${t.draft ? '<i class="mx-d">Draft</i>' : ""}<time>${E(t.status === "snoozed" ? "until " + short(t.snooze_until) : short(t.last_message_at))}</time></div>
          <div class="mx-l2"><span class="mx-sub">${E(t.subject)}</span>${t.has_files ? icon("clip") : ""}</div>
          <div class="mx-l3"><span class="mx-snip">${t.last_dir === "outbound" ? "You: " : ""}${E(t.snippet)}</span>${t.label === "scam" ? '<span class="mx-tag scam">Scam</span>' : t.label === "opportunity" ? '<span class="mx-tag gold">Opportunity</span>' : ""}${S.box ? "" : `<span class="mx-tag">${E(t.mailbox)}@</span>`}</div></div>
        <button type="button" class="mx-star${t.starred ? " on" : ""}" data-do="star" aria-label="${t.starred ? "Remove star" : "Star"}">${icon("star")}</button>
        <div class="mx-quick">${S.place === "trash" || S.place === "spam" ? btn("one", "inbox", "Move to Inbox", "k-" + (S.place === "spam" ? "notspam" : "inbox")) : btn("one", "archive", "Archive", "k-archive") + btn("one", "trash", "Delete", "k-trash") + btn("one", t.unread ? "check" : "unread", t.unread ? "Mark read" : "Mark unread", "k-" + (t.unread ? "read" : "unread"))}</div></div>`;
    }).join("") + (S.more ? '<button type="button" class="btn btn-quiet mx-more" data-do="more">Show older</button>' : "");
  }
  const words = (html) => { const d = new DOMParser().parseFromString(String(html || "").replace(/<(br|\/p|\/div|\/li)[^>]*>/gi, "$& "), "text/html"); return d.body.textContent.replace(/\s+/g, " ").trim(); };

  // ---------------------------------------------------------------- actions ---
  const DONE = { archive: "Archived", trash: "Moved to Trash", spam: "Moved to Spam", inbox: "Moved to Inbox", notspam: "Moved to Inbox", unread: "Marked unread", read: "Marked read", snooze: "Snoozed", block: "Sender blocked", delete: "Deleted for good", label: "Moved" };
  const BACK = { inbox: "inbox", archive: "archive", trash: "trash", spam: "spam", snoozed: "inbox", starred: "inbox", sent: "archive", all: "archive" };
  async function act(ids, action, more = {}) {
    if (!ids.length) return;
    const kept = S.rows, leaving = !["read", "unread", "star", "unstar"].includes(action);
    const was = Object.fromEntries(kept.filter((t) => ids.includes(t.id)).map((t) => [t.id, t.status])), before = S.data?.thread;
    if (before && ids.includes(before.id)) was[before.id] = before.status;
    if (leaving) { S.rows = S.rows.filter((t) => !ids.includes(t.id)); if (ids.includes(S.open)) close(); }
    else S.rows = S.rows.map((t) => ids.includes(t.id) ? { ...t, ...(action === "star" ? { starred: 1 } : action === "unstar" ? { starred: 0 } : { unread: action === "unread" ? 1 : 0 }) } : t);
    S.picked.clear(); S.token++; cache.clear(); bar(); rows();
    try {
      await call("act", "POST", { ids, action, ...more });
      if (leaving) toast((ids.length > 1 ? ids.length + " conversations: " : "") + DONE[action], ["delete", "block"].includes(action) ? null : { label: "Undo", run: async () => {
        for (const [to, group] of Object.entries(Object.groupBy ? Object.groupBy(ids, (i) => ({ open: "inbox", closed: "archive", trash: "trash", spam: "spam" }[was[i]] || BACK[S.place])) : { inbox: ids })) await call("act", "POST", { ids: group, action: to });
        await load(); counts(); } });
    } catch (e) { S.rows = kept; rows(); toast(e.message); }
    counts();
    if (leaving && S.rows.length < 12 && S.more) load({ quiet: true });
  }
  let toastTimer = 0, toastRun = null;
  function toast(text, action, ms = 6000) {
    const el = $("#mx-toast");
    toastRun = action?.run || null;
    el.innerHTML = `<span>${E(text)}</span>${action ? `<button type="button" data-do="toast">${E(action.label)}</button>` : ""}`;
    el.hidden = false; clearTimeout(toastTimer); toastTimer = setTimeout(() => { el.hidden = true; }, ms);
  }
  function search(q) { q = q.trim(); if (q === S.q) return; S.q = q; S.picked.clear(); S.cursor = -1; $(".mx-clear", root).hidden = !q; load(); }
  function go(patch) { Object.assign(S, patch); S.picked.clear(); S.cursor = -1; root.classList.remove("rail-open"); if (S.open) close(); rail(); load(); $("#mx-rows").scrollTop = 0; if (phone()) window.scrollTo(0, 0); }

  // ----------------------------------------------------------------- reader ---
  async function open(id, push = true) {
    S.open = id; S.data = null; root.classList.add("reading"); document.body.classList.toggle("mx-lock", phone());
    $$(".mx-row", root).forEach((r) => r.classList.toggle("open", r.dataset.id === id));
    if (push) history.pushState({ mx: id }, "", "#inbox/t/" + id);
    const row = S.rows.find((t) => t.id === id);
    $("#mx-read").innerHTML = tools(row) + `<div class="mx-scroll"><h2 class="mx-subject">${E(row?.subject || "")}</h2><div class="mx-ghost"></div><div class="mx-ghost"></div></div>`;
    try {
      const data = await call("thread/" + id);
      if (S.open !== id) return;
      S.data = data; reader();
      if (data.thread.unread) { S.rows = S.rows.map((t) => t.id === id ? { ...t, unread: 0 } : t); rows(); await call("act", "POST", { ids: [id], action: "read" }); counts(); }
    } catch (e) { if (S.open === id) $("#mx-read .mx-scroll").innerHTML = `<div class="mx-none"><p>${E(e.message)}</p></div>`; }
  }
  function close(pop = false) {
    S.open = null; S.data = null; root.classList.remove("reading"); document.body.classList.remove("mx-lock");
    $$(".mx-row.open", root).forEach((r) => r.classList.remove("open"));
    if (!pop && location.hash.startsWith("#inbox/t/")) history.replaceState({}, "", "#inbox");
    reader();
  }
  function tools(t) {
    const st = t?.status, gone = st === "trash" || st === "spam";
    return `<div class="mx-tools">${btn("close", "back", "Back to the list", "mx-back")}${gone ? btn("this", "inbox", st === "spam" ? "Not spam" : "Move to Inbox", "k-" + (st === "spam" ? "notspam" : "inbox")) + btn("this", "trash", "Delete for good", "k-delete")
      : (st === "closed" ? btn("this", "inbox", "Move to Inbox", "k-inbox") : btn("this", "archive", "Archive (E)", "k-archive")) + btn("this", "trash", "Delete (#)", "k-trash") + btn("snooze", "clock", "Snooze") + btn("this", "unread", "Mark unread (U)", "k-unread") + btn("this", "spam", "Spam", "k-spam mx-wide")}
      <span class="mx-gap"></span><button type="button" class="mx-star${t?.starred ? " on" : ""}" data-do="star-this" aria-label="Star">${icon("star")}</button>${btn("menu", "more", "More")}</div>`;
  }
  function reader() {
    const el = $("#mx-read"), d = S.data;
    if (!d) { if (!S.open) el.innerHTML = `<div class="mx-none mx-idle">${icon("all")}<p>Choose a conversation</p><small>Keys: C compose, / search, J and K move, E archive, R reply</small></div>`; return; }
    const t = d.thread, last = d.messages.length - 1;
    el.innerHTML = tools(t) + `<div class="mx-scroll"><h2 class="mx-subject">${E(t.subject)}</h2>
      <p class="mx-meta"><span class="mx-tag">${E(t.mailbox)}@golidee.com</span>${t.label === "scam" ? '<span class="mx-tag scam">Scam</span>' : t.label === "opportunity" ? '<span class="mx-tag gold">Opportunity</span>' : t.label === "pitch" ? '<span class="mx-tag">Sales pitch</span>' : ""}${t.label_reason && t.label !== "scam" ? `<small>${E(t.label_reason)}</small>` : ""}${t.unsubscribe ? `<a href="${E(t.unsubscribe)}" target="_blank" rel="noopener noreferrer">Unsubscribe</a>` : ""}</p>
      ${t.label === "scam" ? `<p class="mx-warn mx-scam"><strong>This is a scam.</strong> ${E(t.label_reason)} Its links are switched off.</p>` : t.status === "spam" ? '<p class="mx-warn">This is in Spam. Pictures are off, and links may not be safe.</p>' : ""}
      <div class="mx-msgs">${d.messages.map((m, i) => message(m, i === last || (i === last - 1 && d.messages[last].direction === "outbound"), t)).join("")}</div>
      ${d.draft ? `<button type="button" class="mx-resume" data-do="resume">${icon("draft")}<span><b>Draft</b> ${E(words(d.draft.html).slice(0, 90) || "Unfinished reply")}</span></button>` : ""}</div>
      <div class="mx-answer"><button type="button" class="btn btn-gold" data-do="reply">${icon("reply")}Reply</button>${others(d).length ? `<button type="button" class="btn btn-quiet" data-do="replyall">${icon("replyall")}<span>Reply all</span></button>` : ""}<button type="button" class="btn btn-quiet" data-do="forward">${icon("forward")}<span>Forward</span></button></div>`;
    $$(".mx-msg.on", el).forEach(fill);
    const box = $(".mx-scroll", el), late = $$(".mx-msg", el)[last];
    if (last > 0 && late) box.scrollTop = Math.max(0, late.offsetTop - box.offsetTop - 60);
  }
  function message(m, on, t) {
    const ours = m.direction === "outbound", name = ours ? (m.from.name || "GOLIDE") : m.from.name || nameOf(t), mail = m.from.email || (ours ? t.mailbox + "@golidee.com" : t.participant_ref);
    const to = [...m.to, ...m.cc].map((p) => p.name || p.email).join(", ") || (ours ? t.participant_ref : t.mailbox + "@golidee.com"), files = m.files.filter((f) => !f.inline);
    const who = (label, list) => list.length ? `<div><dt>${label}</dt><dd>${E(list.map((p) => p.name ? `${p.name} <${p.email}>` : p.email).join(", "))}</dd></div>` : "";
    return `<article class="mx-msg${on ? " on" : ""}" data-m="${E(m.id)}"><button type="button" class="mx-mh" data-do="fold" aria-expanded="${on}">${face(name, mail)}<span class="mx-mw"><strong>${E(name)}</strong><small class="mx-ms">${E(m.body.replace(/\s+/g, " ").slice(0, 120))}</small><small class="mx-mt">to ${E(to)}</small></span><time>${E(short(m.at))}</time></button>
      <div class="mx-mb"><details class="mx-who"><summary>${E(mail)}</summary><dl><div><dt>From</dt><dd>${E(m.from.name ? `${m.from.name} <${mail}>` : mail)}</dd></div>${m.reply_to && m.reply_to !== mail ? `<div><dt>Replies go to</dt><dd>${E(m.reply_to)}</dd></div>` : ""}${who("To", m.to)}${who("Cc", m.cc)}${who("Bcc", m.bcc)}<div><dt>Date</dt><dd>${E(full(m.at))}</dd></div></dl></details>
        <div class="mx-body" data-html="${m.html ? 1 : ""}"></div>
        ${files.length ? `<div class="mx-files">${files.map((f) => `<div class="mx-file">${/^image\//.test(f.type) ? `<a href="/api/mail/file/${E(m.id)}/${f.i}?show=1" target="_blank" rel="noopener"><img loading="lazy" src="/api/mail/file/${E(m.id)}/${f.i}?show=1" alt=""></a>` : `<a class="mx-fi" href="/api/mail/file/${E(m.id)}/${f.i}?show=1" target="_blank" rel="noopener">${icon("file")}</a>`}<span><b title="${E(f.name)}">${E(f.name)}</b><small>${size(f.size)}</small></span><a class="mx-i" href="/api/mail/file/${E(m.id)}/${f.i}" download="${E(f.name)}" aria-label="Download ${E(f.name)}">${icon("down")}</a></div>`).join("")}</div>` : ""}</div></article>`;
  }
  function fill(card) {
    const body = $(".mx-body", card), m = S.data?.messages.find((x) => x.id === card.dataset.m);
    if (!m || body.dataset.done) return;
    body.dataset.done = 1;
    if (!body.dataset.html) {
      const cut = m.body.search(/\n\s*(On .{5,200}wrote:\s*\n|>|-{2,}\s*(Original|Forwarded) Message)/s), main = cut > 0 ? m.body.slice(0, cut) : m.body;
      const linked = S.data.thread.label === "scam" ? E : links;        // a scam's addresses are words, never links
      body.innerHTML = `<div class="mx-text">${linked(main.trim())}</div>${cut > 0 ? `<details class="mx-q"><summary>Earlier messages</summary><div class="mx-text">${linked(m.body.slice(cut).trim())}</div></details>` : ""}`;
      return;
    }
    // his browser shows the sender's own design inside a sealed frame: no scripts, no forms, no way out of it
    const f = document.createElement("iframe");
    const fake = S.data.thread.label === "scam";
    f.setAttribute("sandbox", fake ? "allow-same-origin" : "allow-same-origin allow-popups allow-popups-to-escape-sandbox");
    f.title = "Message"; f.src = "/api/mail/body/" + m.id;
    f.onload = () => {
      const d = f.contentDocument;
      if (!d?.body) return;
      if (fake) d.querySelectorAll("a,area").forEach((x) => { x.removeAttribute("href"); x.style.cursor = "not-allowed"; });
      const fit = () => {
        d.body.style.zoom = 1;
        const wide = d.body.scrollWidth, room = f.clientWidth;
        if (room && wide > room + 2) d.body.style.zoom = Math.max(.45, room / wide);
        f.style.height = "0"; f.style.height = Math.ceil(Math.max(40, d.documentElement.scrollHeight)) + "px";
      };
      fit();
      $$("img", d).forEach((i) => { if (!i.complete) { i.addEventListener("load", fit); i.addEventListener("error", fit); } });
      let w = f.clientWidth; new ResizeObserver(() => { if (f.clientWidth !== w) { w = f.clientWidth; fit(); } }).observe(f);
      if (d.querySelector(".gmail_quote,blockquote[type=cite],#divRplyFwdMsg")) {
        const b = document.createElement("button"); b.type = "button"; b.className = "mx-t"; b.textContent = "Show earlier messages";
        b.onclick = () => { b.textContent = d.body.classList.toggle("show-quote") ? "Hide earlier messages" : "Show earlier messages"; fit(); };
        body.append(b);
      }
      if (!d.body.innerText.trim() && !d.images.length) { f.remove(); body.insertAdjacentHTML("afterbegin", `<div class="mx-text">${linked(m.body)}</div>`); }
    };
    body.append(f);
  }

  // ----------------------------------------------------------------- writing ---
  const boxName = () => S.box || S.data?.thread.mailbox || "hello";
  const ownBox = (mail) => /@golidee\.com$/i.test(mail);
  function others(d) {
    const m = d.messages[d.messages.length - 1], main = target(d).email, seen = new Set([main]);
    return [...m.to, ...m.cc].filter((p) => !ownBox(p.email) && !seen.has(p.email) && seen.add(p.email));
  }
  function target(d) {
    const theirs = [...d.messages].reverse().find((m) => m.direction === "inbound"), ours = d.messages[d.messages.length - 1];
    return theirs ? { name: theirs.from.name, email: theirs.reply_to || theirs.from.email || d.thread.participant_ref } : { name: ours.to[0]?.name || "", email: ours.to[0]?.email || d.thread.participant_ref };
  }
  const written = (p) => p.name ? `${/[,;<>"]/.test(p.name) ? `"${p.name.replace(/"/g, "")}"` : p.name} <${p.email}>` : p.email;
  function answer(kind) {
    const d = S.data; if (!d) return;
    const m = d.messages[d.messages.length - 1], subject = d.thread.subject.replace(/^((re|fwd?)\s*:\s*)+/i, "");
    if (kind === "forward") return compose({ mailbox: d.thread.mailbox, subject: "Fwd: " + subject, html: `<p><br></p><p>Forwarded message<br>From: ${E(written({ name: m.from.name, email: m.from.email || d.thread.participant_ref }))}<br>Date: ${E(full(m.at))}<br>Subject: ${E(m.subject || d.thread.subject)}</p><blockquote>${E(m.body).replace(/\n/g, "<br>")}</blockquote>`, start: true,
      note: m.files.some((f) => !f.inline) ? "Files are not forwarded. Download them and attach them here." : "" });
    compose({ thread_id: d.thread.id, mailbox: d.thread.mailbox, to: written(target(d)), cc: kind === "replyall" ? others(d).map(written).join(", ") : "", subject: "Re: " + subject, quote_id: m.id, reply: true });
  }
  async function compose(seed = {}) {
    if (draft) { await flush(); shut(); }
    const boxes = (S.sum?.boxes || []).filter((b) => b.active), from = seed.mailbox || boxName();
    draft = { id: seed.id || (crypto.randomUUID ? crypto.randomUUID() : String(Date.now()) + "-draft"), thread_id: seed.thread_id || "", quote_id: seed.quote_id || "", files: seed.files || [], saved: Boolean(seed.id), dirty: false, busy: 0 };
    const el = $("#mx-write");
    el.innerHTML = `<form class="mx-w" autocomplete="off" aria-label="Write an email"><header><strong>${seed.thread_id ? "Reply" : "New email"}</strong><small id="mx-state"></small>${btn("mini", "min", "Make small", "mx-only-wide")}${btn("shut", "close", "Save and close")}</header>
      <div class="mx-fields"><label><span>From</span><select id="mx-from">${boxes.map((b) => `<option value="${E(b.name)}"${b.name === from ? " selected" : ""}>${E(b.display)} (${E(b.name)}@golidee.com)</option>`).join("")}</select></label>
      <label><span>To</span><input id="mx-to" type="text" inputmode="email" autocapitalize="none" autocorrect="off" spellcheck="false" value="${E(seed.to || "")}"><button type="button" class="mx-t" data-do="cc">Cc Bcc</button></label>
      <label class="mx-cc"${seed.cc || seed.bcc ? "" : " hidden"}><span>Cc</span><input id="mx-ccf" type="text" inputmode="email" autocapitalize="none" autocorrect="off" spellcheck="false" value="${E(seed.cc || "")}"></label>
      <label class="mx-cc"${seed.cc || seed.bcc ? "" : " hidden"}><span>Bcc</span><input id="mx-bcc" type="text" inputmode="email" autocapitalize="none" autocorrect="off" spellcheck="false" value="${E(seed.bcc || "")}"></label>
      <label><span>Subject</span><input id="mx-subject" type="text" value="${E(seed.subject || "")}"></label><div class="mx-hints" id="mx-hints" hidden></div></div>
      <div class="mx-ed" id="mx-ed" contenteditable="true" role="textbox" aria-multiline="true" aria-label="Message" data-hint="Write your email"></div>
      ${seed.note ? `<p class="mx-warn">${E(seed.note)}</p>` : ""}<div class="mx-atts" id="mx-atts"></div>
      <footer><button type="submit" class="btn btn-gold">Send</button><div class="mx-fmt">${btn("b", "bold", "Bold")}${btn("i", "italic", "Italic")}${btn("ul", "list", "List")}${btn("a", "link", "Add a link")}</div>
        <label class="mx-i" title="Attach files" aria-label="Attach files">${icon("clip")}<input id="mx-up" type="file" multiple hidden></label>${seed.thread_id && S.sum?.writer ? btn("ai", "spark", "Draft it for me") : ""}${btn("later", "clock", "Send later")}<span class="mx-gap"></span>${btn("drop", "trash", "Discard")}</footer></form>`;
    el.hidden = false; el.classList.remove("mini"); document.body.classList.toggle("mx-lock", phone());
    $("#mx-ed").innerHTML = seed.html || "";
    atts();
    const changed = () => { draft.dirty = true; state(""); clearTimeout(saveTimer); saveTimer = setTimeout(save, 1200); };
    el.oninput = (e) => { if (e.target.id === "mx-up") return; changed(); if (["mx-to", "mx-ccf", "mx-bcc"].includes(e.target.id)) hints(e.target); };
    $("#mx-up").onchange = (e) => { upload([...e.target.files]); e.target.value = ""; };
    $("#mx-ed").addEventListener("paste", (e) => {
      const files = [...(e.clipboardData?.files || [])];
      e.preventDefault();
      if (files.length) return upload(files);
      document.execCommand("insertText", false, e.clipboardData.getData("text/plain"));
    });
    const form = $("form", el);
    form.addEventListener("dragover", (e) => { e.preventDefault(); }); form.addEventListener("drop", (e) => { if (e.dataTransfer?.files.length) { e.preventDefault(); upload([...e.dataTransfer.files]); } });
    form.onsubmit = (e) => { e.preventDefault(); send(); };
    $("#mx-from").onchange = changed;
    if (seed.to && !seed.start) focusEnd(seed.reply); else $("#mx-to").focus();
  }
  function focusEnd(top) { const ed = $("#mx-ed"); ed.focus(); const r = document.createRange(); r.selectNodeContents(ed); r.collapse(Boolean(top)); const s = getSelection(); s.removeAllRanges(); s.addRange(r); }
  const state = (text, bad) => { const el = $("#mx-state"); if (el) { el.textContent = text; el.classList.toggle("bad", Boolean(bad)); } };
  const form = () => ({ id: draft.id, thread_id: draft.thread_id, quote_id: draft.quote_id, mailbox: $("#mx-from").value, to: $("#mx-to").value, cc: $("#mx-ccf").value, bcc: $("#mx-bcc").value, subject: $("#mx-subject").value, html: $("#mx-ed").innerHTML });
  function save() {
    clearTimeout(saveTimer);
    if (!draft) return saving;
    const mine = draft, body = form();
    mine.dirty = false;
    saving = saving.catch(() => {}).then(async () => { try { await call("drafts", "POST", body); mine.saved = true; if (draft === mine && !mine.dirty) state("Saved"); } catch (e) { mine.dirty = true; if (draft === mine) state("Not saved: " + e.message, true); throw e; } });
    saving.catch(() => {});
    return saving;
  }
  async function flush() { if (draft?.dirty) try { await save(); } catch {} else await saving.catch(() => {}); }
  function shut() { draft = null; clearTimeout(saveTimer); const el = $("#mx-write"); el.hidden = true; el.innerHTML = ""; document.body.classList.toggle("mx-lock", phone() && Boolean(S.open)); }
  function atts() { $("#mx-atts").innerHTML = draft.files.map((f) => `<span class="mx-att${f.error ? " bad" : ""}">${icon("clip")}<b>${E(f.name)}</b><small>${f.error ? E(f.error) : f.key ? size(f.size) : "Uploading"}</small>${f.key || f.error ? `<button type="button" data-do="unattach" data-v="${E(f.key || f.name)}" aria-label="Remove ${E(f.name)}">${icon("close")}</button>` : ""}</span>`).join(""); }
  async function upload(files) {
    const mine = draft;
    if (!mine.saved || mine.dirty) try { await save(); } catch { return; }
    for (const file of files) {
      const row = { name: file.name, size: file.size }; mine.files.push(row); mine.busy += 1; if (draft === mine) atts();
      try {
        const done = await api(`/api/mail/drafts/${mine.id}/file?name=${encodeURIComponent(file.name)}`, { method: "PUT", headers: { "content-type": file.type || "application/octet-stream" }, body: file });
        Object.assign(row, done.files[done.files.length - 1]);
      } catch (e) { row.error = e.message; }
      mine.busy -= 1; if (draft === mine) atts();
    }
  }
  let hintTimer = 0;
  function hints(input) {
    clearTimeout(hintTimer);
    const last = input.value.split(/[,;]/).pop().trim(), el = $("#mx-hints");
    if (last.length < 2) { el.hidden = true; return; }
    hintTimer = setTimeout(async () => {
      const { people } = await call("people?q=" + encodeURIComponent(last)).catch(() => ({ people: [] }));
      if (!draft || document.activeElement !== input) return;
      el.innerHTML = people.map((p) => `<button type="button" data-do="hint" data-f="${input.id}" data-v="${E(written(p))}">${face(p.name || p.email, p.email)}<span><b>${E(p.name || p.email)}</b><small>${E(p.email)}</small></span></button>`).join("");
      el.hidden = !people.length; el.style.top = input.closest("label").offsetTop + input.closest("label").offsetHeight + "px";
    }, 180);
  }
  // Send waits 8 seconds, so it can be taken back; closing Studio in between sends it at once, never loses it.
  async function send() {
    const f = form(), mine = draft, bad = (text, id) => { state(text, true); $(id)?.focus(); };
    if (mine.busy) return state("Wait for the files", true);
    if (!f.to.trim()) return bad("Add who it goes to", "#mx-to");
    if (mine.files.some((x) => x.error)) return state("Remove the file that failed", true);
    if (!words(f.html) && !mine.files.length) return bad("The email is empty", "#mx-ed");
    if (!f.subject.trim() && !mine.asked) { mine.asked = true; return bad("No subject. Press Send again to send it like this", "#mx-subject"); }
    state("Checking");
    try { await save(); } catch { return; }
    if (draft !== mine) return;
    if (pending) await pending.now();
    shut();
    const id = mine.id;
    let done = false;
    const fire = async (last) => {
      if (done) return; done = true; clearTimeout(timer); pending = null;
      if (last) { fetch(`/api/mail/drafts/${id}/send`, { method: "POST", keepalive: true, headers: { "content-type": "application/json" }, body: "{}" }); return; }
      toast("Sending", null, 30000);
      try { const r = await call(`drafts/${id}/send`, "POST"); toast("Sent to " + r.to.join(", ")); cache.clear(); if (S.open && S.open === r.thread_id) { const d = await call("thread/" + S.open); if (S.open === r.thread_id) { S.data = d; reader(); } } load({ quiet: true }); counts(); }
      catch (e) { toast("Not sent: " + e.message, { label: "Open draft", run: () => resume(id) }, 20000); counts(); }
    };
    const timer = setTimeout(() => fire(false), 8000);
    pending = { now: () => fire(false), last: () => fire(true) };
    toast("Sending in a moment", { label: "Undo", run: () => { done = true; clearTimeout(timer); pending = null; resume(id); } }, 8000);
  }
  async function resume(id) { try { const d = await call("drafts/" + id); compose({ ...d, start: !d.to }); if (d.error) state("Not sent: " + d.error, true); } catch (e) { toast(e.message); } }
  addEventListener("pagehide", () => { if (pending) pending.last(); else if (draft?.dirty) fetch("/api/mail/drafts", { method: "POST", keepalive: true, headers: { "content-type": "application/json" }, body: JSON.stringify(form()) }).catch(() => {}); });

  // ------------------------------------------------------------ small sheets ---
  function sheet(title, inner) { const el = $("#mx-sheet"); el.innerHTML = `<div class="mx-back2" data-do="sheet-close"></div><div class="mx-panel" role="dialog" aria-label="${E(title)}"><header><strong>${E(title)}</strong>${btn("sheet-close", "close", "Close")}</header>${inner}</div>`; el.hidden = false; }
  const hideSheet = () => { $("#mx-sheet").hidden = true; $("#mx-sheet").innerHTML = ""; };
  function when(title, doing) {
    const at = (days, hour) => { const d = new Date(); d.setDate(d.getDate() + days); d.setHours(hour, 0, 0, 0); return d; }, now = new Date();
    const monday = ((8 - now.getDay()) % 7) || 7;
    const picks = [["In 3 hours", new Date(Date.now() + 108e5)], ...(now.getHours() < 17 ? [["This evening", at(0, 18)]] : []), ["Tomorrow morning", at(1, 8)], ["Monday morning", at(monday, 8)], ["In a month", at(30, 8)]];
    sheet(title, `<div class="mx-menu">${picks.map(([l, d]) => `<button type="button" data-do="${doing}" data-v="${d.toISOString()}"><span>${l}</span><small>${E(full(d))}</small></button>`).join("")}</div><form class="mx-when"><input type="datetime-local" required aria-label="Choose a day and time"><button class="btn btn-gold">Set</button></form>`);
    $("#mx-sheet form").onsubmit = (e) => { e.preventDefault(); const d = new Date($("input", e.target).value); if (d > new Date()) DO[doing]({ dataset: { v: d.toISOString() } }); else toast("Choose a time still to come"); };
  }
  function addresses() {
    sheet("Addresses", `<p class="mx-note">Every address lands in this inbox, and replies leave from the address people wrote to. A new one works the moment you add it.</p>
      <div class="mx-boxes">${(S.sum?.boxes || []).map((b) => `<details data-box="${E(b.name)}"><summary><i class="mx-dot" style="--h:${hue(b.name + "@")}"></i><span><b>${E(b.name)}@golidee.com</b><small>${E(b.active ? b.purpose : "Switched off")}</small></span>${icon("chev")}</summary>${boxForm(b)}</details>`).join("")}
      <details data-box=""><summary><i class="mx-dot add">${icon("plus")}</i><span><b>Add an address</b><small>For a new employee or a new job</small></span>${icon("chev")}</summary>${boxForm(null)}</details></div>`);
    $$("#mx-sheet .mx-boxes form").forEach((f) => { f.onsubmit = async (e) => {
      e.preventDefault(); const v = Object.fromEntries(new FormData(f)), out = $("small.mx-out", f);
      try { await call("boxes", "POST", { ...v, active: v.active !== undefined, create: !f.dataset.name, name: f.dataset.name || v.name }); await counts(); addresses(); toast("Saved"); } catch (err) { out.textContent = err.message; }
    }; });
  }
  const boxForm = (b) => `<form data-name="${E(b?.name || "")}">${b ? "" : `<label>Address<div class="mx-at"><input name="name" required autocapitalize="none" autocorrect="off" spellcheck="false" placeholder="firstname"><span>@golidee.com</span></div></label>`}
    <label>Name people see<input name="display" required maxlength="80" value="${E(b?.display || "")}" placeholder="Name Surname"></label><label>What it is for<input name="purpose" maxlength="120" value="${E(b?.purpose || "")}"></label>
    <label>Signature<textarea name="signature" rows="3" placeholder="Empty: the name and golidee.com">${E(b?.signature || "")}</textarea></label>
    <label>Look<select name="look"><option value="plain"${b?.look === "brand" ? "" : " selected"}>Plain, like a normal email</option><option value="brand"${b?.look === "brand" ? " selected" : ""}>GOLIDE design with the logo</option></select></label>
    ${b?.name === "hello" ? '<input type="hidden" name="active" value="1">' : `<label class="mx-on"><input type="checkbox" name="active"${!b || b.active ? " checked" : ""}> Receives and sends mail</label>`}<small class="mx-out"></small><button class="btn btn-gold">${b ? "Save" : "Add address"}</button></form>`;

  // ------------------------------------------------------------------ clicks ---
  const verb = (el) => [...el.classList].find((c) => c.startsWith("k-"))?.slice(2);
  let sure = 0;
  const twice = (el, text) => { if (el.dataset.sure) return true; el.dataset.sure = 1; toast(text); clearTimeout(sure); sure = setTimeout(() => { delete el.dataset.sure; }, 4000); return false; };
  const DO = {
    rail: () => root.classList.toggle("rail-open"), "rail-close": () => root.classList.remove("rail-open"),
    place: (el) => { S.q = ""; $("#mx-q").value = ""; $(".mx-clear", root).hidden = true; go({ place: el.dataset.v, tab: "primary" }); }, box: (el) => go({ box: el.dataset.v }), tab: (el) => go({ tab: el.dataset.v }),
    refresh: async (el) => { el.classList?.add("spin"); await Promise.all([load({ quiet: S.rows.length > 0 }), counts()]); el.classList?.remove("spin"); }, clear: () => { $("#mx-q").value = ""; search(""); }, more: (el) => { el.disabled = true; el.textContent = "Loading"; load({ more: true }); },
    pick: (el) => { const id = el.closest(".mx-row").dataset.id; S.picked.has(id) ? S.picked.delete(id) : S.picked.add(id); el.closest(".mx-row").classList.toggle("picked"); bar(); rail(); }, unpick: () => { S.picked.clear(); bar(); rows(); rail(); }, pickall: () => { S.rows.forEach((t) => S.picked.add(t.id)); bar(); rows(); },
    many: (el) => { if (verb(el) === "delete" && !twice(el, "Press again to delete for good")) return; act([...S.picked], verb(el)); }, one: (el) => act([el.closest(".mx-row").dataset.id], verb(el)),
    star: (el) => act([el.closest(".mx-row").dataset.id], el.classList.contains("on") ? "unstar" : "star"),
    "star-this": (el) => { const on = el.classList.toggle("on"); if (S.data) S.data.thread.starred = on ? 1 : 0; act([S.open], on ? "star" : "unstar"); },
    this: (el) => { if (verb(el) === "delete" && !twice(el, "Press again to delete for good")) return; const id = S.open; if (verb(el) === "unread") close(); act([id], verb(el)); },
    empty: async (el) => { if (!twice(el, "Press again to empty it for good")) return; try { await call("empty", "POST", { place: S.place }); cache.clear(); await load(); counts(); toast("Emptied"); } catch (e) { toast(e.message); } },
    close: () => (history.state?.mx ? history.back() : close()), fold: (el) => { const c = el.closest(".mx-msg"); el.setAttribute("aria-expanded", c.classList.toggle("on")); fill(c); },
    reply: () => answer("reply"), replyall: () => answer("replyall"), forward: () => answer("forward"), resume: () => S.data?.draft && resume(S.data.draft.id), compose: () => { root.classList.remove("rail-open"); compose(); },
    snooze: () => when("Snooze until", "snooze-at"), "snooze-at": (el) => { hideSheet(); act([S.open], "snooze", { until: el.dataset.v }); },
    menu: () => { const t = S.data?.thread; if (!t) return; sheet("This conversation", `<div class="mx-menu">${t.status === "open" ? [["message", "Move to Primary"], ["update", "Move to Updates"], ["pitch", "Move to Sales pitches"]].filter(([l]) => (t.label === "opportunity" ? "message" : t.label || "message") !== l).map(([l, x]) => `<button type="button" data-do="move" data-v="${l}"><span>${x}</span></button>`).join("") : ""}
      ${t.status === "spam" ? "" : '<button type="button" data-do="menu-spam"><span>Report as spam</span></button>'}<button type="button" data-do="menu-block"><span>Block this sender</span><small>${E(t.participant_ref)}: their mail goes to Trash</small></button></div>`); },
    move: (el) => { hideSheet(); act([S.open], "label", { label: el.dataset.v }); }, "menu-spam": () => { hideSheet(); act([S.open], "spam"); }, "menu-block": () => { hideSheet(); act([S.open], "block"); },
    boxes: () => { root.classList.remove("rail-open"); addresses(); }, "sheet-close": hideSheet, toast: () => { $("#mx-toast").hidden = true; const run = toastRun; toastRun = null; run?.(); },
    shut: async () => { const mine = draft, empty = !words($("#mx-ed").innerHTML) && !mine.files.length && !$("#mx-to").value.trim() && !$("#mx-subject").value.trim(); if (empty) { shut(); if (mine.saved) call(`drafts/${mine.id}/delete`, "POST").catch(() => {}); return; } const dirty = mine.dirty; await flush(); if (mine.dirty) return; shut(); if (dirty || mine.saved) toast("Saved in Drafts"); cache.clear(); counts(); if (S.place === "drafts") load({ quiet: true }); },
    mini: () => $("#mx-write").classList.toggle("mini"), cc: (el) => { $$(".mx-cc").forEach((x) => { x.hidden = false; }); el.hidden = true; $("#mx-ccf").focus(); },
    b: () => document.execCommand("bold"), i: () => document.execCommand("italic"), ul: () => document.execCommand("insertUnorderedList"),
    a: () => { const s = getSelection(), r = s.rangeCount ? s.getRangeAt(0).cloneRange() : null, text = String(s); sheet("Add a link", `<form class="mx-when"><input type="url" inputmode="url" required placeholder="https://" aria-label="Link"><button class="btn btn-gold">Add</button></form>`); const f = $("#mx-sheet form"); $("input", f).focus();
      f.onsubmit = (e) => { e.preventDefault(); const u = $("input", f).value; hideSheet(); $("#mx-ed").focus(); if (r && $("#mx-ed").contains(r.commonAncestorContainer)) { s.removeAllRanges(); s.addRange(r); } document.execCommand("insertHTML", false, `<a href="${E(u)}">${E(text || u)}</a>&nbsp;`); }; },
    unattach: async (el) => { const v = el.dataset.v, mine = draft; mine.files = mine.files.filter((f) => (f.key || f.name) !== v); atts(); if (v.startsWith("mail/")) try { await api(`/api/mail/drafts/${mine.id}/file?key=${encodeURIComponent(v)}`, { method: "DELETE" }); } catch (e) { toast(e.message); } },
    hint: (el) => { const i = $("#" + el.dataset.f), parts = i.value.split(/[,;]/); parts.pop(); i.value = [...parts.map((p) => p.trim()).filter(Boolean), el.dataset.v].join(", ") + ", "; $("#mx-hints").hidden = true; i.focus(); i.dispatchEvent(new Event("input", { bubbles: true })); },
    drop: async (el) => { if (words($("#mx-ed").innerHTML) && !twice(el, "Press again to throw this email away")) return; const mine = draft; shut(); await saving.catch(() => {}); if (mine.saved) await call(`drafts/${mine.id}/delete`, "POST").catch(() => {}); toast("Discarded"); cache.clear(); counts(); if (S.place === "drafts") load({ quiet: true }); if (S.data?.draft?.id === mine.id) { S.data.draft = null; reader(); } },
    ai: () => { sheet("Draft it for me", `<form class="mx-ai"><label>What should it say?<textarea rows="3" placeholder="Say yes, ask for their logo and website. Leave empty for a normal answer."></textarea></label><p class="mx-note">It writes a draft into your email. Nothing is sent until you press Send.</p><button class="btn btn-gold">Write it</button></form>`); const f = $("#mx-sheet form");
      f.onsubmit = async (e) => { e.preventDefault(); const mine = draft, b = $("button", f); b.disabled = true; b.textContent = "Writing"; try { const { text } = await call(`thread/${mine.thread_id}/write`, "POST", { wish: $("textarea", f).value }); hideSheet(); if (draft !== mine) return; const ed = $("#mx-ed"), had = words(ed.innerHTML); ed.innerHTML = text.split(/\n{2,}/).map((p) => `<p>${E(p).replace(/\n/g, "<br>")}</p>`).join("") + (had ? ed.innerHTML : ""); ed.dispatchEvent(new Event("input", { bubbles: true })); focusEnd(); } catch (err) { b.disabled = false; b.textContent = "Try again"; toast(err.message); } }; },
    later: () => { if (!$("#mx-to").value.trim()) { state("Add who it goes to", true); return $("#mx-to").focus(); } if (!words($("#mx-ed").innerHTML) && !draft.files.length) return state("The email is empty", true); when("Send later", "later-at"); },
    "later-at": async (el) => { const mine = draft; hideSheet(); if (mine.busy) return state("Wait for the files", true); try { await save(); await call(`drafts/${mine.id}/schedule`, "POST", { at: el.dataset.v }); shut(); toast("Goes out " + full(el.dataset.v), { label: "Undo", run: () => resume(mine.id) }); counts(); if (S.place === "scheduled") load({ quiet: true }); } catch (e) { state(e.message, true); } },
  };
  function onClick(e) {
    const el = e.target.closest("[data-do]");
    if (el) { if (el.closest("#mx-write") && ["b", "i", "ul"].includes(el.dataset.do)) e.preventDefault(); DO[el.dataset.do]?.(el, e); return; }
    const row = e.target.closest(".mx-row");
    if (!row || moved) return;
    if (row.dataset.draft) return resume(row.dataset.draft);
    if (S.picked.size && phone()) return DO.pick(row.querySelector(".mx-pick"));
    S.cursor = S.rows.findIndex((t) => t.id === row.dataset.id); open(row.dataset.id);
  }
  document.addEventListener("mousedown", (e) => { if (e.target.closest?.(".mx-fmt")) e.preventDefault(); });   // keep the selection while formatting

  // Swipe a row on a phone: right archives, left deletes; a long press selects.
  let moved = false;
  function swipes(el) {
    let row = null, x = 0, y = 0, dx = 0, on = false, press = 0;
    el.addEventListener("touchstart", (e) => { moved = false; row = e.target.closest(".mx-row[data-id]"); if (!row || e.touches.length > 1) { row = null; return; } x = e.touches[0].clientX; y = e.touches[0].clientY; dx = 0; on = false;
      press = setTimeout(() => { if (row && !on) { moved = true; DO.pick(row.querySelector(".mx-pick")); navigator.vibrate?.(12); row = null; } }, 480); }, { passive: true });
    el.addEventListener("touchmove", (e) => { if (!row) return; dx = e.touches[0].clientX - x; const dy = e.touches[0].clientY - y; if (Math.abs(dx) > 8 || Math.abs(dy) > 8) clearTimeout(press);
      if (!on) { if (Math.abs(dy) > 10 && Math.abs(dy) >= Math.abs(dx)) { row = null; return; } if (Math.abs(dx) < 14) return; on = moved = true; row.classList.add("swipe"); }
      row.style.setProperty("--x", dx + "px"); row.dataset.to = S.place === "trash" || S.place === "spam" ? "inbox" : dx > 0 ? "archive" : "trash"; row.classList.toggle("ready", Math.abs(dx) > 90); }, { passive: true });
    const end = () => { clearTimeout(press); if (!row) { setTimeout(() => { moved = false; }, 50); return; } const r = row, to = r.dataset.to; row = null; if (!on) return; setTimeout(() => { moved = false; }, 50);
      if (Math.abs(dx) > 90) { r.style.setProperty("--x", dx > 0 ? "105%" : "-105%"); setTimeout(() => act([r.dataset.id], to === "inbox" && S.place === "spam" ? "notspam" : to), 160); } else { r.classList.remove("swipe", "ready"); r.style.removeProperty("--x"); } };
    el.addEventListener("touchend", end); el.addEventListener("touchcancel", () => { dx = 0; end(); });
  }

  document.addEventListener("keydown", (e) => {
    if (!root || !$("#inbox").classList.contains("active")) return;
    const typing = e.target.closest?.("input,textarea,select,[contenteditable=true]");
    if (e.key === "Escape") { if (!$("#mx-sheet").hidden) hideSheet(); else if (draft) DO.shut(); else if (typing) e.target.blur(); else if (S.picked.size) DO.unpick(); else if (S.open) DO.close(); return; }
    if (draft && (e.ctrlKey || e.metaKey) && e.key === "Enter") { e.preventDefault(); send(); return; }
    if (typing || e.ctrlKey || e.metaKey || e.altKey || !$("#mx-sheet").hidden) return;
    const row = e.target.closest?.(".mx-row");
    if (e.key === "Enter" && row && !e.target.closest("button")) { row.click(); return; }
    const step = (n) => { if (!S.rows.length) return; S.cursor = Math.max(0, Math.min(S.rows.length - 1, S.cursor + n)); const id = S.rows[S.cursor]?.id; if (S.open && id !== S.open) { history.replaceState({ mx: id }, "", "#inbox/t/" + id); open(id, false); } $$(".mx-row", root).forEach((r, i) => r.classList.toggle("cursor", i === S.cursor)); $$(".mx-row", root)[S.cursor]?.scrollIntoView({ block: "nearest" }); };
    const id = S.open || S.rows[S.cursor]?.id, keys = { c: () => compose(), "/": () => $("#mx-q").focus(), j: () => step(1), k: () => step(-1), o: () => id && open(id), e: () => id && act([id], "archive"), "#": () => id && act([id], "trash"), "!": () => id && act([id], "spam"),
      r: () => answer("reply"), a: () => answer("replyall"), f: () => answer("forward"), u: () => { if (id) { if (S.open) close(); act([id], "unread"); } }, s: () => { const t = S.rows.find((x) => x.id === id); if (t) act([id], t.starred ? "unstar" : "star"); }, x: () => { const r = $$(".mx-row", root)[S.cursor]; if (r) DO.pick(r.querySelector(".mx-pick")); } };
    if (keys[e.key]) { e.preventDefault(); keys[e.key](); }
  });
  addEventListener("popstate", () => { if (!root) return; const m = /^#inbox\/t\/([\w-]+)$/.exec(location.hash); if (m) { if (m[1] !== S.open) open(m[1], false); } else if (S.open) close(true); });
  addEventListener("resize", () => { if (root) document.body.classList.toggle("mx-lock", phone() && (Boolean(S.open) || Boolean(draft))); });

  window.GolideMail = {
    show() {
      if (!S.started) { S.started = true; build(); rail(); }
      const m = /^#inbox\/t\/([\w-]+)$/.exec(location.hash);
      load({ quiet: S.rows.length > 0 }); counts();
      if (m && m[1] !== S.open) open(m[1], false);
    },
    hide() { root?.classList.remove("rail-open"); document.body.classList.remove("mx-lock"); },
  };
  setInterval(() => { if (root && !document.hidden && $("#inbox").classList.contains("active") && !S.picked.size && !moved) { load({ quiet: true }); counts(); } }, 30000);
  document.addEventListener("visibilitychange", () => { if (root && !document.hidden && $("#inbox").classList.contains("active")) { if (!S.picked.size) load({ quiet: true }); counts(); } });
})();
