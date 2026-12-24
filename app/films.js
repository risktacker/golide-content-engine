// Client films (owner 2026-12-24). Loaded before app.js; uses its api(). A card is the film itself: tap it and it plays in place.
(function () {
  const $ = (s, r = document) => r.querySelector(s), $$ = (s, r = document) => [...r.querySelectorAll(s)];
  const E = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#039;" }[c]));
  const PATHS = { play: "M8 5.5v13l11-6.500z", check: "M5 12.5l4.5 4.500L19 7.5", pen: "M4.5 19.500l1-4L16 5l3 3L8.5 18.500zM14 7l3 3", link: "M9.5 14.500l5-5M11 7l1.5-1.500a3.9 3.9 0 0 1 5.5 5.500L16.5 12.500M13 17l-1.5 1.500A3.9 3.9 0 0 1 6 13l1.5-1.5", open: "M13.5 5H19v5.500M19 5l-8 8M10 6H5v13h13v-5", mail: "M4 6h16v12H4zM4 7l8 6 8-6", plus: "M12 5v14M5 12h14" };
  const icon = (n) => `<svg viewBox="0 0 24 24" aria-hidden="true"><path d="${PATHS[n]}"/></svg>`;
  const STAGE = { watch: "To watch", good: "Good to send", sent: "Sent", replied: "Replied", paid: "Paid" };
  const TABS = [["all", "All"], ["watch", "To watch"], ["good", "Good to send"], ["sent", "Sent"], ["replied", "Replied"], ["paid", "Paid"]];
  let films = [], tab = "all", timer = 0, shown = false, openAt = "";
  const day = (iso) => new Date(iso).toLocaleDateString("en-GB", { day: "numeric", month: "short" });
  const host = (u) => String(u || "").replace(/^https?:\/\/(www\.)?/, "");
  const media = (f, kind) => `${f.page}.${kind}?v=${f.version}`;
  const inTab = (f, t) => t === "all" || (f.stage === t && f.status !== "making");

  function build() {
    $("#fx").innerHTML = `
      <form class="fx-new" id="fx-new" novalidate>
        <label class="fx-site"><span>Company website</span><input name="site" inputmode="url" autocapitalize="none" autocomplete="off" spellcheck="false" placeholder="posy.garden" maxlength="400"></label>
        <button class="btn btn-gold" type="submit">Make the film</button>
        <details><summary>Add more</summary><div class="fx-more">
          <label><span>Company name</span><input name="product" maxlength="60" placeholder="Read from the website if empty"></label>
          <label><span>Contact</span><input name="contact" maxlength="200" autocapitalize="none" placeholder="Found on the website if empty"></label>
          <label class="wide"><span>What to show</span><textarea name="note" rows="3" maxlength="1500" placeholder="Left empty, the film shows the one thing the product does best"></textarea></label>
        </div></details>
        <p class="fx-say" id="fx-say" role="status"></p>
      </form>
      <div class="fx-tabs" id="fx-tabs" role="group" aria-label="Show"></div>
      <div class="fx-grid" id="fx-grid"><div class="fx-card fx-wait"></div><div class="fx-card fx-wait"></div><div class="fx-card fx-wait"></div></div>`;
    $("#fx-new").onsubmit = make;
    $("#fx").onclick = press;
  }

  function tabs() {
    $("#fx-tabs").innerHTML = TABS.map(([k, l]) => { const n = films.filter((f) => inTab(f, k)).length;
      return k !== "all" && !n && k !== tab ? "" : `<button type="button" data-tab="${k}" aria-pressed="${k === tab}">${l} <b>${n}</b></button>`; }).join("");
  }

  function card(f) {
    const ready = f.ready_at, making = f.status === "making", failed = f.status === "failed";
    const face = ready ? `<button type="button" class="fx-poster" data-play aria-label="Play ${E(f.product)}"><img src="${media(f, "jpg")}" alt="" loading="lazy" width="640" height="360"><i>${icon("play")}</i></button>`
      : `<div class="fx-poster fx-none">${failed ? "" : '<span class="fx-pulse"></span>'}</div>`;
    const flag = making ? '<span class="fx-flag busy">Being made</span>' : failed ? '<span class="fx-flag bad">Stopped</span>'
      : f.stage === "watch" ? "" : `<span class="fx-flag ${f.stage}">${STAGE[f.stage]}${f.stage === "sent" && f.sent_at ? " " + day(f.sent_at) : ""}</span>`;
    return `<article class="fx-card" data-name="${E(f.name)}" data-at="${f.version}-${f.status}-${f.stage}">
      ${face}
      <div class="fx-body">
        <div class="fx-title"><h3>${E(f.product)}</h3>${flag}</div>
        <p>${E(f.about || (making ? "Ready in about 15 minutes" : host(f.site)))}</p>
        ${failed ? `<div class="fx-row"><button type="button" class="btn btn-quiet" data-again>Try again</button></div>` : ""}
        ${ready ? `<div class="fx-row">
          ${f.stage === "replied" && f.thread_id ? `<a class="btn btn-gold" href="#inbox/t/${E(f.thread_id)}" data-reply>${icon("mail")} Read the answer</a>`
            : `<button type="button" class="btn ${f.stage === "watch" ? "btn-quiet" : "fx-yes"}" data-good aria-pressed="${f.stage !== "watch"}" ${["watch", "good"].includes(f.stage) ? "" : "disabled"}>${icon("check")} Good to send</button>`}
          <button type="button" class="btn btn-quiet" data-change ${making ? "disabled" : ""}>${icon("pen")} Change it</button></div>` : ""}
        <form class="fx-change" hidden><textarea rows="3" maxlength="1500" aria-label="What should change" placeholder="Say it in your own words: the ending is too fast, show the phone first"></textarea>
          <div class="fx-row"><button class="btn btn-gold" type="submit">Make the change</button><button class="btn btn-quiet" type="button" data-cancel>Cancel</button></div></form>
        <details ${openAt === f.name ? "open" : ""}><summary>Details</summary><dl>
          ${f.kind ? `<dt>Tag</dt><dd>${E(f.kind[0].toUpperCase() + f.kind.slice(1))}</dd>` : ""}
          <dt>Website</dt><dd><a href="${E(f.site)}" target="_blank" rel="noopener noreferrer">${E(host(f.site))}</a></dd>
          <dt>Contact</dt><dd><input data-contact value="${E(f.contact)}" maxlength="200" aria-label="Contact of ${E(f.product)}" placeholder="None yet"></dd>
          <dt>Stage</dt><dd><select data-stage aria-label="Stage of ${E(f.product)}">${Object.entries(STAGE).map(([k, l]) => `<option value="${k}"${k === f.stage ? " selected" : ""}>${l}</option>`).join("")}</select></dd>
          ${f.change ? `<dt>Last change</dt><dd>${E(f.change)}</dd>` : ""}</dl>
          ${ready ? `<div class="fx-row"><a class="btn btn-quiet" href="${E(f.page)}" target="_blank" rel="noopener">${icon("open")} Open its page</a><button type="button" class="btn btn-quiet" data-copy>${icon("link")} Copy link</button></div>` : ""}
        </details>
        <p class="fx-say" role="status"></p>
      </div></article>`;
  }

  // Only the cards that changed are drawn again, so a film that is playing or a box he is typing in is never lost.
  function draw() {
    tabs();
    const grid = $("#fx-grid"), rows = films.filter((f) => inTab(f, tab)), old = new Map($$(".fx-card[data-name]", grid).map((c) => [c.dataset.name, c]));
    const cards = rows.map((f) => {
      const was = old.get(f.name);
      if (was && (was.dataset.at === `${f.version}-${f.status}-${f.stage}` || was.contains(document.activeElement))) return was;
      const t = document.createElement("template"); t.innerHTML = card(f); return t.content.firstElementChild;
    });
    if (!cards.length) { grid.innerHTML = `<p class="fx-empty">${tab === "all" ? "No films yet. Paste a company's website above." : "Nothing here."}</p>`; return; }
    if (grid.children.length === cards.length && cards.every((c, i) => c === grid.children[i])) return;
    grid.replaceChildren(...cards);
    $$("details", grid).forEach((d) => { d.ontoggle = () => { if (d.open) openAt = d.closest(".fx-card").dataset.name; else if (openAt === d.closest(".fx-card").dataset.name) openAt = ""; }; });
    $$(".fx-change", grid).forEach((f) => { f.onsubmit = change; });
    $$("[data-contact]", grid).forEach((i) => { i.onchange = () => save(i, { contact: i.value }); });
    $$("[data-stage]", grid).forEach((i) => { i.onchange = () => save(i, { stage: i.value }); });
  }

  async function load() {
    clearTimeout(timer);
    try { films = (await api("/api/films")).films; draw(); }
    catch (e) { if (!films.length) $("#fx-grid").innerHTML = `<p class="fx-empty">The films could not be loaded: ${E(e.message)}</p>`; }
    if (shown) timer = setTimeout(() => (document.hidden ? (timer = setTimeout(load, 60000)) : load()), films.some((f) => f.status === "making") ? 30000 : 180000);
  }

  const of = (el) => films.find((f) => f.name === el.closest(".fx-card").dataset.name);
  const say = (el, text, bad) => { const p = $(".fx-say", el.closest(".fx-card") || $("#fx-new")); p.textContent = text; p.classList.toggle("bad", Boolean(bad)); };
  async function save(el, body, words = "Saved") {
    const f = of(el), box = el.closest(".fx-card");
    el.disabled = true;
    try { await api("/api/films/" + f.name, { method: "POST", body: JSON.stringify(body) }); el.disabled = false; say(el, words); setTimeout(() => { if (box.isConnected) $(".fx-say", box).textContent = ""; }, 2500); el.blur?.(); await load(); return true; }
    catch (e) { el.disabled = false; say(el, e.message, true); return false; }
  }

  async function make(event) {
    event.preventDefault();
    const form = event.currentTarget, b = $("button[type=submit]", form);
    b.disabled = true; say(form, "Starting");
    try {
      await api("/api/films", { method: "POST", body: JSON.stringify(Object.fromEntries(new FormData(form))) });
      form.reset(); $("details", form).open = false; tab = "all"; say(form, "Started. It is ready in about 15 minutes."); await load();
    } catch (e) { say(form, e.message, true); }
    b.disabled = false;
  }
  async function change(event) {
    event.preventDefault();
    const box = $("textarea", event.currentTarget);
    if (await save(box, { change: box.value }, "Started")) box.closest("form").hidden = true;
  }

  function press(event) {
    const t = event.target.closest("[data-tab],[data-play],[data-good],[data-change],[data-cancel],[data-copy],[data-again],[data-reply]");
    if (!t) return;
    const d = t.dataset;
    if ("tab" in d) { tab = d.tab; draw(); }
    else if ("play" in d) {
      const f = of(t), v = document.createElement("video");
      Object.assign(v, { src: media(f, "mp4"), poster: media(f, "jpg"), controls: true, playsInline: true, className: "fx-poster" });
      $$("#fx-grid video").forEach((x) => x.pause());
      t.replaceWith(v); v.focus(); v.play().catch(() => {});
    }
    else if ("good" in d) save(t, { stage: of(t).stage === "good" ? "watch" : "good" }, "");
    else if ("change" in d) { const form = $(".fx-change", t.closest(".fx-card")); form.hidden = !form.hidden; if (!form.hidden) $("textarea", form).focus(); }
    else if ("cancel" in d) t.closest("form").hidden = true;
    else if ("again" in d) save(t, { change: of(t).change }, "Started");
    else if ("reply" in d) { event.preventDefault(); history.pushState({}, "", t.getAttribute("href")); document.querySelector('.nav[data-view="inbox"]').click(); }
    else if ("copy" in d) navigator.clipboard.writeText(of(t).page).then(() => say(t, "Link copied"), () => say(t, of(t).page));
  }

  window.GolideFilms = {
    show() { if (!$("#fx-new")) build(); shown = true; load(); },
    hide() { shown = false; clearTimeout(timer); $$("#fx-grid video").forEach((v) => v.pause()); },
  };
})();
