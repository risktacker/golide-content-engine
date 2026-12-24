// Client films (owner 2026-12-24): a voiceless 20-second film of a company's own product, made for that company, not for social
// media. Studio lists every film on golidee.com/films, starts a new one from a website, takes his "change this", and follows
// each company: to watch, good to send, sent, replied, paid. Nothing here ever writes to a company.
//
// The films themselves are in golide-paid under films/ (<name>.mp4, .jpg, .json, put there by film-to-site.yml); that bucket
// is the truth about what exists. What he decides about them is the table client_films.

const REPO = "risktacker/golide-content-engine";
const clean = (v, most = 300) => String(v ?? "").trim().slice(0, most);
const json = (data, status = 200) => new Response(JSON.stringify(data), { status, headers: { "content-type": "application/json; charset=utf-8", "cache-control": "no-store" } });
export const STAGES = ["watch", "good", "sent", "replied", "paid"];

export async function ensureFilms(db) {
  await db.prepare(`CREATE TABLE IF NOT EXISTS client_films (name TEXT PRIMARY KEY, product TEXT NOT NULL DEFAULT '', site TEXT NOT NULL DEFAULT '',
    about TEXT NOT NULL DEFAULT '', kind TEXT NOT NULL DEFAULT '', contact TEXT NOT NULL DEFAULT '', note TEXT NOT NULL DEFAULT '', week TEXT NOT NULL DEFAULT '',
    stage TEXT NOT NULL DEFAULT 'watch', change TEXT NOT NULL DEFAULT '', asked_at TEXT NOT NULL DEFAULT '', ready_at TEXT NOT NULL DEFAULT '',
    sent_at TEXT NOT NULL DEFAULT '', thread_id TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL)`).run();
}

export const slug = (v) => clean(v, 80).normalize("NFKD").toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-+|-+$/g, "").slice(0, 40);

/** A website as he pastes it, or an error he can act on. */
export function website(value) {
  let v = clean(value, 400);
  if (v && !/^[a-z]+:\/\//i.test(v)) v = "https://" + v;
  let u;
  try { u = new URL(v); } catch { throw new Error("Paste the company's website, such as posy.garden"); }
  if (!/^https?:$/.test(u.protocol) || !/\.[a-z]{2,}$/i.test(u.hostname)) throw new Error("Paste the company's website, such as posy.garden");
  return "https://" + u.hostname + (u.pathname === "/" ? "" : u.pathname.replace(/\/$/, ""));
}

const github = (env, path, init = {}) => fetch(`https://api.github.com/repos/${REPO}/actions/${path}`, { ...init, headers: {
  "Authorization": `Bearer ${env.GITHUB_DISPATCH_TOKEN}`, "Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "golide-studio" } });

async function start(env, inputs) {
  if (!env.GITHUB_DISPATCH_TOKEN) throw new Error("GITHUB_DISPATCH_TOKEN is not set in Studio");
  const res = await github(env, "workflows/product-film.yml/dispatches", { method: "POST", body: JSON.stringify({ ref: "main", inputs }) });
  if (!res.ok) throw new Error(`GitHub refused to start the film (${res.status}). Try again in a minute.`);
}

/** What is in the bucket, written into the table: a film made by the weekly line appears here by itself. */
async function sync(env, now) {
  const db = env.DB, known = new Map((await db.prepare("SELECT name, ready_at FROM client_films").all()).results.map((r) => [r.name, r.ready_at]));
  let cursor;
  do {
    const page = await env.PAID.list({ prefix: "films/", cursor });
    await Promise.all(page.objects.map(async (o) => {
      const name = o.key.match(/^films\/([a-z0-9-]{1,60})\.json$/)?.[1];
      if (!name) return;
      const at = new Date(o.uploaded).toISOString();
      if (known.get(name) === at) return;
      const f = await (await env.PAID.get(o.key))?.json().catch(() => null) || {};
      await db.prepare(`INSERT INTO client_films (name,product,site,about,kind,week,ready_at,created_at) VALUES (?,?,?,?,?,?,?,?)
        ON CONFLICT(name) DO UPDATE SET product=CASE WHEN product='' THEN excluded.product ELSE product END, site=CASE WHEN site='' THEN excluded.site ELSE site END,
          about=CASE WHEN excluded.about='' THEN about ELSE excluded.about END, kind=CASE WHEN excluded.kind='' THEN kind ELSE excluded.kind END,
          week=CASE WHEN week='' THEN excluded.week ELSE week END,
          contact=CASE WHEN contact='' THEN ? ELSE contact END,
          stage=CASE WHEN stage='good' AND ready_at<>'' THEN 'watch' ELSE stage END, ready_at=excluded.ready_at`)
        .bind(name, clean(f.product) || name, clean(f.site), clean(f.about), clean(f.kind), clean(f.week), at, now, clean(f.contact)).run();
    }));
    cursor = page.truncated ? page.cursor : null;
  } while (cursor);
}

/** An answer in the Inbox from the company's own domain after we wrote: the film is marked replied and links to it. */
async function answers(db) {
  const sent = (await db.prepare("SELECT name, site, contact, sent_at FROM client_films WHERE stage='sent' AND sent_at<>''").all()).results;
  for (const f of sent) {
    const host = f.site.replace(/^https?:\/\/(www\.)?/, "").split("/")[0].toLowerCase();
    const mail = clean(f.contact).toLowerCase().match(/[^\s,<>]+@[^\s,<>]+/)?.[0] || "";
    const hit = await db.prepare(`SELECT thread_id FROM inbox_messages WHERE direction='in' AND created_at>? AND (lower(from_email)=? OR lower(from_email) LIKE ?) ORDER BY created_at LIMIT 1`)
      .bind(f.sent_at, mail || "-", "%@" + host).first().catch(() => null);
    if (hit) await db.prepare("UPDATE client_films SET stage='replied', thread_id=? WHERE name=?").bind(hit.thread_id, f.name).run();
  }
}

/** The runs on GitHub, asked only while a film is being made: a film that stopped says so instead of "making" for ever. */
async function runs(env) {
  if (!env.GITHUB_DISPATCH_TOKEN) return [];
  const res = await github(env, "workflows/product-film.yml/runs?per_page=40").catch(() => null);
  return res?.ok ? (await res.json()).workflow_runs || [] : [];
}

export function status(row, seen, now = Date.now()) {
  if (!row.asked_at || row.ready_at > row.asked_at) return row.ready_at ? "ready" : "none";
  const run = seen.find((r) => r.display_title === `Product film ${row.name}` && Date.parse(r.created_at) >= Date.parse(row.asked_at) - 90e3);
  if (run?.status === "completed") return "failed";      // finished, and no new film in the bucket
  if (!run && now - Date.parse(row.asked_at) > 10 * 60e3) return "failed";
  return "making";
}

async function list(env) {
  const now = new Date().toISOString();
  await sync(env, now);
  await answers(env.DB);
  const rows = (await env.DB.prepare("SELECT * FROM client_films ORDER BY CASE WHEN asked_at>ready_at THEN asked_at ELSE ready_at END DESC, name").all()).results;
  const seen = rows.some((r) => r.asked_at && r.ready_at <= r.asked_at) ? await runs(env) : [];
  return rows.map((r) => ({ ...r, status: status(r, seen), page: `https://golidee.com/films/${r.name}`, version: Date.parse(r.ready_at) || 0 }));
}

export async function handleFilms(request, env, url) {
  await ensureFilms(env.DB);
  const db = env.DB, now = new Date().toISOString();
  const path = url.pathname.replace(/^\/api\/films\/?/, "");
  try {
    if (!path && request.method === "GET") return json({ films: await list(env) });
    if (request.method !== "POST") return json({ error: "not found" }, 404);
    const body = await request.json().catch(() => ({}));

    if (!path) {
      const site = website(body.site), product = clean(body.product, 60);
      const name = slug(product || new URL(site).hostname.replace(/^www\./, "").replace(/\.[^.]+$/, ""));
      if (!name) throw new Error("Write the company's name");
      if (await db.prepare("SELECT 1 FROM client_films WHERE name=?").bind(name).first()) throw new Error("This company already has a film. Use Change it on its card.");
      const brief = { product: product || name, site, note: clean(body.note, 1500), contact: clean(body.contact, 200) };
      await start(env, { film: name, brief: JSON.stringify(brief) });
      await db.prepare("INSERT INTO client_films (name,product,site,contact,note,asked_at,created_at) VALUES (?,?,?,?,?,?,?)")
        .bind(name, brief.product, site, brief.contact, brief.note, now, now).run();
      return json({ name }, 201);
    }

    const row = await db.prepare("SELECT * FROM client_films WHERE name=?").bind(path).first();
    if (!row) return json({ error: "This film is not in the list" }, 404);
    if ("change" in body) {
      const change = clean(body.change, 1500);
      if (!change && row.ready_at) throw new Error("Write what should change");
      if (row.asked_at > row.ready_at && Date.parse(row.asked_at) > Date.now() - 10 * 60e3) throw new Error("This film is already being made");
      await start(env, { film: row.name, brief: JSON.stringify({ product: row.product, site: row.site, note: row.note, contact: row.contact }), ...(change ? { change } : {}) });
      await db.prepare("UPDATE client_films SET change=?, asked_at=?, stage=CASE WHEN stage='good' THEN 'watch' ELSE stage END WHERE name=?").bind(change, now, row.name).run();
    }
    if ("stage" in body) {
      if (!STAGES.includes(body.stage)) throw new Error("Unknown stage");
      await db.prepare("UPDATE client_films SET stage=?, sent_at=CASE WHEN ?='sent' THEN ? WHEN ? IN ('watch','good') THEN '' ELSE sent_at END WHERE name=?")
        .bind(body.stage, body.stage, now, body.stage, row.name).run();
    }
    if ("contact" in body) await db.prepare("UPDATE client_films SET contact=? WHERE name=?").bind(clean(body.contact, 200), row.name).run();
    return json({ ok: true });
  } catch (e) { return json({ error: String(e?.message || e) }, 400); }
}
