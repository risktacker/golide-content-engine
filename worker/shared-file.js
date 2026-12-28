// A video file somebody shares from Google Drive or Dropbox (owner 2026-12-28: "our link input only allows youtube links... we need to
// expand that"). It is their own file, so it is taken straight from there: no paid downloader, and it does not count as one of the
// month's YouTube links. Only these addresses are ever asked. The engine reads the same two in goclip/shared_file.py.
import { uploadedSeconds } from "./video-length.js";

/** Where the file itself is; "" for any other link. A folder is no file: it says so. */
export function sharedFile(link) {
  let u; try { u = new URL(String(link || "").trim()); } catch { return ""; }
  const host = u.hostname.toLowerCase();
  if (host === "drive.google.com" || host === "docs.google.com" || host === "drive.usercontent.google.com") {
    if (/\/folders\//.test(u.pathname)) throw new Error("That is a folder. Open the video in Google Drive and share that file.");
    const id = (u.pathname.match(/\/file\/(?:u\/\d+\/)?d\/([\w-]{10,})/) || [])[1] || (/^[\w-]{10,}$/.test(u.searchParams.get("id") || "") ? u.searchParams.get("id") : "");
    if (!id) return "";
    const key = u.searchParams.get("resourcekey");
    return `https://drive.usercontent.google.com/download?id=${id}&export=download&confirm=t${/^[\w-]+$/.test(key || "") ? `&resourcekey=${key}` : ""}`;
  }
  if (["dropbox.com", "www.dropbox.com", "m.dropbox.com"].includes(host)) {
    if (/^\/(?:scl\/fo|sh)\//.test(u.pathname)) throw new Error("That is a folder. Open the video in Dropbox and share that file.");
    if (!/^\/(?:scl\/fi|s)\//.test(u.pathname)) return "";
    const key = u.searchParams.get("rlkey");
    return `https://www.dropbox.com${u.pathname}?${/^\w+$/.test(key || "") ? `rlkey=${key}&` : ""}dl=1`;
  }
  return "";
}

/** Its size, name and length, from a few of its bytes. seconds = 0: a kind of file only the engine can measure. */
export async function sharedInfo(address) {
  const ask = async (offset, length) => {
    const r = await fetch(address, {headers:{range:`bytes=${offset}-${offset + length - 1}`}});
    if (r.status !== 206) { await r.body?.cancel(); throw new Error("We could not open that file. Share it as \"Anyone with the link\" and allow downloads."); }
    return r;
  };
  const first = await ask(0, 16), size = Number((first.headers.get("content-range") || "").split("/")[1]) || 0, kind = first.headers.get("content-type") || "", said = first.headers.get("content-disposition") || "";
  await first.body?.cancel();
  let name = (said.match(/filename\*=UTF-8''([^;]+)/i) || [])[1] || (said.match(/filename="([^"]+)"/i) || [])[1] || "";
  try { name = decodeURIComponent(name); } catch {}
  if (!/^video\//.test(kind) && !/\.(mp4|mov|m4v|mkv|webm|avi)$/i.test(name)) throw new Error("That file is not a video.");
  const seconds = await uploadedSeconds({head:async () => ({size}), get:async (_, {range}) => ask(range.offset, range.length)}, "file");
  return {size, seconds, name:name.replace(/\.[a-z0-9]{2,4}$/i, "").slice(0, 120)};
}
