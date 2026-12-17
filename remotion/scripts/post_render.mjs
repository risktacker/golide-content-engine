// Draws one GOLIDE social post from assets/posts/designs.html (owner 2026-12-17): a still (the end state) or a Reel
// (frames stepped with window.setT, encoded by ffmpeg with a music bed). Usage:
//   node post_render.mjs <post.json> <out.png|out.mp4> <width> <height> [seconds] [music.mp3]
import { spawn } from "node:child_process";
import { readFileSync } from "node:fs";
import { resolve, dirname } from "node:path";
import { fileURLToPath } from "node:url";

const [, , dataPath, out, w = "1080", h = "1350", secs = "7", music = ""] = process.argv;
const here = dirname(fileURLToPath(import.meta.url));
const page_url = "file://" + resolve(here, "../../assets/posts/designs.html") + `?w=${w}&h=${h}`;
const post = JSON.parse(readFileSync(dataPath, "utf8"));
const video = out.endsWith(".mp4");
post.end = video ? Number(secs) : 6;

// puppeteer-core with the machine's Chrome (the loop machine installs only that), else full puppeteer
let puppeteer;
try { puppeteer = (await import("puppeteer-core")).default; } catch { puppeteer = (await import("puppeteer")).default; }
const browser = await puppeteer.launch({
  executablePath: process.env.CHROME || "/usr/bin/google-chrome",
  args: ["--no-sandbox", "--disable-gpu", "--allow-file-access-from-files", "--font-render-hinting=none"],
});
const page = await browser.newPage();
page.on("pageerror", (e) => console.error("PAGE ERROR", e.message));
await page.setViewport({ width: Number(w), height: Number(h), deviceScaleFactor: 1 });
await page.evaluateOnNewDocument((p) => { window.POST = p; }, post);
await page.goto(page_url, { waitUntil: "load" });
await page.evaluate(() => window.READY);

if (!video) {
  await page.evaluate(() => window.setT(99));
  await page.screenshot({ path: out, type: "png" });
} else {
  const fps = 30, n = Math.round(Number(secs) * fps);
  const args = ["-y", "-v", "error", "-f", "image2pipe", "-framerate", String(fps), "-i", "-"];
  if (music) args.push("-i", music);
  args.push("-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p", "-r", String(fps));
  if (music) args.push("-c:a", "aac", "-b:a", "160k", "-af", `afade=t=in:d=0.4,afade=t=out:st=${Number(secs) - 1.2}:d=1.2,volume=0.7`, "-shortest");
  args.push("-movflags", "+faststart", out);
  const ff = spawn("ffmpeg", args, { stdio: ["pipe", "inherit", "inherit"] });
  for (let i = 0; i < n; i++) {
    await page.evaluate((t) => window.setT(t), i / fps);
    const buf = await page.screenshot({ type: "jpeg", quality: 92 });
    if (!ff.stdin.write(buf)) await new Promise((r) => ff.stdin.once("drain", r));
  }
  ff.stdin.end();
  await new Promise((r, j) => ff.on("close", (code) => (code ? j(new Error("ffmpeg " + code)) : r())));
}
await browser.close();
