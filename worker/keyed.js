// Platforms that post with a key instead of a sign-in (owner 2026-12-16: "why are they not showing in the connection?").
// The owner pastes each key once on Studio's Connections page; it is sealed in D1 and handed to the posting loop only
// when it runs (/api/engine/keyed-credentials). Keys are never shown again, only "Saved".
import {seal, openToken} from "./social-oauth.js";

export const KEYED = {
  // Owner 2026-12-16: TikTok (no free route to public posts) and Pinterest (app approval, pin images) are upcoming:
  // shown, never asked for keys, never posted to, never flagged.
  tiktok:   {label:"TikTok", upcoming:true, note:"Upcoming. Needs our own audited TikTok app or a paid posting service.",
             fields:[["UPLOAD_POST_API_KEY","Upload-Post API key"],["UPLOAD_POST_USER","Upload-Post user name"]]},
  whop:     {label:"Whop forum", note:"Whop dashboard, Developer: an API key, and the forum's experience ID (exp_...).",
             fields:[["WHOP_API_KEY","Whop API key"],["WHOP_FORUM_EXPERIENCE_ID","Forum experience ID"]]},
  telegram: {label:"Telegram", note:"Make a bot with BotFather and add it to your channel as an admin.",
             fields:[["TELEGRAM_BOT_TOKEN","Bot token"],["TELEGRAM_CHAT_ID","Channel name or chat ID"]]},
  threads:  {label:"Threads", note:"A Threads API access token and your Threads user ID.",
             fields:[["THREADS_ACCESS_TOKEN","Access token"],["THREADS_USER_ID","User ID"]]},
  bluesky:  {label:"Bluesky", note:"Bluesky Settings, App passwords: make one for GOLIDE.",
             fields:[["BLUESKY_HANDLE","Handle"],["BLUESKY_APP_PASSWORD","App password"]]},
  pinterest:{label:"Pinterest", upcoming:true, note:"Upcoming. Comes back once the guides have pin images and Pinterest approves the app.",
             fields:[["PINTEREST_ACCESS_TOKEN","Access token"],["PINTEREST_BOARD_ID","Board ID"]]},
};
const SEAL_AS = "youtube";   // the sealing key comes from an OAuth secret Studio already holds
let ready = false;
async function schema(db) {
  if (ready) return;
  await db.prepare("CREATE TABLE IF NOT EXISTS keyed_platforms (platform TEXT PRIMARY KEY, values_enc TEXT NOT NULL, updated_at TEXT NOT NULL)").run();
  ready = true;
}
const s = (v) => String(v ?? "").trim();

export async function keyedRows(env) {
  await schema(env.DB);
  const rows = ((await env.DB.prepare("SELECT platform,updated_at FROM keyed_platforms").all()).results || []);
  const saved = Object.fromEntries(rows.map((r) => [r.platform, r.updated_at]));
  return Object.entries(KEYED).map(([platform, p]) => ({platform, label:p.label, note:p.note, upcoming:Boolean(p.upcoming),
    fields:p.fields.map(([name, label]) => ({name, label})), saved:Boolean(saved[platform]), updated_at:saved[platform] || null}));
}

export async function saveKeyed(env, platform, values) {
  const p = KEYED[platform];
  if (!p) throw new Error("unknown platform");
  if (p.upcoming) throw new Error(`${p.label} is upcoming`);
  const clean = {};
  for (const [name] of p.fields) {
    const v = s(values?.[name]);
    if (!v) throw new Error("Fill in every box");
    clean[name] = v.slice(0, 2000);
  }
  await schema(env.DB);
  await env.DB.prepare("INSERT OR REPLACE INTO keyed_platforms (platform,values_enc,updated_at) VALUES (?,?,?)")
    .bind(platform, await seal(env, SEAL_AS, JSON.stringify(clean)), new Date().toISOString()).run();
  return {saved:true};
}

export async function removeKeyed(env, platform) {
  await schema(env.DB);
  await env.DB.prepare("DELETE FROM keyed_platforms WHERE platform=?").bind(s(platform)).run();
  return {removed:true};
}

// For the posting loop only (machine route): every saved key under the environment names the adapters read.
export async function keyedCredentials(env) {
  await schema(env.DB);
  const out = {};
  for (const r of ((await env.DB.prepare("SELECT platform,values_enc FROM keyed_platforms").all()).results || [])) {
    if (KEYED[r.platform]?.upcoming) continue;   // upcoming platforms are never handed to the loop
    try { Object.assign(out, JSON.parse(await openToken(env, SEAL_AS, r.values_enc))); } catch { /* unreadable: skipped */ }
  }
  return out;
}

// Threads long-lived tokens last 60 days and can be refreshed once they are a day old (Threads API th_refresh_token).
// Run daily with the health email: a token saved over 6 days ago is swapped for a fresh 60-day one.
export async function refreshThreadsToken(env, now = new Date()) {
  await schema(env.DB);
  const row = await env.DB.prepare("SELECT values_enc,updated_at FROM keyed_platforms WHERE platform='threads'").first();
  if (!row) return {status:"skipped", reason:"not connected"};
  if (now.getTime() - Date.parse(row.updated_at) < 6 * 86400e3) return {status:"skipped", reason:"fresh"};
  const values = JSON.parse(await openToken(env, SEAL_AS, row.values_enc));
  const url = "https://graph.threads.net/refresh_access_token?grant_type=th_refresh_token&access_token=" + encodeURIComponent(values.THREADS_ACCESS_TOKEN);
  const response = await fetch(url);
  const data = await response.json().catch(() => ({}));
  if (!response.ok || !data.access_token) throw new Error(data?.error?.message || `refresh failed (${response.status})`);
  values.THREADS_ACCESS_TOKEN = data.access_token;
  await env.DB.prepare("UPDATE keyed_platforms SET values_enc=?, updated_at=? WHERE platform='threads'")
    .bind(await seal(env, SEAL_AS, JSON.stringify(values)), now.toISOString()).run();
  return {status:"refreshed"};
}
