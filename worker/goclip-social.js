// A GoClip customer's own social accounts (owner 2026-12-25: "they don't need to be entering keys, just connect the social through
// login and authorize... only one account per social... only YouTube, IG and TikTok"). Paid plans only.
//
// The same sign-in apps as Studio's (social-oauth.js), with the customer's tokens in a table of their own: one row per customer and
// platform, sealed like Studio's. Nothing here ever reads or writes Studio's accounts or the owner's GoClip accounts.
// Posts go out from this Worker (no GitHub, no machine): YouTube takes the file, Instagram fetches it from a one-post address,
// TikTok puts it in the person's TikTok inbox and they press Post there.

import { once } from "./schema-once.js";
import {clientId, clientSecret, seal, openToken, socialOAuthConfigured, instagramCallback, youtubeCallback, refreshInstagram, refreshYouTube} from "./social-oauth.js";

const text = (v) => String(v ?? "").trim();
const now = () => new Date().toISOString();
const APP = "https://golidee.com/goclip/app";
const CALLBACK = (p) => `https://studio.golidee.com/api/oauth/${p}/callback`;
export const SOCIALS = ["youtube", "instagram", "tiktok"];
const NAME = {youtube:"YouTube", instagram:"Instagram", tiktok:"TikTok"};
const YT_SCOPES = "https://www.googleapis.com/auth/youtube.upload https://www.googleapis.com/auth/youtube.readonly";      // only what posting needs
const POSTS_A_DAY = 10;                  // one customer, one platform
const YOUTUBE_A_DAY = 70;                // all customers: YouTube lets our app upload 100 videos a day and Studio's own come first
const IG = "https://graph.instagram.com/v23.0";
const FORM = {"content-type":"application/x-www-form-urlencoded"};

export const ensureCustomerSocial = once("ensureCustomerSocial", async (db) => {
  await db.prepare(`CREATE TABLE IF NOT EXISTS goclip_user_accounts (owner_id TEXT NOT NULL, platform TEXT NOT NULL, access_token_enc TEXT NOT NULL,
    refresh_token_enc TEXT NOT NULL DEFAULT '', expires_at TEXT NOT NULL DEFAULT '', scope TEXT NOT NULL DEFAULT '', account_id TEXT NOT NULL,
    account_label TEXT NOT NULL DEFAULT '', updated_at TEXT NOT NULL, PRIMARY KEY (owner_id, platform))`).run();
  await db.prepare(`CREATE TABLE IF NOT EXISTS goclip_user_oauth (state TEXT PRIMARY KEY, owner_id TEXT NOT NULL, platform TEXT NOT NULL,
    browser TEXT NOT NULL, expires_at TEXT NOT NULL)`).run();
  for (const c of ["owner_id", "remote_id", "media_token"]) try { await db.prepare(`ALTER TABLE goclip_posts ADD COLUMN ${c} TEXT NOT NULL DEFAULT ''`).run(); } catch {}
});
const random = (n = 24) => [...crypto.getRandomValues(new Uint8Array(n))].map((b) => b.toString(16).padStart(2, "0")).join("");
async function sha(v) { return [...new Uint8Array(await crypto.subtle.digest("SHA-256", new TextEncoder().encode(v)))].map((b) => b.toString(16).padStart(2, "0")).join(""); }

export async function customerAccounts(env, owner) {
  await ensureCustomerSocial(env.DB);
  return ((await env.DB.prepare("SELECT platform,account_label FROM goclip_user_accounts WHERE owner_id=? ORDER BY platform").bind(owner).all()).results || [])
    .map((r) => ({id:"mine:" + r.platform, platform:r.platform, label:text(r.account_label) || NAME[r.platform], studio:false}));
}

// ------------------------------------------------------------------------------------------------ sign in
export async function startCustomerOauth(env, owner, platform) {
  if (!SOCIALS.includes(platform) || !socialOAuthConfigured(env, platform)) throw new Error("That account cannot be connected yet");
  await ensureCustomerSocial(env.DB);
  const state = "gcu_" + random(), browser = random();
  await env.DB.prepare("DELETE FROM goclip_user_oauth WHERE expires_at<?").bind(now()).run();
  await env.DB.prepare("INSERT INTO goclip_user_oauth (state,owner_id,platform,browser,expires_at) VALUES (?,?,?,?,?)")
    .bind(state, owner, platform, await sha(browser), new Date(Date.now() + 10 * 60e3).toISOString()).run();
  const common = {response_type:"code", redirect_uri:CALLBACK(platform), state}, app = clientId(env, platform);
  const to = platform === "youtube" ? "https://accounts.google.com/o/oauth2/v2/auth?" + new URLSearchParams({...common, client_id:app, scope:YT_SCOPES, access_type:"offline", prompt:"select_account consent"})
    : platform === "instagram" ? "https://www.instagram.com/oauth/authorize?" + new URLSearchParams({...common, client_id:app, scope:"instagram_business_basic,instagram_business_content_publish", enable_fb_login:"0", force_authentication:"1"})
    : "https://www.tiktok.com/v2/auth/authorize/?" + new URLSearchParams({...common, client_key:app, scope:"user.info.basic,video.upload"});
  // The sign-in must come back to the browser that started it. Without this, somebody could send their own sign-in address to a
  // stranger and end up with the stranger's channel in their GoClip.
  return new Response(null, {status:302, headers:{location:to, "cache-control":"no-store",
    "set-cookie":`goclip-connect=${browser}; Domain=golidee.com; Path=/; Max-Age=600; Secure; HttpOnly; SameSite=Lax`}});
}
const back = (platform, how) => Response.redirect(`${APP}?provider=${platform}&oauth=${how}`, 302);
/** The answer to a customer's sign-in, or null when the sign-in is Studio's own. mayPost(owner) says whether they still pay. */
export async function customerCallback(env, platform, url, request, mayPost) {
  const state = text(url.searchParams.get("state"));
  if (!state.startsWith("gcu_")) return platform === "tiktok" ? back(platform, "expired") : null;
  await ensureCustomerSocial(env.DB);
  const row = await env.DB.prepare("SELECT * FROM goclip_user_oauth WHERE state=?").bind(state).first();
  await env.DB.prepare("DELETE FROM goclip_user_oauth WHERE state=?").bind(state).run();
  const browser = ((request.headers.get("cookie") || "").match(/(?:^|;\s*)goclip-connect=([a-f0-9]+)/) || [])[1] || "";
  if (!row || row.platform !== platform || row.expires_at < now() || !browser || await sha(browser) !== row.browser) return back(platform, "expired");
  if (url.searchParams.get("error")) return back(platform, "cancelled");
  if (!await mayPost(row.owner_id)) return back(platform, "plan");
  try {
    const code = text(url.searchParams.get("code"));
    const d = platform === "youtube" ? await youtubeCallback(env, code, "customer") : platform === "instagram" ? await instagramCallback(env, code) : await tiktokCallback(env, code);
    await env.DB.prepare(`INSERT INTO goclip_user_accounts (owner_id,platform,access_token_enc,refresh_token_enc,expires_at,scope,account_id,account_label,updated_at) VALUES (?,?,?,?,?,?,?,?,?)
      ON CONFLICT(owner_id,platform) DO UPDATE SET access_token_enc=excluded.access_token_enc, refresh_token_enc=excluded.refresh_token_enc, expires_at=excluded.expires_at,
      scope=excluded.scope, account_id=excluded.account_id, account_label=excluded.account_label, updated_at=excluded.updated_at`)
      .bind(row.owner_id, platform, await seal(env, platform, d.accessToken), d.refreshToken ? await seal(env, platform, d.refreshToken) : "", text(d.expiresAt), text(d.scope), text(d.accountId), text(d.accountLabel).slice(0, 80), now()).run();
    return back(platform, "connected");
  } catch (e) {
    console.error("goclip connect", platform, text(e?.message || e).slice(0, 200));
    return back(platform, "error");
  }
}
const tiktokApp = (env) => ({client_key:clientId(env, "tiktok"), client_secret:clientSecret(env, "tiktok")});
async function tiktokToken(env, params) {
  const r = await fetch("https://open.tiktokapis.com/v2/oauth/token/", {method:"POST", headers:FORM, body:new URLSearchParams({...tiktokApp(env), ...params})});
  const d = await r.json().catch(() => ({}));
  if (!r.ok || !text(d.access_token)) throw new Error("TikTok did not give access: " + text(d.error_description || d.error || r.status));
  return {accessToken:d.access_token, refreshToken:d.refresh_token, scope:d.scope, accountId:d.open_id, expiresAt:new Date(Date.now() + Number(d.expires_in || 86400) * 1000).toISOString()};
}
async function tiktokCallback(env, code) {
  const t = await tiktokToken(env, {grant_type:"authorization_code", code, redirect_uri:CALLBACK("tiktok")});
  if (!text(t.scope).includes("video.upload")) throw new Error("TikTok: the permission to send videos was not given");
  const me = await fetch("https://open.tiktokapis.com/v2/user/info/?fields=open_id,display_name", {headers:{authorization:"Bearer " + t.accessToken}}).then((r) => r.json()).catch(() => ({}));
  return {...t, accountLabel:text(me?.data?.user?.display_name) || "TikTok"};
}
export async function disconnectCustomer(env, owner, platform = "") {
  await ensureCustomerSocial(env.DB);
  const rows = (await env.DB.prepare("SELECT * FROM goclip_user_accounts WHERE owner_id=?").bind(owner).all()).results || [];
  for (const row of rows.filter((r) => !platform || r.platform === platform)) {
    // our access is given back to the platform too, not only forgotten here
    try {
      if (row.platform === "youtube") await fetch("https://oauth2.googleapis.com/revoke", {method:"POST", headers:FORM, body:new URLSearchParams({token:await openToken(env, "youtube", row.refresh_token_enc || row.access_token_enc)})});
      if (row.platform === "tiktok") await fetch("https://open.tiktokapis.com/v2/oauth/revoke/", {method:"POST", headers:FORM, body:new URLSearchParams({...tiktokApp(env), token:await openToken(env, "tiktok", row.access_token_enc)})});
    } catch {}
    await env.DB.prepare("DELETE FROM goclip_user_accounts WHERE owner_id=? AND platform=?").bind(owner, row.platform).run();
    await env.DB.prepare("UPDATE goclip_posts SET status='failed', error='The account was disconnected' WHERE owner_id=? AND platform=? AND status='queued'").bind(owner, row.platform).run();
  }
}
async function access(env, post) {
  const row = await env.DB.prepare("SELECT * FROM goclip_user_accounts WHERE owner_id=? AND platform=?").bind(post.owner_id, post.platform).first();
  if (!row) throw new Error(`Connect ${NAME[post.platform]} again`);
  const store = async (_env, enc, expires) => { await env.DB.prepare("UPDATE goclip_user_accounts SET access_token_enc=?, expires_at=?, updated_at=? WHERE owner_id=? AND platform=?").bind(enc, expires, now(), row.owner_id, row.platform).run(); };
  try {
    if (row.platform === "youtube") return {token:(await refreshYouTube(env, row, store)).access, id:row.account_id};
    if (row.platform === "instagram") return {token:(await refreshInstagram(env, row, store)).access, id:row.account_id};
    if (Date.parse(row.expires_at) > Date.now() + 5 * 60e3) return {token:await openToken(env, "tiktok", row.access_token_enc), id:row.account_id};
    const t = await tiktokToken(env, {grant_type:"refresh_token", refresh_token:await openToken(env, "tiktok", row.refresh_token_enc)});
    await env.DB.prepare("UPDATE goclip_user_accounts SET access_token_enc=?, refresh_token_enc=?, expires_at=?, updated_at=? WHERE owner_id=? AND platform='tiktok'")
      .bind(await seal(env, "tiktok", t.accessToken), await seal(env, "tiktok", t.refreshToken), t.expiresAt, now(), row.owner_id).run();
    return {token:t.accessToken, id:row.account_id};
  } catch { throw new Error(`${NAME[row.platform]} ended our access. Connect it again.`); }
}

// ------------------------------------------------------------------------------------------------ posting
const today = () => now().slice(0, 10);
/** Why this customer may not post there today ("" when they may). */
export async function postRefused(env, owner, platform, more = 1) {
  const r = await env.DB.prepare("SELECT COUNT(*) n FROM goclip_posts WHERE owner_id=? AND platform=? AND status<>'failed' AND created_at>=?").bind(owner, platform, today()).first();
  return Number(r?.n || 0) + more > POSTS_A_DAY ? `${NAME[platform]}: ${POSTS_A_DAY} clips a day is the most. Post the rest tomorrow.` : "";
}
const said = async (r) => { const t = await r.text().catch(() => ""); try { const j = JSON.parse(t); return text(j?.error?.message || j?.error?.code || j?.error_description || j?.error).slice(0, 200) || String(r.status); } catch { return String(r.status); } };
async function clipFile(env, post) {
  const file = await env.MEDIA.get(post.video_key);
  if (!file) throw new Error("The clip's file is gone (clips are kept 3 days)");
  return file;
}
async function toYouTube(env, post, me) {
  const file = await clipFile(env, post);
  let tags = []; try { tags = (JSON.parse(post.meta || "{}").tags || []).slice(0, 15); } catch {}
  const open = await fetch("https://www.googleapis.com/upload/youtube/v3/videos?uploadType=resumable&part=snippet,status", {method:"POST",
    headers:{authorization:"Bearer " + me.token, "content-type":"application/json; charset=UTF-8", "x-upload-content-type":"video/mp4", "x-upload-content-length":String(file.size)},
    body:JSON.stringify({snippet:{title:post.title.replace(/[<>]/g, "").slice(0, 100) || "Clip", description:post.caption.replace(/[<>]/g, "").slice(0, 4900), categoryId:"22", tags}, status:{privacyStatus:"public", selfDeclaredMadeForKids:false}})});
  if (!open.ok) throw new Error("YouTube: " + await said(open));
  const sent = await fetch(open.headers.get("location"), {method:"PUT", headers:{"content-type":"video/mp4"}, body:await file.arrayBuffer()});
  if (!sent.ok) throw new Error("YouTube: " + await said(sent));
  const v = await sent.json();
  return {url:`https://youtube.com/shorts/${v.id}`, content_id:v.id, note:v?.status?.privacyStatus === "private" ? "YouTube made it private" : ""};
}
// Instagram works on the file for a minute or two: the first visit hands it over, a later one publishes it
async function toInstagram(env, post, me) {
  const headers = {authorization:"Bearer " + me.token, "content-type":"application/json"};
  if (!post.remote_id) {
    const token = random();
    await env.DB.prepare("UPDATE goclip_posts SET media_token=? WHERE id=?").bind(await sha(token), post.id).run();
    const r = await fetch(`${IG}/${me.id}/media`, {method:"POST", headers, body:JSON.stringify({media_type:"REELS", video_url:`https://studio.golidee.com/api/public/goclip-clip/${token}.mp4`, caption:post.caption.slice(0, 2200), share_to_feed:true})});
    if (!r.ok) throw new Error("Instagram: " + await said(r));
    await env.DB.prepare("UPDATE goclip_posts SET remote_id=?, updated_at=? WHERE id=?").bind(text((await r.json()).id), now(), post.id).run();
    return null;
  }
  const s = await fetch(`${IG}/${post.remote_id}?fields=status_code,status`, {headers});
  if (!s.ok) throw new Error("Instagram: " + await said(s));
  const state = await s.json();
  if (state.status_code === "IN_PROGRESS") {
    if (Date.now() - Date.parse(post.created_at) > 60 * 60e3) throw new Error("Instagram did not finish with the video in an hour. Try again.");
    return null;
  }
  if (state.status_code !== "FINISHED") throw new Error("Instagram did not take the video: " + (text(state.status).slice(0, 160) || state.status_code));
  const p = await fetch(`${IG}/${me.id}/media_publish`, {method:"POST", headers, body:JSON.stringify({creation_id:post.remote_id})});
  if (!p.ok) throw new Error("Instagram: " + await said(p));
  const id = text((await p.json()).id), link = await fetch(`${IG}/${id}?fields=permalink`, {headers}).then((r) => r.json()).catch(() => ({}));
  return {url:text(link.permalink), content_id:id};
}
async function toTikTok(env, post, me) {
  const file = await clipFile(env, post);
  if (file.size > 64e6) throw new Error("TikTok: the clip is over 64 MB");
  const open = await fetch("https://open.tiktokapis.com/v2/post/publish/inbox/video/init/", {method:"POST", headers:{authorization:"Bearer " + me.token, "content-type":"application/json; charset=UTF-8"},
    body:JSON.stringify({source_info:{source:"FILE_UPLOAD", video_size:file.size, chunk_size:file.size, total_chunk_count:1}})});
  if (!open.ok) throw new Error("TikTok: " + await said(open));
  const got = (await open.json()).data || {};
  const sent = await fetch(got.upload_url, {method:"PUT", headers:{"content-type":"video/mp4", "content-range":`bytes 0-${file.size - 1}/${file.size}`}, body:await file.arrayBuffer()});
  if (!sent.ok) throw new Error("TikTok: " + await said(sent));
  return {url:"", content_id:text(got.publish_id), note:"In your TikTok inbox. Open TikTok to post it."};
}
/** Sends what waits, a few at a time. Runs after a press on Post and once a minute. done(post, result) writes it in Results. */
export async function runCustomerPosts(env, done = async () => {}) {
  await ensureCustomerSocial(env.DB);
  // a visit that died half way: YouTube and TikTok may have the clip already, so it is never sent twice by itself
  await env.DB.prepare(`UPDATE goclip_posts SET status='failed', updated_at=?, error='It stopped half way. Look at the account before you post it again.'
    WHERE owner_id<>'' AND status='posting' AND remote_id='' AND updated_at<?`).bind(now(), new Date(Date.now() - 20 * 60e3).toISOString()).run();
  const yt = Number((await env.DB.prepare("SELECT COUNT(*) n FROM goclip_posts WHERE owner_id<>'' AND platform='youtube' AND status IN ('posting','posted') AND updated_at>=?").bind(today()).first())?.n || 0);
  const rows = (await env.DB.prepare(`SELECT p.*, c.video_key, c.meta FROM goclip_posts p JOIN goclip_clips c ON c.id=p.clip_id
    WHERE p.owner_id<>'' AND (p.status='queued' OR (p.status='posting' AND p.remote_id<>'' AND p.updated_at<?)) ${yt >= YOUTUBE_A_DAY ? "AND p.platform<>'youtube'" : ""}
    ORDER BY p.created_at LIMIT 6`).bind(new Date(Date.now() - 20e3).toISOString()).all()).results || [];
  let sent = 0;
  for (const post of rows) {
    // taken by one visit only, however many run at the same moment
    const mine = await env.DB.prepare("UPDATE goclip_posts SET status='posting', updated_at=? WHERE id=? AND status=? AND updated_at=?").bind(now(), post.id, post.status, post.updated_at).run();
    if (!mine.meta?.changes) continue;
    try {
      const out = await ({youtube:toYouTube, instagram:toInstagram, tiktok:toTikTok}[post.platform])(env, post, await access(env, post));
      if (!out) continue;
      await env.DB.prepare("UPDATE goclip_posts SET status='posted', url=?, error=?, media_token='', updated_at=? WHERE id=?").bind(out.url, out.note || "", now(), post.id).run();
      sent++;
      if (post.platform !== "tiktok") await done(post, out).catch(() => null);
    } catch (e) {
      await env.DB.prepare("UPDATE goclip_posts SET status='failed', error=?, media_token='', updated_at=? WHERE id=?").bind(text(e?.message || e).slice(0, 300), now(), post.id).run();
    }
  }
  return sent;
}
/** The address Instagram fetches one clip from: a long random name, alive only while that post is on its way. */
export async function publicClip(env, url, request) {
  const token = (url.pathname.match(/^\/api\/public\/goclip-clip\/([a-f0-9]{48})\.mp4$/) || [])[1];
  if (!token || !["GET", "HEAD"].includes(request.method)) return new Response("Not found", {status:404});
  await ensureCustomerSocial(env.DB);
  const row = await env.DB.prepare("SELECT c.video_key FROM goclip_posts p JOIN goclip_clips c ON c.id=p.clip_id WHERE p.media_token=? AND p.status='posting'").bind(await sha(token)).first();
  const asked = request.headers.get("range")?.match(/^bytes=(\d+)-(\d*)$/);
  const file = row && await env.MEDIA.get(row.video_key, asked ? {range:{offset:Number(asked[1]), ...(asked[2] ? {length:Number(asked[2]) - Number(asked[1]) + 1} : {})}} : undefined);
  if (!file) return new Response("Not found", {status:404});
  const headers = new Headers({"content-type":"video/mp4", "accept-ranges":"bytes", "cache-control":"no-store", "x-robots-tag":"noindex"});
  if (!asked) { headers.set("content-length", String(file.size)); return new Response(request.method === "HEAD" ? null : file.body, {headers}); }
  const from = Number(asked[1]), to = asked[2] ? Math.min(Number(asked[2]), file.size - 1) : file.size - 1;
  headers.set("content-range", `bytes ${from}-${to}/${file.size}`); headers.set("content-length", String(to - from + 1));
  return new Response(request.method === "HEAD" ? null : file.body, {status:206, headers});
}
