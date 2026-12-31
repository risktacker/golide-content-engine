// The shot library's shared parts (owner 2026-12-26: "beat Opus Clip in edit"): one shot is made once from the repos' recipes and
// used on any clip. Easing, springs and the look of a hit follow ShotCraft's demos (github.com/Vincentwei1021/video-shotcraft, Apache-2.0).
import React from 'react';
import { AbsoluteFill, Freeze, OffthreadVideo, spring, staticFile, useCurrentFrame, useVideoConfig } from 'remotion';

export type Item = { text: string; at: number };                        // at = seconds in the clip, the moment it is said
export type Block = { type: string; items: Item[]; label?: string; value?: number; prefix?: string; suffix?: string; decimals?: number; group?: boolean;
  src?: string; own?: boolean; ratio?: number; credit?: string; mark?: string; ink?: string; up?: boolean; key?: number };
export type Face = { x: number; y: number; h: number };
export type Scene = { two?: boolean; stage?: boolean; grow?: boolean; from: number; to: number; shot: string; zoom?: number; push?: number; face?: Face | null; path?: number[][]; block?: Block };       // face = where he stands in THIS scene
export type Cap = { from: number; to: number; size: number; words: { text: string; at: number; key?: boolean }[] };
export type Plan = { tier?: string; duration: number; look: string; accent: string; captionLook: string; hook: string; face: Face | null; hookFace?: Face | null; wide?: number; brand?: { colour?: string; logo?: string } | null; scenes: Scene[]; captions: Cap[]; camera?: { width: number; height: number; shots: { from: number; to: number; h?: number; path?: number[][] }[] } | null };
export type ShotProps = { b: Block; s: Scene; plan: Plan; L: Look };

export const W = 1080, H = 1920, FPS = 30;
export const BOX = { x: 100, y: 230, w: 850, h: 950 };                    // where words and graphics stand: clear of the phone's bars and of the captions (1262)
export type Look = { deep: string; deep2: string; accent: string; onAccent: string; paper: string; paper2: string; ink: string; soft: string };
export const LOOKS: Record<string, Look> = {
  sky:   { deep: '#06173a', deep2: '#0d3176', accent: '#2f7bff', onAccent: '#ffffff', paper: '#eef6ff', paper2: '#c4defc', ink: '#0a1a36', soft: '#4a648c' },
  paper: { deep: '#1a120c', deep2: '#4a2a1c', accent: '#f0442a', onAccent: '#fff8ee', paper: '#f8f1e3', paper2: '#e6d6ba', ink: '#1d1710', soft: '#756752' },
  night: { deep: '#090b10', deep2: '#262b38', accent: '#ffc83d', onAccent: '#15120a', paper: '#f4f4f6', paper2: '#cfd2da', ink: '#101218', soft: '#5d6371' },
};

/** The look in the customer's own colour (Pro): the colour itself, and black or white on it, whichever is read. */
export const branded = (L: Look, colour?: string): Look => { if (!colour || !/^#[0-9a-f]{6}$/i.test(colour)) return L; const n = parseInt(colour.slice(1), 16), v = (((n >> 16) & 255) * .299 + ((n >> 8) & 255) * .587 + (n & 255) * .114) / 255;
  return { ...L, accent: colour, onAccent: v > .6 ? '#101010' : '#ffffff' }; };

const c01 = (x: number) => (x < 0 ? 0 : x > 1 ? 1 : x);
export const bezier = (x1: number, y1: number, x2: number, y2: number) => (t: number) => {
  if (t <= 0) return 0; if (t >= 1) return 1;
  let lo = 0, hi = 1, u = t;
  for (let i = 0; i < 28; i++) { u = (lo + hi) / 2; const x = 3 * (1 - u) * (1 - u) * u * x1 + 3 * (1 - u) * u * u * x2 + u * u * u; if (x < t) lo = u; else hi = u; }
  return 3 * (1 - u) * (1 - u) * u * y1 + 3 * (1 - u) * u * u * y2 + u * u * u;
};
export const EASE = { snappy: bezier(.16, 1, .3, 1), out: bezier(.22, 1, .36, 1), smooth: bezier(.65, 0, .35, 1), swift: bezier(.4, 0, .2, 1), exit: bezier(.7, 0, .84, 0), over: bezier(.34, 1.45, .64, 1), linear: c01 };
export const ramp = (f: number, start: number, dur: number, ease: (t: number) => number = EASE.snappy) => ease(c01((f - start) / Math.max(1e-6, dur)));
export const mix = (a: number, b: number, t: number) => a + (b - a) * t;
export const spr = (f: number, start: number, damping = 14, stiffness = 240) => f < start ? 0 : spring({ frame: f - start, fps: FPS, config: { damping, stiffness, mass: 1 } });
export const alpha = (hex: string, a: number) => { const n = parseInt(hex.slice(1), 16); return `rgba(${(n >> 16) & 255},${(n >> 8) & 255},${n & 255},${Math.max(0, Math.min(1, a)).toFixed(3)})`; };
export const rnd = (n: number) => { const x = Math.sin(n * 127.1 + 311.7) * 43758.5453; return x - Math.floor(x); };
/** The frame inside this scene on which a moment of the clip falls. */
export const on = (at: number, s: Scene) => Math.max(0, Math.round((at - s.from) * FPS));
export const len = (s: Scene) => Math.round(s.to * FPS) - Math.round(s.from * FPS);

export const SANS = '"Inter Display", Inter, Cap, sans-serif';
let pen: CanvasRenderingContext2D | null = null;
export const measure = (text: string, weight: number) => {
  pen = pen || document.createElement('canvas').getContext('2d')!;
  pen.font = `${weight} 200px ${SANS}`;
  return pen.measureText(text).width / 200;
};
/** The size at which a line fits a width: measured, never guessed. */
export const fit = (text: string, width: number, max: number, weight = 800, min = 40) => Math.max(min, Math.min(max, (width / Math.max(.2, measure(text, weight))) * .98));
/** Lines for a text that shares a box: as few as let it stand big. */
export const wrap = (text: string, width: number, height: number, max: number, weight = 800, most = 4): { lines: string[]; size: number } => {
  const words = text.split(/\s+/).filter(Boolean); let best = { lines: [text], size: 0 };
  for (let n = 1; n <= Math.min(most, words.length); n++) {
    const goal = measure(text, weight) / n, lines: string[] = []; let line = '';
    for (const w of words) { const next = line ? `${line} ${w}` : w; if (line && lines.length < n - 1 && measure(next, weight) > goal * 1.08) { lines.push(line); line = w; } else line = next; }
    lines.push(line);
    const size = Math.min(max, height / lines.length / 1.04, ...lines.map((l) => (width / measure(l, weight)) * .98));
    if (size > best.size * 1.02) best = { lines, size };
  }
  return best;
};
export const type = (size: number, weight = 800): React.CSSProperties => ({ fontFamily: SANS, fontSize: size, fontWeight: weight, lineHeight: 1.03, letterSpacing: size > 90 ? '-.045em' : size > 50 ? '-.03em' : '-.012em' });

export const focus = (plan: Plan): Face => plan.face || { x: W / 2, y: plan.wide ? (400 + plan.wide) / 2 : H * .4, h: 340 };
/** The zoom at which his face can stand this high (or this low) without the clip's edge showing. */
export const reach = (a: Face, ty: number, least = 1.04) => Math.min(1.5, Math.max(least, ty < a.y ? (H - ty) / (H - a.y) : ty / a.y));
/** In the lower card of the shared screen a graphic stands on its own ground: he is in the card above it. */
export const InCard = React.createContext<Look | null>(null);
type FootProps = { s: Scene; zoom?: number; cx?: number; cy?: number; tx?: number; ty?: number; still?: number; loose?: boolean; filter?: string; style?: React.CSSProperties };
/** The speaker's own footage. (cx, cy) of the clip is put on (tx, ty) of the frame at this zoom, never past the clip's edge. */
export const Foot: React.FC<FootProps> = ({ s, zoom = 1, cx = W / 2, cy = H / 2, tx = cx, ty = cy, still, loose, filter, style }) => {
  const card = React.useContext(InCard);
  if (card) return <div style={{ position: 'absolute', inset: 0, background: `linear-gradient(160deg, ${card.deep2}, ${card.deep} 70%)` }} />;
  const z = Math.max(1, zoom), x = Math.min(0, Math.max(W - W * z, tx - cx * z)), y = loose ? ty - cy * z : Math.min(0, Math.max(H - H * z, ty - cy * z));      // loose: a panel shows only a part, its edge is outside
  const video = <OffthreadVideo muted src={staticFile('clip.mp4')} startFrom={Math.round(s.from * FPS)} style={{ position: 'absolute', left: 0, top: 0, width: W, height: H }} />;
  return <div style={{ position: 'absolute', inset: 0, overflow: 'hidden', ...style }}>
    <div style={{ position: 'absolute', left: 0, top: 0, width: W, height: H, transformOrigin: '0 0', transform: `translate(${x.toFixed(2)}px,${y.toFixed(2)}px) scale(${z.toFixed(5)})`, filter }}>
      {still === undefined ? video : <Freeze frame={Math.max(0, Math.round(still))}>{video}</Freeze>}</div></div>;
};
/** Where his face is at this frame of the scene: the camera follows it (Pro), eased by the picker. */
export const follow = (s: Scene, f: number, a: Face): Face => { const p = s.path; if (!p || p.length < 2) return a; const t = s.from + f / FPS; let i = 0; while (i < p.length - 2 && p[i + 1][0] <= t) i++; const [t0, x0, y0] = p[i], [t1, x1, y1] = p[i + 1], k = c01((t - t0) / Math.max(.01, t1 - t0)); return { x: mix(x0, x1, k), y: mix(y0, y1, k), h: a.h }; };
/** Footage as a stage: darkened and coloured so that a graphic on it is read at once. */
export const Dim: React.FC<{ L: Look; k: number; from?: number }> = ({ L, k, from = 0 }) => <div style={{ position: 'absolute', inset: 0, opacity: k,
  background: `linear-gradient(180deg, ${alpha(L.deep, .93)} ${from}%, ${alpha(L.deep, .80)} 52%, ${alpha(L.deep, .42)} 100%)` }} />;

export const Blur: React.FC<{ vx?: number; vy?: number; children: React.ReactNode }> = ({ vx = 0, vy = 0, children }) => {
  const id = 'b' + React.useId().replace(/[^a-zA-Z0-9]/g, ''), on_ = Math.hypot(vx, vy) > .5;
  return <div style={{ position: 'absolute', inset: 0, filter: on_ ? `url(#${id})` : undefined }}>
    {on_ && <svg width={0} height={0} style={{ position: 'absolute' }}><filter id={id} x="-20%" y="-20%" width="140%" height="140%"><feGaussianBlur stdDeviation={`${Math.min(60, Math.abs(vx)).toFixed(1)} ${Math.min(60, Math.abs(vy)).toFixed(1)}`} /></filter></svg>}
    {children}</div>;
};
export const Flash: React.FC<{ f: number; at: number; k?: number; colour?: string; dur?: number }> = ({ f, at, k = .85, colour = '#fff', dur = 4 }) =>
  f >= at && f < at + dur ? <AbsoluteFill style={{ background: colour, opacity: k * (1 - ramp(f, at, dur, EASE.out)) }} /> : null;
export const shake = (f: number, hit: number, amp = 18) => { const t = f - hit; if (t < 0 || t > 7) return [0, 0]; const e = amp * Math.exp(-t / 1.9); return [e * .5 * Math.sin(t * 3.3), e * (t === 0 ? 1 : Math.sin(t * 4.2 + .8))]; };
export const Brackets: React.FC<{ x: number; y: number; w: number; h: number; colour: string; arm?: number; width?: number; o?: number }> = ({ x, y, w, h, colour, arm = 70, width = 7, o = 1 }) => {
  const a = Math.min(arm, w / 3, h / 3);
  return <svg width={W} height={H} style={{ position: 'absolute', inset: 0, opacity: o }}><path d={`M${x} ${y + a}V${y}H${x + a}M${x + w - a} ${y}H${x + w}V${y + a}M${x + w} ${y + h - a}V${y + h}H${x + w - a}M${x + a} ${y + h}H${x}V${y + h - a}`} fill="none" stroke={colour} strokeWidth={width} strokeLinecap="square" /></svg>;
};
/** Ring, sparks and shards of one hit (ScoreSlam's three, same frame). */
export const Burst: React.FC<{ f: number; hit: number; x: number; y: number; L: Look; r?: number }> = ({ f, hit, x, y, L, r = 760 }) => {
  const t = f - hit; if (t < 0 || t > 20) return null;
  const ring = ramp(f, hit, 16), gone = ramp(f, hit, 16, EASE.linear), go = ramp(f, hit, 11, EASE.out), fly = ramp(f, hit, 20, EASE.out), left = ramp(f, hit, 20, EASE.linear);
  return <svg width={W} height={H} style={{ position: 'absolute', inset: 0, overflow: 'visible' }}>
    <circle cx={x} cy={y} r={mix(70, r, ring)} fill="none" stroke={L.paper} strokeWidth={mix(20, 2, ring)} opacity={1 - gone} />
    {Array.from({ length: 16 }, (_, i) => { const a = (i / 16) * Math.PI * 2 + rnd(i) * .3, d = r * (.5 + rnd(i + 9) * .5); return <line key={i} x1={x + Math.cos(a) * d * go} y1={y + Math.sin(a) * d * go} x2={x + Math.cos(a) * d * Math.max(0, go - .16)} y2={y + Math.sin(a) * d * Math.max(0, go - .16)} stroke={i % 2 ? L.accent : L.paper} strokeWidth={8} strokeLinecap="round" opacity={1 - ramp(f, hit, 11, EASE.linear)} />; })}
    {Array.from({ length: 12 }, (_, i) => { const a = (i / 12) * Math.PI * 2 + rnd(i + 3) * .5, d = r * (.4 + rnd(i + 20) * .6), k = 20 + rnd(i + 30) * 26; return <polygon key={'s' + i} points={`0,${-k} ${k * .8},${k * .3} ${-k * .5},${k * .7}`} fill={i % 3 ? L.accent : L.paper} opacity={1 - left}
      transform={`translate(${x + Math.cos(a) * d * fly} ${y + Math.sin(a) * d * fly + 240 * left * left}) rotate(${(rnd(i + 40) - .5) * 700 * left})`} />; })}</svg>;
};
export const say = (b: Block, v = b.value!) => { const s = v.toFixed(b.decimals || 0); return `${b.prefix || ''}${b.group ? s.replace(/\B(?=(\d{3})+(?!\d))/g, ',') : s}${b.suffix || ''}`; };
/** A label in its own words, rising from under a line. */
export const Rise: React.FC<{ text: string; f: number; at: number; size: number; colour: string; width?: number; align?: 'center' | 'left'; weight?: number }> = ({ text, f, at, size, colour, width = BOX.w, align = 'center', weight = 700 }) => {
  const { lines, size: z } = wrap(text, width, size * 2.3, size, weight, 2);
  return <div style={{ ...type(z, weight), color: colour, width, textAlign: align }}>{lines.map((l, i) => <div key={i} style={{ overflow: 'hidden', padding: '.06em 0 .16em', margin: '-.06em 0 -.1em' }}>
    <div style={{ transform: `translateY(${(1 - ramp(f, at + i * 3, 14)) * 115}%)` }}>{l}</div></div>)}</div>;
};
export const useF = () => { useVideoConfig(); return useCurrentFrame(); };
