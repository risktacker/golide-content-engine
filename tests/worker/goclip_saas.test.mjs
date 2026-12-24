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
const env = { DB: { prepare: (s) => stmt(s) }, MEDIA, GITHUB_DISPATCH_TOKEN: "t", GOCLIP_RUNNER_KEY: "runner-key", ASSETS: { fetch: async () => new Response("<html><head></head></html>") },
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
  assert.match((await as("ann", "GET", "/goclip")).text, /window\.GOCLIP=/);
  assert.equal((await as("ann", "POST", "/api/goclip/branding", { on: false }, { origin: "https://evil.com" })).status, 403);
});

test("Nothing of the owner's shows, and the owner's routes stay shut", async () => {
  raw.prepare("INSERT INTO goclip_jobs (id,status,created_at,updated_at) VALUES ('ownerjob','done','2026-12-23','2026-12-23')").run();
  const state = (await as("ann", "GET", "/api/goclip/state")).body;
  assert.deepEqual([state.jobs, state.accounts, state.used, state.usage], [[], [], null, null]);
  for (const [m, p] of [["POST", "/api/goclip/post"], ["GET", "/api/goclip/oauth/youtube"], ["POST", "/api/goclip/accounts/remove"], ["POST", "/api/goclip/jobs/ownerjob/delete"], ["GET", "/api/goclip-saas"], ["GET", "/api/goclip/file?key=temp/goclip/ownerjob/goclip-01.mp4"], ["GET", "/api/goclip/file?key=temp/goclip/source/u-bob-1/a.mp4"]])
    assert.equal((await as("ann", m, p, m === "POST" ? {} : undefined)).status, 404, p);
  assert.ok(q("SELECT 1 x FROM goclip_jobs WHERE id='ownerjob'"));
});

test("A free account: 20 minutes, terms first, uploads only, one video at a time, never on GitHub", async () => {
  assert.equal((await as("ann", "GET", "/api/goclip/account")).body.left.minutes, 20);
  await as("ann", "GET", "/api/goclip/account");
  assert.equal((await as("ann", "GET", "/api/goclip/account")).body.left.minutes, 20, "a page load never pays out twice");
  assert.equal((await as("ann", "POST", "/api/goclip/jobs", { upload_key: upload("ann") })).status, 428);
  await as("ann", "POST", "/api/goclip/account/terms", {});
  assert.match((await as("ann", "POST", "/api/goclip/jobs", { source_url: "https://youtu.be/x" })).body.error, /Links open soon/);
  assert.equal((await as("ann", "POST", "/api/goclip/jobs", { upload_key: upload("bob") })).status, 400);
  const before = github.length, made = await newJob("ann");
  assert.equal(made.status, 200);
  assert.equal(github.length, before);
  assert.equal((await newJob("ann")).status, 429);
  assert.equal(q("SELECT owner_id o FROM goclip_jobs WHERE id=?", made.body.id).o, "ann-1");
  // the container takes it; the video turns out longer than what is left: stopped, nothing taken
  const { task } = (await runner("POST", CLAIM, {})).body;
  assert.equal(task.job_id, made.body.id);
  assert.match((await machine(task.token, "POST", "/api/engine/goclip/charge", { id: task.job_id, seconds: 75 * 60 })).body.error, /75 minutes long/);
  await machine(task.token, "POST", "/api/engine/goclip/status", { id: task.job_id, status: "failed", note: "This video is 75 minutes long" });
  await runner("POST", "/api/runner/done", { ok: false, note: "x" }, task.token);
  assert.equal((await saas.balance(env, "ann-1")).minutes, 20);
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
  assert.equal((await saas.balance(env, "ann-1")).minutes, 10);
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
  assert.equal(me.plan, "starter"); assert.equal(me.left.minutes, 10 + 150);
  PEOPLE.bob.payments.push({ ref: "pay_2", offer: "goclip-minutes-100", at: Date.now() });
  await as("bob", "GET", "/api/goclip/account");
  assert.equal((await as("bob", "GET", "/api/goclip/account")).body.left.minutes, 260);
  const made = await newJob("bob");
  const cut = (await runner("POST", CLAIM, {})).body.task; await cutDone(made.body.id, cut.token);
  // the free users' budget is used up: Ann (free) waits and is told so, Bob (paid) goes on, though Ann asked first
  await saas.saveSwitches(env, { day_usd: "0" });
  await as("ann", "GET", "/api/goclip/account");
  raw.prepare("INSERT INTO goclip_tasks (id,owner_id,kind,job_id,n,change_text,created_at,updated_at) VALUES ('annwaits','ann-1','cut','x',1,'','2020','2020')").run();
  assert.equal((await as("ann", "GET", "/api/goclip/account")).body.waits, true); assert.equal((await as("bob", "GET", "/api/goclip/account")).body.waits, false);
  await saas.grant(env, "ann-1", "pay:pack", { minutes: 1, source: "100 more minutes" });
  assert.equal((await as("ann", "GET", "/api/goclip/account")).body.waits, false, "bought minutes never wait");
  raw.exec("DELETE FROM goclip_grants WHERE id='pay:pack'");
  await saas.saveSwitches(env, { edits: "off" });
  assert.equal((await runner("POST", CLAIM, {})).body.task, null, "Ann's waits, Bob's edits are paused");
  raw.exec("DELETE FROM goclip_tasks WHERE id='annwaits'");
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
  assert.equal((await saas.balance(env, "bob-1")).minutes, 250, "only the video's minutes were taken");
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
  assert.equal((await saas.balance(env, "bob-1")).minutes, 245, "5 looks took 5 minutes, the failed one came back");
  const kept = (await cards()).find((c) => c.id === broken.id); assert.deepEqual([kept.pro, kept.fix], ["done", "failed"]);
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
  assert.equal(c.need.length, 4); assert.ok(c.users.some((u) => u.email === "bob@x.com")); assert.equal(c.plans.starter.price, 15);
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
  assert.equal(r.status, 413); assert.match(r.body.error, /45 minutes long.*up to 20/);
  assert.equal((await as("lou", "POST", "/api/goclip/upload/start", { filename: "a.mp4", size: 1.5 * 1024 ** 3, seconds: 60 })).status, 413);
  assert.equal((await as("lou", "POST", "/api/goclip/upload/start", { filename: "a.mp4", size: 5e8, seconds: 20 * 60 })).status, 200);
  // a file nobody could measure is stopped by the engine's own measure, before it is transcribed
  const job = await newJob("lou"), id = q("SELECT id FROM goclip_jobs WHERE owner_id='lou-1'").id;
  assert.equal(job.status, 200); await saas.saveSwitches(env, { mode: "open", day_usd: "1000" });
  const t = (await runner("POST", CLAIM, {})).body.task;
  const paid = await machine(t.token, "POST", "/api/engine/goclip/charge", { id, seconds: 50 * 60 });
  assert.equal(paid.body.ok, false); assert.match(paid.body.error, /up to 20 minutes/);
});

test("A hundred free people at once: only as many videos start as the day's money allows, and what started is finished", async () => {
  raw.exec("DELETE FROM goclip_tasks");
  await saas.saveSwitches(env, { mode: "open", day_usd: "3", edits: "on" });
  const add = (id, owner, kind) => raw.prepare("INSERT INTO goclip_tasks (id,owner_id,kind,job_id,n,change_text,created_at,updated_at) VALUES (?,?,?,?,1,'','2020','2020')").run(id, owner, kind, "job-" + id);
  for (let i = 0; i < 100; i++) add("f" + i, "free-" + i, "cut");
  let started = 0; while ((await runner("POST", CLAIM, {})).body.task) started++;
  assert.equal(started, 4, "20 minutes at $0.032 is $0.64: four fit in $3");
  add("e1", "free-1", "auto");                         // a clip of a video that has started
  assert.equal((await runner("POST", CLAIM, {})).body.task?.kind, "auto");
  assert.equal((await runner("GET", "/api/runner/queue?edit=0&links=0")).body.waiting, 0);
  raw.exec("DELETE FROM goclip_tasks");
});

test("the app asks golidee.com on the direct line, and a line that is down never sends a signed-in person back to the login", async () => {
  const page = (e, cookie) => saas.handleSaas(new Request("https://studio.golidee.com/saas/goclip", { headers: { cookie } }), { ...env, ...e }, new URL("https://studio.golidee.com/saas/goclip"), { ensure: async () => {} });
  let asked = 0;
  const SITE = { fetch: async () => { asked++; return Response.json({ user: { id: "own-1", email: "own@x.com", displayName: "Own", isAdmin: true }, plans: [], payments: [] }); } };
  const ASSETS = { fetch: async () => new Response("<head></head>app") };
  const open = await page({ SITE, ASSETS }, "golide-session-v1=direct"); assert.equal(open.status, 200); assert.equal(asked, 1); assert.match(await open.text(), /GOCLIP/);
  const down = await page({ SITE: { fetch: async () => new Response("", { status: 522 }) }, ASSETS }, "golide-session-v1=down"); assert.equal(down.status, 503);
  const out = await page({ SITE: { fetch: async () => Response.json({ user: null }) }, ASSETS }, "golide-session-v1=old"); assert.equal(out.status, 302); assert.match(out.headers.get("location"), /login/);
});
