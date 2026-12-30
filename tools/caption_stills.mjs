// Stills of every caption style: node tools/caption_stills.mjs <public dir> <out dir> <captions.json> <accent> <frame,frame> [background picture in public]
import { createRequire } from 'node:module';
import { readFileSync, mkdirSync } from 'node:fs';
import { join, resolve } from 'node:path';
const need = createRequire(resolve('remotion/package.json')), { bundle } = need('@remotion/bundler'), { openBrowser, renderStill, selectComposition } = need('@remotion/renderer');
const [pub, out, caps, accent, frames, bg] = process.argv.slice(2), captions = JSON.parse(readFileSync(caps, 'utf8')), browserExecutable = process.env.REMOTION_BROWSER || null;
mkdirSync(out, { recursive: true });
const serveUrl = await bundle({ entryPoint: resolve('remotion/goclip/looks.ts'), publicDir: resolve(pub), enableCaching: false }), puppeteerInstance = await openBrowser('chrome', { browserExecutable });
for (const look of ['serif', 'pill', 'fill', 'poster', 'marker', 'plate']) for (const f of frames.split(',').map(Number)) {
  const inputProps = { look, captions, accent, bg }, composition = await selectComposition({ serveUrl, id: 'captions', inputProps, puppeteerInstance, browserExecutable });
  await renderStill({ composition, serveUrl, inputProps, puppeteerInstance, browserExecutable, frame: f, output: join(resolve(out), `${look}-${f}.jpeg`), imageFormat: 'jpeg', scale: .5 });
}
await puppeteerInstance.close({ silent: true }); process.exit(0);
