// The pictures of GoClip's ready edit (owner 2026-12-25: "as if it never used the repos"). The motion comes from Video ShotCraft
// (Apache-2.0, see src/shotcraft/NOTICE.md): impact-burst-kit and score-slam (slam, ring, shards, shake), draw-svg-trace (icons drawn by
// a pen), scan-bracket-sweep (footage card), marker-underline-title, needle-sweep-selftest (gauge), card-flip-reveal (calendar),
// deck-deal-flyin (tiles). Icons: Lucide (ISC). Flags: flag-icons (MIT). What is drawn comes from the words of the clip.
import React from 'react';
import { Easing, Img, OffthreadVideo, interpolate, random, spring, staticFile, useCurrentFrame, useVideoConfig } from 'remotion';

export type Art = { nodes?: [string, Record<string, string>][]; mark?: string; ink?: string; flag?: string };
export type Item = { text: string; at: number; art?: Art; state?: 'yes' | 'no' };        // at = second in the clip, the moment it is said
export type Block = { type: 'things' | 'number' | 'versus' | 'change' | 'phrase' | 'picture' | 'trend' | 'quote' | 'footage'; title?: string; items?: Item[]; label?: string;
  value?: number; prefix?: string; suffix?: string; decimals?: number; group?: boolean; style?: 'ring' | 'battery' | 'gauge' | 'price' | 'year' | 'clock' | 'size' | 'roll'; unit?: string;
  src?: string; credit?: string; mark?: string; ink?: string; up?: boolean; key?: number; win?: number; verdict?: string; live?: boolean; art?: Art };
type P = { b: Block; start: number; w: number; h: number };

export const LOOKS: Record<string, { bg: string; ink: string; soft: string; card: string; line: string; accent: string; on: string; glow: string }> = {
  night: { bg: 'radial-gradient(120% 70% at 50% 32%,#20242f 0%,#0d0f15 58%,#07080b 100%)', ink: '#ffffff', soft: '#a9b0bf', card: 'linear-gradient(165deg,#262b38,#151821)', line: 'rgba(255,255,255,.16)', accent: '#ffcf1f', on: '#141205', glow: 'rgba(255,207,31,.20)' },
  sky:   { bg: 'radial-gradient(120% 70% at 50% 32%,#16386f 0%,#0a1c3d 55%,#050e20 100%)', ink: '#ffffff', soft: '#a9c0e4', card: 'linear-gradient(165deg,#1f4481,#112a54)', line: 'rgba(180,212,255,.24)', accent: '#5cc8ff', on: '#04162c', glow: 'rgba(92,200,255,.24)' },
  paper: { bg: 'radial-gradient(120% 70% at 50% 32%,#fffaf0 0%,#f3e7d0 60%,#e6d4b3 100%)', ink: '#1c150d', soft: '#74644c', card: 'linear-gradient(165deg,#ffffff,#fff8ea)', line: 'rgba(60,40,15,.18)', accent: '#dc3a1e', on: '#ffffff', glow: 'rgba(220,58,30,.14)' },
};
export const Look = React.createContext(LOOKS.night);
export const useLook = () => React.useContext(Look);
export const clamp = { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' } as const;
const GOOD = '#2fd06f', BAD = '#ff3b3b';
export const fit = (text: string, width: number, max: number, min = 44, ratio = .64) => Math.max(min, Math.min(max, width / Math.max(1, text.length * ratio)));
const longest = (t: string) => t.split(' ').reduce((a, b) => (b.length > a.length ? b : a), '');
/** The size at which a text stands in a box, on as many lines as it needs, no word cut. */
const boxed = (t: string, w: number, h: number, max: number, min = 30) => Math.max(min, Math.min(max, w / (longest(t).length * .70), Math.sqrt(w * h / (t.length * .66 * 1.15))));

const since = (at: number, start: number) => { const f = useCurrentFrame(), { fps } = useVideoConfig(); return f - Math.round((at - start) * fps); };
/** 0 -> 1 with a small overshoot from the moment it is said. */
export const useLand = (at: number, start: number, stiffness = 190) => { const f = since(at, start), { fps } = useVideoConfig(); return spring({ frame: f, fps, config: { damping: 15, stiffness, mass: .8 } }); };
/** impact-burst-kit: hangs in front of the lens, drops in 6 frames, squashes and settles. The hit is the frame the word is said. */
const useSlam = (at: number, start: number) => {
  const f = since(at, start), { fps } = useVideoConfig(), drop = interpolate(f, [-6, 0], [0, 1], { ...clamp, easing: Easing.in(Easing.cubic) });
  const back = spring({ frame: f, fps, config: { damping: 12, stiffness: 300, mass: .8 } });
  return { f, on: f >= -6, style: { opacity: interpolate(f, [-6, -3], [0, 1], clamp), transform: `scale(${f < 0 ? 2.1 - 1.14 * drop : .96 + .04 * back})`, filter: f < 0 ? `blur(${(1 - drop) * 12}px)` : undefined } as React.CSSProperties };
};
/** The ring and the shards that fly off the hit. */
const Burst: React.FC<{ f: number; r: number; seed: string }> = ({ f, r, seed }) => {
  const l = useLook(); if (f < 0 || f > 20) return null;
  const t = interpolate(f, [0, 16], [0, 1], { ...clamp, easing: Easing.out(Easing.cubic) }), fade = interpolate(f, [2, 18], [1, 0], clamp);
  return <svg style={{ position: 'absolute', left: '50%', top: '50%', overflow: 'visible', zIndex: 3 }} width={1} height={1}>
    <circle r={r * (.55 + 1.0 * t)} fill="none" stroke={l.accent} strokeWidth={14 * (1 - t) + 1} opacity={fade * .9} />
    {Array.from({ length: 18 }).map((_, i) => { const a = random(seed + i) * Math.PI * 2, d = r * (.7 + (.6 + random(seed + 'd' + i) * .8) * t), s = 9 + random(seed + 's' + i) * 17;
      return <rect key={i} x={-s / 2} y={-s / 5} width={s} height={s / 2.5} rx={3} fill={i % 3 ? l.accent : l.ink} opacity={fade}
        transform={`translate(${Math.cos(a) * d} ${Math.sin(a) * d * .86 + 60 * t * t}) rotate(${a * 57 + t * 260})`} />; })}</svg>;
};
const Shake: React.FC<{ f: number; children: React.ReactNode }> = ({ f, children }) => {
  const k = f >= 0 && f < 6 ? (6 - f) * 2.2 : 0;
  return <div style={{ transform: `translate(${(random('x' + f) - .5) * 2 * k}px,${(random('y' + f) - .5) * 2 * k}px)`, display: 'grid', placeItems: 'center' }}>{children}</div>;
};

/** draw-svg-trace: the icon is drawn by a pen with a lit tip, then rests. */
export const Icon: React.FC<{ art?: Art; size: number; at: number; start: number; color?: string; width?: number }> = ({ art, size, at, start, color, width = 2 }) => {
  const l = useLook(), f = since(at, start), c = color || l.accent;
  if (!art) return null;
  if (art.flag) return <Img src={staticFile(art.flag)} style={{ width: size * 1.25, borderRadius: size * .07, boxShadow: '0 16px 40px rgba(0,0,0,.4)' }} />;
  if (art.mark) return <div style={{ width: size, height: size, borderRadius: size * .22, background: art.ink, border: `3px solid ${l.line}`, display: 'grid', placeItems: 'center' }}><svg viewBox="0 0 24 24" width="60%" height="60%"><path d={art.mark} fill="#fff" /></svg></div>;
  const n = art.nodes || [], one = 13 / Math.max(1, Math.min(4, n.length)) + 4;
  return <svg viewBox="0 0 24 24" width={size} height={size} fill="none" stroke={c} strokeWidth={width} strokeLinecap="round" strokeLinejoin="round" style={{ overflow: 'visible', filter: `drop-shadow(0 0 ${size * .05}px ${l.glow})` }}>
    {n.map(([Tag, a], i) => { const p = interpolate(f, [-4 + i * one * .6, -4 + i * one * .6 + one], [0, 1], { ...clamp, easing: Easing.inOut(Easing.quad) }), { key, ...rest } = a as any, T = Tag as any;
      return p <= 0 ? null : <React.Fragment key={i}><T {...rest} pathLength={1} strokeDasharray="1 2" strokeDashoffset={1 - p} fill={p >= 1 && Tag !== 'path' && Tag !== 'line' ? c : 'none'} fillOpacity={.14} />
        {p < 1 && <T {...rest} stroke="#fff" strokeWidth={width * 1.25} pathLength={1} strokeDasharray=".05 2" strokeDashoffset={-p + .05} fill="none" />}</React.Fragment>; })}</svg>;
};

const State: React.FC<{ s?: 'yes' | 'no'; size: number; at: number; start: number }> = ({ s, size, at, start }) => {
  const p = useLand(at + .22, start, 260); if (!s) return null;
  return <div style={{ position: 'absolute', right: -size * .28, top: -size * .28, width: size, height: size, borderRadius: 99, background: s === 'yes' ? GOOD : BAD, transform: `scale(${p})`, display: 'grid', placeItems: 'center', boxShadow: '0 8px 22px rgba(0,0,0,.4)', zIndex: 2 }}>
    <svg viewBox="0 0 24 24" width="62%" fill="none" stroke="#fff" strokeWidth={4} strokeLinecap="round" strokeLinejoin="round"><path d={s === 'yes' ? 'M5 13l5 5L19 7' : 'M6 6l12 12M18 6L6 18'} /></svg></div>;
};
/** marker-underline-title under a heading. */
export const Title: React.FC<{ text: string; at: number; start: number; w: number; max?: number; line?: boolean; h?: number }> = ({ text, at, start, w, max = 104, line = true, h = 200 }) => {
  const l = useLook(), words = text.split(' '), f = since(at, start), size = boxed(text, w, h, max, 46), draw = interpolate(f, [8, 20], [0, 1], { ...clamp, easing: Easing.out(Easing.cubic) }), { fps } = useVideoConfig();
  return <div style={{ position: 'relative', textAlign: 'center', fontFamily: 'Cap', fontWeight: 800, fontSize: size, lineHeight: 1.06, color: l.ink, textTransform: 'uppercase', letterSpacing: '-.01em', maxWidth: w }}>
    {words.map((t, i) => { const p = spring({ frame: f - i * 2, fps, config: { damping: 16, stiffness: 240 } });
      return <span key={i} style={{ display: 'inline-block', marginRight: i < words.length - 1 ? '.26em' : 0, color: i === words.length - 1 && words.length > 1 ? l.accent : undefined, opacity: Math.min(1, p * 2), transform: `translateY(${(1 - p) * 60}px)` }}>{t}</span>; })}
    {line && <svg viewBox="0 0 300 16" preserveAspectRatio="none" style={{ display: 'block', margin: '8px auto 0', width: Math.min(w * .8, text.length * size * .5), height: 20 }}><path d="M3 11C60 3 130 14 190 7S270 5 297 9" fill="none" stroke={l.accent} strokeWidth={7} strokeLinecap="round" pathLength={1} strokeDasharray="1 2" strokeDashoffset={1 - draw} /></svg>}</div>;
};

/** scan-bracket-sweep: what the clip itself shows at this moment, framed large, the corners locking on it. */
const Live: React.FC<{ start: number; w: number; h: number; wide?: { top: number; end: number } | null }> = ({ start, w, h, wide }) => {
  const l = useLook(), f = useCurrentFrame(), { fps } = useVideoConfig(), p = spring({ frame: f, fps, config: { damping: 17, stiffness: 170 } });
  const lock = interpolate(f, [4, 16], [1, 0], { ...clamp, easing: Easing.out(Easing.back(1.6)) }), sweep = interpolate(f, [10, 34], [-.1, 1.1], clamp);
  const ph = wide ? wide.end - wide.top : 1920, py = wide ? wide.top : 0, k = Math.max(w / 1080, h / ph) * (1.03 + f * .0009);          // the picture fills the card
  return <div style={{ position: 'relative', width: w, height: h, transform: `translateY(${(1 - p) * 220}px) scale(${.9 + .1 * p})`, opacity: Math.min(1, p * 2) }}>
    <div style={{ position: 'absolute', inset: 0, borderRadius: 34, overflow: 'hidden', border: `5px solid ${l.line}`, boxShadow: '0 30px 70px rgba(0,0,0,.5)', background: '#000' }}>
      <OffthreadVideo muted src={staticFile('clip.mp4')} startFrom={Math.round(start * fps)} style={{ position: 'absolute', width: 1080 * k, height: 1920 * k, maxWidth: 'none', left: (w - 1080 * k) / 2 - 5, top: (h - ph * k) * (wide ? .5 : .4) - py * k }} />
      {sweep < 1.1 && <div style={{ position: 'absolute', left: 0, right: 0, top: `${sweep * 100}%`, height: 5, background: l.accent, boxShadow: `0 0 40px 14px ${l.glow}` }} />}</div>
    {[[0, 0], [1, 0], [0, 1], [1, 1]].map(([x, y], i) => <div key={i} style={{ position: 'absolute', width: 74, height: 74, [x ? 'right' : 'left']: -14 - lock * 90, [y ? 'bottom' : 'top']: -14 - lock * 90, opacity: 1 - lock * .6,
      borderColor: l.accent, borderStyle: 'solid', borderWidth: `${y ? 0 : 9}px ${x ? 9 : 0}px ${y ? 9 : 0}px ${x ? 0 : 9}px`, borderRadius: x ? (y ? '0 0 40px 0' : '0 40px 0 0') : (y ? '0 0 0 40px' : '40px 0 0 0') } as React.CSSProperties} />)}</div>;
};

const Tile: React.FC<{ it: Item; i: number; start: number; w: number; h: number }> = ({ it, i, start, w, h }) => {
  const l = useLook(), p = useLand(it.at, start), no = interpolate(since(it.at, start), [9, 17], [0, 1], { ...clamp, easing: Easing.out(Easing.cubic) }), text = boxed(it.text, w - 44, h * .28, 54, 32), icon = Math.min(w * .5, h * .50);
  return <div style={{ position: 'relative', width: w, height: h, borderRadius: 40, background: l.card, border: `3px solid ${l.line}`, boxShadow: '0 24px 50px rgba(0,0,0,.34)', display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center', gap: h * .06,
    opacity: Math.min(1, p * 2), transform: `translate(${(1 - p) * (i % 2 ? 420 : -420)}px,${(1 - p) * 260}px) rotate(${(1 - p) * (i % 2 ? 22 : -22)}deg)` }}>
    <Icon art={it.art} size={icon} at={it.at + .08} start={start} color={it.state === 'no' ? l.soft : undefined} />
    <div style={{ fontFamily: 'Cap', fontWeight: 800, fontSize: text, lineHeight: 1.08, textAlign: 'center', color: l.ink, padding: '0 20px' }}>{it.text}</div>
    <State s={it.state} size={82} at={it.at} start={start} />
    {it.state === 'no' && <div style={{ position: 'absolute', left: '10%', top: '38%', width: `${80 * no}%`, height: 15, borderRadius: 9, background: BAD, transform: 'rotate(-24deg)', transformOrigin: '50% 50%' }} />}</div>;
};
const Things: React.FC<P> = ({ b, start, w, h }) => {
  const l = useLook(), n = b.items!.length, one = useSlam(b.items![0].at, start), no = interpolate(one.f, [12, 21], [0, 1], { ...clamp, easing: Easing.out(Easing.cubic) });
  if (n === 1) {
    const it = b.items![0], size = Math.min(w * .62, h - 230);
    return <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 34 }}>
      <Shake f={one.f}><div style={{ position: 'relative' }}><Burst f={one.f} r={size * .55} seed={it.text} />
        <div style={{ ...one.style, width: size, height: size, borderRadius: size * .2, background: l.card, border: `4px solid ${l.line}`, display: 'grid', placeItems: 'center', boxShadow: `0 40px 90px rgba(0,0,0,.45),0 0 120px ${l.glow}` }}>
          <Icon art={it.art} size={size * .62} at={it.at + .1} start={start} width={1.7} color={it.state === 'no' ? l.soft : undefined} />
          {it.state === 'no' && <div style={{ position: 'absolute', left: '6%', top: '47%', width: `${88 * no}%`, height: 26, borderRadius: 14, background: BAD, transform: 'rotate(-28deg)' }} />}
          <State s={it.state} size={size * .24} at={it.at} start={start} /></div></div></Shake>
      <Title text={it.text} at={it.at + .1} start={start} w={w} h={170} max={112} /></div>;
  }
  const head = b.title ? 150 : 0, cols = n === 3 ? 1 : 2, rows = Math.ceil(n / cols), gap = 30, th = Math.min(cols === 1 ? 260 : 430, (h - head - gap * (rows - 1)) / rows), tw = cols === 1 ? w : (w - gap) / 2;
  return <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 36 }}>
    {b.title && <Title text={b.title} at={Math.min(b.items![0].at, start + .2)} start={start} w={w} h={120} max={88} line={false} />}
    <div style={{ display: 'flex', flexWrap: 'wrap', gap, width: w }}>{b.items!.map((it, i) => cols === 1 ? <RowTile key={i} it={it} i={i} start={start} w={tw} h={th} /> : <Tile key={i} it={it} i={i} start={start} w={tw} h={th} />)}</div></div>;
};
const RowTile: React.FC<{ it: Item; i: number; start: number; w: number; h: number }> = ({ it, i, start, w, h }) => {
  const l = useLook(), p = useLand(it.at, start), size = boxed(it.text, w - h - 130, h * .7, 70, 36);
  return <div style={{ position: 'relative', width: w, height: h, borderRadius: 40, background: l.card, border: `3px solid ${l.line}`, boxShadow: '0 20px 44px rgba(0,0,0,.32)', display: 'flex', alignItems: 'center', gap: 34, padding: '0 40px', boxSizing: 'border-box', opacity: Math.min(1, p * 2),
    transform: `translateX(${(1 - p) * (i % 2 ? 700 : -700)}px) rotate(${(1 - p) * 8}deg)` }}>
    <Icon art={it.art} size={h * .62} at={it.at + .08} start={start} color={it.state === 'no' ? l.soft : undefined} />
    <div style={{ fontFamily: 'Cap', fontWeight: 800, fontSize: size, lineHeight: 1.08, color: l.ink, flex: 1 }}>{it.text}</div><State s={it.state} size={78} at={it.at} start={start} /></div>;
};

const Num: React.FC<P> = ({ b, start, w, h }) => {
  const l = useLook(), at = b.items![0].at, hit = useSlam(at, start), f = hit.f, t = interpolate(f, [-8, 16], [0, 1], { ...clamp, easing: Easing.out(Easing.cubic) });
  const say = (n: number) => { const s = n.toFixed(b.decimals || 0); return b.group ? s.replace(/\B(?=(\d{3})+(?!\d))/g, ',') : s; };
  const full = `${b.prefix || ''}${say(b.value!)}${b.suffix || ''}`, now = `${b.prefix || ''}${say(b.value! * t)}${b.suffix || ''}`, art = Math.min(w * .82, h - 330);
  const Fig: React.FC<{ size: number; color?: string; text?: string }> = ({ size, color, text }) => <div style={{ fontFamily: 'Cap', fontWeight: 800, fontSize: size, lineHeight: .98, color: color || l.ink, letterSpacing: '-.03em', fontVariantNumeric: 'tabular-nums', whiteSpace: 'nowrap' }}>{text || now}</div>;
  const under = b.label && <Title text={b.label} at={at + .15} start={start} w={w} h={140} max={82} line={false} />;
  const big = (extra?: React.ReactNode) => <Shake f={f}><div style={{ position: 'relative' }}><Burst f={f} r={280} seed={full} /><div style={hit.style}>{extra || <Fig size={fit(full + (b.unit || ''), w, 300, 120, .66)} color={l.accent} text={full + (b.unit ? ' ' + b.unit : '')} />}</div></div></Shake>;
  let pic: React.ReactNode, own = false;
  if (b.style === 'ring' || b.style === 'clock') {
    const r = art / 2 - 40, part = b.style === 'ring' ? b.value! / 100 : 1; own = true;
    pic = <div style={{ position: 'relative', width: art, height: art, display: 'grid', placeItems: 'center' }}><svg width={art} height={art} style={{ position: 'absolute', transform: 'rotate(-90deg)', overflow: 'visible' }}>
      <circle cx={art / 2} cy={art / 2} r={r} fill="none" stroke={l.line} strokeWidth={56} /><circle cx={art / 2} cy={art / 2} r={r} fill="none" stroke={l.accent} strokeWidth={56} strokeLinecap="round" pathLength={1} strokeDasharray="1 2" strokeDashoffset={1 - t * part} style={{ filter: `drop-shadow(0 0 26px ${l.glow})` }} />
      {b.style === 'clock' && Array.from({ length: 12 }).map((_, i) => <line key={i} x1={art / 2 + r - 62} x2={art / 2 + r - 40} y1={art / 2} y2={art / 2} stroke={l.soft} strokeWidth={8} strokeLinecap="round" transform={`rotate(${i * 30} ${art / 2} ${art / 2})`} />)}</svg>
      <div style={{ textAlign: 'center' }}><Fig size={fit(full, art * .62, 250, 90, .66)} />{b.unit && <div style={{ fontFamily: 'Cap', fontSize: 58, color: l.soft }}>{b.unit}</div>}</div></div>;
  } else if (b.style === 'battery') {
    const bh = h - 420, bw = bh * .56;
    pic = <svg width={bw} height={bh} viewBox="0 0 200 356" style={{ overflow: 'visible' }}><rect x={62} y={0} width={76} height={30} rx={10} fill={l.ink} /><rect x={8} y={26} width={184} height={322} rx={40} fill="none" stroke={l.ink} strokeWidth={13} />
      <clipPath id="cell"><rect x={24} y={42} width={152} height={290} rx={26} /></clipPath><g clipPath="url(#cell)"><rect x={24} y={332 - 290 * t} width={152} height={290} fill={GOOD} />{[0, 1, 2].map((i) => <rect key={i} x={24} y={332 - ((f * 5 + i * 110) % 330)} width={152} height={34} fill="#fff" opacity={.16} />)}</g>
      <path d="M112 100L62 198h34l-10 66 52-98h-36z" fill="#fff" stroke="#0a3d1f" strokeWidth={5} strokeLinejoin="round" transform={`translate(100 180) scale(${1 + .05 * Math.sin(f / 4)}) translate(-100 -180)`} /></svg>;
  } else if (b.style === 'gauge') {
    const g = Math.min(art, h - 420), c = g / 2, r = c - 46, sweep = f < 10 ? interpolate(f, [-4, 10], [0, 1], { ...clamp, easing: Easing.out(Easing.cubic) }) : .82 + .18 * Math.exp(-(f - 10) / 7) * Math.cos((f - 10) / 4), a = 135 + 270 * sweep;
    pic = <svg width={g} height={g * .86} viewBox={`0 0 ${g} ${g * .86}`} style={{ overflow: 'visible' }}>{Array.from({ length: 28 }).map((_, i) => { const k = i / 27, on = k <= sweep; return <line key={i} x1={c + r - (i % 3 ? 26 : 48)} x2={c + r} y1={c} y2={c} stroke={on ? (k > .8 ? BAD : l.accent) : l.line} strokeWidth={14} strokeLinecap="round" transform={`rotate(${135 + 270 * k} ${c} ${c})`} />; })}
      <g transform={`rotate(${a} ${c} ${c})`}><path d={`M${c - 34} ${c - 11}L${c + r - 70} ${c}L${c - 34} ${c + 11}z`} fill={l.ink} /></g><circle cx={c} cy={c} r={30} fill={l.accent} /></svg>;
  } else if (b.style === 'price') {
    own = true;
    pic = big(<div style={{ position: 'relative', background: l.accent, borderRadius: 46, padding: '64px 70px 64px 130px', transform: `rotate(${-5 + 2 * Math.sin(f / 16)}deg)`, boxShadow: '0 40px 90px rgba(0,0,0,.45)' }}><div style={{ position: 'absolute', left: 48, top: '50%', width: 44, height: 44, marginTop: -22, borderRadius: 99, background: l.on, opacity: .85 }} />
      <Fig size={fit(full, w - 260, 250, 110, .66)} color={l.on} text={full} /></div>);
  } else if (b.style === 'year') {
    own = true; const flip = interpolate(f, [-7, 3], [-96, 0], { ...clamp, easing: Easing.out(Easing.back(1.4)) }), c = Math.min(w * .84, h - 260);
    pic = <div style={{ width: c, perspective: 1600 }}><div style={{ height: c * .24, background: BAD, borderRadius: '44px 44px 0 0', display: 'flex', justifyContent: 'space-evenly', alignItems: 'center' }}>{[0, 1].map((i) => <div key={i} style={{ width: 38, height: 72, marginTop: -72, borderRadius: 20, background: '#fff', boxShadow: '0 6px 14px rgba(0,0,0,.3)' }} />)}</div>
      <div style={{ height: c * .56, background: '#fff', borderRadius: '0 0 44px 44px', display: 'grid', placeItems: 'center', transform: `rotateX(${flip}deg)`, transformOrigin: '50% 0', boxShadow: '0 40px 80px rgba(0,0,0,.4)' }}><Fig size={c * .34} color="#14161c" text={full} /></div></div>;
  } else if (b.style === 'size') {
    const u = interpolate(f, [2, 18], [0, 1], { ...clamp, easing: Easing.out(Easing.cubic) }), rw = w * .9;
    pic = <div style={{ position: 'relative', width: rw, height: 190 }}><svg width={rw} height={190} style={{ overflow: 'visible' }}><rect x={rw / 2 * (1 - u)} y={54} width={rw * u} height={118} rx={18} fill={l.accent} />{Array.from({ length: 25 }).map((_, i) => { const x = 22 + i * (rw - 44) / 24; return Math.abs(x - rw / 2) < rw / 2 * u - 10 ? <line key={i} x1={x} x2={x} y1={54} y2={54 + (i % 4 ? 34 : 62)} stroke={l.on} strokeWidth={6} /> : null; })}
      <path d={`M${rw / 2 - rw / 2 * u} 14H${rw / 2 + rw / 2 * u}`} stroke={l.ink} strokeWidth={9} strokeLinecap="round" /></svg></div>;
  } else pic = b.art ? <Icon art={b.art} size={Math.min(400, h - 480)} at={at} start={start} width={1.7} /> : null;
  return <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 34 }}>{pic}{!own && big()}{under}</div>;
};

const Sided: React.FC<{ it: Item; start: number; w: number; h: number; from: number; win?: boolean; lose?: boolean }> = ({ it, start, w, h, from, win, lose }) => {
  const l = useLook(), p = useLand(it.at, start);
  return <div style={{ position: 'relative', width: w, height: h, borderRadius: 44, background: l.card, border: `${win ? 8 : 3}px solid ${win ? l.accent : l.line}`, boxSizing: 'border-box', boxShadow: win ? `0 30px 70px rgba(0,0,0,.4),0 0 90px ${l.glow}` : '0 24px 50px rgba(0,0,0,.34)', display: 'flex', flexDirection: 'column',
    alignItems: 'center', justifyContent: 'center', gap: h * .06, padding: 24, opacity: Math.min(lose ? .72 : 1, p * 2), transform: `translateX(${(1 - p) * from}px) rotate(${(1 - p) * from / 24}deg)` }}>
    <Icon art={it.art} size={Math.min(w * .56, h * .5)} at={it.at + .08} start={start} color={win ? l.accent : l.soft} />
    <div style={{ fontFamily: 'Cap', fontWeight: 800, fontSize: boxed(it.text, w - 56, h * .3, 66, 32), lineHeight: 1.08, color: l.ink, textAlign: 'center' }}>{it.text}</div></div>;
};
const Versus: React.FC<P> = ({ b, start, w, h }) => {
  const l = useLook(), [a, z] = b.items!, gap = 34, cw = (w - gap) / 2, ch = Math.min(620, h - (b.verdict ? 250 : 60)), last = Math.max(a.at, z.at), p = useLand(last + .1, start, 240), v = useSlam(last + .55, start);
  return <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 44 }}>
    <div style={{ position: 'relative', display: 'flex', gap }}><Sided it={a} start={start} w={cw} h={ch} from={-620} win={b.win === 0} lose={b.win === 1} /><Sided it={z} start={start} w={cw} h={ch} from={620} win={b.win === 1} lose={b.win === 0} />
      <div style={{ position: 'absolute', left: '50%', top: '50%', width: 128, height: 128, margin: '-64px 0 0 -64px', borderRadius: 99, background: l.accent, color: l.on, display: 'grid', placeItems: 'center', fontFamily: 'Cap', fontSize: 54, transform: `scale(${p}) rotate(${(1 - p) * -120}deg)`, boxShadow: '0 12px 30px rgba(0,0,0,.5)' }}>VS</div></div>
    {b.verdict && <Shake f={v.f}><div style={{ ...v.style, background: BAD, color: '#fff', borderRadius: 30, padding: '26px 48px', fontFamily: 'Cap', fontWeight: 800, fontSize: fit(b.verdict, w - 100, 78, 40), textTransform: 'uppercase', whiteSpace: 'nowrap', boxShadow: '0 24px 50px rgba(0,0,0,.4)' }}>{b.verdict}</div></Shake>}</div>;
};
const Change: React.FC<P> = ({ b, start, w, h }) => {
  const l = useLook(), [a, z] = b.items!, f = since(z.at, start), ch = Math.min(360, (h - 170) / 2), p = interpolate(f, [-9, 2], [0, 1], { ...clamp, easing: Easing.inOut(Easing.cubic) }), gone = interpolate(f, [-2, 8], [1, .45], clamp);
  return <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 24 }}><div style={{ opacity: gone, filter: f > 0 ? 'grayscale(1)' : undefined }}><RowTile it={a} i={0} start={start} w={w} h={ch} /></div>
    <svg width={120} height={120} viewBox="0 0 90 110" style={{ overflow: 'visible' }}><path d="M45 4V96M12 64l33 36 33-36" fill="none" stroke={l.accent} strokeWidth={16} strokeLinecap="round" strokeLinejoin="round" pathLength={1} strokeDasharray="1 2" strokeDashoffset={1 - p} /></svg>
    <div style={{ borderRadius: 44, boxShadow: `0 0 0 ${7 * Math.min(1, Math.max(0, f / 4))}px ${l.accent},0 0 100px ${l.glow}` }}><RowTile it={z} i={1} start={start} w={w} h={ch} /></div></div>;
};
const Phrase: React.FC<P> = ({ b, start, w, h }) => {
  const l = useLook(), all = b.items!.map((i) => i.text), chars = all.join(' ').length, size = Math.min(w / (Math.max(...all.map((t) => t.length)) * .80), Math.sqrt(w * h * .62 / (chars * .7 * 1.1)), 200);
  return <div style={{ width: w, display: 'flex', flexWrap: 'wrap', justifyContent: 'center', alignItems: 'baseline', columnGap: size * .24, rowGap: size * .06, fontFamily: 'Cap', fontWeight: 800, letterSpacing: '-.02em', lineHeight: 1.05, textTransform: 'uppercase' }}>
    {b.items!.map((it, i) => <Word key={i} it={it} start={start} size={size} hot={i === b.key} />)}</div>;
};
const Word: React.FC<{ it: Item; start: number; size: number; hot: boolean }> = ({ it, start, size, hot }) => {
  const l = useLook(), s = useSlam(it.at + .06, start), k = interpolate(s.f, [3, 14], [0, 1], { ...clamp, easing: Easing.out(Easing.cubic) });
  return <span style={{ position: 'relative', display: 'inline-block', fontSize: size * (hot ? 1.16 : 1), color: hot ? l.accent : l.ink, ...s.style }}>{it.text}
    {hot && <svg viewBox="0 0 300 16" preserveAspectRatio="none" style={{ position: 'absolute', left: '2%', bottom: -size * .10, width: '96%', height: size * .14 }}><path d="M3 11C60 3 130 14 190 7S270 5 297 9" fill="none" stroke={l.accent} strokeWidth={8} strokeLinecap="round" pathLength={1} strokeDasharray="1 2" strokeDashoffset={1 - k} /></svg>}</span>;
};
const Picture: React.FC<P> = ({ b, start, w, h }) => {
  const l = useLook(), at = b.items![0].at, s = useSlam(at, start), name = b.items![0].text, box = h - 220;
  return <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 36 }}><Title text={name} at={at} start={start} w={w} h={130} max={100} line={false} />
    <Shake f={s.f}><div style={{ position: 'relative' }}><Burst f={s.f} r={b.mark ? 300 : 380} seed={name} />
      {b.mark ? <div style={{ ...s.style, width: Math.min(box, w * .66), height: Math.min(box, w * .66), borderRadius: 120, background: b.ink, border: `5px solid ${l.line}`, display: 'grid', placeItems: 'center', boxShadow: `0 40px 90px rgba(0,0,0,.45),0 0 120px ${l.glow}` }}><svg viewBox="0 0 24 24" width="58%" height="58%"><path d={b.mark} fill="#fff" /></svg></div>
        : <div style={{ ...s.style, position: 'relative', borderRadius: 40, overflow: 'hidden', border: `12px solid #fff`, boxShadow: '0 40px 90px rgba(0,0,0,.5)', background: '#fff', display: 'flex' }}>
          <Img src={staticFile(b.src!)} style={{ height: Math.min(box - 24, 660), width: w - 24, objectFit: 'cover', objectPosition: '50% 30%', transform: `scale(${1.02 + Math.max(0, s.f) * .0011})` }} />
          {b.credit && <div style={{ position: 'absolute', right: 14, bottom: 14, background: 'rgba(0,0,0,.7)', color: '#fff', fontSize: 24, fontWeight: 600, borderRadius: 9, padding: '5px 12px', maxWidth: 'calc(100% - 50px)', whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }}>{b.credit}</div>}</div>}</div></Shake></div>;
};
const Trend: React.FC<P> = ({ b, start, w, h }) => {
  const l = useLook(), at = b.items![0].at, f = since(at, start), hh = h - 260, t = interpolate(f, [-8, 20], [0, 1], { ...clamp, easing: Easing.inOut(Easing.cubic) }), c = b.up ? GOOD : BAD;
  const pts = [[.03, .82], [.22, .70], [.38, .75], [.56, .47], [.72, .42], [.93, .10]].map(([x, y]) => [x * w, (b.up ? y : 1 - y) * hh]), d = pts.map(([x, y], i) => `${i ? 'L' : 'M'}${x} ${y}`).join(' '), k = Math.max(0, t * 5 - 4), dir = b.up ? 1 : -1;
  return <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 40 }}><Title text={b.label || ''} at={start + .15} start={start} w={w} h={150} max={96} line={false} />
    <svg width={w} height={hh} style={{ overflow: 'visible' }}>{[.2, .5, .8].map((y) => <line key={y} x1={0} x2={w} y1={y * hh} y2={y * hh} stroke={l.line} strokeWidth={4} />)}
      <defs><linearGradient id="tr" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stopColor={c} stopOpacity={.45} /><stop offset="1" stopColor={c} stopOpacity={0} /></linearGradient><clipPath id="trc"><rect x={0} y={-60} width={w * t} height={hh + 60} /></clipPath></defs>
      <path d={`${d}L${pts[5][0]} ${hh}L${pts[0][0]} ${hh}z`} fill="url(#tr)" clipPath="url(#trc)" /><path d={d} pathLength={1} fill="none" stroke={c} strokeWidth={28} strokeLinecap="round" strokeLinejoin="round" strokeDasharray="1 2" strokeDashoffset={1 - t} />
      <path d={`M-52 ${46 * dir}L0 ${-34 * dir}L52 ${46 * dir}z`} transform={`translate(${pts[5][0]} ${pts[5][1]}) rotate(${28 * dir}) scale(${k * 1.25})`} fill={c} stroke={c} strokeWidth={14} strokeLinejoin="round" /></svg></div>;
};
const Quote: React.FC<P> = ({ b, start, w, h }) => {
  const l = useLook(), p = useLand(b.items![0].at - .15, start), f = useCurrentFrame(), { fps } = useVideoConfig(), text = b.items!.map((i) => i.text).join(' '), size = boxed(text, w - 130, h * .42, 96, 50);
  return <div style={{ width: w }}><div style={{ position: 'relative', background: '#fff', color: '#14161c', borderRadius: 54, padding: '62px 60px', transform: `scale(${.6 + .4 * p}) rotate(${(1 - p) * -8}deg)`, transformOrigin: '12% 100%', opacity: Math.min(1, p * 2), boxShadow: '0 40px 90px rgba(0,0,0,.45)' }}>
      <div style={{ fontFamily: 'Cap', fontWeight: 800, fontSize: size, lineHeight: 1.12 }}>{b.items!.map((it, i) => <span key={i} style={{ opacity: f / fps + start >= it.at - .05 ? 1 : .12 }}>{it.text}{' '}</span>)}</div>
      <svg width={110} height={90} style={{ position: 'absolute', left: 90, bottom: -74 }}><path d="M0 0H96L10 84z" fill="#fff" /></svg></div>
    <div style={{ marginTop: 92, marginLeft: 20, display: 'flex', gap: 26, alignItems: 'center', opacity: Math.min(1, p * 2) }}><div style={{ width: 120, height: 120, borderRadius: 99, background: l.accent, display: 'grid', placeItems: 'center' }}><svg viewBox="0 0 24 24" width={70} fill={l.on}><circle cx={12} cy={8} r={5} /><path d="M2.5 22a9.5 9.5 0 0 1 19 0z" /></svg></div>
      {[0, 1].map((i) => <div key={i} style={{ width: i ? 130 : 220, height: 30, borderRadius: 20, background: l.line }} />)}</div></div>;
};
const Footage: React.FC<P> = ({ b, start, w }) => <Title text={b.title || b.items![0].text} at={b.items![0].at} start={start} w={w} h={150} max={104} />;

const KINDS: Record<Block['type'], React.FC<P>> = { things: Things, number: Num, versus: Versus, change: Change, phrase: Phrase, picture: Picture, trend: Trend, quote: Quote, footage: Footage };

/** One graphic on its stage. live = the clip shows something at this moment: it stays on screen, framed, under the graphic. */
export const Scene: React.FC<{ b: Block; from: number; w: number; h: number; wide?: { top: number; end: number } | null }> = ({ b, from, w, h, wide }) => {
  const Kind = KINDS[b.type], lh = b.type === 'footage' ? h - 230 : 370;
  if (!b.live) return <Kind b={b} start={from} w={w} h={h} />;
  return <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'space-between', height: h }}><div style={{ height: h - lh - 40, display: 'grid', placeItems: 'center' }}><Kind b={b} start={from} w={w} h={h - lh - 60} /></div><Live start={from} w={w} h={lh} wide={wide} /></div>;
};
export const Stage: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const l = useLook(), f = useCurrentFrame();
  return <div style={{ position: 'absolute', inset: 0, background: l.bg, overflow: 'hidden' }}>
    <div style={{ position: 'absolute', left: '50%', top: 640, width: 1200, height: 1200, margin: '-600px 0 0 -600px', borderRadius: '50%', background: `radial-gradient(circle,${l.glow},transparent 62%)`, transform: `translate(${Math.sin(f / 40) * 40}px,${Math.cos(f / 50) * 30}px)` }} />
    <div style={{ position: 'absolute', inset: 0, opacity: .5, backgroundImage: `radial-gradient(${l.line} 2.4px,transparent 3px)`, backgroundSize: '60px 60px', backgroundPosition: `0 ${-f * .5}px`, WebkitMaskImage: 'radial-gradient(70% 50% at 50% 36%,#000,transparent)' }} />{children}</div>;
};
