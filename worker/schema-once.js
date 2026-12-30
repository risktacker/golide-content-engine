// The tables are checked once per version of the code, not every time a Worker wakes up (owner 2026-12-30: "take time to load the pages"):
// GoClip alone asked the database about 55 questions, one after the other, before the first page. Now one: is this version's work done?
// `once(name, make)` runs `make(db)` only when its own statements changed; nothing has to be bumped by hand.
const done = new Set();
let known = null;

async function printOf(make) {
  const said = [], blank = {bind:() => blank, run:async () => ({meta:{}}), first:async () => null, all:async () => ({results:[]})};
  await make({prepare:(sql) => (said.push(String(sql).replace(/\s+/g, " ").trim()), blank)});
  return [...new Uint8Array(await crypto.subtle.digest("SHA-256", new TextEncoder().encode(said.join("\n"))))].map((b) => b.toString(16).padStart(2, "0")).join("").slice(0, 32);
}
async function kept(db) {
  try { return new Map(((await db.prepare("SELECT name,print FROM goclip_schema").all()).results || []).map((r) => [r.name, r.print])); }
  catch { return new Map(); }
}
export function once(name, make) {
  return async (db) => {
    if (done.has(name)) return;
    const [want, have] = await Promise.all([printOf(make), known ||= kept(db)]);
    if (have.get(name) !== want) {
      let whole = true;      // a column that is there already is fine; anything else that failed is tried again at the next start
      const watch = (s) => ({bind:(...a) => watch(s.bind(...a)), first:(...a) => s.first(...a), all:() => s.all(),
        run:async () => { try { return await s.run(); } catch (e) { if (!/duplicate column/i.test(String(e?.message || e))) whole = false; throw e; } }});
      await make({prepare:(sql) => watch(db.prepare(sql))});
      if (whole) {
        await db.prepare("CREATE TABLE IF NOT EXISTS goclip_schema (name TEXT PRIMARY KEY, print TEXT NOT NULL)").run();
        await db.prepare("INSERT INTO goclip_schema (name,print) VALUES (?,?) ON CONFLICT(name) DO UPDATE SET print=excluded.print").bind(name, want).run();
      }
    }
    done.add(name);
  };
}
