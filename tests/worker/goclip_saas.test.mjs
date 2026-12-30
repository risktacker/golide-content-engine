// GoClip as a service (owner 2026-12-23): two strangers on one database, the money, the queue and the runner's door.
import test from "node:test";
import assert from "node:assert/strict";
import { DatabaseSync } from "node:sqlite";
import { ensureGoclipSchema, handleGoclipApi, handleGoclipMachine, removeJob } from "../../worker/goclip.js";
import * as saas from "../../worker/goclip-saas.js";

const raw = new DatabaseSync(":memory:");
const clean = (a) => a.map((v) => (v === undefined ? null : typeof v === "boolean" ? (v ? 1 : 0) : v));
const stmt = (sql, args = []) => ({ bind: (...a) => stmt(sql, a), first: async () => raw.prepare(sql).get(...clean(args)) ?? null,
  all: async () => ({ results: raw.prepare(sql).all(...clean(args)) }), run: async () => ({ meta: { changes: Number(raw.prepare(sql).run(...clean(args)).changes) } }) });
raw.exec("CREATE TABLE engine_connections (platform TEXT PRIMARY KEY, connected INTEGER, account_label TEXT, external_account_id TEXT, synced_at TEXT, verification_status TEXT, verification_note TEXT)");
const files = new Map();
const MEDIA = { put: async (k, v) => files.set(k, v), get: async (k) => (files.has(k) ? { body: files.get(k), size: 3, httpMetadata: { contentType: "video/mp4" } } : null),
  delete: async (k) => [].concat(k).forEach((x) => files.delete(x)), createMultipartUpload: async () => ({ uploadId: "u1" }),
  resumeMultipartUpload: () => ({ uploadPart: async (n) => ({ partNumber: n, etag: "e" }), complete: async () => {} }) };
const env = { DB: { prepare: (s) => stmt(s), batch: async (l) => { const r = []; for (const s of l) r.push(await s.run()); return r; } }, MEDIA, GITHUB_DISPATCH_TOKEN: "t", GOCLIP_RUNNER_KEY: "runner-key", ASSETS: { fetch: async () => new Response("<html><head></head></html>") },
  AI: { run: async () => ({ response: { moments: [], title: "T", description: "", hashtags: [], tags: [], keywords: [], emojis: [], hook_text: "", items: [] } }) } };
const PEOPLE = { ann: { user: { id: "ann-1", email: "ann@x.com", displayName: "Ann" }, plans: [], payments: [] }, bob: { user: { id: "bob-1", email: "bob@x.com", displayName: "Bob" }, plans: [], payments: [] } };
const github = [];
globalThis.fetch = async (url, init) => {
  if (String(url).includes("goclip-account")) { const who = PEOPLE[(init.headers.cookie.match(/golide-session-v1=(\w+)/) || [])[1]?.replace(/\d+$/, "")]; return who ? Response.json(who) : Response.json({ user: null }); }
  if (String(url).includes("api.github.com")) github.push(String(url));
  return new Response(null, { status: 204 });
};
let visit = 0;
const as = async (who, method, path, body, headers = {}) => {
  const url = new URL("https://studio.golidee.com/saas" + path);
  const res = await saas.handleSaas(new Request(url, { method, headers: { cookie: who ? `golide-session-v1=${who}${++visit}` : "", "content-type": "application/json", ...headers }, body: body === undefined ? undefined : JSON.stringify(body) }), env, url,
    { api: handleGoclipApi, remove: removeJob, ensure: ensureGoclipSchema });
  return { status: res.status, headers: res.headers, body: await res.clone().json().catch(() => null), text: await res.text() };
};
const runner = async (method, path, body, key = "runner-key") => {
  const url = new URL("https://studio.golidee.com" + path);
  const res = await saas.handleRunner(new Request(url, { method, headers: { authorization: `Bearer ${key}` }, body: body === undefined ? undefined : typeof body === "string" ? body : JSON.stringify(body) }), env, url);
  return { status: res.status, body: await res.json().catch(() => null) };
};
// the way index.js lets a task's call through
const machine = async (token, method, path, body) => {
  const url = new URL("https://studio.golidee.com" + path);
  const request = new Request(url, { method, headers: { authorization: `Bearer ${token}` }, body: body ? JSON.stringify(body) : undefined });
  const task = await saas.taskFromToken(request, env, url);
  if (!task || !(await saas.taskMay(request, task, url))) return { status: 401 };
  const res = await handleGoclipMachine(request, env, url, task);
  return { status: res.status, body: await res.json() };
};
const q = (sql, ...a) => raw.prepare(sql).get(...a);
const CLAIM = "/api/runner/claim?edit=1&links=1";
await ensureGoclipSchema(env.DB);
await saas.saveSwitches(env, { mode: "open" });
const upload = (who) => `temp/goclip/source/u-${PEOPLE[who].user.id}/a.mp4`;
const newJob = async (who, extra = {}) => { await as(who, "POST", "/api/goclip/account/terms", {}); return as(who, "POST", "/api/goclip/jobs", { upload_key: upload(who), title: "v", ...extra }); };
// the machine makes every waiting ready edit
const editAll = async () => { for (;;) { const t = (await runner("POST", CLAIM, {})).body.task; if (!t) return; assert.equal(t.kind, "auto");
  await machine(t.token, "POST", "/api/engine/goclip/pro", { job_id: t.job_id, n: t.n, status: "done", note: "3 min" }); await runner("POST", "/api/runner/done", { ok: true }, t.token); } };
const cutDone = async (id, token, seconds = 600) => {
  assert.equal((await machine(token, "POST", "/api/engine/goclip/charge", { id, seconds })).body.ok, true);
  await machine(token, "POST", "/api/engine/goclip/clips", { job_id: id, clips: [1, 2].map((n) => ({ n, start: 0, end: 40, duration: 40, score: 80 + n, clean: 1, title: "c" + n, video_key: `temp/goclip/${id}/goclip-0${n}.mp4`, thumb_key: `temp/goclip/${id}/goclip-0${n}.jpg` })) });
  await machine(token, "POST", "/api/engine/goclip/status", { id, status: "done" });
  await runner("POST", "/api/runner/done", { ok: true }, token);
};

test("The door: no account goes to sign-in, a closed GoClip lets nobody in, an invited email enters, a foreign site cannot post", async () => {
  assert.match((await as("", "GET", "/goclip")).headers.get("location"), /login\?returnTo=%2Fgoclip%2Fapp/);
  assert.equal((await as("", "GET", "/api/goclip/state")).status, 401);
  await saas.saveSwitches(env, { mode: "invite", invites: "Ann@x.com, nonsense" });
  assert.equal((await as("ann", "GET", "/api/goclip/state")).status, 200);
  assert.equal((await as("bob", "GET", "/api/goclip/state")).status, 403);
  assert.match((await as("bob", "GET", "/goclip")).headers.get("location"), /soon=1/);
  await saas.saveSwitches(env, { mode: "off" });
  assert.equal((await as("ann", "GET", "/api/goclip/state")).status, 403);
  await saas.saveSwitches(env, { mode: "open" });
  assert.equal((await as("ann", "GET", "/goclip")).headers.get("location"), "https://golidee.com/goclip/welcome");      // the first visit on the free plan, once
  assert.match((await as("ann", "GET", "/goclip")).text, /window\.GOCLIP=/);
  assert.equal((await as("ann", "POST", "/api/goclip/branding", { on: false }, { origin: "https://evil.com" })).status, 403);
});

test("Nothing of the owner's shows, and the owner's routes stay shut", async () => {
  raw.prepare("INSERT INTO goclip_jobs (id,status,created_at,updated_at) VALUES ('ownerjob','done','2026-12-23','2026-12-23')").run();
  const state = (await as("ann", "GET", "/api/goclip/state")).body;
  assert.deepEqual([state.jobs, state.accounts, state.used, state.usage], [[], [], null, null]);
  for (const [m, p] of [["GET", "/api/goclip/oauth/youtube"], ["POST", "/api/goclip/accounts/remove"], ["POST", "/api/goclip/jobs/ownerjob/delete"], ["GET", "/api/goclip-saas"], ["GET", "/api/goclip/file?key=temp/goclip/ownerjob/goclip-01.mp4"], ["GET", "/api/goclip/file?key=temp/goclip/source/u-bob-1/a.mp4"]])
    assert.equal((await as("ann", m, p, m === "POST" ? {} : undefined)).status, 404, p);
  assert.ok(q("SELECT 1 x FROM goclip_jobs WHERE id='ownerjob'"));
});

test("A free account: 30 minutes once, terms first, uploads only, one video at a time, never on GitHub", async () => {
  assert.equal((await as("ann", "GET", "/api/goclip/account")).body.left.minutes, 30);
  await as("ann", "GET", "/api/goclip/account");
  assert.equal((await as("ann", "GET", "/api/goclip/account")).body.left.minutes, 30, "a page load never pays out twice");
  assert.equal((await as("ann", "POST", "/api/goclip/jobs", { upload_key: upload("ann") })).status, 428);
  await as("ann", "POST", "/api/goclip/account/terms", {});
  assert.match((await as("ann", "POST", "/api/goclip/jobs", { source_url: "https://youtu.be/x" })).body.error, /Links are paused/);
  assert.equal((await as("ann", "POST", "/api/goclip/jobs", { upload_key: upload("bob") })).status, 400);
  const before = github.length, made = await newJob("ann");
  assert.equal(made.status, 200);
  assert.equal(github.length, before);
  assert.equal((await newJob("ann")).status, 429);
  assert.equal(q("SELECT owner_id o FROM goclip_jobs WHERE id=?", made.body.id).o, "ann-1");
  // the container takes it; the video turns out longer than what is left: stopped, nothing taken
  const { task } = (await runner("POST", CLAIM, {})).body;
  assert.equal(task.job_id, made.body.id);
  assert.match((await machine(task.token, "POST", "/api/engine/goclip/charge", { id: task.job_id, seconds: 75 * 60 })).body.error, /75 minutes/);
  await machine(task.token, "POST", "/api/engine/goclip/status", { id: task.job_id, status: "failed", note: "This video is 75 minutes long" });
  await runner("POST", "/api/runner/done", { ok: false, note: "x" }, task.token);
  assert.equal((await saas.balance(env, "ann-1")).minutes, 30);
  assert.match(q("SELECT note n FROM goclip_jobs WHERE id=?", task.job_id).n, /75 minutes/);
  assert.equal(raw.prepare("SELECT COUNT(*) n FROM goclip_jobs WHERE id=?").get(task.job_id).n, 1);
});

test("The runner's door: one key takes a job, the job's token opens that job only and dies with it", async () => {
  assert.equal((await runner("POST", CLAIM, {}, "wrong")).status, 401);
  const ann = await newJob("ann"), bob = await newJob("bob");
  const a = (await runner("POST", CLAIM, {})).body.task, b = (await runner("POST", CLAIM, {})).body.task;
  assert.deepEqual(new Set([a.job_id, b.job_id]), new Set([ann.body.id, bob.body.id]));
  assert.equal((await runner("POST", CLAIM, {})).body.task, null);
  files.set(`temp/goclip/${b.job_id}/x.mp4`, "bob");
  assert.equal((await runner("GET", `/api/runner/file?key=temp/goclip/${b.job_id}/x.mp4&t=${a.token}`)).status, 403);
  assert.equal((await runner("GET", "/api/runner/file?key=temp/goclip/ownerjob/x.mp4&t=" + a.token)).status, 403);
  assert.equal((await machine(a.token, "GET", `/api/engine/goclip/job?id=${b.job_id}`)).status, 401);
  assert.equal((await machine(a.token, "POST", "/api/engine/goclip/status", { id: b.job_id, status: "failed" })).status, 401);
  for (const p of ["credentials?account=main:youtube", "publish/next", "results", "credit/list"]) assert.equal((await machine(a.token, "GET", "/api/engine/goclip/" + p)).status, 401, p);
  assert.equal((await machine(a.token, "POST", "/api/engine/goclip/clips", { job_id: a.job_id, clips: [{ n: 1, video_key: "temp/goclip/ownerjob/x.mp4" }] })).status, 401);
  await cutDone(a.job_id, a.token); await cutDone(b.job_id, b.token);
  assert.equal((await machine(a.token, "GET", `/api/engine/goclip/job?id=${a.job_id}`)).status, 401, "a finished job's token is dead");
  assert.equal((await saas.balance(env, "ann-1")).minutes, 20);
  // each sees their own, and cannot touch the other's
  const clip = q("SELECT id FROM goclip_clips WHERE job_id=? AND n=1", bob.body.id).id;
  for (const act of ["pro", "delete", "swap", "fix", "undo", "brand", "check", "link"]) assert.equal((await as("ann", "POST", `/api/goclip/clips/${clip}/${act}`, {})).status, 404, act);
  assert.equal((await as("ann", "GET", `/api/goclip/file?key=temp/goclip/${bob.body.id}/goclip-01.mp4`)).status, 404);
  assert.ok((await as("bob", "GET", "/api/goclip/state")).body.clips.every((c) => c.job_id === bob.body.id));
  assert.equal(q("SELECT COUNT(*) n FROM goclip_tasks WHERE kind='auto' AND status='queued'").n, 4, "every clip of both gets its edit, the free plan's too");
  await editAll();
});

test("A payment gives its minutes once, every clip is edited, a look can be changed, our costs stay ours", async () => {
  PEOPLE.bob.plans = [{ entitlement: "goclip-starter", status: "active", expires_at: Date.now() + 20 * 86400e3 }];
  PEOPLE.bob.payments = [{ ref: "pay_1", offer: "goclip-starter", at: Date.now() }];
  const me = (await as("bob", "GET", "/api/goclip/account")).body;
  assert.equal(me.plan, "starter"); assert.equal(me.left.minutes, 20 + 150);
  assert.deepEqual([me.price, me.bought, me.payments.map((p) => [p.what, p.usd])], [15, true, [["Starter plan", 15]]]); assert.ok(Date.parse(me.paid_until) > Date.now());
  PEOPLE.bob.payments.push({ ref: "pay_2", offer: "goclip-minutes-100", at: Date.now() });
  await as("bob", "GET", "/api/goclip/account");
  assert.equal((await as("bob", "GET", "/api/goclip/account")).body.left.minutes, 270);
  const made = await newJob("bob");
  const cut = (await runner("POST", CLAIM, {})).body.task; await cutDone(made.body.id, cut.token);
  await saas.saveSwitches(env, { edits: "off" });
  assert.equal((await runner("POST", CLAIM, {})).body.task, null, "edits paused");
  await saas.saveSwitches(env, { edits: "on" });
  // the first one fails: its clip can be tried again and costs nothing; the other is done
  const bad = (await runner("POST", CLAIM, {})).body.task; assert.equal(bad.kind, "auto");
  raw.prepare("UPDATE goclip_tasks SET updated_at=? WHERE status='running'").run(new Date(Date.now() - 180e3).toISOString());
  await runner("POST", "/api/runner/done", { ok: false, note: "it stopped" }, bad.token);
  const spent = await saas.customerUsdToday(env);
  assert.ok(spent > 0.015 && spent < 0.03, `3 minutes of our machine are counted: ${spent}`);
  await editAll();
  const cards = async () => (await as("bob", "GET", "/api/goclip/state")).body.clips.filter((c) => c.job_id === made.body.id);
  let [broken, good] = [(await cards()).find((c) => c.n === bad.n), (await cards()).find((c) => c.n !== bad.n)];
  assert.equal(broken.pro, "failed"); assert.equal(good.pro, "done"); assert.match(good.video_key, /-pro\.mp4$/);
  assert.equal((await as("bob", "POST", `/api/goclip/clips/${broken.id}/pro`, {})).status, 200); await editAll();
  assert.ok((await cards()).every((c) => c.pro === "done"));
  assert.equal((await saas.balance(env, "bob-1")).minutes, 260, "only the video's minutes were taken");
  // the look: named looks only, 5 times, and a failed one never takes the edit away
  assert.equal((await as("bob", "POST", `/api/goclip/clips/${good.id}/fix`, { look: "neon" })).status, 400);
  for (let i = 0; i < 5; i++) {
    assert.equal((await as("bob", "POST", `/api/goclip/clips/${good.id}/fix`, { look: "night" })).status, 200);
    const t = (await runner("POST", CLAIM, {})).body.task; assert.deepEqual([t.kind, t.change], ["auto", "night"]);
    await machine(t.token, "POST", "/api/engine/goclip/pro", { job_id: t.job_id, n: t.n, status: "done", fix: 1, note: "3 min" }); await runner("POST", "/api/runner/done", { ok: true }, t.token);
  }
  assert.match((await as("bob", "POST", `/api/goclip/clips/${good.id}/fix`, { look: "sky" })).body.error, /5 times/);
  await as("bob", "POST", `/api/goclip/clips/${broken.id}/fix`, { look: "sky" });
  const t = (await runner("POST", CLAIM, {})).body.task; await runner("POST", "/api/runner/done", { ok: false, note: "x" }, t.token);
  assert.equal((await saas.balance(env, "bob-1")).minutes, 255, "5 looks took 5 minutes, the failed one came back");
  const kept = (await cards()).find((c) => c.id === broken.id); assert.deepEqual([kept.pro, kept.fix], ["done", "failed"]);
});

test("Pro swaps or takes out one graphic of a kept edit; Starter is shown the plans", async () => {
  const card = q("SELECT c.id,c.job_id,c.n FROM goclip_clips c JOIN goclip_jobs j ON j.id=c.job_id WHERE j.owner_id='bob-1' AND c.pro='done' AND c.fix='failed'");
  raw.prepare("UPDATE goclip_clips SET project='1', changes=0, fix='', shots=? WHERE id=?").run(JSON.stringify([{ at: 3.2, what: "Number: 55" }, { at: 9, what: "Words: size and weight" }]), card.id);
  const press = (body) => as("bob", "POST", `/api/goclip/clips/${card.id}/fix`, body);
  const no = await press({ do: "swap", shot: 1 }); assert.deepEqual([no.status, no.body.upgrade], [402, "graphics"]);
  raw.exec("UPDATE goclip_users SET plan='pro' WHERE id='bob-1'"); PEOPLE.bob.plans = [{ entitlement: "goclip-pro", status: "active", expires_at: Date.now() + 20 * 86400e3 }];
  assert.equal((await press({ do: "swap", shot: 7 })).status, 400); assert.equal((await press({ do: "burn", shot: 1 })).status, 400);
  const before = (await saas.balance(env, "bob-1")).minutes;
  for (const [what, at] of [["swap", 1], ["remove", 0]]) {
    assert.equal((await press({ do: what, shot: at })).status, 200);
    const t = (await runner("POST", CLAIM, {})).body.task; assert.deepEqual([t.kind, t.change], ["auto", `${what}:${at ? 9 : 3.2}`]);
    await machine(t.token, "POST", "/api/engine/goclip/pro", { job_id: t.job_id, n: t.n, status: "done", fix: 1, project: true, shots: [{ at: 3.2, what: "Number: 55" }, { at: 9, what: "Words: size and weight" }] });
    await runner("POST", "/api/runner/done", { ok: true }, t.token);
  }
  assert.ok(before - (await saas.balance(env, "bob-1")).minutes === 2, "a change takes 1 minute");
});

test("Pro keeps own pictures: checked, private, read by its own jobs only, put in a graphic's place", async () => {
  const send = async (who, method, query, bytes) => { const url = new URL(`https://studio.golidee.com/saas/api/goclip/kit/picture?${new URLSearchParams(query)}`);
    const res = await saas.handleSaas(new Request(url, { method, headers: { cookie: `golide-session-v1=${who}${++visit}` }, body: bytes }), env, url, { api: handleGoclipApi, remove: removeJob, ensure: ensureGoclipSchema });
    return { status: res.status, body: await res.clone().json().catch(() => null) }; };
  const png = new Uint8Array([137, 80, 78, 71, 1, 2, 3]);
  assert.equal((await send("ann", "PUT", { name: "Shop" }, png)).body.upgrade, "graphics");
  assert.match((await send("bob", "PUT", { name: "Shop" }, new Uint8Array([60, 115, 118, 103]))).body.error, /PNG or a JPG/);
  assert.match((await send("bob", "PUT", { name: "!!" }, png)).body.error, /Name the picture/);
  const [mine] = (await send("bob", "PUT", { name: "Shop page" }, png)).body.pictures;
  assert.match((await send("bob", "PUT", { name: "shop page" }, png)).body.error, /already/);
  assert.equal((await send("bob", "GET", { id: mine.id })).status, 200); assert.equal((await send("ann", "GET", { id: mine.id })).status, 404); assert.equal((await send("ann", "POST", { id: mine.id })).status, 404);
  const card = q("SELECT c.id FROM goclip_clips c JOIN goclip_jobs j ON j.id=c.job_id WHERE j.owner_id='bob-1' AND c.project='1'");
  assert.equal((await as("bob", "POST", `/api/goclip/clips/${card.id}/fix`, { do: "picture", shot: 0, picture: "nope" })).status, 400);
  assert.equal((await as("bob", "POST", `/api/goclip/clips/${card.id}/fix`, { do: "picture", shot: 0, picture: mine.id })).status, 200);
  const t = (await runner("POST", CLAIM, {})).body.task; assert.equal(t.change, `picture:3.2:${mine.id}`);
  assert.deepEqual((await machine(t.token, "GET", `/api/engine/goclip/job?id=${t.job_id}`)).body.pictures, [mine]);
  const file = (who) => runner("GET", `/api/runner/file?key=${encodeURIComponent(`goclip-kit/${who}/p-${mine.id}`)}`, undefined, t.token);
  assert.equal((await file("bob-1")).status, 200); assert.equal((await file("ann-1")).status, 403);
  await runner("POST", "/api/runner/done", { ok: true }, t.token);
  assert.deepEqual((await send("bob", "POST", { id: mine.id })).body.pictures, []);
});

test("Pro's 2 best clips get a second version; a customer picks which one stands; a failed one costs nothing", async () => {
  const id = q("SELECT id FROM goclip_jobs WHERE owner_id='bob-1'").id, clip = (n) => q("SELECT * FROM goclip_clips WHERE job_id=? AND n=?", id, n);
  raw.prepare("INSERT INTO goclip_clips (id,job_id,n,start_s,end_s,duration,score,video_key,created_at,pro) VALUES ('low',?,3,0,9,9,10,?,'2026','ready')").run(id, `temp/goclip/${id}/goclip-03.mp4`);
  raw.prepare("UPDATE goclip_clips SET fix='', second='' WHERE job_id=?").run(id);
  const task = async (n, change = "") => { await saas.queueTask(env, { owner: "bob-1", kind: "auto", job: id, n, change }); return (await runner("POST", CLAIM, {})).body.task; };
  for (const n of [1, 3]) { const t = await task(n); await machine(t.token, "POST", "/api/engine/goclip/pro", { job_id: id, n, status: "done", project: true }); await runner("POST", "/api/runner/done", { ok: true }, t.token); }
  assert.deepEqual([clip(1).second, clip(3).second], ["queued", ""], "only the best ones");
  const press = (to) => as("bob", "POST", `/api/goclip/clips/${clip(1).id}/swap`, { to });
  assert.equal((await press("second")).status, 400);
  const minutes = (await saas.balance(env, "bob-1")).minutes, t = (await runner("POST", CLAIM, {})).body.task; assert.equal(t.change, "second");
  await machine(t.token, "POST", "/api/engine/goclip/pro", { job_id: id, n: 1, status: "second", bytes: 9, fix: 1 }); await runner("POST", "/api/runner/done", { ok: true }, t.token);
  assert.match(clip(1).video_key, /-pro\.mp4$/); await press("second"); assert.match(clip(1).video_key, /-prob\.mp4$/); await press("cut"); assert.equal(clip(1).video_key, clip(1).cut_key); await press("edit"); assert.match(clip(1).video_key, /-pro\.mp4$/);
  const bad = await task(1, "second"); await runner("POST", "/api/runner/done", { ok: false, note: "x" }, bad.token);
  assert.deepEqual([clip(1).pro, clip(1).second, (await saas.balance(env, "bob-1")).minutes], ["done", "", minutes]);
  raw.exec("DELETE FROM goclip_clips WHERE id='low'");
});

test("Every plan gets the shot library, its own part of it; no switch", async () => {
  const id = q("SELECT id FROM goclip_jobs WHERE owner_id='bob-1'").id, told = async (plan) => {
    raw.prepare("UPDATE goclip_users SET plan=? WHERE id='bob-1'").run(plan);
    await saas.queueTask(env, { owner: "bob-1", kind: "auto", job: id, n: 1 }); const t = (await runner("POST", CLAIM, {})).body.task;
    const job = (await machine(t.token, "GET", `/api/engine/goclip/job?id=${id}`)).body; await runner("POST", "/api/runner/done", { ok: true }, t.token); return job.tier; };
  assert.deepEqual([await told("free"), await told("starter"), await told("pro")], ["free", "starter", "pro"]);
  raw.exec("UPDATE goclip_users SET plan='pro' WHERE id='bob-1'");
});

test("A machine that dies: the job is tried again once, then given up with the minutes back", async () => {
  const had = (await saas.balance(env, "bob-1")).minutes, made = await newJob("bob");
  for (let i = 0; i < 2; i++) {
    const t = (await runner("POST", CLAIM, {})).body.task; assert.equal(t.job_id, made.body.id);
    await machine(t.token, "POST", "/api/engine/goclip/charge", { id: t.job_id, seconds: 600 });
    raw.exec("UPDATE goclip_tasks SET lease_until='2020' WHERE status='running'");
    assert.equal(await saas.sweepTasks(env), 1);
    assert.equal((await machine(t.token, "GET", `/api/engine/goclip/job?id=${t.job_id}`)).status, 401);
  }
  assert.equal((await runner("POST", CLAIM, {})).body.task, null);
  assert.equal((await saas.balance(env, "bob-1")).minutes, had);
});

test("Settings are each customer's own; branding asks for a name first", async () => {
  assert.match((await as("ann", "POST", "/api/goclip/branding", { on: true })).body.error, /name/);
  assert.equal((await as("ann", "POST", "/api/goclip/kit", { name: "Ann Clips" })).body.kit.name, "Ann Clips");
  assert.equal((await as("ann", "POST", "/api/goclip/branding", { on: true })).body.brand, true);
  const bob = (await as("bob", "GET", "/api/goclip/state")).body;
  assert.equal(bob.kit.name, ""); assert.equal(bob.brand, false);
});

test("Credits: the ones that end first go first, two jobs cannot spend the same credit, an ended month still gives back", async () => {
  await saas.grant(env, "cat", "g-late", { edits: 2, source: "a", expires: "2999" });
  await saas.grant(env, "cat", "g-soon", { edits: 1, source: "b", expires: "2998" });
  const s = await saas.spend(env, "cat", "edits", 1, "x");
  assert.equal(q("SELECT edits_left n FROM goclip_grants WHERE id='g-soon'").n, 0);
  const got = await Promise.all([1, 2, 3].map(() => saas.spend(env, "cat", "edits", 1, "y")));
  assert.equal(got.filter(Boolean).length, 2); assert.equal((await saas.balance(env, "cat")).edits, 0);
  raw.exec("UPDATE goclip_grants SET expires_at='2020' WHERE id='g-soon'");
  assert.equal(await saas.refund(env, s), true); assert.equal(await saas.refund(env, s), false);
  assert.equal((await saas.balance(env, "cat")).edits, 1);
  assert.equal(await saas.spend(env, "cat", "minutes", 1, "z"), "");
});

test("Delete my data removes the work and files, and keeps what was paid", async () => {
  const had = (await saas.balance(env, "bob-1")).minutes, job = q("SELECT id FROM goclip_jobs WHERE owner_id='bob-1'").id;
  files.set(`temp/goclip/${job}/goclip-01.mp4`, "x");
  await as("bob", "POST", "/api/goclip/account/delete", {});
  assert.equal(q("SELECT COUNT(*) n FROM goclip_jobs WHERE owner_id='bob-1'").n, 0);
  assert.equal(files.has(`temp/goclip/${job}/goclip-01.mp4`), false);
  assert.equal((await saas.balance(env, "bob-1")).minutes, had);
  assert.ok(q("SELECT 1 x FROM goclip_jobs WHERE owner_id='ann-1'"));
});

test("Your cockpit: what is missing, switches, credits as a gift, block", async () => {
  const call = async (m, p, b) => { const url = new URL("https://studio.golidee.com" + p); const r = await saas.handleCockpit(new Request(url, { method: m, body: b && JSON.stringify(b) }), env, url); return r.json(); };
  const c = await call("GET", "/api/goclip-saas");
  assert.equal(c.need.length, 7); assert.ok(c.users.some((u) => u.email === "bob@x.com")); assert.equal(c.plans.starter.price, 15);
  assert.equal((await call("POST", "/api/goclip-saas/switches", { mode: "everyone", links: "on" })).switches.links, "on");
  const had = (await saas.balance(env, "ann-1")).minutes;
  await call("POST", "/api/goclip-saas/users/ann-1/credit", { minutes: 20 });
  assert.equal((await saas.balance(env, "ann-1")).minutes, had + 20);
  await call("POST", "/api/goclip-saas/users/ann-1/block", { on: true });
  assert.equal((await as("ann", "GET", "/api/goclip/state")).status, 403);
});

test("a video over the plan's length never starts: not sent, not queued, not charged", async () => {
  PEOPLE.lou = { user: { id: "lou-1", email: "lou@x.com", displayName: "Lou" }, plans: [], payments: [] };
  const r = await as("lou", "POST", "/api/goclip/upload/start", { filename: "a.mp4", type: "video/mp4", size: 5e8, seconds: 45 * 60 });
  assert.equal(r.status, 413); assert.match(r.body.error, /45 minutes.*up to 20.*Pick a part/);
  assert.equal((await as("lou", "POST", "/api/goclip/upload/start", { filename: "a.mp4", size: 1.5 * 1024 ** 3, seconds: 60 })).status, 413);
  assert.equal((await as("lou", "POST", "/api/goclip/upload/start", { filename: "a.mp4", size: 5e8, seconds: 20 * 60 })).status, 200);
  // a file nobody could measure is stopped by the engine's own measure, before it is transcribed
  const job = await newJob("lou"), id = q("SELECT id FROM goclip_jobs WHERE owner_id='lou-1'").id;
  assert.equal(job.status, 200); await saas.saveSwitches(env, { mode: "open" });
  const t = (await runner("POST", CLAIM, {})).body.task;
  const paid = await machine(t.token, "POST", "/api/engine/goclip/charge", { id, seconds: 50 * 60 });
  assert.equal(paid.body.ok, false); assert.match(paid.body.error, /up to 20 minutes/);
});

test("Free spots: the set number of people, 30 minutes once; a started video takes the spot, a failed one gives it back; paid people are never counted", async () => {
  raw.exec("DELETE FROM goclip_tasks"); raw.exec("DELETE FROM goclip_grants WHERE id LIKE 'promo:%'"); raw.exec("UPDATE goclip_jobs SET status='done'");
  await saas.saveSwitches(env, { mode: "open", spots: "20" });
  const come = (id, plans = []) => saas.syncAccount(env, { user: { id, email: id + "@x.com", displayName: id }, plans, payments: [] }), has = async (id) => (await saas.balance(env, id)).minutes;
  const job = (id, status) => raw.prepare("INSERT INTO goclip_jobs (id,owner_id,status,created_at,updated_at) VALUES (?,?,?,'2027','2027')").run("j-" + id, id, status);
  for (let i = 0; i < 30; i++) await come("p" + i);
  assert.equal(await has("p29"), 30); assert.equal(await saas.spotsLeft(env), 20, "looking takes no spot");
  for (let i = 0; i < 20; i++) job("p" + i, "queued");
  assert.equal(await saas.spotsLeft(env), 0);
  await come("p29"); await come("late"); await come("p3"); assert.deepEqual([await has("p29"), await has("late"), await has("p3")], [0, 0, 30]);
  raw.exec("UPDATE goclip_jobs SET status='failed' WHERE id='j-p3'"); assert.equal(await saas.spotsLeft(env), 1);
  raw.exec("UPDATE goclip_grants SET minutes_left=0 WHERE id='promo:p1'"); raw.exec("UPDATE goclip_jobs SET status='done' WHERE id='j-p1'");
  await come("p1"); assert.equal(await has("p1"), 0, "never a second time"); assert.equal(await saas.spotsLeft(env), 1);
  await saas.saveSwitches(env, { spots: "0" }); await come("later"); assert.equal(await has("later"), 0);
  raw.exec("DELETE FROM goclip_grants WHERE id LIKE 'promo:%'"); raw.exec("DELETE FROM goclip_jobs WHERE id LIKE 'j-p%'"); await saas.saveSwitches(env, { spots: "20" });
});

test("the app asks golidee.com on the direct line, and a line that is down never sends a signed-in person back to the login", async () => {
  const page = (e, cookie) => saas.handleSaas(new Request("https://studio.golidee.com/saas/goclip", { headers: { cookie } }), { ...env, ...e }, new URL("https://studio.golidee.com/saas/goclip"), { ensure: async () => {} });
  let asked = 0;
  const SITE = { fetch: async () => { asked++; return Response.json({ user: { id: "own-1", email: "own@x.com", displayName: "Own", isAdmin: true }, plans: [], payments: [] }); } };
  const ASSETS = { fetch: async () => new Response("<head></head>app") };
  await page({ SITE, ASSETS }, "golide-session-v1=first"); asked = 0;      // the first visit goes to the welcome
  const open = await page({ SITE, ASSETS }, "golide-session-v1=direct"); assert.equal(open.status, 200); assert.equal(asked, 1); assert.match(await open.text(), /GOCLIP/);
  const down = await page({ SITE: { fetch: async () => new Response("", { status: 522 }) }, ASSETS }, "golide-session-v1=down"); assert.equal(down.status, 503);
  const out = await page({ SITE: { fetch: async () => Response.json({ user: null }) }, ASSETS }, "golide-session-v1=old"); assert.equal(out.status, 302); assert.match(out.headers.get("location"), /login/);
});

// ---- 25 Dec 2026: links, a part of a long video, own social accounts, the upgrade card
const person = (k, plans = []) => { PEOPLE[k] = { user: { id: k + "-1", email: k + "@x.com", displayName: k }, plans, payments: [] }; return k; };
const cockpit = async (p, b) => { const url = new URL("https://studio.golidee.com/api/goclip-saas" + p); return (await saas.handleCockpit(new Request(url, { method: "POST", body: JSON.stringify(b) }), env, url)).json(); };
const LINK = "https://www.youtube.com/watch?v=abcdefghijk";
// YouTube, Google, Instagram and TikTok as they answer
const world = { seconds: 3600, calls: [], privacy: "public", igReady: true };
const before = globalThis.fetch;
globalThis.fetch = async (url, init = {}) => {
  const u = String(url), body = init.body instanceof URLSearchParams ? Object.fromEntries(init.body) : init.body; 
  if (u.includes("youtubei")) return Response.json({ videoDetails: { lengthSeconds: String(world.seconds) } });
  if (/oauth2.googleapis|googleapis.com|instagram.com|tiktokapis/.test(u)) world.calls.push([u, body]);
  if (u.includes("oauth2.googleapis.com/token")) return Response.json({ access_token: "yt-" + (body.code || "fresh"), refresh_token: "r-" + (body.code || "x"), expires_in: 3600, scope: "https://www.googleapis.com/auth/youtube.upload https://www.googleapis.com/auth/youtube.readonly" });
  if (u.includes("youtube/v3/channels")) return Response.json({ items: [{ id: "UC" + init.headers.authorization.slice(-3), snippet: { title: "Channel " + init.headers.authorization.slice(-3) } }] });
  if (u.includes("uploadType=resumable")) return new Response(null, { status: 200, headers: { location: "https://upload.googleapis.com/put" } });
  if (u.includes("upload.googleapis.com/put")) return Response.json({ id: "vid123", status: { privacyStatus: world.privacy } });
  return before(url, init);
};
Object.assign(env, { STUDIO_ENCRYPTION_KEY: "k".repeat(43) + "=", GOOGLE_OAUTH_CLIENT_ID: "g", GOOGLE_OAUTH_CLIENT_SECRET: "s" });
const social = await import("../../worker/goclip-social.js");
const back = async (state, cookie, code = "ann") => (await social.customerCallback(env, "youtube", new URL(`https://studio.golidee.com/api/oauth/youtube/callback?state=${state}&code=${code}`), new Request("https://x", { headers: { cookie } }), (o) => saas.mayPostSocial(env, o))).headers.get("location");

test("A link: its length first, a part of a long video, counted a month, the card's reason when they are used up, given back when it fails", async () => {
  raw.exec("DELETE FROM goclip_tasks"); await saas.saveSwitches(env, { mode: "open", links: "on" });
  const k = person("lin"); await as(k, "POST", "/api/goclip/account/terms", {});
  assert.equal((await as(k, "GET", "/api/goclip/length?link=" + encodeURIComponent(LINK))).body.seconds, 3600);
  const whole = await as(k, "POST", "/api/goclip/jobs", { source_url: LINK });
  assert.equal(whole.status, 413); assert.equal(whole.body.upgrade, "length");       // an hour, and Free clips 20 minutes at a time
  assert.equal((await as(k, "GET", "/api/goclip/account")).body.links_left, 2, "a refused link is not counted");
  const made = await as(k, "POST", "/api/goclip/jobs", { source_url: LINK, part: { from: 600, to: 1500 } });
  assert.equal(made.status, 200, made.text);
  const row = q("SELECT part_start a, part_end b, source_url u FROM goclip_jobs WHERE id=?", made.body.id); assert.deepEqual([row.a, row.b], [600, 1500]);
  assert.equal((await as(k, "GET", "/api/goclip/account")).body.links_left, 1);
  // a machine without the download key never takes it; one with it charges the part only
  assert.equal((await runner("POST", "/api/runner/claim?edit=1&links=0", {})).body.task, null);
  const t = (await runner("POST", CLAIM, {})).body.task; assert.equal(t.job_id, made.body.id);
  await runner("POST", "/api/runner/done", { ok: false, note: "YouTube refused" }, t.token);
  const again = (await runner("POST", CLAIM, {})).body.task;
  if (again) await runner("POST", "/api/runner/done", { ok: false, note: "YouTube refused" }, again.token);
  assert.equal((await as(k, "GET", "/api/goclip/account")).body.links_left, 2, "a link that failed is given back");
  raw.exec("DELETE FROM goclip_tasks");
  raw.prepare("INSERT OR REPLACE INTO goclip_settings (k,v) VALUES (?,?)").run(`links:lin-1:${new Date().toISOString().slice(0, 7)}`, "2");
  const out = await as(k, "POST", "/api/goclip/jobs", { source_url: LINK, part: { from: 0, to: 600 } });
  assert.deepEqual([out.status, out.body.upgrade], [402, "links"]);
  await as(k, "POST", "/api/goclip/account/delete", {});
  assert.equal((await as(k, "GET", "/api/goclip/account")).body.links_left, 0, "deleting the videos does not start the count again");
});

test("A Google Drive file: counted in minutes, never as a YouTube link, its address never printed as the credit", async () => {
  raw.exec("DELETE FROM goclip_tasks"); const k = person("dri"), DRIVE = "https://drive.google.com/file/d/1AbCdEfGhIjKlMn/view"; await as(k, "POST", "/api/goclip/account/terms", {});
  const box = (n, b) => { const h = Buffer.alloc(8); h.writeUInt32BE(8 + b.length); h.write(n, 4); return Buffer.concat([h, b]); }, t = Buffer.alloc(100); t.writeUInt32BE(1, 12); t.writeUInt32BE(900, 16);
  const film = Buffer.concat([box("ftyp", Buffer.from("isom")), box("moov", box("mvhd", t))]), real = globalThis.fetch;
  globalThis.fetch = async (u, init = {}) => { if (!String(u).includes("drive.usercontent")) return real(u, init); const [a, b] = init.headers.range.slice(6).split("-").map(Number);
    return new Response(film.subarray(a, b + 1), { status: 206, headers: { "content-range": `bytes ${a}-${b}/${film.length}`, "content-disposition": 'attachment; filename="Episode 4.mp4"' } }); };
  assert.deepEqual((await as(k, "GET", "/api/goclip/length?link=" + encodeURIComponent(DRIVE))).body, { seconds: 900, name: "Episode 4", file: true });
  const made = await as(k, "POST", "/api/goclip/jobs", { source_url: DRIVE }); assert.equal(made.status, 200, made.text); globalThis.fetch = real;
  assert.equal(q("SELECT title t FROM goclip_jobs WHERE id=?", made.body.id).t, "Episode 4");
  assert.equal((await as(k, "GET", "/api/goclip/account")).body.links_left, 2);
  assert.equal((await runner("POST", "/api/runner/claim?edit=1&links=0", {})).body.task.job_id, made.body.id, "a machine without the download key can take it");
  raw.exec("DELETE FROM goclip_tasks");
});

test("A Facebook link: counted as a link, measured by the engine; too long, and the same link then shows its length to pick a part", async () => {
  raw.exec("DELETE FROM goclip_tasks"); const k = person("fbk"), FB = "https://www.facebook.com/NASA/videos/this-week/1235695737051006/"; await as(k, "POST", "/api/goclip/account/terms", {});
  assert.deepEqual((await as(k, "GET", "/api/goclip/length?link=" + encodeURIComponent(FB))).body, { seconds: 0, site: "Facebook" });
  assert.match((await as(k, "POST", "/api/goclip/jobs", { source_url: "https://netflix.com/watch/1" })).body.error, /links from YouTube, Google Drive/);
  const made = await as(k, "POST", "/api/goclip/jobs", { source_url: FB }); assert.equal(made.status, 200, made.text);
  assert.equal(q("SELECT title t FROM goclip_jobs WHERE id=?", made.body.id).t, "Video from Facebook"); assert.equal((await as(k, "GET", "/api/goclip/account")).body.links_left, 1);
  const t = (await runner("POST", CLAIM, {})).body.task, paid = (await machine(t.token, "POST", "/api/engine/goclip/charge", { id: made.body.id, seconds: 3000 })).body;
  assert.equal(paid.ok, false); assert.match(paid.error, /50 minutes.*Paste the link again and pick a part/);
  assert.equal((await as(k, "GET", "/api/goclip/length?link=" + encodeURIComponent(FB))).body.seconds, 3000); raw.exec("DELETE FROM goclip_tasks");
});

test("A 12-hour stream is never refused on Pro: a part is picked and only that is counted; on a smaller plan the Pro card opens", async () => {
  raw.exec("DELETE FROM goclip_tasks"); const real = globalThis.fetch, TW = "https://www.twitch.tv/videos/1916636739", ask = "/api/goclip/length?link=" + encodeURIComponent(TW);
  globalThis.fetch = async (u, o) => String(u).includes("twitch.tv") ? new Response('{"duration":"PT12H0M0S"}') : real(u, o);
  try {
    const f = person("twf"); await as(f, "POST", "/api/goclip/account/terms", {});
    assert.equal((await as(f, "GET", ask)).body.upgrade, "streams"); assert.equal((await as(f, "POST", "/api/goclip/jobs", { source_url: TW, part: { from: 0, to: 600 } })).body.upgrade, "streams");
    raw.exec("UPDATE goclip_users SET plan='pro' WHERE id='twf-1'"); PEOPLE.twf.plans = [{ entitlement: "goclip-pro", status: "active", expires_at: Date.now() + 20 * 86400e3 }];
    assert.equal((await as(f, "GET", ask)).body.seconds, 43200);
    assert.match((await as(f, "POST", "/api/goclip/jobs", { source_url: TW })).body.error, /Pick a part/);
    const made = await as(f, "POST", "/api/goclip/jobs", { source_url: TW, part: { from: 21600, to: 22800 } }); assert.equal(made.status, 200, made.text);
    const j = q("SELECT part_start a, part_end b FROM goclip_jobs WHERE id=?", made.body.id); assert.deepEqual([j.a, j.b], [21600, 22800]);
  } finally { globalThis.fetch = real; raw.exec("DELETE FROM goclip_tasks"); }
});

test("Social accounts: paid only, one a platform, bound to the browser that asked, two customers never mixed, the owner's never touched", async () => {
  await saas.saveSwitches(env, { mode: "open", socials: "youtube,facebook" });
  for (const k of ["fay", "pia", "rob"]) { person(k); await as(k, "POST", "/api/goclip/account/terms", {}); }
  assert.match((await as("fay", "GET", "/api/goclip/connect/youtube")).headers.get("location"), /oauth=plan/);
  assert.equal((await as("fay", "POST", "/api/goclip/post", { clip_ids: ["x"], account_ids: ["mine:youtube"] })).body.upgrade, "social");
  await cockpit("/users/pia-1/plan", { plan: "pro" }); await cockpit("/users/rob-1/plan", { plan: "starter" });
  const a = (await as("pia", "GET", "/api/goclip/account")).body;
  assert.deepEqual([a.plan, a.left.minutes >= 300, a.social, a.socials.map((s) => s.id).join()], ["pro", true, true, "youtube"]);
  const go = await as("pia", "GET", "/api/goclip/connect/youtube"), state = new URL(go.headers.get("location")).searchParams.get("state"), cookie = go.headers.get("set-cookie").split(";")[0];
  assert.match(go.headers.get("location"), /accounts\.google\.com/); assert.match(go.headers.get("set-cookie"), /HttpOnly/);
  assert.match(await back(state, "goclip-connect=" + "0".repeat(48)), /oauth=expired/, "another browser cannot finish it");
  assert.match(await back(state, cookie), /oauth=expired/, "and the state is spent");
  const two = await as("pia", "GET", "/api/goclip/connect/youtube");
  assert.match(await back(new URL(two.headers.get("location")).searchParams.get("state"), two.headers.get("set-cookie").split(";")[0], "pia"), /oauth=connected/);
  const three = await as("pia", "GET", "/api/goclip/connect/youtube");
  await back(new URL(three.headers.get("location")).searchParams.get("state"), three.headers.get("set-cookie").split(";")[0], "new");
  assert.equal(q("SELECT COUNT(*) n FROM goclip_user_accounts WHERE owner_id='pia-1'").n, 1, "a second channel takes the place of the first");
  assert.ok(!JSON.stringify(q("SELECT * FROM goclip_user_accounts")).includes("yt-new"), "the token is sealed");
  assert.deepEqual((await as("rob", "GET", "/api/goclip/state")).body.accounts, []);
  assert.equal((await as("pia", "GET", "/api/goclip/state")).body.accounts[0].id, "mine:youtube");
  assert.equal(await social.customerCallback(env, "youtube", new URL("https://x/?state=studio-own"), new Request("https://x"), async () => true), null, "Studio's own sign-in goes its own way");
});

test("Posting: only their own clips, sent once from here, never the owner's queue, kept off GitHub; disconnecting ends it", async () => {
  const { sendCustomerPosts } = await import("../../worker/goclip.js");
  raw.exec("DELETE FROM goclip_tasks");
  const job = await newJob("pia"); const t = (await runner("POST", CLAIM, {})).body.task; await cutDone(job.body.id, t.token); await editAll();
  const clips = raw.prepare("SELECT id,video_key FROM goclip_clips WHERE job_id=?").all(job.body.id); for (const c of clips) files.set(c.video_key, "movie");
  env.MEDIA.get = async (k) => files.has(k) ? { body: "movie", size: 5, arrayBuffer: async () => new ArrayBuffer(5) } : null;
  await cockpit("/users/rob-1/plan", { plan: "starter" });
  assert.equal((await as("rob", "POST", "/api/goclip/post", { clip_ids: [clips[0].id], account_ids: ["mine:youtube"] })).status, 404);
  const was = github.length, r = await as("pia", "POST", "/api/goclip/post", { clip_ids: [clips[0].id], account_ids: ["mine:youtube", "main:youtube"], force: true });
  assert.equal(r.body.queued, 1, r.text); assert.equal(github.length, was);
  const next = await handleGoclipMachine(new Request("https://studio.golidee.com/api/engine/goclip/publish/next", { method: "POST" }), env, new URL("https://studio.golidee.com/api/engine/goclip/publish/next")).then((x) => x.json());
  assert.ok(!next.post, "the owner's poster never sees it");
  await Promise.all([sendCustomerPosts(env), sendCustomerPosts(env)]);
  const p = q("SELECT status,url,error FROM goclip_posts WHERE owner_id='pia-1'"); assert.deepEqual([p.status, p.url], ["posted", "https://youtube.com/shorts/vid123"], p.error);
  assert.equal(world.calls.filter(([u]) => u.includes("googleapis.com/put")).length, 1, "two visits at once send it once");
  assert.equal(q("SELECT owner_id o FROM goclip_results WHERE content_id='vid123'").o, "pia-1");
  assert.equal((await as("pia", "POST", "/api/goclip/post", { clip_ids: [clips[0].id], account_ids: ["mine:youtube"], force: true })).body.error, "This clip is already posted there", "never twice to one place");
  await as("pia", "DELETE", "/api/goclip/connect/youtube");
  assert.ok(world.calls.some(([u]) => u.includes("oauth2.googleapis.com/revoke")));
  assert.deepEqual((await as("pia", "GET", "/api/goclip/state")).body.accounts, []);
});
