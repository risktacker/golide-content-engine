// The length of a customer's video is known before anything is cut, downloaded or paid for (owner 2026-12-24).
import test from "node:test";
import assert from "node:assert/strict";
import { linkedSeconds, uploadedSeconds } from "../../worker/video-length.js";
import { siteInfo, siteOf } from "../../worker/other-sites.js";
import { sharedFile, sharedInfo } from "../../worker/shared-file.js";
import { PLANS, tooLong } from "../../worker/goclip-saas.js";

const box = (name, ...parts) => { const body = Buffer.concat(parts), h = Buffer.alloc(8); h.writeUInt32BE(8 + body.length); h.write(name, 4); return Buffer.concat([h, body]); };
const mvhd = (seconds, v1) => { const b = Buffer.alloc(v1 ? 112 : 100); b[0] = v1 ? 1 : 0;
  if (v1) { b.writeUInt32BE(600, 20); b.writeBigUInt64BE(BigInt(seconds * 600), 24); } else { b.writeUInt32BE(600, 12); b.writeUInt32BE(seconds * 600, 16); } return box("mvhd", b); };
const bigMdat = (n) => { const h = Buffer.alloc(16); h.writeUInt32BE(1); h.write("mdat", 4); h.writeBigUInt64BE(BigInt(16 + n), 8); return Buffer.concat([h, Buffer.alloc(n)]); };
const bucket = (file) => { let read = 0; return { get read() { return read; }, head: async () => ({ size: file.length }),
  get: async (_, { range: { offset, length } }) => { read += length; const b = file.subarray(offset, offset + length); return { arrayBuffer: async () => b.buffer.slice(b.byteOffset, b.byteOffset + b.length) }; } }; };

test("a phone's MP4 (its table at the end, 64-bit sizes) is measured from a few bytes", async () => {
  const b = bucket(Buffer.concat([box("ftyp", Buffer.from("isom")), bigMdat(500000), box("moov", mvhd(2400, true))]));
  assert.equal(await uploadedSeconds(b, "k"), 2400); assert.ok(b.read < 1000);
  assert.equal(await uploadedSeconds(bucket(Buffer.concat([box("ftyp", Buffer.from("qt  ")), box("moov", mvhd(90, false))])), "k"), 90);
});
test("another kind of file says 0, and the engine measures it", async () => {
  assert.equal(await uploadedSeconds(bucket(Buffer.from("\x1aE\xdf\xa3 this is a webm file, not an mp4")), "k"), 0);
  assert.equal(await uploadedSeconds({}, "k"), 0);
});
test("a link's length comes from YouTube, by the second way when the first is refused", async () => {
  const real = globalThis.fetch;
  globalThis.fetch = async (u) => String(u).includes("youtubei") ? Response.json({ playabilityStatus: { status: "LOGIN_REQUIRED" } }) : new Response('x"lengthSeconds":"3725"x');
  assert.equal(await linkedSeconds("https://youtu.be/abcdefghijk"), 3725); assert.equal(await linkedSeconds("https://example.com"), 0);
  globalThis.fetch = real;
});
test("each plan clips so much of one video, and the reason names the way out", () => {
  assert.equal(tooLong("free", 20 * 60 + 2), ""); assert.match(tooLong("free", 21 * 60), /up to 20 minutes.*Pick a part/);
  assert.match(tooLong("studio", 4 * 3600), /Pick a part/);
  assert.ok(Object.values(PLANS).every((p) => p.longest <= 90 && p.gb <= 2 && p.longest <= p.minutes));
});

test("Google Drive and Dropbox: the file behind the link, its size and length from a few bytes; a page, a folder or a closed file says why", async () => {
  const cases = JSON.parse((await import("node:fs")).readFileSync(new URL("../fixtures/shared_links.json", import.meta.url), "utf8"));
  for (const [link, file] of cases) assert.equal(sharedFile(link), file, link);
  assert.throws(() => sharedFile("https://drive.google.com/drive/folders/1AbCdEfGhIjKlMn"), /folder/); assert.throws(() => sharedFile("https://www.dropbox.com/scl/fo/abc/x?rlkey=k"), /folder/);
  const real = globalThis.fetch, film = Buffer.concat([box("ftyp", Buffer.from("isom")), bigMdat(500000), box("moov", mvhd(2400, true))]); let sent = 0;
  globalThis.fetch = async (_u, { headers }) => { const [a, b] = headers.range.slice(6).split("-").map(Number), part = film.subarray(a, b + 1); sent += part.length;
    return new Response(part, { status: 206, headers: { "content-type": "application/octet-stream", "content-range": `bytes ${a}-${b}/${film.length}`, "content-disposition": "attachment; filename*=UTF-8''My%20talk.mp4" } }); };
  assert.deepEqual(await sharedInfo("x"), { size: film.length, seconds: 2400, name: "My talk" }); assert.ok(sent < 1200);
  globalThis.fetch = async () => new Response("<html>sign in", { status: 200 }); await assert.rejects(sharedInfo("x"), /Anyone with the link/);
  globalThis.fetch = async () => new Response("%PDF", { status: 206, headers: { "content-type": "application/pdf", "content-range": "bytes 0-15/900" } }); await assert.rejects(sharedInfo("x"), /not a video/);
  globalThis.fetch = real;
});

test("other sites: which one it is, and the length they tell for free; a look-alike address is no site", async () => {
  for (const [l, s] of [["https://www.tiktok.com/@nasa/video/7676868860749827342", "TikTok"], ["https://vm.tiktok.com/ZM123/", "TikTok"], ["https://www.tiktok.com/@nasa", ""], ["https://www.twitch.tv/videos/1916636739", "Twitch"], ["https://www.twitch.tv/xqc", ""], ["https://www.instagram.com/reel/DAbc_1-x/", "Instagram"], ["https://www.instagram.com/share/D-JAodqqm", "Instagram"], ["https://www.instagram.com/nasa", ""], ["https://vimeo.com/1207376272", "Vimeo"], ["https://www.facebook.com/NASA/videos/this-week-at-nasa/1235695737051006/", "Facebook"], ["https://fb.watch/abc", "Facebook"],
    ["https://x.com/NASA/status/1491475671058681863", "X"], ["https://twitter.com/a/status/12", "X"], ["https://x.com/NASA", ""], ["https://netflix.com/watch/1", ""], ["https://vimeo.com.evil.com/123456", ""], ["javascript:alert(1)", ""], ["", ""]]) assert.equal(siteOf(l), s, l);
  const real = globalThis.fetch;
  globalThis.fetch = async (u) => String(u).includes("vimeo") ? Response.json({ duration: 5945, title: "Meeting 3", author_name: "Academies" }) : String(u).includes("twitch") ? new Response('<meta property="og:title" content="NASA&#x27;s Crew-6 - NASA on Twitch"><script>{"duration":"PT12H0M40S"}') : Response.json({ title: "Moon", author_name: "NASA" });
  const v = await siteInfo("https://vimeo.com/1207376272"), t = await siteInfo("https://www.tiktok.com/@nasa/video/7676868860749827342"); assert.deepEqual([v.seconds, v.title, v.creator], [5945, "Meeting 3", "Academies"]); assert.deepEqual([t.seconds, t.title, t.creator], [0, "Moon", "NASA"]); const w = await siteInfo("https://www.twitch.tv/videos/1916636739"); assert.deepEqual([w.seconds, w.title], [43240, "NASA's Crew-6"]);
  globalThis.fetch = async () => { throw new Error("down"); }; assert.equal((await siteInfo("https://vimeo.com/1207376272")).seconds, 0); globalThis.fetch = real;
});
