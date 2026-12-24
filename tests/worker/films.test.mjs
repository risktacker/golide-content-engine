// Client films (owner 2026-12-24): every control on the page, against a real SQLite database and a bucket.
import test from "node:test";
import assert from "node:assert/strict";
import { handleFilms, slug, status, website } from "../../worker/films.js";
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
