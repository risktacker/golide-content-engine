// GoClip (owner 2026-12-08): every GoClip button against a real SQLite database (studio.golidee.com/goclip).
import test from "node:test";
import assert from "node:assert/strict";
import { DatabaseSync } from "node:sqlite";
import { handleGoclipApi, handleGoclipMachine } from "../../worker/goclip.js";

function d1() {
  const db = new DatabaseSync(":memory:");
  const clean = (a) => a.map((v) => (v === undefined ? null : typeof v === "boolean" ? (v ? 1 : 0) : v));
  const stmt = (sql, args = []) => ({
    bind: (...a) => stmt(sql, a),
    first: async () => db.prepare(sql).get(...clean(args)) ?? null,
    all: async () => ({ results: db.prepare(sql).all(...clean(args)) }),
    run: async () => { const r = db.prepare(sql).run(...clean(args)); return { meta: { changes: Number(r.changes) } }; },
  });
  db.exec(`CREATE TABLE engine_connections (platform TEXT PRIMARY KEY, connected INTEGER, account_label TEXT,
    external_account_id TEXT, synced_at TEXT, verification_status TEXT, verification_note TEXT)`);
  return { prepare: (sql) => stmt(sql), raw: db };
}

const DB = d1();
const dispatched = [];
globalThis.fetch = async (url, init) => { dispatched.push({ url: String(url), body: init?.body }); return new Response(null, { status: 204 }); };
const env = { DB, GITHUB_DISPATCH_TOKEN: "t", AI: { run: async () => ({ response: { moments: [{ start: 1, end: 40, score: 88, title: "t" }] } }) } };

async function call(handler, method, path, body) {
  const url = new URL("https://studio.golidee.com" + path);
  const res = await handler(new Request(url, { method, body: body === undefined ? undefined : JSON.stringify(body),
    headers: { "content-type": "application/json" } }), env, url);
  return { status: res.status, body: await res.json() };
}

test("Find clips starts a job and the cutting workflow", async () => {
  const r = await call(handleGoclipApi, "POST", "/api/goclip/jobs", { source_url: "https://www.youtube.com/watch?v=abc", max_clips: 5, min_score: 75 });
  assert.equal(r.status, 200);
  const job = DB.raw.prepare("SELECT * FROM goclip_jobs WHERE id=?").get(r.body.id);
  assert.equal(job.max_clips, 5);
  assert.equal(job.min_score, 75);
  assert.match(dispatched.at(-1).url, /goclip\.yml\/dispatches$/);
  assert.equal(JSON.parse(dispatched.at(-1).body).inputs.job_id, r.body.id);
});

test("A job without a link or upload is refused", async () => {
  const r = await call(handleGoclipApi, "POST", "/api/goclip/jobs", {});
  assert.equal(r.status, 400);
});

test("The machine gets moments, stores clips; Keep, Skip and Post work", async () => {
  const { id } = (await call(handleGoclipApi, "POST", "/api/goclip/jobs", { source_url: "https://youtu.be/x" })).body;
  const m = await call(handleGoclipMachine, "POST", "/api/engine/goclip/moments", { id, transcript: "[0.0-2.0] hi", want: 3 });
  assert.equal(m.body.moments[0].score, 88);
  await call(handleGoclipMachine, "POST", "/api/engine/goclip/clips", { job_id: id, clips: [{ n: 1, start: 1, end: 40,
    duration: 39, score: 88, title: "t", video_key: `temp/goclip/${id}/goclip-01.mp4`, thumb_key: `temp/goclip/${id}/goclip-01.jpg` }] });
  await call(handleGoclipMachine, "POST", "/api/engine/goclip/status", { id, status: "done", note: "1 clips" });
  const state = (await call(handleGoclipApi, "GET", "/api/goclip/state")).body;
  const clip = state.clips.find((c) => c.job_id === id);
  assert.equal(state.jobs.find((j) => j.id === id).status, "done");
  assert.equal((await call(handleGoclipApi, "POST", `/api/goclip/clips/${clip.id}/mark`, { mark: "skip" })).body.mark, "skip");
  // posting needs a linked account: add an extra GoClip one straight in the table
  DB.raw.prepare(`INSERT INTO goclip_accounts (id,platform,access_token_enc,account_id,account_label,updated_at)
    VALUES ('a1','youtube','x','UC1','Clips channel','now')`).run();
  const p = await call(handleGoclipApi, "POST", "/api/goclip/post", { clip_ids: [clip.id], account_ids: ["acct:a1"], captions: { [clip.id]: "cap" } });
  assert.equal(p.body.queued, 1);
  assert.match(dispatched.at(-1).url, /goclip-post\.yml\/dispatches$/);
  const next = (await call(handleGoclipMachine, "POST", "/api/engine/goclip/publish/next", {})).body.post;
  assert.equal(next.caption, "cap");
  assert.equal(next.video_key, clip.video_key);
  await call(handleGoclipMachine, "POST", "/api/engine/goclip/publish/report", { id: next.id, status: "posted", url: "https://youtube.com/shorts/1" });
  const after = (await call(handleGoclipApi, "GET", "/api/goclip/state")).body;
  assert.equal(after.posts[0].status, "posted");
  assert.equal(after.accounts.find((a) => a.id === "acct:a1").label, "Clips channel");
  assert.equal((await call(handleGoclipMachine, "POST", "/api/engine/goclip/publish/next", {})).body.post, null);
});

test("Studio's own accounts cannot be removed from GoClip", async () => {
  const r = await call(handleGoclipApi, "POST", "/api/goclip/accounts/remove", { id: "main:youtube" });
  assert.equal(r.status, 400);
});
