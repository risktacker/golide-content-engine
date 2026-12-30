// The owner's caption styles (30 Dec 2026: "we need more type of caption style than two"). Every style reads the same captions.json (2 to 5 words
// as he says them, the word that carries the line marked `key`), stands in the same strip, and is timed word by word on the voice.
//   serif   the carrying word in a lit italic serif (library/captions.tsx)      pill    a plate in the accent colour slides from word to word
//   fill    the line stands dim, each word is filled from the left as he says it  poster  the carrying word alone, across the frame, the rest small above it
//   marker  a quiet line, a marker is drawn under the carrying word               plate   white words on dark plates, one plate a row, the spoken word lit
import React from 'react';
import { continueRender, delayRender, staticFile, useCurrentFrame } from 'remotion';
import { Cap, EASE, FPS, W, alpha, mix, ramp } from '../library/kit';
import { SerifCaptions, Span } from './own';

const hold = delayRender('the caption fonts');
const faces = [new FontFace('Bric', `url(${staticFile('Bricolage.woff2')})`, { weight: '800' }), new FontFace('Arch', `url(${staticFile('Archivo.woff2')})`)];
Promise.all(faces.map((f) => f.load())).then((all) => { all.forEach((f) => (document.fonts as any).add(f)); continueRender(hold); });

export type CaptionLook = 'serif' | 'pill' | 'fill' | 'poster' | 'marker' | 'plate';
type Props = { look: CaptionLook; captions: Cap[]; accent: string; pictures?: (Span & { light?: boolean })[]; cards?: Span[]; without?: Span[] };
type Word = Cap['words'][number];
const BRIC = 'Bric, Inter, sans-serif', ARCH = 'Arch, Inter, sans-serif', INTER = '"Inter Display", Inter, sans-serif', MAX = W - 150;
const SHADE = '0 2px 3px rgba(0,0,0,.75), 0 0 18px rgba(0,0,0,.55), 0 8px 30px rgba(0,0,0,.55)';
let pen: CanvasRenderingContext2D | null = null;
const wide = (text: string, font: string, weight: number, spacing = 0) => { pen = pen || document.createElement('canvas').getContext('2d')!; pen.font = `${weight} 200px ${font}`; return pen.measureText(text).width / 200 + spacing * text.length; };
const lum = (hex: string) => { const n = parseInt(hex.slice(1), 16); return (((n >> 16) & 255) * .299 + ((n >> 8) & 255) * .587 + (n & 255) * .114) / 255; };
/** One row when it stands big enough, else two of about the same width. */
const rows = (ws: Word[], w: (x: Word) => number, gap: number, size: number, one: boolean): { rows: Word[][]; size: number } => {
  const len = (r: Word[]) => r.reduce((s, x) => s + w(x), 0) + gap * (r.length - 1), fits = (set: Word[][]) => Math.min(size, ...set.map((r) => MAX / Math.max(.1, len(r))));
  if (one || ws.length < 2 || fits([ws]) > .9 * size) return { rows: [ws], size: fits([ws]) };
  let best = { rows: [ws], size: 0 };
  for (let k = 1; k < ws.length; k++) { const set = [ws.slice(0, k), ws.slice(k)], s = fits(set) - Math.abs(len(set[0]) - len(set[1])) * .5; if (s > best.size) best = { rows: set, size: s }; }
  return { rows: best.rows, size: fits(best.rows) };
};

const Pill: React.FC<{ c: Cap; t: number; accent: string; one: boolean }> = ({ c, t, accent, one }) => {
  const gap = .3, w = (x: Word) => wide(x.text, BRIC, 800, -.02), set = rows(c.words, w, gap, one ? 80 : 100, one), size = set.size, line = size * 1.32, dark = lum(accent) > .55;
  const now = Math.max(0, c.words.reduce((k, x, i) => (t >= x.at - .03 ? i : k), 0));
  const spot: { x: number; y: number; w: number }[] = [];
  set.rows.forEach((r, j) => { const total = r.reduce((s, x) => s + w(x), 0) * size + gap * size * (r.length - 1); let x = (W - total) / 2; r.forEach((v) => { spot.push({ x, y: j * line, w: w(v) * size }); x += (w(v) + gap) * size; }); });
  const a = spot[Math.max(0, now - 1)], b = spot[now], p = now ? ramp((t - c.words[now].at + .06) * FPS, 0, 5, EASE.out) : 1, same = a.y === b.y, x = same ? mix(a.x, b.x, p) : b.x, ww = same ? mix(a.w, b.w, p) : b.w, pad = size * .16;
  return <div style={{ position: 'relative', width: W, height: line * set.rows.length, opacity: ramp((t - c.from) * FPS, -1, 4, EASE.out) }}>
    <div style={{ position: 'absolute', left: x - pad, top: b.y + size * .06, width: ww + 2 * pad, height: size * 1.18, borderRadius: size * .28, background: accent, boxShadow: `0 10px 34px ${alpha(accent, .45)}`, transform: `scale(${same ? 1 : mix(.9, 1, p)})` }} />
    {c.words.map((v, i) => <div key={i} style={{ position: 'absolute', left: spot[i].x, top: spot[i].y, fontFamily: BRIC, fontWeight: 800, fontSize: size, lineHeight: `${line}px`, letterSpacing: '-.02em', whiteSpace: 'nowrap', color: i === now ? (dark ? '#12100c' : '#fff') : '#fff', textShadow: i === now ? 'none' : SHADE }}>{v.text}</div>)}</div>;
};

const Fill: React.FC<{ c: Cap; t: number; accent: string; one: boolean }> = ({ c, t, accent, one }) => {
  const gap = .24, w = (x: Word) => wide(x.text, INTER, 850, -.03), set = rows(c.words, w, gap, one ? 88 : 116, one), size = set.size;
  return <div>{set.rows.map((r, j) => <div key={j} style={{ display: 'flex', justifyContent: 'center', columnGap: gap * size, lineHeight: 1.06 }}>{r.map((v) => {
    const k = c.words.indexOf(v), next = c.words[k + 1]?.at ?? c.to, p = Math.max(0, Math.min(1, (t - v.at + .04) / Math.max(.12, Math.min(.45, next - v.at)))), st: React.CSSProperties = { fontFamily: INTER, fontWeight: 850, fontSize: size, letterSpacing: '-.03em', whiteSpace: 'nowrap' };
    return <span key={k} style={{ position: 'relative', display: 'inline-block', transform: `translateY(${-6 * Math.sin(Math.PI * p)}px)` }}><span style={{ ...st, color: 'rgba(255,255,255,.42)', textShadow: SHADE }}>{v.text}</span>
      <span style={{ ...st, position: 'absolute', left: 0, top: 0, padding: '0 .08em .2em 0', color: v.key ? accent : '#fff', clipPath: `inset(0 ${(1 - p) * 100}% 0 0)` }}>{v.text}</span></span>; })}</div>)}</div>;
};

const Poster: React.FC<{ c: Cap; t: number; accent: string; one: boolean }> = ({ c, t, accent, one }) => {
  const at = c.words.findIndex((w) => w.key), k = at < 0 ? c.words.length - 1 : at, key = c.words[k], small = c.words.filter((_, i) => i !== k), before = c.words.slice(0, k), after = c.words.slice(k + 1);
  const big = Math.min(one ? 100 : 190, MAX / Math.max(.1, wide(key.text.toUpperCase(), ARCH, 400, -.03))), s = one ? 0 : Math.min(54, MAX / Math.max(.1, wide(small.map((x) => x.text).join(' '), INTER, 700))), p = ramp((t - key.at + .07) * FPS, 0, 7, EASE.over), on = t >= key.at - .07;
  const row = (ws: Word[]) => ws.length ? <div style={{ display: 'flex', justifyContent: 'center', columnGap: s * .28, fontFamily: INTER, fontWeight: 700, fontSize: s, lineHeight: 1.2, color: '#fff', textShadow: SHADE }}>{ws.map((x, i) => <span key={i} style={{ opacity: ramp((t - x.at + .05) * FPS, 0, 4, EASE.out) }}>{x.text}</span>)}</div> : null;
  if (one) return <Fill c={c} t={t} accent={accent} one />;
  return <div>{row(before)}<div style={{ textAlign: 'center', fontFamily: ARCH, fontSize: big, lineHeight: .98, letterSpacing: '-.03em', color: accent, opacity: on ? 1 : 0, transform: `scale(${mix(1.22, 1, p)})`, textShadow: '0 4px 0 rgba(0,0,0,.35), 0 14px 40px rgba(0,0,0,.6)' }}>{key.text.toUpperCase()}</div>{row(after)}</div>;
};

const Marker: React.FC<{ c: Cap; t: number; accent: string; one: boolean }> = ({ c, t, accent, one }) => {
  const gap = .26, w = (x: Word) => wide(x.text, INTER, 650, -.02), set = rows(c.words, w, gap, one ? 74 : 88, one), size = set.size;
  return <div>{set.rows.map((r, j) => <div key={j} style={{ display: 'flex', justifyContent: 'center', columnGap: gap * size, lineHeight: 1.24 }}>{r.map((v, i) => { const p = ramp((t - v.at + .05) * FPS, 0, 6, EASE.out), d = ramp((t - v.at) * FPS, 2, 9, EASE.swift), ww = w(v) * size;
    return <span key={i} style={{ position: 'relative', display: 'inline-block', fontFamily: INTER, fontWeight: v.key ? 800 : 650, fontSize: size, letterSpacing: '-.02em', color: '#fff', opacity: .28 + .72 * p, textShadow: SHADE, whiteSpace: 'nowrap' }}>
      {v.key && <svg width={ww + size * .3} height={size * .36} viewBox={`0 0 100 20`} preserveAspectRatio="none" style={{ position: 'absolute', left: -size * .1, bottom: -size * .04, overflow: 'visible', clipPath: `inset(-40% ${(1 - d) * 110 - 5}% -60% -10%)` }}><path d="M2 13 C 22 5, 45 15, 64 9 S 92 6, 98 10" fill="none" stroke={accent} strokeWidth={size * .13} strokeLinecap="round" vectorEffect="non-scaling-stroke" /></svg>}
      <span style={{ position: 'relative' }}>{v.text}</span></span>; })}</div>)}</div>;
};

const Plate: React.FC<{ c: Cap; t: number; accent: string; one: boolean }> = ({ c, t, accent, one }) => {
  const gap = .27, w = (x: Word) => wide(x.text, BRIC, 800, -.02), set = rows(c.words, w, gap, one ? 74 : 86, one), size = set.size, now = c.words.reduce((k, x, i) => (t >= x.at - .03 ? i : k), 0);
  return <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center' }}>{set.rows.map((r, j) => { const p = ramp((t - r[0].at + .07) * FPS, 0, 6, EASE.out); return <div key={j} style={{ display: 'flex', columnGap: gap * size, padding: `${size * .1}px ${size * .34}px ${size * .16}px`, marginTop: j ? -2 : 0, borderRadius: size * .22, background: 'rgba(12,11,10,.86)', opacity: p, transform: `translateY(${(1 - p) * 16}px)` }}>
    {r.map((v, i) => { const k = c.words.indexOf(v); return <span key={i} style={{ fontFamily: BRIC, fontWeight: 800, fontSize: size, lineHeight: 1.12, letterSpacing: '-.02em', whiteSpace: 'nowrap', color: k === now ? accent : '#fff', opacity: t >= v.at - .05 ? 1 : .35 }}>{v.text}</span>; })}</div>; })}</div>;
};

const LOOK = { pill: Pill, fill: Fill, poster: Poster, marker: Marker, plate: Plate } as const;
/** Captions over the whole clip in the style `clip.json` names. They stand at y=1150 to 1420; where the two cards stand, between them (y=905 to 1055). */
export const Captions: React.FC<Props> = ({ look, ...p }) => {
  const t = useCurrentFrame() / FPS, inside = (s?: Span[]) => !!s?.some((q) => t >= q.from - .001 && t < q.to);
  if (look === 'serif') return <SerifCaptions {...p} />;
  const c = p.captions.find((k) => t >= k.from - .001 && t < k.to), one = inside(p.cards), Draw = LOOK[look] || Pill;
  if (!c || inside(p.without)) return null;
  const on = p.pictures?.find((q) => t >= q.from - .001 && t < q.to);
  return <div style={{ position: 'absolute', left: 0, width: W, top: one ? 905 : 1150, height: one ? 150 : 270, display: 'flex', flexDirection: 'column', justifyContent: one ? 'center' : 'flex-end', alignItems: 'center' }}>
    {on?.light && <div style={{ position: 'absolute', inset: '-10px 60px', borderRadius: 40, background: 'rgba(12,11,10,.82)' }} />}
    <div style={{ position: 'relative', width: W }}><Draw c={c} t={t} accent={p.accent} one={one || !!on} /></div></div>;
};
