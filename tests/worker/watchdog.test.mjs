import { restartStuckProduction } from "../../worker/watchdog.js";
import { test } from "node:test"; import assert from "node:assert/strict";
const now = Date.parse("2026-12-16T12:00:00Z");
const mk = (q, ip) => async (url, init) => ({ ok: true, status: 202, json: async () => ({ workflow_runs: url.includes("queued") ? q : url.includes("in_progress") ? ip : [] }) });
const run = (id, min, path = ".github/workflows/production-scheduler.yml") => ({ id, path, created_at: new Date(now - min * 60000).toISOString() });
let sent = 0; const d = async () => { sent++; };
const env = { GITHUB_DISPATCH_TOKEN: "x", DB: { prepare: () => ({ bind: () => ({ run: async () => {} }) }) } };
test("a run stuck in the queue is restarted; one behind the lock or young is left", async () => {
  globalThis.fetch = mk([run(1, 25)], []); assert.deepEqual(await restartStuckProduction(env, d, now), { restarted: [1] }); assert.equal(sent, 1);
  globalThis.fetch = mk([run(2, 25)], [run(3, 40, ".github/workflows/rebuild-video.yml")]); assert.deepEqual((await restartStuckProduction(env, d, now)).behind, [3]);
  globalThis.fetch = mk([run(4, 5)], []); assert.equal((await restartStuckProduction(env, d, now)).young, true); assert.equal(sent, 1);
});
