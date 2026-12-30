// GoClip as a service (owner 2026-12-23: "the whole code and the whole configuration should be done now; money and keys
// will just be switches"). What is here: customers and their credits, the job queue the runner takes work from, the
// switches, and the owner's cockpit. The clipping itself is goclip.js, the same code the owner uses, run for one customer.
//
// Two rules that shaped it (read 2026-12-23):
//   - Anthropic: a customer's edit never uses the owner's Claude plan. It runs on our API key through the Agent SDK.
//   - GitHub: Actions is not for other people's jobs. A customer's job goes to our own container (runner/), never GitHub.
// The owner's own clips (owner_id = '') keep their plan and GitHub exactly as before.

import { once } from "./schema-once.js";
import { readPictures, picturePath } from "./goclip-plus.js";
import {linkedSeconds, uploadedSeconds} from "./video-length.js";
import {sharedFile, sharedInfo} from "./shared-file.js";
import {TAKES, byPart, siteInfo, siteOf} from "./other-sites.js";
import {SOCIALS, customerAccounts, disconnectCustomer, ensureCustomerSocial, postRefused, startCustomerOauth} from "./goclip-social.js";
import {socialOAuthConfigured} from "./social-oauth.js";

const text = (v) => String(v ?? "").trim();
const now = () => new Date().toISOString();
const DAY = 86400e3;
const json = (data, status = 200) => new Response(JSON.stringify(data), {status, headers:{"content-type":"application/json; charset=utf-8", "cache-control":"no-store"}});
const fail = (message, status = 400) => json({error:message}, status);

// What a plan gives each month (owner 2026-12-23: "we can't be doing 5 edits... this is users"). Like OpusClip, the minutes of
// video that go IN are counted; the clips that come out are not, and every one of them is edited. The prices are on
// golidee.com (app/offers.ts, ids goclip-*); keep the two lists equal.
// longest = minutes clipped from ONE video (a longer one is welcome: the person picks which part, owner 2026-12-25), gb = its size (owner 2026-12-24: "the length that can't cause lagging or storage issues and
// makes the process fast"): cutting takes about as long as the video is, so these are also the longest wait for the cut.
// Free is a promotion, not a plan that goes on (owner 2026-12-28: "only few slots for 3 dollars... nothing for free continuously"):
// SWITCHES.spots people get these minutes ONCE. 30 minutes at 3.2 cents is about $1 a person, about $60 for 60 (owner 2026-12-29, before: 90 minutes, 20 people).
export const PLANS = {
  free:    {name:"Free", price:0, minutes:30, active:1, longest:20, gb:1, links:2, social:false},
  starter: {name:"Starter", price:15, minutes:150, active:2, longest:60, gb:2, links:15, social:true},
  pro:     {name:"Pro", price:49, minutes:300, active:5, longest:90, gb:2, links:30, social:true},
};
export const PACKS = {"goclip-minutes-100":{name:"100 more minutes", price:10, minutes:100}};
const planIn = (offer) => PLANS[text(offer).replace(/^goclip-/, "")];
export const NEW_LOOKS = 5;  // how often the look of one clip can be changed; each takes 1 minute, about what it costs us
// Our machine on Cloudflare: 4 CPUs, 12 GB and 20 GB of disk, per second (their price list, 2026-12-23)
const MACHINE_USD = 4 * 0.000020 + 12 * 0.0000025 + 20 * 0.00000007;
const SOURCE_MAX = 180;      // minutes a whole video may have, whatever part of it is clipped
const STREAM_MAX = 720;     // a stream taken by the part (Pro): only the part is fetched, so its whole length costs nothing (owner 2026-12-28)
const ROLL_DAYS = 62;        // unused credits of a paid month stay one more month
const LEASE = {cut:4 * 3600e3, auto:3600e3, edit:3 * 3600e3, fix:3 * 3600e3, brand:3600e3};
const PART_MB = 90;          // goclip.js PART_LIMIT
const tooBig = (plan) => `The video is over ${PLANS[plan].gb} GB. Export a smaller one (720p is enough).`;
/** Why a video of this length may not start on this plan ("" when it may). */
export function tooLong(plan, seconds) {
  const p = PLANS[plan] || PLANS.free, minutes = Math.ceil(Number(seconds) / 60 - 0.05);      // 3 seconds over is not over
  if (!(minutes > p.longest)) return "";
  return `That is ${minutes} minutes. ${p.name} clips up to ${p.longest} minutes of one video at a time. Pick a part of it.`;
}
/** Which seconds of a video to clip: the part the person picked, or all of it. seconds = 0 when its length is not known. */
export function partOf(part, seconds) {
  const end = Number(seconds) > 0 ? Number(seconds) : Infinity;
  const from = Math.max(0, Number(part?.from) || 0), to = Math.min(end, Number(part?.to) || 0);
  if (!(to > from) || (from < 1 && to > end - 1)) return {from:0, to:0, seconds:Number(seconds) || 0};
  return {from:Math.round(from), to:Math.round(to), seconds:Math.round(to) - Math.round(from)};
}
// A limit was reached: the page shows its upgrade card with this reason (owner 2026-12-25: "the pop up card should come for upgrade")
const limit = (message, what, status = 402) => json({error:message, upgrade:what}, status);

export const ensureSaasSchema = once("ensureSaasSchema", async (db) => {
  for (const sql of [
    `CREATE TABLE IF NOT EXISTS goclip_users (id TEXT PRIMARY KEY, email TEXT NOT NULL, name TEXT NOT NULL DEFAULT '', plan TEXT NOT NULL DEFAULT 'free',
      blocked INTEGER NOT NULL DEFAULT 0, terms_at TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL, seen_at TEXT NOT NULL)`,
    `CREATE TABLE IF NOT EXISTS goclip_grants (id TEXT PRIMARY KEY, owner_id TEXT NOT NULL, source TEXT NOT NULL, minutes INTEGER NOT NULL DEFAULT 0,
      edits INTEGER NOT NULL DEFAULT 0, minutes_left INTEGER NOT NULL DEFAULT 0, edits_left INTEGER NOT NULL DEFAULT 0,
      expires_at TEXT NOT NULL DEFAULT '9999', created_at TEXT NOT NULL)`,
    "CREATE INDEX IF NOT EXISTS goclip_grants_owner ON goclip_grants (owner_id, expires_at)",
    `CREATE TABLE IF NOT EXISTS goclip_spends (id TEXT PRIMARY KEY, owner_id TEXT NOT NULL, kind TEXT NOT NULL, amount INTEGER NOT NULL, what TEXT NOT NULL,
      parts TEXT NOT NULL, refunded INTEGER NOT NULL DEFAULT 0, created_at TEXT NOT NULL)`,
    "CREATE INDEX IF NOT EXISTS goclip_spends_owner ON goclip_spends (owner_id, created_at)",
    `CREATE TABLE IF NOT EXISTS goclip_tasks (id TEXT PRIMARY KEY, owner_id TEXT NOT NULL, kind TEXT NOT NULL, job_id TEXT NOT NULL, n INTEGER NOT NULL DEFAULT 0,
      change_text TEXT NOT NULL DEFAULT '', status TEXT NOT NULL DEFAULT 'queued', attempts INTEGER NOT NULL DEFAULT 0, token_hash TEXT NOT NULL DEFAULT '',
      lease_until TEXT NOT NULL DEFAULT '', note TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL, updated_at TEXT NOT NULL)`,
    "CREATE INDEX IF NOT EXISTS goclip_tasks_status ON goclip_tasks (status, created_at)",
  ]) await db.prepare(sql).run();
  try { await db.prepare("ALTER TABLE goclip_tasks ADD COLUMN usd REAL NOT NULL DEFAULT 0").run(); } catch {}
  try { await db.prepare("ALTER TABLE goclip_users ADD COLUMN gift_plan TEXT NOT NULL DEFAULT ''").run(); } catch {}
  // who came before the free welcome existed (27 Dec 2026) counts as welcomed
  try { await db.prepare("ALTER TABLE goclip_users ADD COLUMN welcomed TEXT NOT NULL DEFAULT ''").run(); await db.prepare("UPDATE goclip_users SET welcomed=created_at").run(); } catch {}
});

// ------------------------------------------------------------------------------------------------ switches
export const SWITCHES = {
  mode:"invite",          // off | invite (only the emails on the list) | open (anyone with a golidee.com account)
  invites:"",             // emails, one per line
  edits:"on",             // customers' pro edits (each one costs API money)
  links:"off",            // customers may paste links (uploads always work)
  socials:"",             // platforms customers may connect, after that platform approved our app: "youtube,instagram,tiktok"
  mail:"on",              // "your clips are ready" emails
  opens:"2026-12-31T22:00:00.000Z",   // GoClip opens to everyone by itself (owner 2026-12-27: 1 January, 00:00 in Lusaka), unless it is set to Nobody
  opened:"",              // the moment it did; from then on only the owner changes the mode
  spots:"60",             // how many people get the free start, once each; more only when he raises it
};
export async function readSwitches(env, at = Date.now()) {
  const rows = (await env.DB.prepare("SELECT k,v FROM goclip_settings WHERE k LIKE 'saas:%'").all()).results || [];
  const s = {...SWITCHES, ...Object.fromEntries(rows.map((r) => [r.k.slice(5), r.v]))};
  if (s.mode !== "invite" || s.opened || !(at >= Date.parse(s.opens))) return s;
  Object.assign(s, {mode:"open", opened:new Date(at).toISOString()});
  for (const k of ["mode", "opened"]) await env.DB.prepare("INSERT INTO goclip_settings (k,v) VALUES (?,?) ON CONFLICT(k) DO UPDATE SET v=excluded.v").bind("saas:" + k, s[k]).run();
  return s;
}
export async function saveSwitches(env, raw) {
  const clean = {};
  if (["off", "invite", "open"].includes(raw.mode)) clean.mode = raw.mode;
  if (raw.invites !== undefined) clean.invites = [...new Set(text(raw.invites).toLowerCase().split(/[\s,;]+/).filter((e) => /^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(e)))].join("\n");
  for (const k of ["edits", "links", "mail"]) if (["on", "off"].includes(raw[k])) clean[k] = raw[k];
  if (raw.socials !== undefined) clean.socials = SOCIALS.filter((p) => text(raw.socials).split(",").includes(p)).join(",");
  if (raw.spots !== undefined && raw.spots !== "" && Number(raw.spots) >= 0) clean.spots = String(Math.min(1000, Math.floor(Number(raw.spots))));
  for (const [k, v] of Object.entries(clean)) {
    await env.DB.prepare("INSERT INTO goclip_settings (k,v) VALUES (?,?) ON CONFLICT(k) DO UPDATE SET v=excluded.v").bind("saas:" + k, v).run();
  }
  return readSwitches(env);
}
const TAKEN = "(g.minutes_left<g.minutes OR EXISTS (SELECT 1 FROM goclip_jobs j WHERE j.owner_id=g.owner_id AND j.status NOT IN ('done','failed')))";      // used, or a video on its way
/** The free spots still open. A spot is taken when somebody starts a first video, not by signing up; a video that fails gives it back. */
export async function spotsLeft(env, switches) {
  const taken = Number((await env.DB.prepare(`SELECT COUNT(*) n FROM goclip_grants g WHERE g.id LIKE 'promo:%' AND ${TAKEN}`).first())?.n || 0);
  return Math.max(0, Number((switches || await readSwitches(env)).spots) - taken);
}
// The free start: there while a spot is open, gone when the last one is taken before this person used it. Never twice, never for somebody who has paid.
async function freeStart(env, id) {
  const g = await env.DB.prepare(`SELECT ${TAKEN} taken FROM goclip_grants g WHERE g.id=?`).bind("promo:" + id).first();
  if (g?.taken) return;
  const open = await spotsLeft(env) > 0;
  if (g && !open) await env.DB.prepare("DELETE FROM goclip_grants WHERE id=? AND minutes_left=minutes").bind("promo:" + id).run();
  if (!g && open && !await env.DB.prepare("SELECT 1 yes FROM goclip_grants WHERE owner_id=? AND id LIKE 'pay:%' LIMIT 1").bind(id).first())
    await grant(env, id, "promo:" + id, {minutes:PLANS.free.minutes, source:"Free start", expires:new Date(Date.now() + 30 * DAY).toISOString()});
}
export function mayEnter(switches, user) {
  if (user.isAdmin) return true;
  if (switches.mode === "open") return true;
  return switches.mode === "invite" && switches.invites.split("\n").includes(text(user.email).toLowerCase());
}

/** The platforms this person may connect: the ones that approved our app; the owner may try every one that has its keys. */
export const openSocials = (env, switches, admin) => SOCIALS.filter((p) => socialOAuthConfigured(env, p) && (admin || switches.socials.split(",").includes(p)));
export async function mayPostSocial(env, owner) {
  return Boolean(PLANS[(await env.DB.prepare("SELECT plan FROM goclip_users WHERE id=? AND blocked=0").bind(owner).first())?.plan]?.social);
}
const ownFile = (link) => { try { return Boolean(sharedFile(link)); } catch { return false; } };
/** How long a linked video is: null = no link we take; 0 = its site does not say, the engine measures it before anything is counted. */
async function lengthOf(env, link) {
  if (!siteOf(link)) return (await linkedSeconds(link)) || null;
  return Number((await env.DB.prepare("SELECT v FROM goclip_settings WHERE k=?").bind("len:" + text(link)).first())?.v) || (await siteInfo(link)).seconds;
}
/** Why this link may not be clipped on this plan: streams come with Pro (owner 2026-12-28), and a video too long to be fetched whole is refused. */
function linkRefused(plan, link, seconds) {
  if (byPart(link)) return plan !== "pro" ? limit("Twitch streams come with Pro: paste a stream of up to 12 hours and pick the part to clip.", "streams") : seconds > STREAM_MAX * 60 + 60 ? fail("GoClip takes streams up to 12 hours.", 413) : null;
  return seconds > SOURCE_MAX * 60 + 60 ? fail(`GoClip takes ${siteOf(link) || "YouTube"} videos up to ${SOURCE_MAX / 60} hours by link. Upload the part you want to clip.`, 413) : null;
}
const YT = /^https?:\/\/([a-z]+\.)?(youtube\.com|youtu\.be)\//i;
const unread = (link) => YT.test(text(link)) ? "YouTube did not tell us how long this video is. Upload the file instead." : TAKES;
// Links this month (a file from Google Drive or Dropbox costs no downloader and is not counted). Kept apart from the person's own settings, so deleting their videos does not start the count again.
const linkKey = (owner) => `links:${owner}:${now().slice(0, 7)}`;
async function linksUsed(env, owner) { return Number((await env.DB.prepare("SELECT v FROM goclip_settings WHERE k=?").bind(linkKey(owner)).first())?.v || 0); }
async function countLink(env, owner, by) {
  await env.DB.prepare("INSERT INTO goclip_settings (k,v) VALUES (?,?) ON CONFLICT(k) DO UPDATE SET v=MAX(0,CAST(v AS INTEGER)+?)").bind(linkKey(owner), String(Math.max(0, by)), by).run();
}

// ------------------------------------------------------------------------------------------------ credits
// Every credit is a grant with what is left of it. Money in = one grant per payment (its reference is the id, so a
// repeated webhook or page load never pays out twice). The grant that ends first is used first. A failed job gives back.
export async function grant(env, owner, id, {minutes = 0, edits = 0, source, expires = "9999"}) {
  const r = await env.DB.prepare(`INSERT OR IGNORE INTO goclip_grants (id,owner_id,source,minutes,edits,minutes_left,edits_left,expires_at,created_at)
    VALUES (?,?,?,?,?,?,?,?,?)`).bind(id, owner, source, minutes, edits, minutes, edits, expires, now()).run();
  return Boolean(r.meta?.changes);
}
export async function balance(env, owner) {
  const r = await env.DB.prepare("SELECT COALESCE(SUM(minutes_left),0) minutes, COALESCE(SUM(edits_left),0) edits FROM goclip_grants WHERE owner_id=? AND expires_at>?").bind(owner, now()).first();
  return {minutes:Number(r?.minutes || 0), edits:Number(r?.edits || 0)};
}
export async function spend(env, owner, kind, amount, what) {
  const col = kind === "edits" ? "edits_left" : "minutes_left";
  const rows = (await env.DB.prepare(`SELECT id, ${col} have FROM goclip_grants WHERE owner_id=? AND expires_at>? AND ${col}>0 ORDER BY expires_at, created_at`).bind(owner, now()).all()).results || [];
  const parts = [];
  let left = amount;
  for (const g of rows) {
    if (left <= 0) break;
    const take = Math.min(left, Number(g.have));
    const r = await env.DB.prepare(`UPDATE goclip_grants SET ${col}=${col}-? WHERE id=? AND ${col}>=?`).bind(take, g.id, take).run();
    if (r.meta?.changes) { parts.push([g.id, take]); left -= take; }
  }
  if (left > 0) {              // not enough, or another job was faster: nothing is taken
    for (const [id, take] of parts) await env.DB.prepare(`UPDATE goclip_grants SET ${col}=${col}+? WHERE id=?`).bind(take, id).run();
    return "";
  }
  const id = crypto.randomUUID();
  await env.DB.prepare("INSERT INTO goclip_spends (id,owner_id,kind,amount,what,parts,created_at) VALUES (?,?,?,?,?,?,?)")
    .bind(id, owner, kind === "edits" ? "edits" : "minutes", amount, text(what).slice(0, 160), JSON.stringify(parts), now()).run();
  return id;
}
export async function refund(env, spendId) {
  if (!spendId) return false;
  const once = await env.DB.prepare("UPDATE goclip_spends SET refunded=1 WHERE id=? AND refunded=0").bind(spendId).run();
  if (!once.meta?.changes) return false;
  const s = await env.DB.prepare("SELECT * FROM goclip_spends WHERE id=?").bind(spendId).first();
  const col = s.kind === "edits" ? "edits_left" : "minutes_left";
  let ended = 0;
  for (const [id, take] of JSON.parse(s.parts)) {
    const r = await env.DB.prepare(`UPDATE goclip_grants SET ${col}=${col}+? WHERE id=? AND expires_at>?`).bind(take, id, now()).run();
    if (!r.meta?.changes) ended += take;
  }
  // the month ended while the job was failing: what it took comes back with 30 days to use it
  if (ended) await grant(env, s.owner_id, "back:" + spendId, {[s.kind]:ended, source:"Given back", expires:new Date(Date.now() + 30 * DAY).toISOString()});
  return true;
}

// ------------------------------------------------------------------------------------------------ who is asking
// golidee.com owns accounts and payments: it answers who the cookie belongs to and what that account has paid for.
const SEEN = new Map();
// The app is opened through golidee.com, so asking golidee.com again over the internet is a circle and fails (owner 2026-12-24: the
// login page came back every time). The direct line between the two Workers (SITE in wrangler.jsonc) is used instead.
const askSite = (env, headers = {}) => {
  const url = "https://golidee.com/api/goclip-account", init = {headers:{accept:"application/json", "user-agent":"GOLIDE-GoClip/1.0", ...headers}};
  return env.SITE ? env.SITE.fetch(url, init) : fetch(url, init);
};
// Let in a moment ago: a page has a picture for every clip, and each one used to look the whole account up again (owner 2026-12-30)
const PASSED = new Map();
const DOWN = {down:true};               // golidee.com did not answer: never the same as "not signed in"
async function whoAsks(request, env) {
  const cookie = request.headers.get("cookie") || "";
  if (!/golide-session/.test(cookie)) return null;
  const key = [...new Uint8Array(await crypto.subtle.digest("SHA-256", new TextEncoder().encode(cookie)))].map((b) => b.toString(16).padStart(2, "0")).join("");
  const hit = SEEN.get(key);
  if (hit && hit.until > Date.now()) return hit.who;
  let who = null;
  try {
    const res = await askSite(env, {cookie});
    if (!res.ok) { console.error("goclip: golidee.com answered", res.status); return DOWN; }
    who = await res.json();
  } catch (e) { console.error("goclip: golidee.com did not answer", String(e)); return DOWN; }
  if (!who?.user?.id) return null;
  if (SEEN.size > 500) SEEN.clear();
  SEEN.set(key, {who, until:Date.now() + 45e3});
  return who;
}
export function planOf(paid) {
  const live = (paid || []).filter((e) => e.status === "active" && (!e.expires_at || Number(e.expires_at) + DAY > Date.now())).map((e) => text(e.entitlement).replace(/^goclip-/, ""));
  return ["pro", "starter"].find((p) => live.includes(p)) || "free";
}
export async function syncAccount(env, who) {
  const u = who.user, rank = Object.keys(PLANS), gift = text((await env.DB.prepare("SELECT gift_plan FROM goclip_users WHERE id=?").bind(u.id).first())?.gift_plan);
  const bought = planOf(who.plans), plan = rank.indexOf(gift) > rank.indexOf(bought) ? gift : bought;       // a plan given in the cockpit
  await Promise.all([env.DB.prepare(`INSERT INTO goclip_users (id,email,name,plan,created_at,seen_at) VALUES (?,?,?,?,?,?)
    ON CONFLICT(id) DO UPDATE SET email=excluded.email, name=excluded.name, plan=excluded.plan, seen_at=excluded.seen_at`)
    .bind(u.id, text(u.email).toLowerCase(), text(u.displayName).slice(0, 80), plan, now(), now()).run(), ...(who.payments || []).map(async (p) => {
    const offer = text(p.offer), ref = text(p.ref), pack = PACKS[offer], paid = planIn(offer);
    if (!ref) return;
    if (p.back) { await env.DB.prepare("UPDATE goclip_grants SET minutes_left=0, edits_left=0 WHERE id=? AND owner_id=?").bind("pay:" + ref, u.id).run(); return; }      // the money went back, its minutes too
    if (pack) await grant(env, u.id, "pay:" + ref, {minutes:pack.minutes, source:pack.name});
    else if (paid?.price) await grant(env, u.id, "pay:" + ref, {minutes:paid.minutes, source:`${paid.name} plan`,
      expires:new Date(Number(p.at || Date.now()) + ROLL_DAYS * DAY).toISOString()});
  })]);
  if (plan === "free") await freeStart(env, u.id);
  else if (plan !== bought) {
    const d = new Date(), month = d.toISOString().slice(0, 7);
    await grant(env, u.id, `gift:${u.id}:${plan}:${month}`, {minutes:PLANS[plan].minutes, source:`${PLANS[plan].name}, from GOLIDE`,
      expires:new Date(Date.UTC(d.getUTCFullYear(), d.getUTCMonth() + 1, 1)).toISOString()});
  }
  return env.DB.prepare("SELECT * FROM goclip_users WHERE id=?").bind(u.id).first();
}

// ------------------------------------------------------------------------------------------------ the queue
export async function queueTask(env, {owner, kind, job, n = 0, change = ""}) {
  await env.DB.prepare(`INSERT INTO goclip_tasks (id,owner_id,kind,job_id,n,change_text,created_at,updated_at) VALUES (?,?,?,?,?,?,?,?)`)
    .bind(crypto.randomUUID(), owner, kind, job, Number(n) || 0, text(change).slice(0, 1500), now(), now()).run();
}
async function sha(v) { return [...new Uint8Array(await crypto.subtle.digest("SHA-256", new TextEncoder().encode(v)))].map((b) => b.toString(16).padStart(2, "0")).join(""); }
function same(a, b) { if (a.length !== b.length) return false; let d = 0; for (let i = 0; i < a.length; i++) d |= a.charCodeAt(i) ^ b.charCodeAt(i); return d === 0; }

// A task that ended badly: the customer gets the credit back and the card says why
async function taskFailed(env, task, note) {
  const why = text(note).slice(0, 280) || "it stopped unexpectedly";
  await env.DB.prepare("UPDATE goclip_tasks SET status='failed', note=?, token_hash='', updated_at=? WHERE id=?").bind(why, now(), task.id).run();
  if (task.kind === "cut") {
    const job = await env.DB.prepare("SELECT * FROM goclip_jobs WHERE id=?").bind(task.job_id).first();
    if (job && job.status !== "done") {
      await env.DB.prepare("UPDATE goclip_jobs SET status='failed', note=?, updated_at=? WHERE id=?").bind(job.status === "failed" && job.note ? job.note : why, now(), job.id).run();
      await refund(env, job.spend);
      if (job.source_url && !ownFile(job.source_url)) await countLink(env, task.owner_id, -1);      // a video YouTube refused does not count
    }
    return;
  }
  const clip = await env.DB.prepare("SELECT * FROM goclip_clips WHERE job_id=? AND n=?").bind(task.job_id, task.n).first();
  if (!clip) return;
  if (["edit", "auto"].includes(task.kind) && ["queued", "editing"].includes(clip.pro)) await env.DB.prepare("UPDATE goclip_clips SET pro='failed', pro_note=? WHERE id=?").bind(why, clip.id).run();
  if (task.change_text === "second") return void await env.DB.prepare("UPDATE goclip_clips SET second='' WHERE id=?").bind(clip.id).run();      // the first version stands
  if (task.kind === "auto" && ["queued", "editing"].includes(clip.fix)) await refund(env, clip.spend);
  if (["fix", "auto"].includes(task.kind) && ["queued", "editing"].includes(clip.fix)) await env.DB.prepare("UPDATE goclip_clips SET fix='failed', fix_note=? WHERE id=?").bind(why, clip.id).run();
  if (task.kind === "brand" && clip.branded === "making") await env.DB.prepare("UPDATE goclip_clips SET branded='' WHERE id=?").bind(clip.id).run();
}
// A machine that died holds its task until the lease ends; then the task is tried once more, then given up
export async function sweepTasks(env) {
  await ensureSaasSchema(env.DB);
  const dead = (await env.DB.prepare("SELECT * FROM goclip_tasks WHERE status='running' AND lease_until<?").bind(now()).all()).results || [];
  for (const t of dead) {
    if (t.attempts < 2) await env.DB.prepare("UPDATE goclip_tasks SET status='queued', token_hash='', updated_at=? WHERE id=? AND status='running'").bind(now(), t.id).run();
    else await taskFailed(env, t, "the machine stopped twice on this one");
  }
  await env.DB.prepare("DELETE FROM goclip_tasks WHERE status IN ('done','failed') AND updated_at<?").bind(new Date(Date.now() - 35 * DAY).toISOString()).run();
  return dead.length;
}
export async function customerUsdToday(env) {
  const day = now().slice(0, 10);
  const r = await env.DB.prepare("SELECT (SELECT COALESCE(SUM(usd),0) FROM goclip_ledger WHERE owner_id<>'' AND at>=?1) + (SELECT COALESCE(SUM(usd),0) FROM goclip_tasks WHERE updated_at>=?1) usd").bind(day).first();
  return Number(r?.usd || 0);
}
// a customer who pays: a plan, or bought minutes that are still valid
const PAYS = (id) => `(EXISTS (SELECT 1 FROM goclip_users u WHERE u.id=${id} AND u.plan<>'free') OR EXISTS (SELECT 1 FROM goclip_grants g WHERE g.owner_id=${id} AND g.id LIKE 'pay:%' AND g.expires_at>strftime('%Y-%m-%dT%H:%M:%fZ','now')))`;
async function mayStart(env, can) {
  const s = await readSwitches(env);
  return ["cut", "brand", ...(s.edits === "on" ? ["auto", ...(can.edit ? ["edit", "fix"] : [])] : [])];
}
const REACH = (t, can) => can.links ? "" : `AND NOT (${t}.kind='cut' AND EXISTS (SELECT 1 FROM goclip_jobs j WHERE j.id=${t}.job_id AND j.source_url<>'' AND j.source_url NOT LIKE 'https://drive.google.com/%' AND j.source_url NOT LIKE 'https://www.dropbox.com/%'))`;     // a machine without the download key leaves links alone
async function nextTask(env, kinds, can) {
  // paying customers first; then one customer never fills the line: the ones with the fewest jobs running go first, then the oldest; a second version waits for every first one
  return env.DB.prepare(`SELECT t.* FROM goclip_tasks t WHERE t.status='queued' AND t.kind IN (${kinds.map(() => "?").join(",")})
    ${REACH("t", can)}
    ORDER BY CASE WHEN ${PAYS("t.owner_id")} THEN 0 ELSE 1 END, t.change_text='second', (SELECT COUNT(*) FROM goclip_tasks r WHERE r.owner_id=t.owner_id AND r.status='running'), t.created_at LIMIT 1`).bind(...kinds).first();
}

// ------------------------------------------------------------------------------------------------ the runner's door
// The container signs in with one key to take a task. From then on it holds only that task's own token, which opens
// that job's files and nothing else, and dies with the task. It never sees Studio's storage keys.
const TASK_PATHS = new Set(["job", "status", "pro", "charge", "budget", "meta", "moments", "clips", "kit", "plan"]);
export async function taskFromToken(request, env, url) {
  const token = text(url.searchParams.get("t")) || text((request.headers.get("authorization") || "").replace(/^Bearer\s+/i, ""));
  if (!token.startsWith("gct_")) return null;
  await ensureSaasSchema(env.DB);
  return env.DB.prepare("SELECT * FROM goclip_tasks WHERE token_hash=? AND status='running'").bind(await sha(token)).first();
}
// May this task make this call? Only GoClip's own routes, only about its own job.
export async function taskMay(request, task, url) {
  const name = (url.pathname.match(/^\/api\/engine\/goclip\/([a-z]+)$/) || [])[1];
  if (!TASK_PATHS.has(name)) return false;
  if (request.method === "GET") return !url.searchParams.has("id") || url.searchParams.get("id") === task.job_id;
  const body = await request.clone().json().catch(() => ({}));
  if (text(body.job_id ?? body.id) !== task.job_id) return false;
  if (name === "pro" && Number(body.n) !== Number(task.n)) return false;
  return !(body.clips || []).some((c) => [c.video_key, c.thumb_key].some((k) => k && !text(k).startsWith(`temp/goclip/${task.job_id}/`)));
}
function taskFile(task, job, key) {
  if (key.includes("..")) return false;
  return key.startsWith(`temp/goclip/${task.job_id}/`) || (Boolean(job?.upload_key) && key === job.upload_key) || key === `goclip-kit/${task.owner_id}/logo.png` || (Boolean(task.owner_id) && key.startsWith(`goclip-kit/${task.owner_id}/p-`));
}
export async function handleRunner(request, env, url) {
  await ensureSaasSchema(env.DB);
  const path = url.pathname, method = request.method;
  if (path === "/api/runner/file") {
    const task = await taskFromToken(request, env, url);
    if (!task) return fail("unknown task", 401);
    const key = text(url.searchParams.get("key"));
    const job = await env.DB.prepare("SELECT upload_key FROM goclip_jobs WHERE id=?").bind(task.job_id).first();
    if (!taskFile(task, job, key)) return fail("not this task's file", 403);
    if (method === "GET") {
      const o = await env.MEDIA.get(key);
      return o ? new Response(o.body, {headers:{"content-type":o.httpMetadata?.contentType || "application/octet-stream", "content-length":String(o.size)}}) : fail("no such file", 404);
    }
    if (key.startsWith("goclip-kit/")) return fail("read only", 403);
    if (method === "PUT") { await env.MEDIA.put(key, request.body, {httpMetadata:{contentType:request.headers.get("content-type") || "application/octet-stream"}}); return json({ok:true}); }
    if (method === "DELETE") { await env.MEDIA.delete(key); return json({ok:true}); }
    return fail("bad method", 405);
  }
  if (path === "/api/runner/done" && method === "POST") {
    const task = await taskFromToken(request, env, url);
    if (!task) return fail("unknown task", 401);
    const body = await request.json().catch(() => ({}));
    const usd = Math.max(0, Date.now() - Date.parse(task.updated_at)) / 1000 * MACHINE_USD;      // what the machine cost for this one
    await env.DB.prepare("UPDATE goclip_tasks SET usd=usd+? WHERE id=?").bind(usd, task.id).run();
    if (body.ok) await env.DB.prepare("UPDATE goclip_tasks SET status='done', token_hash='', updated_at=? WHERE id=?").bind(now(), task.id).run();
    else await taskFailed(env, task, body.note);
    return json({ok:true});
  }
  const key = text(env.GOCLIP_RUNNER_KEY);
  if (!key) return fail("The runner is not set up (GOCLIP_RUNNER_KEY)", 503);
  if (!same(await sha(text((request.headers.get("authorization") || "").replace(/^Bearer\s+/i, ""))), await sha(key))) return fail("wrong runner key", 401);
  const can = {edit:url.searchParams.get("edit") === "1", links:url.searchParams.get("links") === "1"};
  await env.DB.prepare("INSERT INTO goclip_settings (k,v) VALUES ('runner:seen',?) ON CONFLICT(k) DO UPDATE SET v=excluded.v").bind(JSON.stringify({at:now(), ...can})).run();
  await sweepTasks(env);
  const kinds = await mayStart(env, can);
  if (path === "/api/runner/queue" && method === "GET") {
    const r = await env.DB.prepare(`SELECT COUNT(*) n FROM goclip_tasks WHERE status='queued' AND kind IN (${kinds.map(() => "?").join(",")}) ${REACH("goclip_tasks", can)}`).bind(...kinds).first();
    const running = await env.DB.prepare("SELECT COUNT(*) n FROM goclip_tasks WHERE status='running'").first();
    return json({waiting:Number(r?.n || 0), running:Number(running?.n || 0)});
  }
  if (path === "/api/runner/claim" && method === "POST") {
    for (let i = 0; i < 5; i++) {
      const task = await nextTask(env, kinds, can);
      if (!task) return json({task:null});
      const token = "gct_" + [...crypto.getRandomValues(new Uint8Array(24))].map((b) => b.toString(16).padStart(2, "0")).join("");
      const got = await env.DB.prepare("UPDATE goclip_tasks SET status='running', attempts=attempts+1, token_hash=?, lease_until=?, updated_at=? WHERE id=? AND status='queued'")
        .bind(await sha(token), new Date(Date.now() + LEASE[task.kind]).toISOString(), now(), task.id).run();
      if (got.meta?.changes) return json({task:{kind:task.kind, job_id:task.job_id, n:task.n, change:task.change_text, token}});
    }
    return json({task:null});
  }
  return fail("not found", 404);
}

// ------------------------------------------------------------------------------------------------ the customer's door
// golidee.com/goclip/app shows this page; golidee.com/goclip/api/* lands on /saas/api/*. Everything a customer can touch
// is checked against their own jobs first; then the same GoClip code answers, for them only.
const OPEN_PATHS = [/^\/api\/goclip\/(state|post)$/, /^\/api\/goclip\/upload\/(start|part|complete)$/, /^\/api\/goclip\/jobs$/, /^\/api\/goclip\/campaign$/,
  /^\/api\/goclip\/(kit|kit\/logo|kit\/picture|branding|file)$/];
async function owns(env, owner, url) {
  const p = url.pathname;
  if (p === "/api/goclip/file") {
    const id = (text(url.searchParams.get("key")).match(/^temp\/goclip\/([A-Za-z0-9-]+)\/[^/]+$/) || [])[1];
    return Boolean(id && await env.DB.prepare("SELECT 1 FROM goclip_jobs WHERE id=? AND owner_id=?").bind(id, owner).first());
  }
  if (OPEN_PATHS.some((re) => re.test(p))) return true;
  const job = p.match(/^\/api\/goclip\/jobs\/([A-Za-z0-9-]+)\/(run|delete|rules)$/);
  if (job) return Boolean(await env.DB.prepare("SELECT 1 FROM goclip_jobs WHERE id=? AND owner_id=?").bind(job[1], owner).first());
  const clip = p.match(/^\/api\/goclip\/clips\/([A-Za-z0-9-]+)\/(pro|swap|brand|fix|undo|check|link|delete|mark)$/);
  if (clip) return Boolean(await env.DB.prepare("SELECT 1 FROM goclip_clips c JOIN goclip_jobs j ON j.id=c.job_id WHERE c.id=? AND j.owner_id=?").bind(clip[1], owner).first());
  return false;
}
export const PRO_TOOLS = ["pro"];
export async function proTools(env, owner) { return PRO_TOOLS.includes((await env.DB.prepare("SELECT plan FROM goclip_users WHERE id=?").bind(owner).first())?.plan); }
/** Whose edit a job gets, told to the machine: the shots of that plan (goclip/library_edit.py). */
export async function editorOf(env, owner) {
  if (!owner) return {};
  const plan = (await env.DB.prepare("SELECT plan FROM goclip_users WHERE id=?").bind(owner).first())?.plan;
  return {tier:PRO_TOOLS.includes(plan) ? "pro" : plan === "starter" ? "starter" : "free"};
}
/** What a customer looks for under payments: the plan, its price, until when it is paid, and what was paid. */
export function moneyView(who, plan) {
  const live = (who?.plans || []).filter((e) => e.status === "active" && text(e.entitlement) === `goclip-${plan}` && Number(e.expires_at) > Date.now()), at = (v) => new Date(Number(v)).toISOString();
  const payments = (who?.payments || []).map((p) => ({p, x:PACKS[text(p.offer)] || planIn(p.offer)})).filter(({p, x}) => x?.price && Number(p.at) > 0)
    .map(({p, x}) => ({at:at(p.at), what:PACKS[text(p.offer)] ? x.name : `${x.name} plan`, usd:Number(p.cents) > 0 ? Number(p.cents) / 100 : x.price, back:Boolean(p.back)})).slice(0, 24);
  return {price:PLANS[plan]?.price || 0, minutes_month:(PLANS[plan] || PLANS.free).minutes, bought:planOf(who?.plans) === plan && plan !== "free", paid_until:live.length ? at(Math.max(...live.map((e) => Number(e.expires_at)))) : "", payments,
    manage_url:(live.find((e) => /^https:\/\/([a-z0-9-]+\.)*whop\.com\//.test(text(e.manage_url))) || {}).manage_url || ""};
}
export async function accountView(env, user, switches, admin = false, who = null) {
  const [spends, grants, mine, left, links, promo] = await Promise.all([
    env.DB.prepare("SELECT kind,amount,what,refunded,created_at FROM goclip_spends WHERE owner_id=? ORDER BY created_at DESC LIMIT 30").bind(user.id).all().then((r) => r.results || []),
    env.DB.prepare("SELECT source,minutes_left,edits_left,expires_at FROM goclip_grants WHERE owner_id=? AND expires_at>? AND (minutes_left>0 OR edits_left>0) ORDER BY expires_at").bind(user.id, now()).all().then((r) => r.results || []),
    customerAccounts(env, user.id), balance(env, user.id), linksUsed(env, user.id),
    env.DB.prepare("SELECT 1 yes FROM goclip_grants WHERE id=?").bind("promo:" + user.id).first()]);
  const p = PLANS[user.plan] || PLANS.free, open = openSocials(env, switches, admin);
  return {name:user.name || user.email, email:user.email, plan:user.plan, plan_name:PLANS[user.plan]?.name || "Free", ...moneyView(who, user.plan), terms:Boolean(user.terms_at),
    left, grants, spends, edits_on:switches.edits === "on", links_on:switches.links === "on", new_looks:NEW_LOOKS, pro_tools:PRO_TOOLS.includes(user.plan), longest:p.longest, gb:p.gb, source_max:SOURCE_MAX,
    links:p.links, links_left:Math.max(0, p.links - links), social:p.social, socials:open.map((id) => ({id, label:mine.find((a) => a.platform === id)?.label || ""})),
    plans:Object.entries(PLANS).filter(([, x]) => x.price).map(([id, x]) => ({id, name:x.name, price:x.price, minutes:x.minutes, longest:x.longest, links:x.links, active:x.active, social:x.social})), free_start:Boolean(promo)};
}
// handlers = {api: handleGoclipApi, remove: removes one job and its files}; passed in so the two modules stay apart
export async function handleSaas(request, env, url, handlers) {
  await handlers.ensure(env.DB);
  const inner = new URL(url); inner.pathname = url.pathname.replace(/^\/saas/, "") || "/";
  const path = inner.pathname, method = request.method;
  if (path === "/api/public" && method === "GET") {
    const s = await readSwitches(env);
    return new Response(JSON.stringify({mode:s.mode, links:s.links === "on", socials:s.socials ? s.socials.split(",") : [], free_left:await spotsLeft(env, s)}), {headers:{"content-type":"application/json", "cache-control":"public, max-age=60"}});
  }
  // a form on another site can never act for a signed-in customer
  const origin = request.headers.get("origin");
  if (method !== "GET" && origin && !/^https:\/\/([a-z0-9-]+\.)?golidee\.com$/.test(origin)) return fail("wrong origin", 403);
  if (path === "/api/door" && method === "GET") {          // can the app ask golidee.com who somebody is? No names, only the answers' status
    const status = async (ask) => { try { return (await ask()).status; } catch (e) { return String(e).slice(0, 80); } };
    return json({direct:await status(() => askSite(env)), internet:await status(() => fetch("https://golidee.com/api/goclip-account"))});
  }
  const who = await whoAsks(request, env);
  const page = path === "/goclip";
  if (who?.down) return page ? new Response("<!doctype html><meta name=viewport content='width=device-width'><title>GoClip</title><body style='font:17px system-ui;margin:20vh auto;max-width:26em;padding:0 20px'><h1>GoClip could not check your sign-in</h1><p>You are still signed in. <a href='/goclip/app'>Try again</a></p>",
    {status:503, headers:{"content-type":"text/html; charset=utf-8", "cache-control":"no-store"}}) : fail("Could not check your sign-in. Try again in a moment.", 503);
  if (!who) return page ? Response.redirect("https://golidee.com/login?returnTo=%2Fgoclip%2Fapp", 302) : fail("Sign in first", 401);
  if (method !== "GET") PASSED.delete(who.user.id);
  else if (path === "/api/goclip/file" && PASSED.get(who.user.id) > Date.now())
    return await owns(env, who.user.id, inner) ? handlers.api(new Request(inner, request), env, inner, who.user.id) : fail("not found", 404);
  const switches = await readSwitches(env);
  if (!mayEnter(switches, who.user)) return page ? Response.redirect("https://golidee.com/goclip?soon=1", 302) : fail("GoClip is not open for this account yet", 403);
  const user = await syncAccount(env, who);
  if (user.blocked) return page ? new Response("This GoClip account is closed. Write to hello@golidee.com.", {status:403}) : fail("This account is closed", 403);
  if (PASSED.size > 500) PASSED.clear();
  PASSED.set(user.id, Date.now() + 45e3);
  if (page) {
    if (!user.welcomed) {          // the first visit: the welcome, once. Who paid first has seen the paid one already
      await env.DB.prepare("UPDATE goclip_users SET welcomed=? WHERE id=?").bind(now(), user.id).run();
      if (user.plan === "free") return Response.redirect((await balance(env, user.id)).minutes >= 1 ? "https://golidee.com/goclip/welcome" : "https://golidee.com/goclip/app#upgrade", 302);
    }
    const res = await env.ASSETS.fetch(new Request(new URL("/goclip", url), {headers:{accept:"text/html"}}));
    const html = (await res.text()).replace("<head>", `<head>\n<script>window.GOCLIP=${JSON.stringify({base:"/goclip", id:user.id}).replace(/</g, "\\u003c")}</script>`)
      .replace('href="/favicon.png" type="image/png"', 'href="/favicon.ico"');
    return new Response(html, {status:res.status, headers:{"content-type":"text/html; charset=utf-8", "cache-control":"no-store", "x-frame-options":"DENY"}});
  }
  if (path === "/api/goclip/state" && method === "GET") {       // the page asks once: the work and the account together
    const [res, account] = await Promise.all([handlers.api(new Request(inner, request), env, inner, user.id), accountView(env, user, switches, who.user.isAdmin, who)]);
    return res.ok ? json({...await res.json(), account}) : res;
  }
  if (path === "/api/goclip/account" && method === "GET") return json(await accountView(env, user, switches, who.user.isAdmin, who));
  if (path === "/api/goclip/account/terms" && method === "POST") {
    await env.DB.prepare("UPDATE goclip_users SET terms_at=? WHERE id=? AND terms_at=''").bind(now(), user.id).run();
    return json({ok:true});
  }
  if (path === "/api/goclip/account/delete" && method === "POST") {
    const jobs = (await env.DB.prepare("SELECT id FROM goclip_jobs WHERE owner_id=?").bind(user.id).all()).results || [];
    for (const j of jobs) await handlers.remove(env, j.id);
    for (const t of ["goclip_results", "goclip_ledger", "goclip_tasks"]) await env.DB.prepare(`DELETE FROM ${t} WHERE owner_id=?`).bind(user.id).run();
    await disconnectCustomer(env, user.id);
    if (env.MEDIA) for (const p of await readPictures(env, user.id)) await env.MEDIA.delete(picturePath(user.id, p.id));
    await env.DB.prepare("DELETE FROM goclip_settings WHERE k LIKE ?").bind(`u:${user.id}:%`).run();
    if (env.MEDIA) await env.MEDIA.delete(`goclip-kit/${user.id}/logo.png`);
    // paid credits stay with the account: deleting the work is not giving up what was bought
    return json({deleted:jobs.length});
  }
  // their own YouTube, Instagram and TikTok (goclip-social.js): paid plans, one account each
  const social = path.match(/^\/api\/goclip\/connect\/(youtube|instagram|tiktok)$/);
  if (social) {
    if (method === "DELETE") { await disconnectCustomer(env, user.id, social[1]); return json({ok:true}); }
    const home = (how) => Response.redirect(`https://golidee.com/goclip/app?provider=${social[1]}&oauth=${how}`, 302);
    if (!PLANS[user.plan].social) return home("plan");
    if (!user.terms_at) return home("terms");
    if (!openSocials(env, switches, who.user.isAdmin).includes(social[1])) return home("error");
    return startCustomerOauth(env, user.id, social[1]);
  }
  if (path === "/api/goclip/length" && method === "GET") {
    if (switches.links !== "on") return fail("Links are paused right now. Upload the video file.");
    const link = inner.searchParams.get("link");
    try { const file = sharedFile(link); if (file) { const f = await sharedInfo(file); return f.size > PLANS[user.plan].gb * 1073741824 ? limit(tooBig(user.plan), "size", 413) : json({seconds:f.seconds, name:f.name, file:true}); } } catch (e) { return fail(e.message); }
    const seconds = await lengthOf(env, link);
    return seconds === null ? fail(unread(link)) : linkRefused(user.plan, link, seconds) || json({seconds, site:siteOf(link) || "YouTube"});
  }
  if (!await owns(env, user.id, inner)) return fail("not found", 404);
  let body = null;
  if (path === "/api/goclip/post" && method === "POST") {
    if (!PLANS[user.plan].social) return limit("Posting from GoClip comes with a paid plan.", "social");
    const b = await request.clone().json().catch(() => ({})), ids = [...new Set((b.clip_ids || []).map(text))].slice(0, 40);
    if (!ids.length) return fail("Pick a clip");
    const own = await env.DB.prepare(`SELECT COUNT(*) n FROM goclip_clips c JOIN goclip_jobs j ON j.id=c.job_id WHERE j.owner_id=? AND c.id IN (${ids.map(() => "?").join(",")})`).bind(user.id, ...ids).first();
    if (Number(own?.n) !== ids.length) return fail("not found", 404);
    for (const id of new Set((b.account_ids || []).map(text))) { const why = await postRefused(env, user.id, id.replace(/^mine:/, ""), ids.length); if (why) return fail(why, 429); }
  }
  if (path === "/api/goclip/jobs" && method === "POST") {
    if (!user.terms_at) return fail("Accept the terms first: you may only clip videos you have the right to use", 428);
    body = await request.clone().json().catch(() => ({}));
    let file = null;
    try { const at = text(body.upload_key) ? "" : sharedFile(body.source_url); if (at) file = await sharedInfo(at); } catch (e) { return fail(e.message); }
    if (file && file.size > PLANS[user.plan].gb * 1073741824) return limit(tooBig(user.plan), "size", 413);
    const isLink = Boolean(text(body.source_url)) && !text(body.upload_key) && !file;
    if (isLink && switches.links !== "on") return fail("Links are paused right now. Upload the video file.");
    if (isLink && await linksUsed(env, user.id) >= PLANS[user.plan].links) return limit(`You used your ${PLANS[user.plan].links} links this month. You can still upload the video file.`, "links");
    if (text(body.upload_key) && !text(body.upload_key).startsWith(uploadPrefix(user.id))) return fail("bad upload");
    const live = await env.DB.prepare("SELECT COUNT(*) n FROM goclip_jobs WHERE owner_id=? AND status NOT IN ('done','failed')").bind(user.id).first();
    if (Number(live?.n || 0) >= PLANS[user.plan].active) return limit(`Your plan runs ${PLANS[user.plan].active} video${PLANS[user.plan].active > 1 ? "s" : ""} at a time. Wait for one to finish.`, "active", 429);
    const left = (await balance(env, user.id)).minutes;
    if (left < 1) return limit(user.plan !== "free" ? "You have no minutes left this month." : await env.DB.prepare("SELECT 1 yes FROM goclip_grants WHERE id=?").bind("promo:" + user.id).first() ? "You used your free minutes. Pick a plan to go on." : "The free spots are taken. Pick a plan to start clipping.", "minutes");
    // the length is known before a machine starts, and before a link is downloaded
    const key = text(body.upload_key), seconds = key ? await uploadedSeconds(env.MEDIA, key) : file ? file.seconds : await lengthOf(env, body.source_url);
    if (!key && !file && seconds === null) return fail(unread(body.source_url));
    const no = isLink && linkRefused(user.plan, body.source_url, seconds); if (no) return no;
    const part = partOf(body.part, seconds), need = Math.ceil(part.seconds / 60 - 0.05);
    const why = !isLink && seconds > SOURCE_MAX * 60 + 60 ? `GoClip takes videos up to ${SOURCE_MAX / 60} hours. Cut this one first.` : "";
    const long = why ? "" : tooLong(user.plan, part.seconds), much = why ? "" : long || (need > left ? `That is ${need} minutes and you have ${left} left. Pick a shorter part.` : "");
    if (why || much) { if (key) await env.MEDIA.delete(key); return why ? fail(why, 413) : limit(much, long ? "length" : "minutes", 413); }
    const made = await handlers.api(new Request(inner, request), env, inner, user.id);
    if (made.ok && isLink) await countLink(env, user.id, 1);
    return made;
  }
  const again = method === "POST" && path.match(/^\/api\/goclip\/jobs\/([A-Za-z0-9-]+)\/run$/);
  const from = again && (await env.DB.prepare("SELECT source_url FROM goclip_jobs WHERE id=?").bind(again[1]).first())?.source_url;
  if (from && !ownFile(from)) {      // the link is downloaded once more
    if (await linksUsed(env, user.id) >= PLANS[user.plan].links) return limit(`You used your ${PLANS[user.plan].links} links this month. You can still upload the video file.`, "links");
    await countLink(env, user.id, 1);
  }
  // refused before a single byte is sent
  if (path === "/api/goclip/upload/start" && method === "POST") {
    const f = await request.clone().json().catch(() => ({}));
    if (Number(f.size) > PLANS[user.plan].gb * 1073741824) return limit(tooBig(user.plan), "size", 413);
    const why = tooLong(user.plan, partOf(f.part, f.seconds).seconds); if (why) return limit(why, "length", 413);
  }
  if (/\/upload\/(part|complete)$/.test(path)) {
    const key = path.endsWith("part") ? text(inner.searchParams.get("key")) : text((await request.clone().json().catch(() => ({}))).key);
    if (!key.startsWith(uploadPrefix(user.id))) return fail("bad upload");
    if (path.endsWith("part") && Number(inner.searchParams.get("part")) > Math.ceil(PLANS[user.plan].gb * 1024 / PART_MB)) return fail(tooBig(user.plan), 413);
  }
  return handlers.api(new Request(inner, request), env, inner, user.id);
}
export const uploadPrefix = (owner) => `temp/goclip/source/${owner ? `u-${owner}/` : ""}`;

// ------------------------------------------------------------------------------------------------ the owner's cockpit
export async function handleCockpit(request, env, url) {
  await ensureSaasSchema(env.DB);
  const path = url.pathname, method = request.method;
  if (path === "/api/goclip-saas" && method === "GET") {
    const s = await readSwitches(env);
    let seen = null; try { seen = JSON.parse((await env.DB.prepare("SELECT v FROM goclip_settings WHERE k='runner:seen'").first())?.v || "null"); } catch {}
    const alive = Boolean(seen && Date.now() - Date.parse(seen.at) < 10 * 60e3);
    const users = (await env.DB.prepare(`SELECT u.id,u.email,u.name,u.plan,u.gift_plan,u.blocked,u.created_at,u.seen_at,
      (SELECT COUNT(*) FROM goclip_jobs j WHERE j.owner_id=u.id) jobs,
      (SELECT COALESCE(SUM(minutes_left),0) FROM goclip_grants g WHERE g.owner_id=u.id AND g.expires_at>?1) minutes,
      (SELECT COALESCE(SUM(edits_left),0) FROM goclip_grants g WHERE g.owner_id=u.id AND g.expires_at>?1) edits,
      (SELECT COALESCE(SUM(usd),0) FROM goclip_ledger l WHERE l.owner_id=u.id AND l.at>=?2) + (SELECT COALESCE(SUM(usd),0) FROM goclip_tasks t WHERE t.owner_id=u.id AND t.updated_at>=?2) usd
      FROM goclip_users u ORDER BY u.seen_at DESC LIMIT 200`).bind(now(), new Date(Date.now() - 30 * DAY).toISOString()).all()).results || [];
    // real cost of one minute of a customer's video: everything the machines did in 35 days over the minutes that were clipped
    const cost = await env.DB.prepare(`SELECT (SELECT COUNT(*) FROM goclip_tasks WHERE kind='cut' AND status='done') n, (SELECT COALESCE(SUM(usd),0) FROM goclip_tasks) usd,
      (SELECT COALESCE(SUM(amount),0) FROM goclip_spends WHERE kind='minutes' AND refunded=0 AND created_at>=?) minutes`).bind(new Date(Date.now() - 35 * DAY).toISOString()).first();
    const tasks = (await env.DB.prepare("SELECT kind,status,COUNT(*) n FROM goclip_tasks GROUP BY kind,status").all()).results || [];
    const need = [
      {what:"Whop checkout", ok:true, say:"Live on golidee.com. GoClip's plans are on it."},
      {what:"Runner key", ok:Boolean(text(env.GOCLIP_RUNNER_KEY)), say:"Made by itself when the GoClip runner is deployed. Nothing to do."},
      {what:"Runner machine", ok:alive, say:alive ? `Seen ${seen.at.slice(11, 16)} UTC.` : "Cloudflare Workers Paid, then run the workflow \"GoClip runner\" with deploy."},
      {what:"Link downloads", ok:Boolean(alive && seen.links), say:alive && seen.links ? "On the same Apify account as your own videos. One link costs 10 cents at most." : "Deploy the GoClip runner again: it takes your Apify key by itself."},
      ...SOCIALS.map((p) => ({what:{youtube:"YouTube login", instagram:"Instagram login", tiktok:"TikTok login"}[p], ok:openSocials(env, s, false).includes(p),
        say:!socialOAuthConfigured(env, p) ? "Needs our TikTok app: secrets TIKTOK_OAUTH_CLIENT_KEY and TIKTOK_OAUTH_CLIENT_SECRET." : openSocials(env, s, false).includes(p) ? "Open for paying customers." : "Works for you. Open it for customers after the platform approves our app."})),
    ];
    return json({switches:s, free_left:await spotsLeft(env, s), need, users, plans:PLANS, packs:PACKS, tasks, cost, usd_today:await customerUsdToday(env)});
  }
  if (path === "/api/goclip-saas/switches" && method === "POST") return json({switches:await saveSwitches(env, await request.json().catch(() => ({})))});
  const act = path.match(/^\/api\/goclip-saas\/users\/([A-Za-z0-9-]+)\/(block|credit|plan)$/);
  if (act && method === "POST") {
    const body = await request.json().catch(() => ({}));
    const user = await env.DB.prepare("SELECT id FROM goclip_users WHERE id=?").bind(act[1]).first();
    if (!user) return fail("no such customer", 404);
    if (act[2] === "block") { PASSED.delete(user.id); await env.DB.prepare("UPDATE goclip_users SET blocked=? WHERE id=?").bind(body.on ? 1 : 0, user.id).run(); return json({ok:true}); }
    if (act[2] === "plan") {            // a plan as a gift, also how the owner sees GoClip as a paying customer
      const plan = PLANS[body.plan]?.price ? body.plan : "";
      await env.DB.prepare("UPDATE goclip_users SET gift_plan=? WHERE id=?").bind(plan, user.id).run();
      return json({ok:true, plan});
    }
    const minutes = Math.min(5000, Math.max(0, Math.round(Number(body.minutes) || 0)));
    if (!minutes) return fail("Give minutes");
    await grant(env, user.id, "gift:" + crypto.randomUUID(), {minutes, source:"From GOLIDE"});
    return json({ok:true});
  }
  return fail("not found", 404);
}
