// Links from other sites than YouTube (owner 2026-12-28: "our link input only allows youtube links... we need to expand that"). Which site it is,
// and what it tells for free before anything is downloaded. The engine takes them through one downloader (apify_video.py MANY_SITES).
const SITES = [
  ["TikTok", /^(www\.|m\.)?tiktok\.com$/, /\/(video\/\d+|t\/\w+)/], ["TikTok", /^(vm|vt)\.tiktok\.com$/, /^\/\w+/],
  ["Vimeo", /^(www\.|player\.)?vimeo\.com$/, /\/\d{5,}/],
  ["Facebook", /^(www\.|m\.|web\.)?facebook\.com$/, /\/(videos|reel|share\/[vr]|watch)\b/], ["Facebook", /^fb\.watch$/, /^\/[\w-]+/],
  ["Instagram", /^(www\.|m\.)?instagram\.com$/, /^\/([\w.]+\/)?(reels?|p|tv|share)\/[\w-]+/],
  ["Twitch", /^(www\.|m\.)?twitch\.tv$/, /^\/(videos\/\d+|\w+\/v\/\d+)/],
  ["X", /^(www\.|mobile\.)?(x|twitter)\.com$/, /\/status\/\d+/],
];
export const TAKES = "GoClip takes links from YouTube, Google Drive, Dropbox, TikTok, Instagram, Vimeo, Facebook, X and Twitch. Any other video: upload the file.";
/** Sites whose long videos are taken by the part (owner 2026-12-28): only the pieces inside it are fetched, never the whole stream. */
export const byPart = (link) => siteOf(link) === "Twitch";
export function siteOf(link) {
  let u; try { u = new URL(String(link || "").trim()); } catch { return ""; }
  return u.protocol === "https:" || u.protocol === "http:" ? (SITES.find(([, host, path]) => host.test(u.hostname.toLowerCase()) && path.test(u.pathname)) || [""])[0] : "";
}
const secondsOf = (iso) => { const m = /^PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?$/.exec(iso || ""); return m ? (Number(m[1]) || 0) * 3600 + (Number(m[2]) || 0) * 60 + (Number(m[3]) || 0) : 0; };
/** What the site says by itself: seconds (0 = it does not say; the engine measures it), title and maker. */
export async function siteInfo(link) {
  const site = siteOf(link), none = {site, seconds:0, title:"", creator:"", creator_url:""};
  try {
    if (site === "Vimeo") {
      const r = await fetch(`https://vimeo.com/api/oembed.json?url=${encodeURIComponent(link)}`), d = r.ok ? await r.json() : {};
      return {...none, seconds:Number(d.duration) || 0, title:String(d.title || "").slice(0, 160), creator:String(d.author_name || "").slice(0, 80), creator_url:String(d.author_url || "").slice(0, 200)};
    }
    if (site === "Twitch") {
      const r = await fetch(link, {headers:{"accept-language":"en"}}), page = r.ok ? await r.text() : "";
      const title = (page.match(/<meta property="og:title" content="([^"]+)"/) || [])[1] || "";
      return {...none, seconds:secondsOf((page.match(/"duration":"(PT[0-9HMS]+)"/) || [])[1]), title:title.replace(/&#x27;|&#39;/g, "'").replace(/&amp;/g, "&").replace(/&quot;/g, '"').replace(/ - [^-]+ on Twitch$/, "").slice(0, 160)};
    }
    if (site === "TikTok") {
      const r = await fetch(`https://www.tiktok.com/oembed?url=${encodeURIComponent(link)}`), d = r.ok ? await r.json() : {};
      return {...none, title:String(d.title || "").slice(0, 160), creator:String(d.author_name || "").slice(0, 80), creator_url:String(d.author_url || "").slice(0, 200)};
    }
  } catch {}
  return none;
}
