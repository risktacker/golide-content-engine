// When a GoClip customer gets an email (owner 2026-12-27: "use what professionals use"): from what they used, not from a calendar alone.
// golidee.com asks every 10 minutes (main.js GoclipMail), puts them in its own outbox with an unsubscribe link and writes them
// (golide worker/goclip-mail.ts holds the words). Here is only who, which one and when.
//   welcome  the first visit, once            start  2 days later and nothing made yet, once
//   low      20% or less left, once a month   out    nothing left, once a month
//   week     7 days after the first clips and still free, once
// The free start is given once (SWITCHES.spots), so its "low" and "out" come once too, and who got no spot gets no welcome.
// Two reminders never come within 3 days (welcome and out excepted), none at night, none for Pro. Buying ends the free ones by itself.
import { PLANS, balance, ensureSaasSchema, readSwitches, spotsLeft } from "./goclip-saas.js";

const DAY = 86400e3, SINCE = "2026-12-27T17:00:00.000Z", MOST = 60;       // who came before the emails existed gets no late welcome
let ready = false;
async function ensure(db) {
  await ensureSaasSchema(db);
  if (!ready) await db.prepare("CREATE TABLE IF NOT EXISTS goclip_mails (id TEXT PRIMARY KEY, owner_id TEXT NOT NULL, template TEXT NOT NULL, at TEXT NOT NULL)").run();
  ready = true;
}

export async function dueMails(env, at = Date.now()) {
  await ensure(env.DB);
  const s = await readSwitches(env, at);
  if (s.mode === "off") return [];
  const iso = (ms) => new Date(ms).toISOString(), day = new Date(at), month = iso(at).slice(0, 7), monthStart = month + "-01T00:00:00.000Z";
  const hour = day.getUTCHours(), awake = hour >= 6 && hour < 18;       // 8:00 to 20:00 in Lusaka
  const made = "FROM goclip_spends s WHERE s.owner_id=u.id AND s.kind='minutes' AND s.refunded=0";
  const people = (await env.DB.prepare(`SELECT u.*, (SELECT MIN(created_at) ${made}) first_made, EXISTS (SELECT 1 FROM goclip_grants g WHERE g.id='promo:'||u.id) promo,
      (SELECT COALESCE(SUM(amount),0) ${made} AND s.created_at>=?) used
    FROM goclip_users u WHERE u.blocked=0 AND u.welcomed<>'' AND (u.seen_at>=? OR EXISTS (SELECT 1 ${made} AND s.created_at>=?))`)
    .bind(monthStart, iso(at - 62 * DAY), iso(at - 62 * DAY)).all()).results || [];
  const out = [], full = await spotsLeft(env, s) < 1;       // every free spot taken: who has not started yet is not told about free minutes
  // GoClip has just opened: everybody who was invited hears it (the waiting list is golidee.com's own, it asks opened())
  if (s.opened && at - Date.parse(s.opened) < 2 * DAY) for (const email of s.invites.split("\n").filter(Boolean)) {
    const u = people.find((p) => p.email === email), id = `${u?.id || email}:live:once`;
    if (out.length < MOST && !await env.DB.prepare("SELECT 1 yes FROM goclip_mails WHERE id=?").bind(id).first()) out.push({id, email, template:"goclip-live", data:{name:u?.name || "", plan:PLANS[u?.plan] ? u.plan : "free", month:PLANS[u?.plan || "free"].minutes}});
  }
  for (const u of people) {
    if (out.length >= MOST) break;
    if (out.some((m) => m.email === u.email)) continue;
    const sent = (await env.DB.prepare("SELECT id, template, at FROM goclip_mails WHERE owner_id=?").bind(u.id).all()).results || [], had = new Set(sent.map((m) => m.id));
    const plan = PLANS[u.plan] ? u.plan : "free", per = PLANS[plan].minutes, age = at - Date.parse(u.welcomed), since = (v) => at - Date.parse(v);
    const mail = (template, period, more = {}) => { const id = `${u.id}:${template}:${period}`; return had.has(id) ? null : {id, email:u.email, template:"goclip-" + template, data:{name:u.name, plan, month:per, ...more}}; };
    const free = plan === "free", period = free ? "once" : month, began = free ? u.first_made : u.used > 0;
    let one = u.welcomed >= SINCE && age < 2 * DAY && (!free || (u.promo && !full)) ? mail("welcome", "once") : null;
    if (!one && plan !== "pro") {
      const {minutes:left} = await balance(env, u.id), used = free ? per - left : u.used;
      // a video still being cut may give its minutes back: nobody is told they ran out before it is certain
      const busy = await env.DB.prepare("SELECT 1 yes FROM goclip_tasks WHERE owner_id=? AND kind='cut' AND status IN ('queued','running') LIMIT 1").bind(u.id).first();
      const quiet = !sent.some((m) => since(m.at) < (["welcome", "out"].includes(m.template) ? 1 : 3) * DAY);
      if (began && !busy && left <= 0) one = mail("out", period, {left:0, used});
      if (!one && awake && quiet) {
        if (began && !busy && left > 0 && left <= per * 0.2) one = mail("low", period, {left, used});
        else if (!u.first_made && u.welcomed >= SINCE && age >= 2 * DAY && age < 12 * DAY && left > 0 && !(free && full)) one = mail("start", "once", {left});
        else if (free && u.first_made && since(u.first_made) >= 7 * DAY && since(u.first_made) < 25 * DAY) one = mail("week", "once");
      }
    }
    if (one) out.push(one);
  }
  return out;
}

/** When GoClip opened to everyone; empty before. */
export async function openedAt(env, at = Date.now()) { await ensure(env.DB); return (await readSwitches(env, at)).opened; }

/** golidee.com has them in its outbox: they are never offered again. */
export async function mailsTaken(env, ids, at = Date.now()) {
  await ensure(env.DB);
  for (const id of (ids || []).map(String).slice(0, MOST)) {
    const [owner, template] = id.split(":");
    await env.DB.prepare("INSERT OR IGNORE INTO goclip_mails (id,owner_id,template,at) VALUES (?,?,?,?)").bind(id, owner, template, new Date(at).toISOString()).run();
  }
  return (ids || []).length;
}
