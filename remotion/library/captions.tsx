// Pro's captions: a line the way he speaks it, not capitals in blocks. The words come up on his voice, the one that carries the line stands
// large in an italic serif in the customer's colour, lit from behind. Starter and Free keep the block captions of Library.tsx.
import React from 'react';
import { Easing, interpolate, useCurrentFrame } from 'remotion';
import { FPS, Look, Plan, W, alpha, measure } from './kit';

const LIGHT = new Set(['snap', 'bars', 'shove', 'nummask']);          // these shots stand on a light ground: the line gets a dark plate, so it is always read
const clamp = { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' } as const, SERIF = 'Lit, "Instrument Serif", serif';
let pen: CanvasRenderingContext2D | null = null;
const serif = (t: string) => { pen = pen || document.createElement('canvas').getContext('2d')!; pen.font = `italic 400 200px ${SERIF}`; return pen.measureText(t).width / 200; };
export const ProCaptions: React.FC<{ plan: Plan; L: Look; hidden: (words: string[], t: number) => boolean }> = ({ plan, L, hidden }) => {
  const t = useCurrentFrame() / FPS, c = plan.captions.find((k) => t >= k.from - .001 && t < k.to); if (!c || hidden(c.words.map((w) => w.text), t)) return null;
  const seam = !!plan.scenes.find((q) => t >= q.from - .001 && t < q.to)?.two, BIG = seam ? 1.5 : 1.85;          // two frames: the line stands between them
  const k = Math.max(0, c.words.findIndex((w) => w.key)), SMALL = seam ? 88 : 98, gap = .22, light = L.accent, max = W - 130, ground = LIGHT.has(plan.scenes.find((q) => t >= q.from - .001 && t < q.to)?.shot || '');
  const wide = (ws: typeof c.words, size: number) => ws.reduce((m, w) => m + (w.key ? serif(w.text) * size * BIG : measure(w.text, 850) * size) + gap * size, -gap * size);
  const busy = !!plan.scenes.find((q) => t >= q.from - .001 && t < q.to)?.block?.items?.length;          // under a graphic the line stays on one row: two reached up to the graphic's own words (27 Dec, "Meta")
  const one = seam || busy || wide(c.words, SMALL) <= max, rows = one || k === 0 ? [c.words] : [c.words.slice(0, k), c.words.slice(k)];
  return <div style={{ position: 'absolute', left: 0, width: W, top: seam ? 905 : 1150, height: seam ? 150 : 270, display: 'flex', flexDirection: 'column', justifyContent: seam ? 'center' : 'flex-end', alignItems: 'center' }}><div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', ...(ground ? { background: alpha(L.deep, .9), borderRadius: 34, padding: '14px 34px 24px' } : {}) }}>{rows.map((r, i) => { const size = Math.min(SMALL, SMALL * max / Math.max(1, wide(r, SMALL))); return <div key={i} style={{ display: 'flex', alignItems: 'baseline', columnGap: gap * size, whiteSpace: 'nowrap', lineHeight: 1 }}>
    {r.map((w, j) => { const p = interpolate(t - w.at + .05, [0, .2], [0, 1], { ...clamp, easing: Easing.out(Easing.cubic) }), hot = w.key; return <span key={j} style={{ display: 'inline-block', fontFamily: hot ? SERIF : '"Inter Display", Inter, sans-serif', fontStyle: hot ? 'italic' : 'normal', fontWeight: hot ? 400 : 850, fontSize: hot ? size * BIG : size, lineHeight: hot ? .92 : 1.12, letterSpacing: hot ? '-.02em' : '-.025em', color: hot ? light : '#fff',
      opacity: .3 + .7 * p, transform: `translateY(${(1 - p) * 14}px) scale(${hot ? .86 + .14 * p : 1})`, filter: p < 1 ? `blur(${(1 - p) * 4}px)` : undefined, WebkitTextStroke: hot ? `${size * .035}px ${light}` : undefined, textShadow: hot ? `0 0 26px ${alpha(light, .75)}, 0 0 70px ${alpha(light, .5)}, 0 4px 3px rgba(0,0,0,.85), 0 0 14px rgba(0,0,0,.7), 0 10px 30px rgba(0,0,0,.6)` : '0 3px 3px rgba(0,0,0,.9), 0 0 16px rgba(0,0,0,.65), 0 8px 28px rgba(0,0,0,.7)' }}>{w.text}</span>; })}</div>; })}</div></div>;
};
