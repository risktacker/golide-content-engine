// Builds the live captions of GoClip's page: node tools/build_caption_preview.mjs (after any change in remotion/library/{styles,captions,kit}.tsx;
// tests/test_goclip_captions.py fails when app/captions/captions.js is older than its source).
import { createRequire } from 'node:module';
import { createHash } from 'node:crypto';
import { copyFileSync, mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { resolve } from 'node:path';
const { build } = createRequire(resolve('remotion/package.json'))('esbuild');
mkdirSync('app/captions', { recursive: true });
await build({ entryPoints: ['remotion/preview/preview.tsx'], outfile: 'app/captions/captions.js', bundle: true, minify: true, format: 'esm', target: 'es2020', jsx: 'automatic', define: { 'process.env.NODE_ENV': '"production"' }, alias: { remotion: resolve('remotion/preview/remotion-shim.ts') }, legalComments: 'none' });
const F = 'assets/fonts/captions/';
for (const [to, from] of [['Serif.woff2', 'InstrumentSerif-Italic.woff2'], ['Bricolage.woff2', 'Bricolage-ExtraBold.woff2'], ['Archivo.woff2', 'ArchivoBlack.woff2'], ['Cap.ttf', 'Poppins-ExtraBold.ttf']]) copyFileSync(F + from, 'app/captions/' + to);
const hash = createHash('sha256'); for (const f of ['library/styles.tsx', 'library/captions.tsx', 'library/kit.tsx', 'preview/preview.tsx', 'preview/remotion-shim.ts']) hash.update(readFileSync('remotion/' + f));
writeFileSync('app/captions/source.txt', hash.digest('hex') + '\n');
