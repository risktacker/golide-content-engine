// The captions of a clip drawn live over its player, by the very code that draws the finished file (../library/styles.tsx).
// Built into app/captions/captions.js by tools/build_caption_preview.mjs.
import React from 'react';
import { createRoot } from 'react-dom/client';
import { Frame } from './remotion-shim';
import { Captions, Layer } from '../library/styles';

type Style = { look: string; accent: string; variant?: string };
let fonts: Promise<unknown> | null = null;
const load = (from: string) => fonts ||= Promise.all(([['Lit', 'Serif.woff2', { style: 'italic' }], ['Bric', 'Bricolage.woff2', { weight: '800' }], ['Arch', 'Archivo.woff2', {}], ['Cap', 'Cap.ttf', { weight: '800' }]] as const)
  .map(([name, file, more]) => new FontFace(name, `url(${from}${file})`, more).load().then((f) => (document.fonts as any).add(f)).catch(() => null)));

export async function mount(host: HTMLElement, video: HTMLVideoElement, layer: Layer, style: Style, from: string) {
  await load(from);
  const stage = document.createElement('div'); let on = true, now = style, shown = -1, wide = 0, moment = 0;
  Object.assign(stage.style, { position: 'absolute', left: '0', top: '0', width: '1080px', height: '1920px', transformOrigin: '0 0', pointerEvents: 'none' });
  host.appendChild(stage); const root = createRoot(stage);
  const draw = () => {
    if (!on) return;
    // the picture inside the player, which may be wider than 9:16
    const k = Math.min(host.clientWidth / 1080, host.clientHeight / 1920); if (k !== wide) { wide = k; stage.style.transform = `translate(${(host.clientWidth - 1080 * k) / 2}px,${(host.clientHeight - 1920 * k) / 2}px) scale(${k})`; }
    // a clip that has not started shows its first line whole, so a style can be judged before Play
    const still = video.paused && video.currentTime < .05, c = layer.captions.find((x) => !(layer.without || []).some((w) => x.from >= w.from && x.from < w.to));
    moment = still && c ? Math.max(c.from, c.to - .05) : video.currentTime; const f = Math.round(moment * 30);
    if (f !== shown) { shown = f; root.render(<Frame.Provider value={f}><Captions layer={layer} look={now.look} accent={now.accent} variant={now.variant} /></Frame.Provider>); }
    requestAnimationFrame(draw);
  };
  draw();
  return { set: (s: Style) => { now = s; shown = -1; }, off: () => { on = false; root.unmount(); stage.remove(); } };
}
