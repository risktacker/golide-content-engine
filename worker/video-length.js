// How long is this video? Asked before anything is cut, downloaded or paid for (owner 2026-12-24: "before the engine works it
// needs to screen the length of the video uploaded or on link").

// An MP4 or MOV says its length in a small table (moov > mvhd). Only that table's few bytes are read from storage, never the
// video. Returns seconds, or 0 when the file is another kind (the engine measures those before it cuts).
export async function uploadedSeconds(bucket, key) {
  const head = bucket?.head ? await bucket.head(key).catch(() => null) : null;
  if (!head) return 0;
  const read = async (offset, length) => {
    const got = await bucket.get(key, {range:{offset, length:Math.min(length, head.size - offset)}});
    return got ? new DataView(await got.arrayBuffer()) : null;
  };
  const box = (v, at) => {
    let size = v.getUint32(at), skip = 8;
    const name = String.fromCharCode(v.getUint8(at + 4), v.getUint8(at + 5), v.getUint8(at + 6), v.getUint8(at + 7));
    if (size === 1) { if (v.byteLength < at + 16) return null; size = Number(v.getBigUint64(at + 8)); skip = 16; }
    return {name, size, skip};
  };
  try {
    let at = 0;
    for (let i = 0; i < 40 && at + 8 <= head.size; i++) {
      const v = await read(at, 16); if (!v || v.byteLength < 8) return 0;
      const b = box(v, 0); if (!b) return 0;
      if (i === 0 && !/^(ftyp|moov|mdat|wide|free|skip)$/.test(b.name)) return 0;
      if (b.name !== "moov") { if (!b.size || b.size < 8) return 0; at += b.size; continue; }
      const m = await read(at + b.skip, 256); if (!m) return 0;
      for (let p = 0; p + 32 < m.byteLength;) {
        const c = box(m, p); if (!c || c.size < 8) return 0;
        if (c.name !== "mvhd") { p += c.size; continue; }
        const d = p + c.skip, long = m.getUint8(d) === 1;
        const scale = m.getUint32(d + (long ? 20 : 12)), length = long ? Number(m.getBigUint64(d + 24)) : m.getUint32(d + 16);
        return scale ? length / scale : 0;
      }
      return 0;
    }
  } catch {}
  return 0;
}

// A YouTube video's length, from YouTube's own player answer, then from the video's page. 0 when neither says it.
export async function linkedSeconds(link) {
  const id = (String(link).match(/(?:v=|youtu\.be\/|\/shorts\/|\/live\/|\/embed\/)([\w-]{11})/) || [])[1];
  if (!id) return 0;
  const ways = [
    async () => {
      const r = await fetch("https://www.youtube.com/youtubei/v1/player?prettyPrint=false", {method:"POST",
        headers:{"content-type":"application/json", "user-agent":"com.google.android.youtube/20.10.38 (Linux; U; Android 14) gzip"},
        body:JSON.stringify({videoId:id, context:{client:{clientName:"ANDROID", clientVersion:"20.10.38", androidSdkVersion:34, hl:"en"}}})});
      return r.ok ? Number((await r.json())?.videoDetails?.lengthSeconds) : 0;
    },
    async () => {
      const r = await fetch(`https://www.youtube.com/watch?v=${id}&hl=en`, {headers:{"accept-language":"en", cookie:"CONSENT=YES+1; SOCS=CAI"}});
      return r.ok ? Number(((await r.text()).match(/"lengthSeconds":"(\d+)"/) || [])[1]) : 0;
    },
  ];
  for (const way of ways) { const s = await way().catch(() => 0); if (s > 0) return s; }
  return 0;
}
