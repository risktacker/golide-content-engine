// Which GoClip email goes to whom and when, on a real SQLite.
import test from "node:test";
import assert from "node:assert/strict";
import { DatabaseSync } from "node:sqlite";
import { ensureGoclipSchema } from "../../worker/goclip.js";
import * as saas from "../../worker/goclip-saas.js";
import { dueMails, mailsTaken } from "../../worker/goclip-mails.js";

const raw = new DatabaseSync(":memory:");
const stmt = (sql, a = []) => ({ bind: (...b) => stmt(sql, b), first: async () => raw.prepare(sql).get(...a) ?? null, all: async () => ({ results: raw.prepare(sql).all(...a) }), run: async () => ({ meta: { changes: Number(raw.prepare(sql).run(...a).changes) } }) });
const env = { DB: { prepare: (s) => stmt(s), batch: async (l) => { const r = []; for (const s of l) r.push(await s.run()); return r; } } }, DAY = 86400e3, T = Date.parse("2027-01-05T09:00:00Z"), iso = (t) => new Date(t).toISOString();
await ensureGoclipSchema(env.DB); await saas.ensureSaasSchema(env.DB); await saas.saveSwitches(env, { mode: "open" });
const person = (id, plan, welcomed, left = saas.PLANS[plan].minutes) => {
  raw.prepare("INSERT INTO goclip_users (id,email,name,plan,created_at,seen_at,welcomed) VALUES (?,?,?,?,?,?,?)").run(id, id + "@test", "Ann Banda", plan, iso(welcomed), iso(welcomed), iso(welcomed));
  raw.prepare("INSERT INTO goclip_grants (id,owner_id,source,minutes,minutes_left,created_at) VALUES (?,?,?,?,?,?)").run((plan === "free" ? "promo:" : "g") + id, id, "x", saas.PLANS[plan].minutes, left, iso(welcomed));
};
const used = (id, at, n = 10) => raw.prepare("INSERT INTO goclip_spends (id,owner_id,kind,amount,what,parts,created_at) VALUES (?,?,'minutes',?,'v','[]',?)").run(id + at, id, n, iso(at));
const left = (id, n) => raw.prepare("UPDATE goclip_grants SET minutes_left=? WHERE owner_id=?").run(n, id);
const fresh = () => { raw.exec("DELETE FROM goclip_users"); raw.exec("DELETE FROM goclip_grants"); };
const run = async (at) => { const d = await dueMails(env, at); await mailsTaken(env, d.map((m) => m.id), at); return d.map((m) => m.email.split("@")[0] + " " + m.template); };

test("a new person is welcomed once, and reminded once after 2 days with nothing made", async () => {
  person("a", "free", T);
  assert.deepEqual(await run(T), ["a goclip-welcome"]); assert.deepEqual(await run(T + 600e3), []);
  assert.deepEqual(await run(T + 2 * DAY), ["a goclip-start"]); assert.deepEqual(await run(T + 3 * DAY), []); assert.deepEqual(await run(T + 8 * DAY), []);
});
test("few left, none left, never at night, once a month", async () => {
  fresh(); person("b", "free", T, 4); await run(T); used("b", T + DAY, 16);
  assert.deepEqual(await run(T + 1.6 * DAY), [], "23:00 is night");
  const low = await dueMails(env, T + 2 * DAY);
  assert.deepEqual([low[0].template, low[0].data.left, low[0].data.used, low[0].data.name], ["goclip-low", 4, 26, "Ann Banda"]);
  await run(T + 2 * DAY); left("b", 0);
  assert.deepEqual(await run(T + 2.1 * DAY), ["b goclip-out"], "out is told at once"); assert.deepEqual(await run(T + 6 * DAY), []);
});
test("a video still being cut: nobody is told they ran out yet", async () => {
  fresh(); person("c", "free", T, 0); await run(T); used("c", T + DAY, 20);
  raw.prepare("INSERT INTO goclip_tasks (id,owner_id,kind,job_id,status,created_at,updated_at) VALUES ('t','c','cut','j','running','','')").run();
  assert.deepEqual(await run(T + 1.1 * DAY), []);
  raw.exec("DELETE FROM goclip_tasks"); assert.deepEqual(await run(T + 1.1 * DAY), ["c goclip-out"]);
});
test("a week after the first clips: free only; nothing free comes back on the 1st; Pro is only welcomed", async () => {
  fresh();
  for (const p of ["free", "starter", "pro"]) { person("d" + p, p, T); used("d" + p, T + DAY, 5); }
  assert.equal((await run(T)).length, 3);
  assert.deepEqual(await run(T + 8 * DAY), ["dfree goclip-week"]);
  assert.deepEqual(await run(Date.parse("2027-02-02T09:00:00Z")), []);
  left("dpro", 0); used("dpro", Date.parse("2027-02-05T09:00:00Z")); assert.deepEqual(await run(Date.parse("2027-02-06T09:00:00Z")), []);
});
test("nobody without a free spot is told about free minutes", async () => {
  fresh(); person("n", "free", T, 0); raw.exec("DELETE FROM goclip_grants"); assert.deepEqual(await run(T), []); assert.deepEqual(await run(T + 3 * DAY), []);
});
test("who was here before gets no late welcome; blocked or closed: nothing", async () => {
  fresh(); person("e", "free", Date.parse("2026-12-24T09:00:00Z")); assert.deepEqual(await run(T), []);
  person("f", "free", T); raw.exec("UPDATE goclip_users SET blocked=1 WHERE id='f'"); assert.deepEqual(await run(T), []);
  raw.exec("UPDATE goclip_users SET blocked=0"); await saas.saveSwitches(env, { mode: "off" }); assert.deepEqual(await run(T), []);
  await saas.saveSwitches(env, { mode: "open" }); assert.deepEqual(await run(T), ["f goclip-welcome"]);
});
test("GoClip opens by itself on 1 January at 00:00 in Lusaka, tells the invited once, and never opens again against the owner", async () => {
  fresh(); raw.exec("DELETE FROM goclip_settings"); const NY = Date.parse("2026-12-31T22:00:00Z");
  await saas.saveSwitches(env, { invites: "z@test.com" }); assert.equal((await saas.readSwitches(env, NY - 1)).mode, "invite"); assert.deepEqual(await run(NY - 1), []);
  assert.deepEqual(await run(NY), ["z goclip-live"]); assert.deepEqual(await run(NY + 600e3), []); assert.equal((await saas.readSwitches(env, NY)).mode, "open");
  await saas.saveSwitches(env, { mode: "invite" }); assert.equal((await saas.readSwitches(env, NY + DAY)).mode, "invite");
  raw.exec("DELETE FROM goclip_settings"); await saas.saveSwitches(env, { mode: "off" }); assert.equal((await saas.readSwitches(env, NY + DAY)).mode, "off");
});
