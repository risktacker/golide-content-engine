// The length of a customer's video is known before anything is cut, downloaded or paid for (owner 2026-12-24).
import test from "node:test";
import assert from "node:assert/strict";
import { linkedSeconds, uploadedSeconds } from "../../worker/video-length.js";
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
