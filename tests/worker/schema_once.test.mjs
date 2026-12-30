import test from "node:test";
import assert from "node:assert/strict";
const wake = (n) => import(`../../worker/schema-once.js?wake=${n}`);      // a Worker that just woke up knows nothing
function base(broken = {}) {
  const rows = new Map(), said = [];
  const st = (sql, a = []) => ({ bind: (...b) => st(sql, b), first: async () => (said.push(sql), null),
    all: async () => (said.push(sql), { results: [...rows].map(([name, print]) => ({ name, print })) }),
    run: async () => { said.push(sql); if (broken.why && /ALTER/.test(sql)) throw new Error(broken.why); if (/INTO goclip_schema/.test(sql)) rows.set(a[0], a[1]); return { meta: { changes: 1 } }; } });
  return { prepare: (s) => st(s), said, rows, broken };
}
const make = (more = "") => async (db) => { await db.prepare("CREATE TABLE IF NOT EXISTS a (x)").run(); try { await db.prepare("ALTER TABLE a ADD COLUMN y" + more).run(); } catch {} };

test("The tables are checked once per version of the code: the next start asks one question", async () => {
  const db = base({ why: "duplicate column name: y" });
  await (await wake(1)).once("a", make())(db); assert.ok(db.said.some((s) => /CREATE TABLE IF NOT EXISTS a/.test(s)));
  db.said.length = 0; await (await wake(2)).once("a", make())(db); assert.deepEqual(db.said, ["SELECT name,print FROM goclip_schema"]);
  db.said.length = 0; await (await wake(3)).once("a", make(" TEXT"))(db); assert.ok(db.said.some((s) => /ADD COLUMN y TEXT/.test(s)), "a new column is made by itself");
});
test("A check that broke off is never written down as done", async () => {
  const db = base({ why: "D1_ERROR: network" });
  await (await wake(4)).once("a", make())(db); assert.equal(db.rows.size, 0);
  db.broken.why = ""; await (await wake(5)).once("a", make())(db); assert.equal(db.rows.size, 1);
});
