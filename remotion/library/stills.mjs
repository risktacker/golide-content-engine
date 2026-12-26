// Single frames of a library plan: node library/stills.mjs <plan.json> <public dir> <out dir> <scale> <frame,frame,...>
import { bundle } from '@remotion/bundler';
import { ensureBrowser, openBrowser, renderStill, selectComposition } from '@remotion/renderer';
import { readFileSync } from 'node:fs';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
const [plan, pub, out, scale, frames] = process.argv.slice(2), here = dirname(fileURLToPath(import.meta.url));
const inputProps = JSON.parse(readFileSync(plan, 'utf8')), browserExecutable = process.env.REMOTION_BROWSER || null;
if (!browserExecutable) await ensureBrowser();
const serveUrl = await bundle({ entryPoint: join(here, 'index.ts'), publicDir: resolve(pub), enableCaching: false });
const puppeteerInstance = await openBrowser('chrome', { browserExecutable });
const composition = await selectComposition({ serveUrl, id: 'library', inputProps, puppeteerInstance, browserExecutable });
for (const f of frames.split(',').map(Number)) await renderStill({ composition, serveUrl, inputProps, puppeteerInstance, browserExecutable, frame: Math.min(f, composition.durationInFrames - 1), output: join(resolve(out), `f${f}.jpeg`), imageFormat: 'jpeg', jpegQuality: 86, scale: Number(scale), offthreadVideoCacheSizeInBytes: 200 * 1024 * 1024 });
await puppeteerInstance.close({ silent: true });
process.exit(0);
