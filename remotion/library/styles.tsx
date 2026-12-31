// The caption styles (owner 30 Dec 2026: "we need more type of caption style than two ... captions got to be optional for every clip"). Captions are a
// layer of their own: no edit draws them, they are laid over the finished picture (bake.tsx), so a style or a colour changes without a new edit.
// The very same code draws them live on the clip's page (tools/build_caption_preview.mjs). Every style reads the same lines (2 to 5 words as he says
// them, the word that carries the line marked `key`), stands in the same strip and is timed word by word on the voice.
//   block   heavy white capitals-free blocks, the spoken word in the colour      serif   the carrying word in a lit italic serif (captions.tsx)
//   pill    a plate in the colour slides from word to word                       fill    the line stands dim, each word fills as he says it
//   poster  the carrying word alone across the frame, the rest small above it    marker  a quiet line, a marker drawn under the carrying word
//   plate   white words on dark plates, one a row, the spoken word lit
import React from 'react';
import { useCurrentFrame } from 'remotion';
import { ProCaptions } from './captions';
import { Cap, EASE, FPS, LOOKS, Plan, Scene, W, alpha, branded, mix, ramp } from './kit';

export type Span = { y?: number; from: number; to: number; light?: boolean };
/** pictures: a graphic stands above the line (`light`: on a light ground). cards: two frames, the line stands between them. without: the graphic writes the line itself. */
export type Layer = { duration: number; captions: Cap[]; pictures?: Span[]; cards?: Span[]; without?: Span[]; places?: { from: number; y: number }[] };
export const CAPTION_LOOKS = ['block', 'serif', 'pill', 'fill', 'poster', 'marker', 'plate'] as const;
export type CaptionLook = typeof CAPTION_LOOKS[number];
type Word = Cap['words'][number];
type Draw = React.FC<{ c: Cap; t: number; accent: string; one: boolean; variant?: string }>;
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

/** The clips' first style: `variant` clean = a soft shadow and no outline, box = the spoken word on a box. */
const Block: Draw = ({ c, t, accent, one, variant }) => {
  const gap = .34, w = (x: Word) => wide(x.text, 'Cap, Inter, sans-serif', 800), set = rows(c.words, w, gap, one ? 84 : 104, one), size = set.size, now = c.words.reduce((k, x, i) => (t >= x.at - .03 ? i : k), 0), pop = mix(.86, 1, ramp((t - c.from) * FPS, 0, 4, EASE.over)), clean = variant === 'clean', box = variant === 'box';
  return <div style={{ transform: `scale(${pop})` }}>{set.rows.map((r, j) => <div key={j} style={{ display: 'flex', justifyContent: 'center', columnGap: gap * size, lineHeight: 1.12, whiteSpace: 'nowrap', fontFamily: 'Cap, Inter, sans-serif', fontWeight: 800, fontSize: size }}>{r.map((v) => { const on = c.words.indexOf(v) === now; return <span key={v.at} style={{ color: on && !box ? accent : on && lum(accent) > .55 ? '#12100c' : '#fff', background: on && box ? accent : undefined, borderRadius: size * .18, padding: box ? `0 ${size * .12}px` : 0, transform: on ? 'scale(1.05)' : undefined, WebkitTextStroke: clean || box && on ? undefined : `${size * .14}px #000`, paintOrder: 'stroke fill', textShadow: clean ? SHADE : box && on ? 'none' : '0 6px 14px rgba(0,0,0,.45)' }}>{v.text}</span>; })}</div>)}</div>;
};
const LOOK: Record<string, Draw> = { block: Block, pill: Pill, fill: Fill, poster: Poster, marker: Marker, plate: Plate };
const lit = (layer: Layer) => [...(layer.pictures || []).map((p) => ({ from: p.from, to: p.to, shot: p.light ? 'snap' : '', block: { type: 'picture', items: [{ text: '', at: p.from }] } })), ...(layer.cards || []).map((c) => ({ from: c.from, to: c.to, shot: '', two: true }))] as Scene[];
/** The captions of a clip in one style and colour. They stand at y=1150 to 1420; where two frames stand, between them (y=905 to 1055). */
export const Captions: React.FC<{ layer: Layer; look: string; accent: string; variant?: string }> = ({ layer, look, accent, variant }) => {
  const t = useCurrentFrame() / FPS, inside = (s?: Span[]) => !!s?.some((q) => t >= q.from - .001 && t < q.to);
  if (inside(layer.without)) return null;
  if (layer.places?.length) {                              // the shared screen: one row on the seam of the two cards, and it travels with them
    const k = layer.places.reduce((a, q, i) => (t >= q.from - .001 ? i : a), 0), at = layer.places[k], y = mix(layer.places[Math.max(0, k - 1)].y, at.y, k ? ramp((t - at.from) * FPS, 0, 13, EASE.snappy) : 1);
    return <div style={{ position: 'absolute', left: 0, top: y - 980, width: W, height: 1920 }}><Captions layer={{ ...layer, places: undefined, pictures: [], cards: [{ from: 0, to: 1e6 }] }} look={look} accent={accent} variant={variant} /></div>;
  }
  const seam = layer.cards?.find((q) => q.y && t >= q.from - .001 && t < q.to);
  if (seam) return <div style={{ position: 'absolute', left: 0, top: seam.y! - 980, width: W, height: 1920 }}><Captions layer={{ ...layer, pictures: [], cards: [{ from: 0, to: 1e6 }] }} look={look} accent={accent} variant={variant} /></div>;
  if (look === 'serif') return <ProCaptions plan={{ tier: 'pro', duration: 0, look: 'night', accent, captionLook: '', hook: '', face: null, scenes: lit(layer), captions: layer.captions } as Plan} L={branded(LOOKS.night, accent)} hidden={() => false} />;
  const c = layer.captions.find((k) => t >= k.from - .001 && t < k.to), one = inside(layer.cards), Style = LOOK[look] || Block;
  if (!c) return null;
  const on = layer.pictures?.find((q) => t >= q.from - .001 && t < q.to), plate = on?.light && look !== 'plate' && look !== 'block';
  return <div style={{ position: 'absolute', left: 0, width: W, top: one ? 905 : 1150, height: one ? 150 : 270, display: 'flex', flexDirection: 'column', justifyContent: one ? 'center' : 'flex-end', alignItems: 'center' }}>
    {plate && <div style={{ position: 'absolute', left: 70, right: 70, bottom: -14, height: 170, borderRadius: 40, background: 'rgba(12,11,10,.84)' }} />}
    <div style={{ position: 'relative', width: W }}><Style c={c} t={t} accent={accent} one={one || !!on} variant={variant} /></div></div>;
};
