// GoClip (owner 2026-12-08): every GoClip button against a real SQLite database (studio.golidee.com/goclip).
import test from "node:test";
import assert from "node:assert/strict";
import { DatabaseSync } from "node:sqlite";
import { PLAN_LOOKS, handleGoclipApi, handleGoclipMachine, expire } from "../../worker/goclip.js";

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
  return { prepare: (sql) => stmt(sql), batch: async (l) => { const r = []; for (const s of l) r.push(await s.run()); return r; }, raw: db };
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

test("his Instagram clips are always trial reels, whatever the page sends (owner 2026-12-26)", async () => {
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
  assert.deepEqual(rows.map((r) => r.trial), [1, 1]);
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
  assert.match(aiSeen.findLast((x) => x.includes("Clip transcript")), /Creator in the clip: IShowSpeed/);
  assert.match(aiSeen.findLast((x) => x.includes("Clip transcript")), /must name: Expedia/);
  assert.match(aiSeen.findLast((x) => x.includes("Clip transcript")), /ten thousand dollars from expedia/, "the rewrite reads the clip's own words");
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
  assert.equal(shapeTitle("Marques Brownlee on the iPhone 17 Pro camera #iphone17 #tech", "Marques Brownlee"), "The iPhone 17 Pro camera | Marques Brownlee #MarquesBrownlee #iphone17 #tech");
  assert.equal(shapeTitle("Is the Pixel 10 worth it? #pixel10 #tech #android #google"), "Is the Pixel 10 worth it? #pixel10 #tech #android");
});


test("Titles carry the main character: the creator's searched name (handle) when the title lacks it", async () => {
  const { shapeTitle } = await import("../../worker/goclip.js");
  assert.equal(shapeTitle("Is a $1,600 Motorola worth it? #motorola #smartphone", "Marques Brownlee", "mkbhd"),
    "MKBHD: Is a $1,600 Motorola worth it? #MKBHD #motorola #smartphone");
  assert.equal(shapeTitle("MKBHD tests the brightest phone screen #motorola #tech", "Marques Brownlee", "mkbhd"),
    "MKBHD tests the brightest phone screen #MKBHD #motorola #tech");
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

// ---- owner 2026-12-23: results, campaign check, fixes, brand kit, what edits used
const media = new Map();
const MEDIA = { put: async (k, v) => { media.set(k, v); }, delete: async (k) => { for (const x of [].concat(k)) media.delete(x); },
  get: async (k) => (media.has(k) ? { body: media.get(k), httpMetadata: { contentType: "video/mp4" } } : null) };
const editedClip = async (link, extra = {}, rules) => {
  const { id } = (await call(handleGoclipApi, "POST", "/api/goclip/jobs", { source_url: link, rules })).body;
  const k = `temp/goclip/${id}/goclip-01`;
  await call(handleGoclipMachine, "POST", "/api/engine/goclip/clips", { job_id: id, clips: [
    { n: 1, start: 0, end: 48, duration: 48, score: 90, clean: 1, title: "Clip", transcript: "words said here", video_key: k + ".mp4", thumb_key: k + ".jpg" }] });
  const row = () => DB.raw.prepare("SELECT * FROM goclip_clips WHERE job_id=? AND n=1").get(id);
  const done = (more = {}) => call(handleGoclipMachine, "POST", "/api/engine/goclip/pro", { job_id: id, n: 1, status: "done", bytes: 5, branded: 1, project: true,
    note: "Claude sonnet on your plan, 17 min", shots: [{ at: 0, what: "Captions for every word" }, { at: 3.4, what: "Apple tile grid" }, { at: 7.6, what: "Google Home page card" }], ...extra, ...more });
  const act = (what, body = {}) => call(handleGoclipApi, "POST", `/api/goclip/clips/${row().id}/${what}`, body);
  return { id, k, row, done, act };
};
const card = async (id) => (await call(handleGoclipApi, "GET", "/api/goclip/state")).body.clips.find((c) => c.job_id === id);

test("Change this edit: hook and a block together, the edit stays when a change fails, Undo brings the old one back", async () => {
  env.MEDIA = MEDIA;
  const c = await editedClip("https://youtu.be/fix-a");
  assert.equal((await c.act("fix", { hook: true })).status >= 400, true);                 // not edited yet
  await c.done();
  assert.deepEqual((await card(c.id)).shots.map((s) => s.what), ["Apple tile grid", "Google Home page card"]);
  assert.equal((await c.act("fix", {})).status >= 400, true);                             // nothing asked
  assert.equal((await c.act("fix", { hook: true, block: "1" })).body.fix, "queued");
  const sent = JSON.parse(dispatched.at(-1).body).inputs;
  assert.equal(sent.mode, "fix");
  assert.match(sent.change, /no hook text\. Add one/); assert.match(sent.change, /7\.6 s \("Google Home page card"\)/);
  assert.equal((await c.act("fix", { hook: true })).status >= 400, true);                 // one change at a time
  await call(handleGoclipMachine, "POST", "/api/engine/goclip/pro", { job_id: c.id, n: 1, status: "failed", note: "ran out", fix: 1 });
  assert.equal(c.row().pro, "done"); assert.equal(c.row().fix, "failed"); assert.equal(c.row().video_key, c.k + "-pro.mp4");
  await c.act("brand");                                                                  // shown with the tag now
  assert.equal((await c.act("fix", { text: "bigger logos" })).status, 200);
  media.set(c.k + "-pro.mp4", "new"); media.set(c.k + "-pro-old.mp4", "before");
  await c.done({ fix: 1, shots: [{ at: 3.4, what: "Apple tile grid" }] });
  assert.equal(c.row().video_key, c.k + "-pro-brand.mp4", "a change keeps showing what was shown");
  assert.equal((await card(c.id)).shots.length, 1);
  assert.equal((await c.act("undo")).body.undone, true);
  assert.equal(media.get(c.k + "-pro.mp4"), "before");
  assert.equal((await card(c.id)).shots.length, 2);
  assert.equal((await c.act("undo")).status >= 400, true);
});

test("An edit made before projects were kept says so instead of failing later", async () => {
  const c = await editedClip("https://youtu.be/fix-b", { project: false });
  await c.done();
  assert.match((await c.act("fix", { hook: true })).body.error, /before its project was kept/);
});

test("Campaign check: a broken rule stops the post with its reason; Post anyway is his call; no rules, no check", async () => {
  const plain = await editedClip("https://youtu.be/check-0"); assert.equal((await card(plain.id)).check, null);
  const c = await editedClip("https://youtu.be/check-a", {}, { hashtags: "#TJR", max_seconds: 45, brief: "No reposts. Keep the speaker's words." });
  const seen = await card(c.id);
  assert.equal(seen.check.verdict, "fail");
  assert.match(JSON.stringify(seen.check.items), /At most 45 s long.*the clip is 48 s/);
  const accounts = (await call(handleGoclipApi, "GET", "/api/goclip/state")).body.accounts;
  assert.ok(accounts.length);
  {
    const body = { clip_ids: [c.row().id], account_ids: [accounts[0].id] };
    const stopped = await call(handleGoclipApi, "POST", "/api/goclip/post", body);
    assert.equal(stopped.body.queued, 0); assert.match(stopped.body.blocked[0].why[0], /At most 45 s/);
    assert.equal((await call(handleGoclipApi, "POST", "/api/goclip/post", { ...body, force: true })).body.queued, 1);
    DB.raw.prepare("DELETE FROM goclip_posts WHERE clip_id=?").run(c.row().id);
  }
  await c.done(); await c.act("brand");
  assert.match(JSON.stringify((await card(c.id)).check.items), /No logo of ours.*switch Branding off/);
  assert.equal((await c.act("check")).body.check.read, true);
});

test("Campaign check: the campaign's own words are read by the model once per version of the clip", async () => {
  const { readRules, checkKey, storedCheck } = await import("../../worker/goclip-plus.js");
  const { cleanRules } = await import("../../worker/goclip.js");
  const rules = cleanRules({ brief: "Only clips about trading." }), clip = { title: "T", duration: 40, meta: "{}", transcript: "cooking", pro: "", cut_key: "", video_key: "a.mp4" };
  const items = await readRules(env, clip, rules, async () => ({ items: [{ rule: "About trading", ok: "fail", why: "it is about cooking" }, { rule: "x", ok: "maybe", why: "" }] }));
  assert.deepEqual(items, [{ ok: "fail", rule: "About trading", why: "it is about cooking" }]);
  clip.rule_check = JSON.stringify({ key: checkKey(clip, rules), items });
  assert.equal(storedCheck(clip, rules).length, 1);
  assert.equal(storedCheck({ ...clip, title: "New" }, rules), null, "a changed title is read again");
});

test("Results: a post joins them, one posted by hand too, the numbers come back, and nothing is claimed too early", async () => {
  const c = await editedClip("https://youtu.be/res-a");
  assert.equal((await c.act("link", { url: "https://example.com/x" })).status >= 400, true);
  assert.equal((await c.act("link", { url: "https://www.youtube.com/shorts/abcdefghijk?feature=share" })).body.platform, "youtube");
  assert.equal(JSON.parse(dispatched.at(-1).body).inputs.mode, "stats");
  assert.equal((await c.act("link", { url: "https://youtu.be/abcdefghijk" })).status >= 400, true);   // the same post twice
  assert.equal((await c.act("link", { url: "https://vm.tiktok.com/ZM123/" })).status >= 400, true);   // YouTube only
  const due = (await call(handleGoclipMachine, "GET", "/api/engine/goclip/results")).body.results.find((r) => r.content_id === "abcdefghijk");
  await call(handleGoclipMachine, "POST", "/api/engine/goclip/results", { results: [{ id: due.id, views: "1200", likes: "30", comments: null, kept_pct: 61.5 }] });
  const state = (await call(handleGoclipApi, "GET", "/api/goclip/state")).body;
  const mine = state.results.find((r) => r.id === due.id);
  assert.equal(mine.views, 1200); assert.equal(mine.kept_pct, 61.5);
  assert.equal(state.learned.lines.length, 0);
  assert.ok(state.results.every((r) => r.platform === "youtube"));
});

test("Learning: clips are judged against their own account, a pattern needs 3 clips on both sides", async () => {
  const { learned } = await import("../../worker/goclip-plus.js");
  const old = new Date(Date.now() - 5 * 86400e3).toISOString();
  const row = (views, edited, label = "A", over = {}) => ({ views, edited, platform: "youtube", account_label: label, title: "T", hook: "h", duration: 50, posted_at: old, ...over });
  assert.equal(learned([row(10, 1), row(20, 0)]).lines.length, 0);
  const rows = [row(900, 1), row(800, 1), row(1000, 1), row(100, 0), row(120, 0), row(90, 0)];
  assert.match(learned(rows).lines[0], /^Edited clips do .*x the views of plain cuts \(3 against 3 clips\)$/);
  assert.equal(learned(rows.map((r) => ({ ...r, posted_at: new Date().toISOString() }))).count, 0, "too young to judge");
  assert.equal(learned(rows.slice(0, 3).concat(rows.slice(3, 5), row(95, 1))).lines.length, 0);
  // a small account's normal clips are not called weak because another account is big
  const two = learned([row(10, 0, "small"), row(10, 0, "small"), row(10, 0, "small"), row(9000, 1), row(9000, 1), row(9000, 1)]);
  assert.equal(two.lines.length, 0);
});

test("Brand kit: saved clean, bad values fall back, the logo must be a PNG", async () => {
  env.MEDIA = MEDIA;
  const kit = (await call(handleGoclipApi, "POST", "/api/goclip/kit", { name: "  My Clips ", lead: "", color: "red", caption_color: "#12ab34", caption_look: "neon", logo: 1 })).body.kit;
  assert.deepEqual(kit, { name: "My Clips", lead: "", color: "#E8BC54", caption_color: "#12AB34", caption_look: "", logo: 0 });
  const put = (bytes) => { const url = new URL("https://studio.golidee.com/api/goclip/kit/logo"); return handleGoclipApi(new Request(url, { method: "PUT", body: new Uint8Array(bytes) }), env, url); };
  assert.equal((await put([1, 2, 3, 4])).status >= 400, true);
  assert.equal((await (await put([137, 80, 78, 71, 1])).json()).kit.logo, 1);
  assert.equal((await call(handleGoclipMachine, "GET", "/api/engine/goclip/kit")).body.kit.name, "My Clips");
  assert.equal((await (await put([])).json()).kit.logo, 0);
  await call(handleGoclipApi, "POST", "/api/goclip/kit", { name: "GOLIDE", lead: "Edited by", color: "#E8BC54" });
});

test("His own edits take the caption styles in turn, in the order of the page, whoever starts first", async () => {
  const clip = (n, score) => ({ n, start: n * 50, end: n * 50 + 40, duration: 40, score, title: "c" + n, video_key: `temp/goclip/f/goclip-0${n}.mp4`, thumb_key: `temp/goclip/f/goclip-0${n}.jpg`, clean: 1 });
  const font = async (id, n, task = null) => { const url = new URL(`https://studio.golidee.com/api/engine/goclip/kit?id=${id}&n=${n}`); return (await (await handleGoclipMachine(new Request(url), env, url, task)).json()).caption_font; };
  const run = async (link) => {
    const { id } = (await call(handleGoclipApi, "POST", "/api/goclip/jobs", { source_url: link })).body;
    await call(handleGoclipMachine, "POST", "/api/engine/goclip/clips", { job_id: id, clips: [clip(1, 80), clip(2, 90), clip(3, 60), clip(4, 61), clip(5, 95), clip(6, 50)] });
    await call(handleGoclipMachine, "POST", "/api/engine/goclip/status", { id, status: "done" });
    return id;
  };
  DB.raw.prepare("DELETE FROM goclip_settings WHERE k='own:font'").run();
  const a = await run("https://youtu.be/fonts1");
  assert.deepEqual([await font(a, 5), await font(a, 1), await font(a, 2)], ["plate", "fill", "marker"]);      // asked in any order, any number of times
  assert.equal(await font(a, 3), "");                                                                          // not edited: no turn used up
  const b = await run("https://youtu.be/fonts2");
  assert.deepEqual([await font(b, 1), await font(b, 2), await font(b, 5)], ["pill", "serif", "poster"]);      // the next video goes on where this one ended
  assert.equal(await font(a, 1, { owner_id: "u1" }), undefined);
});

test("Captions change on a finished edit: style by plan, no minute taken, a failed change leaves the clip as it was (owner 30 Dec 2026)", async () => {
  const clip = { n: 1, start: 0, end: 40, duration: 40, score: 80, title: "c", video_key: "temp/goclip/cp/goclip-01.mp4", thumb_key: "temp/goclip/cp/goclip-01.jpg", clean: 1 };
  const { id } = (await call(handleGoclipApi, "POST", "/api/goclip/jobs", { source_url: "https://youtu.be/caps1" })).body;
  await call(handleGoclipMachine, "POST", "/api/engine/goclip/clips", { job_id: id, clips: [clip] });
  const row = () => DB.raw.prepare("SELECT * FROM goclip_clips WHERE job_id=?").get(id), caps = () => JSON.parse(row().caps || "null"), cid = row().id;
  const pick = (look, colour = "#4FB8FF") => call(handleGoclipApi, "POST", `/api/goclip/clips/${cid}/captions`, { look, colour });
  const report = (more) => call(handleGoclipMachine, "POST", "/api/engine/goclip/pro", { job_id: id, n: 1, ...more });
  await report({ status: "done", bytes: 1, shots: [], project: true });
  assert.match((await pick("pill")).body.error, /before captions could be changed/);                    // an edit without the layer
  await report({ status: "done", bytes: 1, shots: [], project: true, captions: { look: "serif", colour: "#ffd60a" } });
  assert.equal(caps().look, "serif");
  assert.equal((await pick("nonsense")).status, 400); assert.equal((await pick("pill", "red")).status, 400);
  assert.match((await pick("serif", "#ffd60a")).body.error, /already/);
  assert.equal((await pick("pill")).status, 200);
  assert.deepEqual([caps().state, caps().want], ["queued", { look: "pill", colour: "#4fb8ff", variant: "" }]);
  assert.match((await pick("fill")).body.error, /already being changed/);
  await report({ status: "captions-failed" }); assert.deepEqual([caps().state, caps().look], ["failed", "serif"]);
  await pick("pill"); await report({ status: "captions", bytes: 5, captions: { look: "pill", colour: "#4fb8ff" } });
  assert.deepEqual([caps().state, caps().look, caps().colour, caps().n, row().pro], ["", "pill", "#4fb8ff", 2, "done"]);
  assert.deepEqual(PLAN_LOOKS.free.length + "," + PLAN_LOOKS.starter.length + "," + PLAN_LOOKS.pro.length, "2,4,7");
});

test("What edits used: real minutes and real API amounts, failed ones listed and not counted as finished", async () => {
  const { readUse } = await import("../../worker/goclip-plus.js");
  assert.deepEqual(readUse("Claude sonnet on your plan, 17 min"), { payer: "plan", usd: null, minutes: 17 });
  assert.deepEqual(readUse("Claude (sonnet) on the API, $1.23, 20 min"), { payer: "api", usd: 1.23, minutes: 20 });
  assert.deepEqual(readUse("the editor ran out of time (the API, $0.4)"), { payer: "api", usd: 0.4, minutes: null });
  DB.raw.exec("DELETE FROM goclip_ledger");
  const c = await editedClip("https://youtu.be/use-a"); await c.done();
  await call(handleGoclipMachine, "POST", "/api/engine/goclip/pro", { job_id: c.id, n: 1, status: "failed", note: "ran out (the API, $0.4)", fix: 1 });
  const used = (await call(handleGoclipApi, "GET", "/api/goclip/state")).body.used;
  assert.equal(used.done, 1); assert.equal(used.failed, 1); assert.equal(used.minutes, 17); assert.equal(used.on_plan, 1); assert.equal(used.usd, 0.4);
});

test("Shorten the hook shortens the one there; without one it adds a short one", async () => {
  const { fixOrder } = await import("../../worker/goclip-plus.js");
  assert.match(fixOrder({ meta: JSON.stringify({ hook_text: "A long hook line" }) }, { hook: true }).order, /^Shorten the hook/);
  assert.match(fixOrder({ meta: "{}" }, { hook: true }).label, /added/);
});

test("TikTok is an account in GoClip once its key is saved: no link in the caption, never a gambling clip (owner 2026-12-23)", async () => {
  DB.raw.exec("CREATE TABLE IF NOT EXISTS keyed_platforms (platform TEXT PRIMARY KEY, values_enc TEXT NOT NULL, updated_at TEXT NOT NULL)");
  const has = async () => (await call(handleGoclipApi, "GET", "/api/goclip/state")).body.accounts.some((a) => a.id === "main:tiktok");
  assert.equal(await has(), false);
  DB.raw.exec("INSERT INTO keyed_platforms VALUES ('tiktok','x','now')");
  assert.equal(await has(), true);
  const c = await editedClip("https://youtu.be/tiktok-a"), body = { clip_ids: [c.row().id], account_ids: ["main:tiktok"] };
  assert.equal((await call(handleGoclipApi, "POST", "/api/goclip/post", body)).body.queued, 1);
  const post = DB.raw.prepare("SELECT * FROM goclip_posts WHERE clip_id=?").get(c.row().id);
  assert.equal(post.platform, "tiktok"); assert.ok(!/https?:/.test(post.caption));
  DB.raw.prepare("DELETE FROM goclip_posts WHERE clip_id=?").run(c.row().id);
  DB.raw.prepare("UPDATE goclip_clips SET meta=? WHERE id=?").run(JSON.stringify({ title: "T", tiktok_risk: "gambling" }), c.row().id);
  const stopped = await call(handleGoclipApi, "POST", "/api/goclip/post", { ...body, force: true });
  assert.equal(stopped.body.queued, 0); assert.match(stopped.body.blocked[0].why[0], /gambling/);
  DB.raw.exec("DELETE FROM keyed_platforms");
});

test("The creator's name is in the title's words AND a hashtag, in the description and in the tags (owner 2026-12-24)", async () => {
  const { named, credited, searchName } = await import("../../worker/goclip.js");
  const job = { creator:"Marques Brownlee", creator_url:"https://www.youtube.com/@mkbhd", source_url:"https://youtu.be/x", rules:"{}" };
  const seen = ["OnePlus 16 vs Older Model #mkbhd", "OnePlus 16 Battery Life Test #mkbhd", "OnePlus 16 GPU Upgrade Worth It? #MKBHD #OnePlus16", "MKBHD Not Impressed With HomeView",
    "OnePlus 16 Review Marques Brownlee #OnePlus16 #MKBHD", "A title " + "that is far too long ".repeat(6) + "#a #b #c #d"].map((title) => credited({ title, description:"What changed.", hashtags:["#shorts"], tags:["oneplus"] }, job));
  for (const m of seen) {
    const words = m.title.replace(/#\S+/g, "");
    assert.match(words, /MKBHD|Marques Brownlee/, m.title); assert.match(m.title, /#mkbhd/i, m.title); assert.ok(m.title.length <= 100);
    assert.ok((m.title.match(/#/g) || []).length <= 3); assert.match(m.description, /Marques Brownlee \(MKBHD\)/);
    assert.ok(m.hashtags.includes("#MKBHD") && m.tags.includes("MKBHD") && m.tags.includes("Marques Brownlee"));
  }
  assert.ok(new Set(seen.slice(0, 3).map((m) => m.title.startsWith("MKBHD:"))).size === 2, "not every title opens the same way");
  assert.equal(named(named("X test", "TJR"), "TJR"), named("X test", "TJR"), "adding it twice changes nothing");
  assert.equal(searchName("Tom Bilyeu", "TomBilyeu"), "Tom Bilyeu");
});

test("One customer never reaches another's clips, videos or files, at the clip itself (owner 31 Dec 2026)", async () => {
  const files = { "temp/goclip/annsjob/goclip-01.mp4": "ann", "temp/goclip/bensjob/goclip-01.mp4": "ben", "temp/goclip/hisjob/goclip-01.mp4": "owner" };
  const e = { ...env, MEDIA: { get: async (k) => files[k] ? { body: files[k], size: files[k].length, httpMetadata: {} } : null, delete: async () => {}, resumeMultipartUpload: () => ({ uploadPart: async () => ({ partNumber: 1, etag: "x" }), complete: async () => {} }) } };
  for (const [job, owner] of [["annsjob", "ann"], ["bensjob", "ben"], ["hisjob", ""]]) {
    DB.raw.prepare("INSERT INTO goclip_jobs (id,title,source_url,upload_key,status,note,max_clips,min_score,created_at,updated_at,owner_id) VALUES (?,?,'','','done','',0,0,'2026-12-31','2026-12-31',?)").run(job, job, owner);
    await call(handleGoclipMachine, "POST", "/api/engine/goclip/clips", { job_id: job, clips: [{ n: 1, start: 0, end: 40, duration: 40, score: 80, title: job, video_key: `temp/goclip/${job}/goclip-01.mp4`, thumb_key: "", clean: 1 }] });
  }
  const clip = (job) => DB.raw.prepare("SELECT * FROM goclip_clips WHERE job_id=?").get(job);
  const as = async (who, method, path, body) => { const url = new URL("https://golidee.com" + path);
    return handleGoclipApi(new Request(url, { method, body: body === undefined ? undefined : JSON.stringify(body) }), e, url, who); };
  const file = (job) => `/api/goclip/file?key=temp/goclip/${job}/goclip-01.mp4`;
  // his own opens, also as a download
  assert.equal(await (await as("ann", "GET", file("annsjob"))).text(), "ann"); assert.equal((await as("ben", "GET", file("bensjob") + "&download=1")).status, 200);
  assert.equal((await as("ann", "POST", `/api/goclip/clips/${clip("annsjob").id}/mark`, { mark: "keep" })).status, 200);
  // another customer's, and the owner's, do not: open, download, change, delete, run again
  const before = JSON.stringify([clip("bensjob"), clip("hisjob")]), sent = dispatched.length;
  for (const job of ["bensjob", "hisjob"]) {
    for (const k of [file(job), file(job) + "&download=1", `/api/goclip/file?key=temp/goclip/annsjob/../${job}/goclip-01.mp4`]) assert.equal((await as("ann", "GET", k)).status, 404, k);
    for (const what of ["pro", "swap", "brand", "fix", "undo", "check", "link", "captions", "mark", "delete"]) assert.equal((await as("ann", "POST", `/api/goclip/clips/${clip(job).id}/${what}`, { look: "pill", colour: "#ffffff", mark: "skip" })).status, 404, what);
    for (const what of ["rules", "run", "delete"]) assert.equal((await as("ann", "POST", `/api/goclip/jobs/${job}/${what}`, {})).status, 404, what);
  }
  assert.equal(JSON.stringify([clip("bensjob"), clip("hisjob")]), before); assert.equal(dispatched.length, sent);
  // another's upload cannot be written to, finished or clipped; the owner's accounts are not his to touch
  const started = await (await handleGoclipApi(new Request("https://golidee.com/api/goclip/upload/start", { method: "POST", body: JSON.stringify({ filename: "a.mp4" }) }), { ...e, MEDIA: { ...e.MEDIA, createMultipartUpload: async () => ({ uploadId: "u" }) } }, new URL("https://golidee.com/api/goclip/upload/start"), "ben")).json();
  assert.equal((await as("ann", "PUT", `/api/goclip/upload/part?key=${started.key}&upload_id=u&part=1`, {})).status, 404); assert.equal((await as("ben", "PUT", `/api/goclip/upload/part?key=${started.key}&upload_id=u&part=1`, {})).status, 200);
  assert.equal((await as("ann", "POST", "/api/goclip/upload/complete", { key: started.key, upload_id: "u", parts: [] })).status, 400); assert.equal((await as("ben", "POST", "/api/goclip/upload/complete", { key: started.key, upload_id: "u", parts: [] })).status, 200);
  assert.equal((await as("ann", "POST", "/api/goclip/jobs", { upload_key: started.key })).status, 400);
  assert.equal((await as("ann", "POST", "/api/goclip/accounts/remove", { id: "x" })).status, 404);
  // the list shows only his, and the owner still opens his own
  const list = await (await as("ann", "GET", "/api/goclip/state")).json(); assert.deepEqual(list.jobs.map((j) => j.id), ["annsjob"]); assert.deepEqual(list.clips.map((c) => c.job_id), ["annsjob"]);
  assert.equal((await as("", "GET", file("hisjob"))).status, 200);
});

test("A clip is shown as it was cut, then its edit starts by itself, and a deleted one stays deleted (owner 31 Dec 2026)", async () => {
  const job = "firstjob", add = (extra) => call(handleGoclipMachine, "POST", "/api/engine/goclip/clips", { job_id: job, clips: [{ start: 0, end: 40, duration: 40, score: 80, title: "T", thumb_key: "", ...extra }] });
  DB.raw.prepare("INSERT INTO goclip_jobs (id,title,source_url,upload_key,status,note,max_clips,min_score,created_at,updated_at,owner_id) VALUES (?,?,'','','cutting','',0,0,'2026-12-31','2026-12-31','')").run(job, job);
  const at = (n) => DB.raw.prepare("SELECT * FROM goclip_clips WHERE job_id=? AND n=?").get(job, n);
  for (const n of [1, 2, 3]) await add({ n, first: 1, video_key: `temp/goclip/${job}/goclip-0${n}-first.mp4` });
  assert.equal(at(1).pro, "soon"); assert.match(at(1).video_key, /-first\.mp4$/);
  assert.equal((await call(handleGoclipApi, "POST", `/api/goclip/clips/${at(1).id}/pro`, {})).status, 400);
  DB.raw.prepare("DELETE FROM goclip_clips WHERE job_id=? AND n=2").run(job);
  await add({ n: 1, clean: 1, again: 1, video_key: `temp/goclip/${job}/goclip-01.mp4` }); await add({ n: 2, clean: 1, again: 1, video_key: `temp/goclip/${job}/goclip-02.mp4` });
  assert.equal(at(1).pro, "ready"); assert.equal(at(1).video_key, `temp/goclip/${job}/goclip-01.mp4`); assert.equal(at(2), undefined);
  await call(handleGoclipMachine, "POST", "/api/engine/goclip/status", { id: job, status: "failed", note: "x" }); assert.equal(at(3).pro, "");
});

test("A customer's edits start with each cut, the mail waits for the last one and the long video goes (owner 2 Jan 2027: one after the other took 50 minutes)", async () => {
  const job = "sidejob", gone = [], e = { ...env, MEDIA: { ...env.MEDIA, list: async ({ prefix }) => ({ objects: [{ key: prefix + "part-000" }] }), delete: async (k) => gone.push(...[k].flat()) } };
  const send = (path, body) => handleGoclipMachine(new Request("https://studio.golidee.com" + path, { method: "POST", body: JSON.stringify(body) }), e, new URL("https://studio.golidee.com" + path));
  const add = (extra) => send("/api/engine/goclip/clips", { job_id: job, clips: [{ start: 0, end: 40, duration: 40, score: 80, title: "T", thumb_key: "", ...extra }] });
  const pro = (n) => DB.raw.prepare("SELECT pro FROM goclip_clips WHERE job_id=? AND n=?").get(job, n).pro;
  DB.raw.prepare("INSERT INTO goclip_jobs (id,title,source_url,upload_key,status,note,max_clips,min_score,created_at,updated_at,owner_id) VALUES (?,?,'','','cutting','',0,0,'2027-01-02','2027-01-02','side')").run(job, job);
  await add({ n: 1, first: 1, edit: 1, video_key: `temp/goclip/${job}/goclip-01-first.mp4` });
  assert.equal(pro(1), "queued"); assert.equal(DB.raw.prepare("SELECT COUNT(*) n FROM goclip_tasks WHERE job_id=? AND kind='auto'").get(job).n, 1);
  await add({ n: 1, made: 1, again: 1, video_key: `temp/goclip/${job}/goclip-01.mp4` });
  assert.equal(pro(1), "editing"); assert.equal(DB.raw.prepare("SELECT COUNT(*) n FROM goclip_tasks WHERE job_id=?").get(job).n, 1, "made ready asks for no second edit");
  await send("/api/engine/goclip/pro", { job_id: job, n: 1, status: "done", bytes: 1 });
  assert.equal(pro(1), "done"); assert.deepEqual(gone, [], "the other clips still need the video");
  await send("/api/engine/goclip/status", { id: job, status: "done", note: "1 clips" });
  assert.deepEqual(gone, [`temp/goclip/${job}/cache/part-000`]);
});

test("His 3 best edits start while the other clips are still made ready (owner 2 Jan 2027)", async () => {
  const job = "bestjob", pro = () => DB.raw.prepare("SELECT n,pro FROM goclip_clips WHERE job_id=? ORDER BY n").all(job).map((r) => r.pro).join();
  const add = (extra) => call(handleGoclipMachine, "POST", "/api/engine/goclip/clips", { job_id: job, clips: [{ start: 0, end: 40, duration: 40, title: "T", thumb_key: "", video_key: `temp/goclip/${job}/goclip-0${extra.n}.mp4`, ...extra }] });
  DB.raw.prepare("INSERT INTO goclip_jobs (id,title,source_url,upload_key,status,note,max_clips,min_score,created_at,updated_at,owner_id) VALUES (?,?,'','','cutting','',0,0,'2027-01-02','2027-01-02','')").run(job, job);
  for (const n of [1, 2, 3, 4]) await add({ n, first: 1, score: 80 + n });
  for (const n of [4, 3, 2, 1]) await add({ n, clean: 1, again: 1, best: 1, score: 80 + n });
  assert.equal(pro(), "ready,queued,queued,queued");
  await call(handleGoclipMachine, "POST", "/api/engine/goclip/status", { id: job, status: "done", note: "4 clips" });
  assert.equal(pro(), "ready,queued,queued,queued", "never more than 3");
});
