// Pro's captions: a line the way he speaks it, not capitals in blocks. The words come up on his voice, the one that carries the line stands
// large in an italic serif in the customer's colour, lit from behind. Starter and Free keep the block captions of Library.tsx.
import React from 'react';
import { Easing, interpolate, useCurrentFrame } from 'remotion';
import { FPS, Look, Plan, W, alpha, measure } from './kit';

const clamp = { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' } as const, SERIF = 'Lit, "Instrument Serif", serif';
let pen: CanvasRenderingContext2D | null = null;
const serif = (t: string) => { pen = pen || document.createElement('canvas').getContext('2d')!; pen.font = `italic 400 200px ${SERIF}`; return pen.measureText(t).width / 200; };
export const ProCaptions: React.FC<{ plan: Plan; L: Look; hidden: (words: string[], t: number) => boolean }> = ({ plan, L, hidden }) => {
  const t = useCurrentFrame() / FPS, c = plan.captions.find((k) => t >= k.from - .001 && t < k.to); if (!c || hidden(c.words.map((w) => w.text), t)) return null;
  const k = Math.max(0, c.words.findIndex((w) => w.key)), SMALL = 74, gap = .24, light = L.accent, max = W - 150;
  const wide = (ws: typeof c.words, size: number) => ws.reduce((m, w) => m + (w.key ? serif(w.text) * size * 2.05 : measure(w.text, 750) * size) + gap * size, -gap * size);
  const one = wide(c.words, SMALL) <= max, rows = one || k === 0 ? [c.words] : [c.words.slice(0, k), c.words.slice(k)];
  return <div style={{ position: 'absolute', left: 0, width: W, top: 1172, height: 250, display: 'flex', flexDirection: 'column', justifyContent: 'flex-end', alignItems: 'center' }}>{rows.map((r, i) => { const size = Math.min(SMALL, SMALL * max / Math.max(1, wide(r, SMALL))); return <div key={i} style={{ display: 'flex', alignItems: 'baseline', columnGap: gap * size, whiteSpace: 'nowrap', lineHeight: 1 }}>
    {r.map((w, j) => { const p = interpolate(t - w.at + .05, [0, .2], [0, 1], { ...clamp, easing: Easing.out(Easing.cubic) }), hot = w.key; return <span key={j} style={{ display: 'inline-block', fontFamily: hot ? SERIF : '"Inter Display", Inter, sans-serif', fontStyle: hot ? 'italic' : 'normal', fontWeight: hot ? 400 : 750, fontSize: hot ? size * 2.05 : size, lineHeight: hot ? .92 : 1.12, letterSpacing: hot ? '-.02em' : '-.025em', color: hot ? light : '#fff',
      opacity: p, transform: `translateY(${(1 - p) * 26}px) scale(${hot ? .86 + .14 * p : 1})`, filter: p < 1 ? `blur(${(1 - p) * 9}px)` : undefined, textShadow: hot ? `0 0 26px ${alpha(light, .75)}, 0 0 70px ${alpha(light, .5)}, 0 3px 3px rgba(0,0,0,.75), 0 8px 26px rgba(0,0,0,.6)` : '0 2px 3px rgba(0,0,0,.8), 0 6px 24px rgba(0,0,0,.75)' }}>{w.text}</span>; })}</div>; })}</div>;
};
