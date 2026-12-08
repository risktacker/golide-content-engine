// GoClip (owner 2026-12-08): studio.golidee.com/goclip — paste a link or upload a long video, get clean 9:16 clips
// (no logo, no watermark), mark them and post them to any linked account. The cutting runs on GitHub Actions
// (goclip.yml); the moments are picked and scored here with Cloudflare Workers AI (env.AI, free daily allowance);
// files live in the existing R2 bucket under temp/goclip/ and go with the 72-hour sweep.

import {startSocialOauth, goclipAccountRows, removeGoclipAccount, goclipCredential} from "./social-oauth.js";

const ENGINE_REPO = "risktacker/golide-content-engine";
const MOMENT_MODEL = "@cf/meta/llama-3.3-70b-instruct-fp8-fast";
const PART_LIMIT = 90 * 1024 * 1024;  // under Cloudflare's 100 MB request cap

function text(v) { return String(v ?? "").trim(); }
function nowIso() { return new Date().toISOString(); }
function json(data, status = 200) {
  return new Response(JSON.stringify(data), {status, headers:{"content-type":"application/json; charset=utf-8","cache-control":"no-store"}});
}
function fail(message, status = 400) { return json({error:message}, status); }

let ready = false;
export async function ensureGoclipSchema(db) {
  if (ready) return;
  for (const sql of [
    `CREATE TABLE IF NOT EXISTS goclip_jobs (id TEXT PRIMARY KEY, title TEXT NOT NULL DEFAULT '', source_url TEXT NOT NULL DEFAULT '',
      upload_key TEXT NOT NULL DEFAULT '', status TEXT NOT NULL, note TEXT NOT NULL DEFAULT '', max_clips INTEGER NOT NULL DEFAULT 10,
      min_score INTEGER NOT NULL DEFAULT 70, created_at TEXT NOT NULL, updated_at TEXT NOT NULL)`,
    `CREATE TABLE IF NOT EXISTS goclip_clips (id TEXT PRIMARY KEY, job_id TEXT NOT NULL, n INTEGER NOT NULL, start_s REAL NOT NULL,
      end_s REAL NOT NULL, duration REAL NOT NULL, score INTEGER NOT NULL, title TEXT NOT NULL DEFAULT '', hook TEXT NOT NULL DEFAULT '',
      reason TEXT NOT NULL DEFAULT '', video_key TEXT NOT NULL, thumb_key TEXT NOT NULL DEFAULT '', mark TEXT NOT NULL DEFAULT 'new',
      created_at TEXT NOT NULL, UNIQUE(job_id, n))`,
    `CREATE TABLE IF NOT EXISTS goclip_posts (id TEXT PRIMARY KEY, clip_id TEXT NOT NULL, account_id TEXT NOT NULL, platform TEXT NOT NULL,
      account_label TEXT NOT NULL DEFAULT '', title TEXT NOT NULL DEFAULT '', caption TEXT NOT NULL DEFAULT '', status TEXT NOT NULL,
      url TEXT NOT NULL DEFAULT '', error TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL, updated_at TEXT NOT NULL)`,
  ]) await db.prepare(sql).run();
  try { await db.prepare("ALTER TABLE goclip_clips ADD COLUMN grades TEXT NOT NULL DEFAULT '{}'").run(); } catch {}
  ready = true;
}

async function dispatch(env, workflow, inputs = {}) {
  const token = env.GITHUB_DISPATCH_TOKEN;
  if (!token) throw new Error("GITHUB_DISPATCH_TOKEN is not set in Studio");
  const res = await fetch(`https://api.github.com/repos/${ENGINE_REPO}/actions/workflows/${workflow}/dispatches`, {
    method:"POST",
    headers:{"Authorization":`Bearer ${token}`,"Accept":"application/vnd.github+json",
      "X-GitHub-Api-Version":"2022-11-28","User-Agent":"golide-goclip"},
    body:JSON.stringify({ref:"main", inputs}),
  });
  if (!res.ok) throw new Error(`GitHub refused to start ${workflow} (${res.status})`);
}

function youtubeLink(value) {
  const v = text(value);
  if (!v) return "";
  let u;
  try { u = new URL(v); } catch { throw new Error("That is not a link"); }
  if (!/^https?:$/.test(u.protocol)) throw new Error("That is not a web link");
  return u.toString();
}

// Clips live 3 days, like Opus Clip's own free plan and the same 72 hours Studio's sweep clears R2 on. A card leaves
// with its files, so the page never shows a clip that is gone; a clip still waiting to be posted stays.
const KEEP_HOURS = 72;
async function expire(env) {
  const cutoff = new Date(Date.now() - KEEP_HOURS * 3600e3).toISOString();
  const pending = "SELECT clip_id FROM goclip_posts WHERE status IN ('queued','posting')";
  await env.DB.prepare(`DELETE FROM goclip_posts WHERE clip_id IN (SELECT id FROM goclip_clips WHERE created_at<? AND id NOT IN (${pending}))`).bind(cutoff).run();
  await env.DB.prepare(`DELETE FROM goclip_clips WHERE created_at<? AND id NOT IN (${pending})`).bind(cutoff).run();
  await env.DB.prepare(`DELETE FROM goclip_jobs WHERE updated_at<? AND status IN ('done','failed')
    AND id NOT IN (SELECT job_id FROM goclip_clips)`).bind(cutoff).run();
}

async function state(env) {
  await expire(env);
  const accounts = await goclipAccountRows(env);
  const jobs = (await env.DB.prepare("SELECT * FROM goclip_jobs ORDER BY created_at DESC LIMIT 25").all()).results || [];
  const ids = jobs.map((j) => j.id);
  let clips = [], posts = [];
  if (ids.length) {
    const marks = ids.map(() => "?").join(",");
    clips = (await env.DB.prepare(`SELECT * FROM goclip_clips WHERE job_id IN (${marks}) ORDER BY job_id, n`).bind(...ids).all()).results || [];
    const clipIds = clips.map((c) => c.id);
    if (clipIds.length) {
      posts = (await env.DB.prepare(`SELECT id,clip_id,account_id,platform,account_label,status,url,error,updated_at FROM goclip_posts
        WHERE clip_id IN (${clipIds.map(() => "?").join(",")}) ORDER BY created_at`).bind(...clipIds).all()).results || [];
    }
  }
  return {accounts, jobs, clips, posts, keep_hours:KEEP_HOURS, ai:Boolean(env.AI), dispatch:Boolean(env.GITHUB_DISPATCH_TOKEN)};
}

// ---------------------------------------------------------------- the page's API (owner signed in)

export async function handleGoclipApi(request, env, url) {
  await ensureGoclipSchema(env.DB);
  const path = url.pathname, method = request.method;

  if (path === "/api/goclip/state" && method === "GET") return json(await state(env));

  const connect = path.match(/^\/api\/goclip\/oauth\/(youtube|instagram|linkedin)$/);
  if (connect && method === "GET") {
    try { return Response.redirect(await startSocialOauth(env, connect[1], "goclip"), 302); }
    catch (e) { return fail(e?.message || String(e), 503); }
  }
  if (path === "/api/goclip/accounts/remove" && method === "POST") {
    const body = await request.json().catch(() => ({}));
    try { return json(await removeGoclipAccount(env, body.id)); } catch (e) { return fail(e.message); }
  }

  // Upload a long video straight into R2 in parts (a single request is capped at 100 MB by Cloudflare).
  if (path === "/api/goclip/upload/start" && method === "POST") {
    if (!env.MEDIA) return fail("R2 is not bound", 503);
    const body = await request.json().catch(() => ({}));
    const name = text(body.filename).replace(/[^A-Za-z0-9._-]+/g, "-").slice(-80) || "video.mp4";
    const key = `temp/goclip/source/${crypto.randomUUID()}-${name}`;
    const upload = await env.MEDIA.createMultipartUpload(key, {httpMetadata:{contentType:text(body.type) || "video/mp4"}});
    return json({key, upload_id:upload.uploadId, part_size:PART_LIMIT});
  }
  if (path === "/api/goclip/upload/part" && method === "PUT") {
    const key = text(url.searchParams.get("key")), id = text(url.searchParams.get("upload_id"));
    const n = Number(url.searchParams.get("part"));
    if (!key.startsWith("temp/goclip/source/") || !id || !Number.isInteger(n) || n < 1) return fail("bad part");
    if (!request.body) return fail("empty part");
    const upload = env.MEDIA.resumeMultipartUpload(key, id);
    const part = await upload.uploadPart(n, request.body);
    return json({part_number:part.partNumber, etag:part.etag});
  }
  if (path === "/api/goclip/upload/complete" && method === "POST") {
    const body = await request.json().catch(() => ({}));
    const key = text(body.key);
    if (!key.startsWith("temp/goclip/source/")) return fail("bad upload");
    const upload = env.MEDIA.resumeMultipartUpload(key, text(body.upload_id));
    const parts = (body.parts || []).map((p) => ({partNumber:Number(p.part_number), etag:text(p.etag)}));
    await upload.complete(parts);
    return json({key});
  }

  if (path === "/api/goclip/jobs" && method === "POST") {
    const body = await request.json().catch(() => ({}));
    let link;
    try { link = youtubeLink(body.source_url); } catch (e) { return fail(e.message); }
    const uploadKey = text(body.upload_key);
    if (!link && !uploadKey) return fail("Paste a link or upload a video");
    if (uploadKey && !uploadKey.startsWith("temp/goclip/source/")) return fail("bad upload");
    const id = crypto.randomUUID().slice(0, 12);
    const at = nowIso();
    // Like Opus Clip, the number of clips follows the video's length (decided by the engine); 0 = automatic.
    const maxClips = 0;
    const minScore = 0;
    await env.DB.prepare(`INSERT INTO goclip_jobs (id,title,source_url,upload_key,status,note,max_clips,min_score,created_at,updated_at)
      VALUES (?,?,?,?,'queued','',?,?,?,?)`).bind(id, text(body.title).slice(0, 120) || (link || uploadKey.split("/").pop()),
      link, uploadKey, maxClips, minScore, at, at).run();
    try { await dispatch(env, "goclip.yml", {job_id:id}); }
    catch (e) {
      await env.DB.prepare("UPDATE goclip_jobs SET status='failed', note=?, updated_at=? WHERE id=?").bind(e.message, nowIso(), id).run();
      return fail(e.message, 503);
    }
    return json({id});
  }
  const rerun = path.match(/^\/api\/goclip\/jobs\/([A-Za-z0-9-]+)\/run$/);
  if (rerun && method === "POST") {
    const job = await env.DB.prepare("SELECT id FROM goclip_jobs WHERE id=?").bind(rerun[1]).first();
    if (!job) return fail("job not found", 404);
    await env.DB.prepare("DELETE FROM goclip_clips WHERE job_id=? AND id NOT IN (SELECT clip_id FROM goclip_posts)").bind(job.id).run();
    await env.DB.prepare("UPDATE goclip_jobs SET status='queued', note='', updated_at=? WHERE id=?").bind(nowIso(), job.id).run();
    try { await dispatch(env, "goclip.yml", {job_id:job.id}); } catch (e) { return fail(e.message, 503); }
    return json({id:job.id});
  }
  const remove = path.match(/^\/api\/goclip\/jobs\/([A-Za-z0-9-]+)\/delete$/);
  if (remove && method === "POST") {
    const clips = (await env.DB.prepare("SELECT video_key,thumb_key FROM goclip_clips WHERE job_id=?").bind(remove[1]).all()).results || [];
    const job = await env.DB.prepare("SELECT upload_key FROM goclip_jobs WHERE id=?").bind(remove[1]).first();
    const keys = clips.flatMap((c) => [c.video_key, c.thumb_key]).filter(Boolean);
    if (job?.upload_key) keys.push(job.upload_key);
    if (env.MEDIA && keys.length) await env.MEDIA.delete(keys);
    await env.DB.prepare("DELETE FROM goclip_posts WHERE clip_id IN (SELECT id FROM goclip_clips WHERE job_id=?)").bind(remove[1]).run();
    await env.DB.prepare("DELETE FROM goclip_clips WHERE job_id=?").bind(remove[1]).run();
    await env.DB.prepare("DELETE FROM goclip_jobs WHERE id=?").bind(remove[1]).run();
    return json({deleted:true});
  }

  const drop = path.match(/^\/api\/goclip\/clips\/([A-Za-z0-9-]+)\/delete$/);
  if (drop && method === "POST") {
    const clip = await env.DB.prepare("SELECT video_key,thumb_key FROM goclip_clips WHERE id=?").bind(drop[1]).first();
    if (!clip) return fail("clip not found", 404);
    const busy = await env.DB.prepare("SELECT id FROM goclip_posts WHERE clip_id=? AND status IN ('queued','posting')").bind(drop[1]).first();
    if (busy) return fail("This clip is still being posted");
    if (env.MEDIA) await env.MEDIA.delete([clip.video_key, clip.thumb_key].filter(Boolean));
    await env.DB.prepare("DELETE FROM goclip_posts WHERE clip_id=?").bind(drop[1]).run();
    await env.DB.prepare("DELETE FROM goclip_clips WHERE id=?").bind(drop[1]).run();
    return json({deleted:true});
  }
  const mark = path.match(/^\/api\/goclip\/clips\/([A-Za-z0-9-]+)\/mark$/);
  if (mark && method === "POST") {
    const body = await request.json().catch(() => ({}));
    const value = ["keep","skip","new"].includes(text(body.mark)) ? text(body.mark) : "new";
    await env.DB.prepare("UPDATE goclip_clips SET mark=? WHERE id=?").bind(value, mark[1]).run();
    return json({mark:value});
  }

  if (path === "/api/goclip/post" && method === "POST") {
    const body = await request.json().catch(() => ({}));
    const clipIds = (body.clip_ids || []).map(text).filter(Boolean);
    const accountIds = (body.account_ids || []).map(text).filter(Boolean);
    if (!clipIds.length || !accountIds.length) return fail("Pick at least one clip and one account");
    const accounts = new Map((await goclipAccountRows(env)).map((a) => [a.id, a]));
    const captions = body.captions || {};
    const at = nowIso();
    let queued = 0;
    for (const clipId of clipIds) {
      const clip = await env.DB.prepare("SELECT id,title FROM goclip_clips WHERE id=?").bind(clipId).first();
      if (!clip) continue;
      const caption = text(captions[clipId] ?? body.caption ?? clip.title).slice(0, 2200);
      for (const accountId of accountIds) {
        const account = accounts.get(accountId);
        if (!account) continue;
        await env.DB.prepare(`INSERT INTO goclip_posts (id,clip_id,account_id,platform,account_label,title,caption,status,created_at,updated_at)
          VALUES (?,?,?,?,?,?,?,'queued',?,?)`).bind(crypto.randomUUID(), clipId, accountId, account.platform, account.label,
          text(clip.title).slice(0, 100), caption, at, at).run();
        queued += 1;
      }
      await env.DB.prepare("UPDATE goclip_clips SET mark='keep' WHERE id=?").bind(clipId).run();
    }
    if (!queued) return fail("Nothing to post");
    try { await dispatch(env, "goclip-post.yml"); } catch (e) { return fail(e.message, 503); }
    return json({queued});
  }

  // Clip files for the page (preview, download). Range requests so the phone's player can seek.
  if (path === "/api/goclip/file" && method === "GET") {
    const key = text(url.searchParams.get("key"));
    if (!key.startsWith("temp/goclip/") || key.includes("..")) return fail("bad key");
    const range = request.headers.get("range");
    let options;
    const m = range && range.match(/bytes=(\d*)-(\d*)/);
    if (m) {
      const start = m[1] ? Number(m[1]) : undefined, end = m[2] ? Number(m[2]) : undefined;
      options = {range: start === undefined ? {suffix:end} : (end === undefined ? {offset:start} : {offset:start, length:end - start + 1})};
    }
    const object = await env.MEDIA.get(key, options);
    if (!object) return fail("The file is gone (clips are kept 72 hours)", 404);
    const headers = new Headers({"content-type":object.httpMetadata?.contentType || "application/octet-stream",
      "accept-ranges":"bytes", "cache-control":"private, max-age=3600"});
    if (url.searchParams.get("download")) headers.set("content-disposition", `attachment; filename="${key.split("/").pop()}"`);
    if (options && object.range) {
      const offset = object.range.offset ?? (object.size - object.range.suffix);
      const length = object.range.length ?? (object.size - offset);
      headers.set("content-range", `bytes ${offset}-${offset + length - 1}/${object.size}`);
      headers.set("content-length", String(length));
      return new Response(object.body, {status:206, headers});
    }
    headers.set("content-length", String(object.size));
    return new Response(object.body, {headers});
  }

  return fail("not found", 404);
}

// ---------------------------------------------------------------- the machine's API (GitHub Actions)

const MOMENT_PROMPT = `You are the editor of a clipping channel. From the transcript of a long video, pick the moments that
will work as stand-alone vertical clips (TikTok, YouTube Shorts, Instagram Reels) of 30 to 60 seconds.

A good moment:
- opens with a strong hook in its first sentence (a bold claim, a question, a surprising number, a funny line)
- is one complete thought a stranger understands with no context from the rest of the video
- has a payoff: a lesson, a punchline, a strong opinion, a memorable quote, a story with an ending
- never mocks, misquotes or shows the speaker in a bad light, and is not cut to change what they meant

Each transcript line is "[start-end] words" in seconds. Use only those times: a moment starts on a line's start and
ends on a line's end, and runs 30 to 60 seconds.

Grade each moment the way Opus Clip's Virality Score does, each part 0-99 (90+ only for the truly best):
- hook: does the opening grab attention in the first seconds and tie straight to what the clip is about?
- flow: does it run logically from one part to the next and end on a satisfying conclusion (no cut-off thought)?
- value: does it give the viewer something (a lesson, a laugh, an emotion) and make a personal connection?
- trend: does the topic match what audiences care about and talk about right now?
Return JSON only: {"moments":[{"start":12.3,"end":55.1,"hook":88,"flow":82,"value":85,"trend":70,
"title":"short catchy caption for the post","hook_line":"the opening line","reason":"why it works in a few words"}]}.
Give up to WANT moments, best first, no overlaps.`;

async function findMoments(env, transcript, want) {
  if (!env.AI) throw new Error("Workers AI is not bound to Studio (wrangler.jsonc \"ai\")");
  const answer = await env.AI.run(MOMENT_MODEL, {
    messages:[
      {role:"system", content:MOMENT_PROMPT.replace("WANT", String(want))},
      {role:"user", content:transcript.slice(0, 60000)},
    ],
    max_tokens:2500,
    temperature:0.3,
    response_format:{type:"json_object"},
  });
  const raw = answer?.response;
  if (raw && typeof raw === "object") return raw;
  const s = text(raw);
  const start = s.indexOf("{"), end = s.lastIndexOf("}");
  if (start < 0 || end <= start) throw new Error("the moment finder gave no JSON");
  return JSON.parse(s.slice(start, end + 1));
}

export async function handleGoclipMachine(request, env, url) {
  await ensureGoclipSchema(env.DB);
  const path = url.pathname, method = request.method;
  if (path === "/api/engine/goclip/job" && method === "GET") {
    const job = await env.DB.prepare("SELECT * FROM goclip_jobs WHERE id=?").bind(text(url.searchParams.get("id"))).first();
    return job ? json(job) : fail("job not found", 404);
  }
  if (path === "/api/engine/goclip/status" && method === "POST") {
    const body = await request.json();
    await env.DB.prepare("UPDATE goclip_jobs SET status=?, note=?, updated_at=? WHERE id=?")
      .bind(text(body.status).slice(0, 40), text(body.note).slice(0, 400), nowIso(), text(body.id)).run();
    return json({ok:true});
  }
  if (path === "/api/engine/goclip/moments" && method === "POST") {
    const body = await request.json();
    try {
      return json(await findMoments(env, text(body.transcript), Math.max(1, Math.min(12, Number(body.want) || 6))));
    } catch (e) { return fail(e?.message || String(e), 502); }
  }
  if (path === "/api/engine/goclip/clips" && method === "POST") {
    const body = await request.json();
    const jobId = text(body.job_id);
    for (const c of body.clips || []) {
      await env.DB.prepare(`INSERT INTO goclip_clips (id,job_id,n,start_s,end_s,duration,score,title,hook,reason,video_key,thumb_key,mark,created_at,grades)
        VALUES (?,?,?,?,?,?,?,?,?,?,?,?,'new',?,?)
        ON CONFLICT(job_id,n) DO UPDATE SET start_s=excluded.start_s,end_s=excluded.end_s,duration=excluded.duration,score=excluded.score,
        title=excluded.title,hook=excluded.hook,reason=excluded.reason,video_key=excluded.video_key,thumb_key=excluded.thumb_key,grades=excluded.grades`)
        .bind(crypto.randomUUID(), jobId, Number(c.n), Number(c.start), Number(c.end), Number(c.duration), Number(c.score) || 0,
          text(c.title).slice(0, 120), text(c.hook).slice(0, 240), text(c.reason).slice(0, 240), text(c.video_key), text(c.thumb_key), nowIso(),
          JSON.stringify(c.grades || {})).run();
    }
    return json({ok:true});
  }
  if (path === "/api/engine/goclip/publish/next" && method === "POST") {
    const row = await env.DB.prepare(`SELECT p.*, c.video_key FROM goclip_posts p JOIN goclip_clips c ON c.id=p.clip_id
      WHERE p.status='queued' ORDER BY p.created_at LIMIT 1`).first();
    if (!row) return json({post:null});
    await env.DB.prepare("UPDATE goclip_posts SET status='posting', updated_at=? WHERE id=? AND status='queued'").bind(nowIso(), row.id).run();
    return json({post:row});
  }
  if (path === "/api/engine/goclip/publish/report" && method === "POST") {
    const body = await request.json();
    await env.DB.prepare("UPDATE goclip_posts SET status=?, url=?, error=?, updated_at=? WHERE id=?")
      .bind(text(body.status) === "posted" ? "posted" : "failed", text(body.url), text(body.error).slice(0, 400), nowIso(), text(body.id)).run();
    return json({ok:true});
  }
  if (path === "/api/engine/goclip/credentials" && method === "GET") {
    try { return json(await goclipCredential(env, url.searchParams.get("account"))); }
    catch (e) { return fail(e?.message || String(e), 503); }
  }
  return fail("not found", 404);
}
