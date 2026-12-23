// GoClip (owner 2026-12-08): every GoClip button against a real SQLite database (studio.golidee.com/goclip).
import test from "node:test";
import assert from "node:assert/strict";
import { DatabaseSync } from "node:sqlite";
import { handleGoclipApi, handleGoclipMachine, expire } from "../../worker/goclip.js";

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
const CAMPAIGN_HTML = `<html><head><script>x()</script></head><body><h1>$8,000 Expedia x IShowSpeed Campaign</h1>
  <li>Captions must use the hashtag: #IShowSpeed</li><li>Submitted videos must mention Expedia.</li>
  <a href="https://www.youtube.com/live/Kyv61l2vF6M">Footage</a> ${"Clips must come from the Expedia segment. ".repeat(8)}</body></html>`;
globalThis.fetch = async (url, init) => { if (String(url).startsWith("https://reachclipping.com/"))
  return new Response(CAMPAIGN_HTML, { headers: { "content-type": "text/html" } });
  if (String(url).startsWith("https://www.youtube.com/oembed"))
  return new Response(JSON.stringify({ author_name: "Tom Bilyeu", author_url: "https://www.youtube.com/@TomBilyeu" }));
  dispatched.push({ url: String(url), body: init?.body }); return new Response(null, { status: 204 }); };
const aiSeen = [];
const env = { DB, GITHUB_DISPATCH_TOKEN: "t", AI: { run: async (_m, req) => (aiSeen.push(req.messages[1].content),
  req.messages[0].content.startsWith("You read a clipping campaign page"))
  ? { response: { hashtags: ["#IShowSpeed", "#MadeUp"], mentions: [], must: ["Expedia"], creator: "IShowSpeed",
      campaign: "Expedia x IShowSpeed", source: "https://www.youtube.com/live/Kyv61l2vF6M", brief: "Expedia must be the focus." } }
  : req.messages[0].content.startsWith("You write the post text")
  ? { response: { title: "Why Traders Lose Money #fyp", description: "The one habit. #x", hashtags: ["trading", "#Forex Tips", "trading"],
      tags: ["trading psychology", "forex*tips"], keywords: ["money", "unicorn"], emojis: [{ word: "money", emoji: "💸" }, { word: "zzz", emoji: "x" }], hook_text: "Why traders lose money every week" } }
  : { response: { moments: [{ start: 1, end: 40, score: 88, title: "t" }] } } } };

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
  assert.equal(job.max_clips, 0, "the clip count follows the video's length, like Opus Clip");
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
  const p = await call(handleGoclipApi, "POST", "/api/goclip/post", { clip_ids: [clip.id], account_ids: ["acct:a1"] });
  assert.equal(p.body.queued, 1);
  assert.match(dispatched.at(-1).url, /goclip-post\.yml\/dispatches$/);
  const next = (await call(handleGoclipMachine, "POST", "/api/engine/goclip/publish/next", {})).body.post;
  assert.equal(next.trial, 0, "a YouTube post is never a trial");
  assert.match(next.caption, /^Credit: Tom Bilyeu \| https:\/\/youtu.be\/x/, "a clip without written post text still credits the creator");
  assert.equal(next.video_key, clip.video_key);
  await call(handleGoclipMachine, "POST", "/api/engine/goclip/publish/report", { id: next.id, status: "posted", url: "https://youtube.com/shorts/1" });
  const after = (await call(handleGoclipApi, "GET", "/api/goclip/state")).body;
  assert.equal(after.posts[0].status, "posted");
  assert.equal(after.accounts.find((a) => a.id === "acct:a1").label, "Clips channel");
  assert.equal((await call(handleGoclipMachine, "POST", "/api/engine/goclip/publish/next", {})).body.post, null);
});

test("Delete removes the clip and its files at once; old clips leave after 3 days", async () => {
  const { id } = (await call(handleGoclipApi, "POST", "/api/goclip/jobs", { source_url: "https://youtu.be/y" })).body;
  await call(handleGoclipMachine, "POST", "/api/engine/goclip/clips", { job_id: id, clips: [
    { n: 1, start: 0, end: 31, duration: 31, score: 80, grades: { hook: 90, flow: 80, value: 80, trend: 70 }, video_key: "temp/goclip/a.mp4", thumb_key: "temp/goclip/a.jpg" },
    { n: 2, start: 40, end: 75, duration: 35, score: 70, video_key: "temp/goclip/b.mp4", thumb_key: "temp/goclip/b.jpg" }] });
  const removed = [];
  env.MEDIA = { delete: async (keys) => removed.push(...keys) };
  const [a, b] = DB.raw.prepare("SELECT id FROM goclip_clips WHERE job_id=? ORDER BY n").all(id);
  assert.equal(JSON.parse(DB.raw.prepare("SELECT grades FROM goclip_clips WHERE id=?").get(a.id).grades).hook, 90);
  await call(handleGoclipApi, "POST", `/api/goclip/clips/${a.id}/delete`, {});
  assert.deepEqual(removed, ["temp/goclip/a.mp4", "temp/goclip/a.jpg"]);
  DB.raw.prepare("UPDATE goclip_clips SET created_at='2020-01-01T00:00:00Z' WHERE id=?").run(b.id);
  await expire(env);  // the page runs this at most every 10 minutes
  const st = (await call(handleGoclipApi, "GET", "/api/goclip/state")).body;
  assert.ok(!st.clips.some((c) => c.job_id === id));
  delete env.MEDIA;
});

test("A Studio account removed from GoClip stays connected in Studio and can be brought back", async () => {
  const r = await call(handleGoclipApi, "POST", "/api/goclip/accounts/remove", { id: "main:youtube" });
  assert.equal(r.status, 200);
  assert.equal(r.body.studio_kept, true);
  assert.ok(DB.raw.prepare("SELECT 1 FROM goclip_hidden WHERE platform='youtube'").get());
  await call(handleGoclipApi, "POST", "/api/goclip/accounts/restore", { id: "main:youtube" });
  assert.equal(DB.raw.prepare("SELECT 1 FROM goclip_hidden WHERE platform='youtube'").get(), undefined);
});

test("Post text: short searchable title with its own hashtags (2-3), few hashtags with #shorts, clean tags, keywords from the clip only", async () => {
  const r = await call(handleGoclipMachine, "POST", "/api/engine/goclip/meta", { transcript: "most traders lose money every day", source_title: "TJR" });
  assert.equal(r.body.title, "Why Traders Lose Money #fyp");
  assert.deepEqual(r.body.hashtags, ["#trading", "#ForexTips", "#shorts"]);
  assert.deepEqual(r.body.tags, ["trading psychology", "forextips"]);
  assert.deepEqual(r.body.keywords, ["money"]);
  assert.deepEqual(r.body.emojis, [{ word: "money", emoji: "💸" }]);
});

test("Daily storage limit: near 3 GB in 24 hours no job starts and the page says when it opens again", async () => {
  DB.raw.prepare("INSERT INTO goclip_usage (at,bytes) VALUES (?,?)").run(new Date().toISOString(), 3 * 1024 ** 3);
  const r = await call(handleGoclipApi, "POST", "/api/goclip/jobs", { source_url: "https://youtu.be/z" });
  assert.equal(r.status, 429);
  assert.match(r.body.error, /done clipping for today/);
  const b = (await call(handleGoclipMachine, "GET", "/api/engine/goclip/budget")).body;
  assert.equal(b.full, true);
  assert.ok(b.reset_at && b.reset_label);
  DB.raw.exec("DELETE FROM goclip_usage");
  assert.equal((await call(handleGoclipMachine, "GET", "/api/engine/goclip/budget")).body.full, false);
});

test("Instagram posts go out as trial reels unless switched off", async () => {
  const { id } = (await call(handleGoclipApi, "POST", "/api/goclip/jobs", { source_url: "https://youtu.be/t" })).body;
  await call(handleGoclipMachine, "POST", "/api/engine/goclip/clips", { job_id: id, clips: [{ n: 1, start: 0, end: 40, duration: 40,
    score: 80, video_key: "temp/goclip/t.mp4", thumb_key: "temp/goclip/t.jpg" }] });
  const clip = DB.raw.prepare("SELECT id FROM goclip_clips WHERE job_id=?").get(id);
  DB.raw.prepare(`INSERT INTO goclip_accounts (id,platform,access_token_enc,account_id,account_label,updated_at)
    VALUES ('ig1','instagram','x','IG1','Clips IG','now')`).run();
  await call(handleGoclipApi, "POST", "/api/goclip/post", { clip_ids: [clip.id], account_ids: ["acct:ig1"] });
  DB.raw.prepare("UPDATE goclip_posts SET status='failed' WHERE clip_id=?").run(clip.id); // a failed post may be tried again
  await call(handleGoclipApi, "POST", "/api/goclip/post", { clip_ids: [clip.id], account_ids: ["acct:ig1"], ig_trial: false });
  const rows = DB.raw.prepare("SELECT trial FROM goclip_posts WHERE clip_id=? ORDER BY created_at, rowid").all(clip.id);
  assert.deepEqual(rows.map((r) => r.trial), [1, 0]);
});

test("Post text names the creator of the pasted video: credit line with the link, creator hashtag and tag", async () => {
  const r = await call(handleGoclipApi, "POST", "/api/goclip/jobs", { source_url: "https://www.youtube.com/watch?v=cred1" });
  const job = DB.raw.prepare("SELECT * FROM goclip_jobs WHERE id=?").get(r.body.id);
  assert.equal(job.creator, "Tom Bilyeu");
  const meta = (await call(handleGoclipMachine, "POST", "/api/engine/goclip/meta", { id: job.id, transcript: "money habit" })).body;
  await call(handleGoclipMachine, "POST", "/api/engine/goclip/clips", { job_id: job.id, clips: [{ n: 1, start: 0, end: 45, duration: 45,
    score: 80, title: meta.title, meta, video_key: "temp/goclip/c/x.mp4", thumb_key: "" }] });
  const state = (await call(handleGoclipApi, "GET", "/api/goclip/state")).body;
  const clip = state.clips.find((c) => c.job_id === job.id);
  const m = JSON.parse(clip.meta);
  assert.match(m.description, /Credit: Tom Bilyeu \| https:\/\/www.youtube.com\/watch\?v=cred1/);
  assert.equal(m.hashtags[0], "#TomBilyeu");
  assert.ok(m.hashtags.includes("#shorts") && m.hashtags.length <= 5);
  assert.equal(m.tags[0], "Tom Bilyeu");
  const acc = state.accounts[0];
  if (acc) {
    await call(handleGoclipApi, "POST", "/api/goclip/post", { clip_ids: [clip.id], account_ids: [acc.id] });
    const post = DB.raw.prepare("SELECT caption FROM goclip_posts WHERE clip_id=?").get(clip.id);
    assert.match(post.caption, /Credit: Tom Bilyeu/);
    assert.match(post.caption, /#TomBilyeu/);
  }
});

test("Published YouTube clips are listed with the credited description for the credit update", async () => {
  const list = (await call(handleGoclipMachine, "GET", "/api/engine/goclip/credit/list")).body.posts;
  assert.ok(list.length >= 1);
  assert.ok(list.every((p) => /Credit: Tom Bilyeu/.test(p.description) && p.tags[0] === "Tom Bilyeu" && p.url));
});

test("Campaign rules: required hashtag first and never cut, @ tags in the credit, extra line; editable; no reposts", async () => {
  const r = await call(handleGoclipApi, "POST", "/api/goclip/jobs", { source_url: "https://www.youtube.com/watch?v=tjr1",
    rules: { hashtags: "TJR #trading", mentions: "tjrtrades", extra: "#ad" } });
  const id = r.body.id;
  await call(handleGoclipMachine, "POST", "/api/engine/goclip/clips", { job_id: id, clips: [{ n: 1, start: 0, end: 45, duration: 45, score: 80,
    title: "t", meta: { title: "t", description: "Why gold moves.", hashtags: ["#a", "#b", "#c", "#d", "#e", "#shorts"], tags: ["gold"] },
    video_key: "temp/goclip/r/x.mp4", thumb_key: "" }] });
  let clip = (await call(handleGoclipApi, "GET", "/api/goclip/state")).body.clips.find((c) => c.job_id === id);
  let m = JSON.parse(clip.meta);
  assert.deepEqual(m.hashtags.slice(0, 3), ["#TJR", "#trading", "#TomBilyeu"]);
  assert.equal(m.hashtags.at(-1), "#shorts");
  assert.match(m.description, /^Why gold moves\.\nCredit: @tjrtrades \| https:\/\/www\.youtube\.com\/watch\?v=tjr1\n#ad$/);
  assert.equal(m.tags[0], "Tom Bilyeu");
  assert.ok(m.tags.includes("TJR"));
  const saved = await call(handleGoclipApi, "POST", `/api/goclip/jobs/${id}/rules`, { hashtags: "#TJRclips", mentions: "", extra: "" });
  assert.deepEqual(saved.body.rules.hashtags, ["#TJRclips"]);
  clip = (await call(handleGoclipApi, "GET", "/api/goclip/state")).body.clips.find((c) => c.job_id === id);
  m = JSON.parse(clip.meta);
  assert.equal(m.hashtags[0], "#TJRclips");
  assert.match(m.description, /Credit: Tom Bilyeu \|/);
  const first = await call(handleGoclipApi, "POST", "/api/goclip/post", { clip_ids: [clip.id], account_ids: ["acct:a1"] });
  assert.equal(first.body.queued, 1);
  const again = await call(handleGoclipApi, "POST", "/api/goclip/post", { clip_ids: [clip.id], account_ids: ["acct:a1"] });
  assert.equal(again.status, 400);
  assert.match(again.body.error, /reposts/);
});

test("Campaign link: rules read from the page (no invented hashtag); titles carry the must-name word and the hashtag; saving rewrites clips", async () => {
  const read = await call(handleGoclipApi, "POST", "/api/goclip/campaign", { input: "https://reachclipping.com/Expedia-IShowSpeed" });
  assert.equal(read.status, 200);
  const rules = read.body.rules;
  assert.deepEqual(rules.hashtags, ["#IShowSpeed"], "a hashtag the page does not show is dropped");
  assert.deepEqual(rules.must, ["Expedia"]);
  assert.equal(rules.creator, "IShowSpeed");
  // an uploaded recording made before the rules were set
  const job = await call(handleGoclipApi, "POST", "/api/goclip/jobs", { upload_key: "temp/goclip/source/speed.mp4" });
  await call(handleGoclipMachine, "POST", "/api/engine/goclip/clips", { job_id: job.body.id, clips: [{ n: 1, start: 0, end: 50, duration: 50,
    score: 88, title: "Hudson on Travel Dramas", meta: { title: "Hudson on Travel Dramas", description: "Travel stories.", hashtags: ["#travel", "#shorts"],
    tags: [], keywords: ["prize"], emojis: [] }, transcript: "news for you, ten thousand dollars from expedia", video_key: "temp/goclip/s/x.mp4", thumb_key: "" }] });
  const saved = await call(handleGoclipApi, "POST", `/api/goclip/jobs/${job.body.id}/rules`, rules);
  assert.equal(saved.body.rewritten, 1);
  assert.match(aiSeen.at(-1), /Creator in the clip: IShowSpeed/);
  assert.match(aiSeen.at(-1), /must name: Expedia/);
  assert.match(aiSeen.at(-1), /ten thousand dollars from expedia/, "the rewrite reads the clip's own words");
  const clip = (await call(handleGoclipApi, "GET", "/api/goclip/state")).body.clips.find((c) => c.job_id === job.body.id);
  const m = JSON.parse(clip.meta);
  assert.match(m.title, /^Expedia: .* #IShowSpeed( #\w+){0,2}$/);
  assert.ok(m.title.length <= 100);
  assert.match(m.description.split("\n")[0], /Expedia x IShowSpeed/);
  assert.match(m.description, /Credit: IShowSpeed \| https:\/\/www\.youtube\.com\/live\/Kyv61l2vF6M/);
  assert.deepEqual(m.hashtags.slice(0, 2), ["#IShowSpeed", "#Expedia"]);
  assert.deepEqual(m.keywords, ["prize"], "the drawn captions' keywords stay");
});

test("Hook text on the video only states what the clip says: numbers and names are checked against its words", async () => {
  const { safeHook } = await import("../../worker/goclip.js");
  const said = "got some good news for you bro, expedia is giving you $10,000 to go to hong kong";
  assert.equal(safeHook("Speed gives a fan $10,000 from Expedia", said, ["Speed", "Expedia"]), "Speed gives a fan $10,000 from Expedia");
  assert.equal(safeHook("Speed gives a fan $10K from Expedia", said, ["Speed", "Expedia"]), "Speed gives a fan $10K from Expedia");
  assert.equal(safeHook("Hudson gets $10K to go to Japan", said, ["Speed"]), "", "a place never said is refused");
  assert.equal(safeHook("He wins $5,000", said), "", "an amount never said is refused");
  assert.equal(safeHook("Fan wins 10K trip", "expedia gives ten thousand dollars"), "Fan wins 10K trip");
  assert.equal(safeHook("This fan is going to Hong Kong #fyp 🔥", said), "This fan is going to Hong Kong");
});

test("A burned hook is recorded on its clip and reported, so it is never drawn twice", async () => {
  const id = DB.raw.prepare("SELECT id, video_key FROM goclip_clips LIMIT 1").get();
  const before = (await call(handleGoclipMachine, "POST", "/api/engine/goclip/hook/check", { video_keys: [id.video_key] })).body;
  assert.deepEqual(before.burned, []);
  await call(handleGoclipMachine, "POST", "/api/engine/goclip/hook", { video_key: id.video_key, hook_text: "Hook" });
  const after = (await call(handleGoclipMachine, "POST", "/api/engine/goclip/hook/check", { video_keys: [id.video_key] })).body;
  assert.deepEqual(after.burned, [id.video_key]);
});

test("The writer's hook text survives cleaning and is checked; hooks/write fills clips that have none", async () => {
  const job = await call(handleGoclipApi, "POST", "/api/goclip/jobs", { source_url: "https://www.youtube.com/watch?v=hk1" });
  await call(handleGoclipMachine, "POST", "/api/engine/goclip/clips", { job_id: job.body.id, clips: [{ n: 1, start: 0, end: 40, duration: 40,
    score: 80, title: "t", meta: { title: "t", hook_text: "" }, transcript: "why traders lose money every week",
    video_key: "temp/goclip/hk/goclip-01.mp4", thumb_key: "" }] });
  const out = (await call(handleGoclipMachine, "POST", "/api/engine/goclip/hooks/write", { job_id: job.body.id })).body;
  assert.equal(out.clips, 1);
  assert.equal(out.hooks["temp/goclip/hk/goclip-01.mp4"], "Why traders lose money every week");
});

test("TikTok: gambling never named in post text; a gambling clip is marked not for TikTok", async () => {
  const { tiktokSafe } = await import("../../worker/goclip.js");
  const m = tiktokSafe({ title: "TJR doubles $50,000", description: "Big win.", hashtags: ["#TJR", "#Gambling", "#DoublingMoney"], tags: ["blackjack", "TJR"] },
    { transcript: "we are at the blackjack table" });
  assert.deepEqual(m.hashtags, ["#TJR", "#DoublingMoney"]);
  assert.deepEqual(m.tags, ["TJR"]);
  assert.equal(m.tiktok_risk, "gambling");
  assert.equal(tiktokSafe({ title: "Speed's gift", hashtags: [] }, { transcript: "you are going to japan" }).tiktok_risk, undefined);
});

test("post text never carries gambling or get-rich words (2026-12-12 TikTok ban)", async () => {
  const { tiktokSafe } = await import("../../worker/goclip.js");
  const r = tiktokSafe({ title: "TJR plays Blackjack for guaranteed profits", description: "Betting at the casino",
    hook_text: "Poker night", hashtags: ["#TJR", "#Gambling", "#EasyMoney"], tags: ["poker tips", "trading"] }, {});
  const all = [r.title, r.description, r.hook_text, ...r.hashtags, ...r.tags].join(" ");
  assert.doesNotMatch(all, /gambl|casino|blackjack|poker|betting|guaranteed|easymoney/i);
  assert.deepEqual(r.hashtags, ["#TJR"]);
});


test("Titles: no '<Name> on ...' template, short words, at most 3 hashtags", async () => {
  const { shapeTitle } = await import("../../worker/goclip.js");
  assert.equal(shapeTitle("Marques Brownlee on the iPhone 17 Pro camera #iphone17 #tech", "Marques Brownlee"), "The iPhone 17 Pro camera #MarquesBrownlee #iphone17 #tech");
  assert.equal(shapeTitle("Is the Pixel 10 worth it? #pixel10 #tech #android #google"), "Is the Pixel 10 worth it? #pixel10 #tech #android");
});


test("Titles carry the main character: the creator's searched name (handle) when the title lacks it", async () => {
  const { shapeTitle } = await import("../../worker/goclip.js");
  assert.equal(shapeTitle("Is a $1,600 Motorola worth it? #motorola #smartphone", "Marques Brownlee", "mkbhd"),
    "Is a $1,600 Motorola worth it? #mkbhd #motorola #smartphone");
  assert.equal(shapeTitle("MKBHD tests the brightest phone screen #motorola #tech", "Marques Brownlee", "mkbhd"),
    "MKBHD tests the brightest phone screen #motorola #tech");
  assert.equal(shapeTitle("Is the Pixel 10 worth it? #pixel10 #tech"), "Is the Pixel 10 worth it? #pixel10 #tech");
});

test("Edit like a pro: the 3 best clips of a link are edited by themselves, an edit takes the clip's place, and the plain cut comes back", async () => {
  const { id } = (await call(handleGoclipApi, "POST", "/api/goclip/jobs", { source_url: "https://youtu.be/pro" })).body;
  const k = (n) => `temp/goclip/${id}/goclip-0${n}`;
  await call(handleGoclipMachine, "POST", "/api/engine/goclip/clips", { job_id: id, clips: [
    { n: 1, start: 0, end: 31, duration: 31, score: 70, clean: 1, video_key: k(1) + ".mp4", thumb_key: k(1) + ".jpg" },
    { n: 2, start: 40, end: 75, duration: 35, score: 91, clean: 1, video_key: k(2) + ".mp4", thumb_key: k(2) + ".jpg" },
    { n: 3, start: 80, end: 99, duration: 19, score: 99, video_key: k(3) + ".mp4", thumb_key: k(3) + ".jpg" },
    { n: 4, start: 100, end: 140, duration: 40, score: 80, clean: 1, video_key: k(4) + ".mp4", thumb_key: k(4) + ".jpg" },
    { n: 5, start: 150, end: 190, duration: 40, score: 85, clean: 1, video_key: k(5) + ".mp4", thumb_key: k(5) + ".jpg" }] });
  const before = dispatched.length;
  await call(handleGoclipMachine, "POST", "/api/engine/goclip/status", { id, status: "done" });
  await call(handleGoclipMachine, "POST", "/api/engine/goclip/status", { id, status: "done" });
  const sent = dispatched.slice(before);
  assert.deepEqual(sent.map((s) => JSON.parse(s.body).inputs.n), ["2", "5", "4"]);
  assert.match(sent[0].url, /goclip-edit\.yml\/dispatches$/);
  assert.deepEqual(JSON.parse(sent[0].body).inputs, { mode: "edit", job_id: id, n: "2" });
  const row = (n) => DB.raw.prepare("SELECT * FROM goclip_clips WHERE job_id=? AND n=?").get(id, n);
  assert.equal((await call(handleGoclipApi, "POST", `/api/goclip/clips/${row(2).id}/pro`, {})).status >= 400, true);
  assert.equal((await call(handleGoclipApi, "POST", `/api/goclip/clips/${row(3).id}/pro`, {})).status >= 400, true);
  await call(handleGoclipMachine, "POST", "/api/engine/goclip/pro", { job_id: id, n: 2, status: "done", note: "Claude sonnet", bytes: 5 });
  assert.equal(row(2).video_key, k(2) + "-pro.mp4");
  assert.equal((await call(handleGoclipApi, "POST", `/api/goclip/clips/${row(2).id}/swap`, {})).body.showing, "cut");
  assert.equal(row(2).video_key, k(2) + ".mp4");
  assert.equal((await call(handleGoclipApi, "POST", `/api/goclip/clips/${row(2).id}/swap`, {})).body.showing, "edit");
  assert.equal((await call(handleGoclipApi, "POST", `/api/goclip/clips/${row(1).id}/pro`, {})).body.pro, "queued");
  await call(handleGoclipMachine, "POST", "/api/engine/goclip/pro", { job_id: id, n: 1, status: "failed", note: "limit" });
  assert.equal(row(1).pro, "failed");
  assert.equal(row(1).video_key, k(1) + ".mp4");
});

test("Branding: off until switched on, on for new edits, a button per clip, never by itself on a campaign's clip", async () => {
  const make = async (link, rules) => {
    const { id } = (await call(handleGoclipApi, "POST", "/api/goclip/jobs", { source_url: link, rules })).body;
    const k = `temp/goclip/${id}/goclip-01`;
    await call(handleGoclipMachine, "POST", "/api/engine/goclip/clips", { job_id: id, clips: [
      { n: 1, start: 0, end: 31, duration: 31, score: 90, clean: 1, video_key: k + ".mp4", thumb_key: k + ".jpg" }] });
    return { id, k, row: () => DB.raw.prepare("SELECT * FROM goclip_clips WHERE job_id=? AND n=1").get(id) };
  };
  const done = (c, branded) => call(handleGoclipMachine, "POST", "/api/engine/goclip/pro", { job_id: c.id, n: 1, status: "done", bytes: 5, ...(branded ? { branded: 1 } : {}) });
  const press = async (c) => (await call(handleGoclipApi, "POST", `/api/goclip/clips/${c.row().id}/brand`, {}));
  const a = await make("https://youtu.be/brand-a");
  assert.equal((await press(a)).status >= 400, true);            // not edited yet
  await done(a, true);
  assert.equal(a.row().video_key, a.k + "-pro.mp4");
  assert.equal((await press(a)).body.branding, "on");
  assert.equal(a.row().video_key, a.k + "-pro-brand.mp4");
  assert.equal((await press(a)).body.branding, "off");
  assert.equal((await call(handleGoclipApi, "POST", "/api/goclip/branding", { on: true })).body.brand, true);
  assert.equal((await call(handleGoclipApi, "GET", "/api/goclip/state")).body.brand, true);
  const b = await make("https://youtu.be/brand-b"); await done(b, true);
  assert.equal(b.row().video_key, b.k + "-pro-brand.mp4");
  const c = await make("https://youtu.be/brand-c", { hashtags: "#TJR" }); await done(c, true);
  assert.equal(c.row().video_key, c.k + "-pro.mp4");
  const d = await make("https://youtu.be/brand-d"); await done(d, false);   // edited before branding existed
  assert.equal(d.row().video_key, d.k + "-pro.mp4");
  assert.equal((await press(d)).body.branding, "making");
  assert.equal(JSON.parse(dispatched.at(-1).body).inputs.mode, "brand");
  await call(handleGoclipMachine, "POST", "/api/engine/goclip/pro", { job_id: d.id, n: 1, status: "unbranded" });
  assert.equal((await press(d)).body.branding, "making");        // a failed copy can be asked for again
  await call(handleGoclipMachine, "POST", "/api/engine/goclip/pro", { job_id: d.id, n: 1, status: "branded", bytes: 5 });
  assert.equal(d.row().video_key, d.k + "-pro-brand.mp4");
  await call(handleGoclipApi, "POST", "/api/goclip/branding", { on: false });
});
