// Client films (owner 2026-12-24): every control on the page, against a real SQLite database and a bucket.
import test from "node:test";
import assert from "node:assert/strict";
import { ensureFilms, handleFilms, slug, status, website } from "../../worker/films.js";
import { ensureMail } from "../../worker/mailbox.js";
import { world } from "./mailbox.test.mjs";

const film = (product, at, extra = {}) => ({ at, data: { product, site: "https://" + product.toLowerCase() + ".app", about: "About", kind: "Mac app", ...extra } });
function studio(films) {
  const sent = [], runs = [];
  const PAID = { list: async () => ({ objects: Object.entries(films).flatMap(([n, f]) => [{ key: `films/${n}.json`, uploaded: new Date(f.at) }, { key: `films/${n}.mp4`, uploaded: new Date(f.at) }]), truncated: false }),
    get: async (k) => ({ json: async () => films[k.slice(6, -5)].data }) };
  globalThis.fetch = async (u, init = {}) => {
    if (init.method === "POST") { sent.push(JSON.parse(init.body).inputs); return new Response(null, { status: 204 }); }
    return new Response(JSON.stringify({ workflow_runs: runs }));
  };
  const env = world({ PAID, GITHUB_DISPATCH_TOKEN: "t" });
  const call = async (path = "", body) => { const url = new URL("https://studio.golidee.com/api/films" + path);
    const r = await handleFilms(new Request(url, body ? { method: "POST", body: JSON.stringify(body) } : {}), env, url); return { status: r.status, ...(await r.json()) }; };
  return { env, call, sent, runs };
}

test("films made by the weekly line show up by themselves, to watch", async () => {
  const { call } = studio({ posy: film("Posy", "2026-12-24T19:00:00Z") });
  const [f] = (await call()).films;
  assert.deepEqual([f.product, f.stage, f.status, f.page], ["Posy", "watch", "ready", "https://golidee.com/films/posy"]);
});

test("a new film from a website starts the maker with what he typed", async () => {
  const { call, sent } = studio({});
  const r = await call("", { site: "www.acme-tools.io/", contact: "hi@acme-tools.io", note: "Show the phone" });
  assert.equal(r.status, 201);
  assert.equal(r.name, "acme-tools");
  assert.deepEqual(JSON.parse(sent[0].brief), { product: "acme-tools", site: "https://www.acme-tools.io", note: "Show the phone", contact: "hi@acme-tools.io" });
  assert.equal((await call()).films[0].status, "making");
  assert.match((await call("", { site: "acme-tools.io" })).error, /already has a film/);
  assert.match((await call("", { site: "nonsense" })).error, /website/);
  assert.equal(sent.length, 1);
});

test("good to send, sent, and back", async () => {
  const { call } = studio({ posy: film("Posy", "2026-12-24T19:00:00Z") });
  await call();
  await call("/posy", { stage: "good" });
  assert.equal((await call()).films[0].stage, "good");
  await call("/posy", { stage: "sent" });
  assert.ok((await call()).films[0].sent_at);
  await call("/posy", { stage: "watch" });
  assert.equal((await call()).films[0].sent_at, "");
  assert.equal((await call("/posy", { stage: "nonsense" })).status, 400);
  assert.equal((await call("/nobody", { stage: "good" })).status, 404);
});

test("change it: his words go to the maker, and the new film must be watched again", async () => {
  const films = { posy: film("Posy", "2026-12-24T19:00:00Z") }, { call, sent } = studio(films);
  await call(); await call("/posy", { stage: "good" });
  assert.match((await call("/posy", { change: " " })).error, /what should change/);
  await call("/posy", { change: "Slower ending" });
  assert.equal(sent[0].change, "Slower ending");
  assert.deepEqual((({ status, stage }) => [status, stage])((await call()).films[0]), ["making", "watch"]);
  assert.match((await call("/posy", { change: "Again" })).error, /already being made/);
  films.posy.at = new Date(Date.now() + 60e3).toISOString();
  assert.equal((await call()).films[0].status, "ready");
});

test("a film that stopped says so", () => {
  const row = { name: "x", asked_at: "2026-12-24T19:00:00.000Z", ready_at: "" }, run = { display_title: "Product film x", created_at: "2026-12-24T19:00:05Z" };
  const now = Date.parse("2026-12-24T19:20:00Z");
  assert.equal(status(row, [{ ...run, status: "in_progress" }], now), "making");
  assert.equal(status(row, [{ ...run, status: "completed" }], now), "failed");
  assert.equal(status(row, [{ ...run, status: "completed", created_at: "2026-12-24T10:00:00Z" }], Date.parse("2026-12-24T19:01:00Z")), "making");
  assert.equal(status(row, [], now), "failed");
});

test("an answer from the company's own address marks the film replied", async () => {
  const { env, call } = studio({ posy: film("Posy", "2026-12-24T19:00:00Z") });
  await ensureMail(env.DB);
  await call(); await call("/posy", { contact: "ann@gmail.example" }); await call("/posy", { stage: "sent" });
  const add = (id, from) => env.DB.prepare("INSERT INTO inbox_messages (id,thread_id,external_message_id,direction,body,created_at,from_email) VALUES (?,?,?,'in','',?,?)").bind(id, "t" + id, id, new Date(Date.now() + 5e3).toISOString(), from).run();
  await add("1", "x@other.app");
  assert.equal((await call()).films[0].stage, "sent");
  await add("2", "team@posy.app");
  assert.deepEqual((({ stage, thread_id }) => [stage, thread_id])((await call()).films[0]), ["replied", "t2"]);
});

test("names and websites", () => {
  assert.equal(slug("Café & Co. 2"), "cafe-co-2");
  assert.equal(website("posy.garden"), "https://posy.garden");
  assert.throws(() => website("javascript:alert(1)"));
});

test("a full video: our AI voice, 1 to 5 minutes, next to the free film; longer is refused", async () => {
  const { call, sent } = studio({ posy: film("Posy", "2026-12-24T19:00:00Z") });
  await call();
  const r = await call("", { site: "posy.app", product: "Posy", format: "full", minutes: 3 });
  assert.deepEqual([r.status, r.name], [201, "posy-full"]);
  assert.equal(JSON.parse(sent[0].brief).minutes, 3);
  assert.match((await call("", { site: "x.app", format: "full", minutes: 6 })).error, /1 to 5 minutes/);
  assert.match((await call("", { site: "posy.app", product: "Posy", format: "full", minutes: 2 })).error, /already has a full video/);
  const f = (await call()).films.find((x) => x.name === "posy-full");
  assert.deepEqual([f.format, f.minutes, f.status], ["full", 3, "making"]);
});

test("a table from before keeps what he decided when the new columns come", async () => {
  const { env, call } = studio({ posy: film("Posy", "2026-12-24T19:00:00Z") });
  await env.DB.prepare(`CREATE TABLE client_films (name TEXT PRIMARY KEY, product TEXT NOT NULL DEFAULT '', site TEXT NOT NULL DEFAULT '', about TEXT NOT NULL DEFAULT '', kind TEXT NOT NULL DEFAULT '',
    contact TEXT NOT NULL DEFAULT '', note TEXT NOT NULL DEFAULT '', week TEXT NOT NULL DEFAULT '', stage TEXT NOT NULL DEFAULT 'watch', change TEXT NOT NULL DEFAULT '', asked_at TEXT NOT NULL DEFAULT '',
    ready_at TEXT NOT NULL DEFAULT '', sent_at TEXT NOT NULL DEFAULT '', thread_id TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL)`).run();
  await env.DB.prepare("INSERT INTO client_films (name,product,stage,ready_at,created_at) VALUES ('posy','Posy','good','2026-12-24T19:00:00.000Z','x')").run();
  await ensureFilms(env.DB);
  const [f] = (await call()).films;
  assert.deepEqual([f.stage, f.seconds, f.format], ["good", 20, "film"]);
});
test("our own GoClip trial clips never stand among the clients' films; the finished GoClip film does", async () => {
  const at = "2026-12-28T10:00:00.000Z", films = { posy: { at, product: "Posy" }, "goclip-trial-3-pro": { at, product: "TRIAL" }, "goclip-full": { at, product: "GoClip", format: "full" } };
  const PAID = { list: async () => ({ objects: Object.keys(films).map((n) => ({ key: `films/${n}.json`, uploaded: new Date(at) })), truncated: false }), get: async (k) => ({ json: async () => films[k.slice(6, -5)] }) };
  const env = world({ PAID, GITHUB_DISPATCH_TOKEN: "t" }), url = new URL("https://studio.golidee.com/api/films");
  const got = (await (await handleFilms(new Request(url), env, url)).json()).films.map((f) => f.name).sort();
  assert.deepEqual(got, ["goclip-full", "posy"]);
});
