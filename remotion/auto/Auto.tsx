// GoClip's ready edit (owner 2026-12-23: "we can't be doing 5 edits, this is users"): the motion graphics are made once, here;
// goclip/auto_edit.py says which one shows on which spoken words. No model writes code for a clip, so an edit costs cents.
import React from 'react';
import { AbsoluteFill, Composition, Easing, Img, OffthreadVideo, Sequence, interpolate, spring, staticFile, useCurrentFrame, useVideoConfig } from 'remotion';

type Item = { text: string; at: number };                    // at = seconds in the clip, the moment it is said
type Block = { type: 'number' | 'list' | 'versus' | 'change' | 'phrase' | 'picture' | 'trend'; items?: Item[]; label?: string; value?: number;
  prefix?: string; suffix?: string; decimals?: number; group?: boolean; src?: string; credit?: string; mark?: string; ink?: string; up?: boolean; key?: number };
type Scene = { from: number; to: number; view: 'speaker' | 'split' | 'full' | 'under'; zoom?: number; push?: number; block?: Block };
type Cap = { from: number; to: number; size: number; words: { text: string; at: number; key?: boolean }[] };
export type Plan = { duration: number; look: string; accent: string; captionLook: string; hook: string; face: { x: number; y: number; h: number } | null; hookFace?: { x: number; y: number; h: number } | null; wide?: number;
  scenes: Scene[]; captions: Cap[] };

const W = 1080, H = 1920, SEAM = 1010;
const LIFT = 170;                                            // how far a wide picture moves up to make room for a graphic (plan.wide = where it ends)
const SAFE = { left: 100, right: 130, top: 220 };             // the phone's own buttons and bars
const LOOKS: Record<string, { bg: string; ink: string; soft: string; card: string; line: string; accent: string }> = {
  sky:   { bg: 'linear-gradient(170deg,#dff0ff 0%,#b9dcff 100%)', ink: '#0b1b33', soft: '#49617f', card: '#ffffff', line: 'rgba(11,27,51,.10)', accent: '#1267e8' },
  paper: { bg: 'linear-gradient(170deg,#f8f1e3 0%,#eaddc4 100%)', ink: '#1d1710', soft: '#6f6250', card: '#fffdf8', line: 'rgba(29,23,16,.12)', accent: '#d1381f' },
  night: { bg: 'linear-gradient(170deg,#191c25 0%,#0c0e13 100%)', ink: '#f7f7f8', soft: '#a7adba', card: '#242833', line: 'rgba(255,255,255,.12)', accent: '#ffc83d' },
};
const Look = React.createContext(LOOKS.sky);
const useLook = () => React.useContext(Look);
const clamp = { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' } as const;
/** 0 -> 1 with a small overshoot, starting the moment `at` (clip seconds) is said. */
const useLand = (at: number, start: number, stiffness = 190) => {
  const f = useCurrentFrame(), { fps } = useVideoConfig();
  return spring({ frame: f - Math.round((at - start) * fps), fps, config: { damping: 17, stiffness, mass: .8 } });
};
const fit = (text: string, width: number, max: number, min = 44, ratio = .60) => Math.max(min, Math.min(max, width / Math.max(1, text.length * ratio)));

const Label: React.FC<{ children: React.ReactNode; size?: number }> = ({ children, size = 50 }) => {
  const l = useLook();
  return <div style={{ fontSize: size, fontWeight: 600, color: l.soft, lineHeight: 1.15, textAlign: 'center', textTransform: 'capitalize', textWrap: 'balance' as any }}>{children}</div>;
};

const Num: React.FC<{ b: Block; start: number; w: number; h: number }> = ({ b, start, w, h }) => {
  const l = useLook(), f = useCurrentFrame(), { fps } = useVideoConfig(), at = b.items![0].at;
  const t = interpolate(f, [(at - start) * fps - 12, (at - start) * fps + 10], [0, 1], { ...clamp, easing: Easing.out(Easing.cubic) });
  const pop = useLand(at, start), v = b.value! * t;
  const say = (n: number) => { const s = n.toFixed(b.decimals || 0); return b.group ? s.replace(/\B(?=(\d{3})+(?!\d))/g, ',') : s; };
  const full = `${b.prefix || ''}${say(b.value!)}${b.suffix || ''}`;
  const percent = (b.suffix || '').startsWith('%') && b.value! > 0 && b.value! <= 100, ring = Math.min(w * .72, h * .74), r = ring / 2 - 34;
  const text = <div style={{ fontSize: fit(full, percent ? ring * .56 : w, 330, 110, .62), fontWeight: 800, color: percent ? l.ink : l.accent, letterSpacing: '-.04em', lineHeight: 1,
    fontVariantNumeric: 'tabular-nums', transform: `scale(${.82 + .18 * pop})` }}>{b.prefix}{say(v)}{b.suffix}</div>;
  return <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 34 }}>
    {percent ? <div style={{ position: 'relative', width: ring, height: ring, display: 'grid', placeItems: 'center' }}>
      <svg width={ring} height={ring} style={{ position: 'absolute', transform: 'rotate(-90deg)' }}>
        <circle cx={ring / 2} cy={ring / 2} r={r} fill="none" stroke={l.line} strokeWidth={52} />
        <circle cx={ring / 2} cy={ring / 2} r={r} fill="none" stroke={l.accent} strokeWidth={52} strokeLinecap="round" strokeDasharray={2 * Math.PI * r}
          strokeDashoffset={2 * Math.PI * r * (1 - t * b.value! / 100)} /></svg>{text}</div> : text}
    {b.label && <Label size={58}>{b.label}</Label>}
  </div>;
};

const Row: React.FC<{ it: Item; i: number; start: number; size: number; pad: number }> = ({ it, i, start, size, pad }) => {
  const l = useLook(), p = useLand(it.at, start);
  return <div style={{ display: 'flex', alignItems: 'center', gap: 28, background: l.card, borderRadius: 30, padding: `${pad}px 34px`, boxShadow: '0 14px 34px rgba(0,0,0,.13)',
    opacity: Math.min(1, p * 2), transform: `translateX(${(1 - p) * 260}px)` }}>
    <div style={{ width: size * 1.35, height: size * 1.35, flex: 'none', borderRadius: 99, background: l.accent, color: l.card, display: 'grid', placeItems: 'center', fontWeight: 800, fontSize: size * .8 }}>{i + 1}</div>
    <div style={{ fontSize: size, fontWeight: 700, color: l.ink, lineHeight: 1.12 }}>{it.text}</div></div>;
};
const List: React.FC<{ b: Block; start: number; w: number; h: number }> = ({ b, start, w, h }) => {
  const n = b.items!.length, long = Math.max(...b.items!.map((i) => i.text.length));
  const size = Math.min(fit('x'.repeat(long), w - 230, 74, 46, .58), (h - (b.label ? 100 : 0)) / n / 2.5);
  return <div style={{ width: w, display: 'flex', flexDirection: 'column', gap: 24 }}>
    {b.label && <Label size={54}>{b.label}</Label>}
    {b.items!.map((it, i) => <Row key={i} it={it} i={i} start={start} size={size} pad={Math.min(38, size * .52)} />)}</div>;
};

const Side: React.FC<{ it: Item; start: number; from: number; strong?: boolean; dim?: boolean; w: number; h: number }> = ({ it, start, from, strong, dim, w, h }) => {
  const l = useLook(), p = useLand(it.at, start);
  return <div style={{ width: w, height: h, borderRadius: 38, background: strong ? l.accent : l.card, display: 'grid', placeItems: 'center', padding: 30, boxShadow: '0 18px 44px rgba(0,0,0,.16)',
    transform: `translateX(${(1 - p) * from}px)`, opacity: Math.min(1, p * 2) }}>
    <div style={{ fontSize: fit([...it.text.split(' ')].sort((a, b) => b.length - a.length)[0], w - 60, 86, 40, .62), fontWeight: 800, textAlign: 'center', lineHeight: 1.06, color: strong ? l.card : dim ? l.soft : l.ink }}>{it.text}</div></div>;
};
const Versus: React.FC<{ b: Block; start: number; w: number; h: number }> = ({ b, start, w, h }) => {
  const l = useLook(), [a, z] = b.items!, p = useLand(z.at, start), cw = (w - 26) / 2, ch = Math.min(h * .82, 560);
  return <div style={{ position: 'relative', display: 'flex', gap: 26 }}>
    <Side it={a} start={start} from={-500} w={cw} h={ch} /><Side it={z} start={start} from={500} strong w={cw} h={ch} />
    <div style={{ position: 'absolute', left: '50%', bottom: -40, width: 132, height: 132, marginLeft: -66, borderRadius: 99, background: l.ink, color: l.card, display: 'grid', placeItems: 'center',
      fontSize: 54, fontWeight: 800, transform: `scale(${p}) rotate(${(1 - p) * -90}deg)` }}>vs</div></div>;
};
const Change: React.FC<{ b: Block; start: number; w: number; h: number }> = ({ b, start, w, h }) => {
  const l = useLook(), [a, z] = b.items!, p = useLand(z.at, start), ch = (h - 150) / 2;
  return <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 20 }}>
    <Side it={a} start={start} from={-500} dim w={w * .9} h={Math.min(ch, 300)} />
    <svg width={90} height={110} viewBox="0 0 90 110" style={{ transform: `scaleY(${p})`, transformOrigin: 'top' }}><path d="M45 4V96M12 64l33 36 33-36" fill="none" stroke={l.accent} strokeWidth={15} strokeLinecap="round" strokeLinejoin="round" /></svg>
    <Side it={z} start={start} from={500} strong w={w * .9} h={Math.min(ch, 300)} /></div>;
};

const PhraseWord: React.FC<{ it: Item; start: number; size: number; key_: boolean }> = ({ it, start, size, key_ }) => {
  const l = useLook(), p = useLand(it.at, start, 260);
  return <span style={{ display: 'inline-block', fontSize: size * (key_ ? 1.22 : 1), color: key_ ? l.accent : l.ink, opacity: Math.min(1, p * 2.4), transform: `translateY(${(1 - p) * 46}px) scale(${.9 + .1 * p})` }}>{it.text}</span>;
};
const Phrase: React.FC<{ b: Block; start: number; w: number; h: number }> = ({ b, start, w, h }) => {
  const all = b.items!.map((i) => i.text), longest = Math.max(...all.map((t) => t.length)), chars = all.join(' ').length;
  const size = Math.min(w / (longest * .78), Math.sqrt(w * h * .72 / (chars * .66 * 1.08)), 190);
  return <div style={{ width: w, display: 'flex', flexWrap: 'wrap', justifyContent: 'center', alignItems: 'baseline', columnGap: size * .26, rowGap: size * .06, fontWeight: 800, letterSpacing: '-.03em', lineHeight: 1.08 }}>
    {b.items!.map((it, i) => <PhraseWord key={i} it={it} start={start} size={size} key_={i === b.key} />)}</div>;
};

const Picture: React.FC<{ b: Block; start: number; w: number; h: number }> = ({ b, start, w, h }) => {
  const l = useLook(), f = useCurrentFrame(), p = useLand(b.items![0].at - .12, start), name = b.items![0].text, box = h - 130;
  return <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 26, transform: `translateY(${(1 - p) * 120}px) rotate(${(1 - p) * -5}deg)`, opacity: Math.min(1, p * 2) }}>
    {b.mark ? <div style={{ width: Math.min(box, w * .74), height: Math.min(box, w * .74), borderRadius: 96, background: b.ink, border: `4px solid ${l.line}`, display: 'grid', placeItems: 'center', boxShadow: '0 26px 60px rgba(0,0,0,.24)' }}>
      <svg viewBox="0 0 24 24" width="56%" height="56%" style={{ transform: `scale(${1 + f * .0008})` }}><path d={b.mark} fill="#fff" /></svg></div>
      : <div style={{ position: 'relative', borderRadius: 34, overflow: 'hidden', border: `12px solid ${l.card}`, boxShadow: '0 26px 60px rgba(0,0,0,.24)', background: l.card, maxWidth: w, display: 'flex' }}>
        <Img src={staticFile(b.src!)} style={{ height: box - 24, maxWidth: w - 24, objectFit: 'cover', objectPosition: '50% 25%', transform: `scale(${1 + f * .0007})` }} />
        {b.credit && <div style={{ position: 'absolute', right: 12, bottom: 12, background: 'rgba(0,0,0,.66)', color: '#fff', fontSize: 23, fontWeight: 600, borderRadius: 9, padding: '4px 11px', maxWidth: 'calc(100% - 46px)', whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }}>{b.credit}</div>}</div>}
    <div style={{ fontSize: fit(name, w, 78, 44), fontWeight: 800, color: l.ink, lineHeight: 1 }}>{name}</div></div>;
};

const Trend: React.FC<{ b: Block; start: number; w: number; h: number }> = ({ b, start, w, h }) => {
  const l = useLook(), f = useCurrentFrame(), { fps } = useVideoConfig(), at = b.items![0].at, hh = h - 130;
  const t = interpolate(f, [(at - start) * fps - 8, (at - start) * fps + 22], [0, 1], { ...clamp, easing: Easing.inOut(Easing.cubic) });
  const pts = [[.03, .80], [.22, .70], [.38, .74], [.56, .48], [.72, .44], [.95, .10]].map(([x, y]) => [x * w, (b.up ? y : 1 - y) * hh]);
  const d = pts.map(([x, y], i) => `${i ? 'L' : 'M'}${x} ${y}`).join(' ');
  return <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 26 }}>
    <svg width={w} height={hh} style={{ overflow: 'visible' }}>
      {[.2, .5, .8].map((y) => <line key={y} x1={0} x2={w} y1={y * hh} y2={y * hh} stroke={l.line} strokeWidth={4} />)}
      <path d={d} pathLength={1} fill="none" stroke={l.accent} strokeWidth={26} strokeLinecap="round" strokeLinejoin="round" strokeDasharray={1} strokeDashoffset={1 - t} />
      <circle cx={pts[5][0]} cy={pts[5][1]} r={32 * Math.max(0, t * 5 - 4)} fill={l.card} stroke={l.accent} strokeWidth={16} /></svg>
    <Label size={60}>{b.label}</Label></div>;
};

const KINDS: Record<Block['type'], React.FC<{ b: Block; start: number; w: number; h: number }>> = { number: Num, list: List, versus: Versus, change: Change, phrase: Phrase, picture: Picture, trend: Trend };

const Panel: React.FC<{ s: Scene; plan: Plan }> = ({ s, plan }) => {
  const l = useLook(), f = useCurrentFrame(), Kind = KINDS[s.block!.type], w = W - SAFE.left - SAFE.right, big = s.block!.type === 'phrase';
  // the box on the frame, and inside it where the graphic may stand: under the phone's bar, clear of the captions
  const [y, height, top, bottom] = s.view === 'split' ? [0, SEAM, SAFE.top, SEAM - 96] : s.view === 'under' ? [plan.wide! - LIFT, H, big ? 60 : 112, 1500 - plan.wide! + LIFT] : [0, H, SAFE.top, big ? 1420 : 1200];
  const h = bottom - top;
  const inn = interpolate(f, [0, 8], [0, 1], { ...clamp, easing: Easing.out(Easing.cubic) });
  return <div style={{ position: 'absolute', left: 0, top: y, width: W, height, background: l.bg, overflow: 'hidden', transform: s.view === 'split' ? `translateY(${(inn - 1) * 100}%)` : s.view === 'under' ? `translateY(${(1 - inn) * 60}%)` : undefined }}>
    <div style={{ position: 'absolute', inset: 0, backgroundImage: `radial-gradient(${l.line} 3px,transparent 3.5px)`, backgroundSize: '54px 54px', backgroundPosition: `0 ${f * .35}px` }} />
    <div style={{ position: 'absolute', left: SAFE.left, top, width: w, height: h, display: 'grid', placeItems: 'center' }}><Kind b={s.block!} start={s.from} w={w} h={h} /></div></div>;
};

const Speaker: React.FC<{ s: Scene; plan: Plan }> = ({ s, plan }) => {
  const f = useCurrentFrame(), { fps } = useVideoConfig(), face = plan.face || { x: W / 2, y: plan.wide ? (400 + plan.wide) / 2 : H * .4, h: 300 };
  const start = Math.round(s.from * fps);
  let scale = 1, x = 0, y = 0;
  if (s.view === 'under') y = -LIFT * interpolate(f, [0, 8], [0, 1], { ...clamp, easing: Easing.out(Easing.cubic) });
  else if (s.view === 'split') {                                   // he stays with us: his face in the lower half, whole
    const inn = interpolate(f, [0, 8], [0, 1], { ...clamp, easing: Easing.out(Easing.cubic) });
    y = face.y > SEAM ? 0 : Math.max(SEAM - 640, Math.min(SEAM, 1400 - face.y)) * inn;
  } else {
    scale = (s.zoom || 1) + (s.push || 0) * f / Math.max(1, (s.to - s.from) * fps);
    const pop = interpolate(f, [0, 5], [.965, 1], { ...clamp, easing: Easing.out(Easing.quad) });
    scale = Math.max(1, scale * ((s.zoom || 1) > 1 ? pop : 1));
    x = -(face.x * (scale - 1)); y = -(face.y * (scale - 1));  // the push-in lands on the face, never past the clip's edge
  }
  return <OffthreadVideo muted src={staticFile('clip.mp4')} startFrom={start} style={{ position: 'absolute', left: 0, top: 0, width: W, height: H, transformOrigin: '0 0', transform: `translate(${x}px,${y}px) scale(${scale})` }} />;
};

const Captions: React.FC<{ plan: Plan }> = ({ plan }) => {
  const f = useCurrentFrame(), { fps } = useVideoConfig(), t = f / fps;
  const c = plan.captions.find((k) => t >= k.from && t < k.to); if (!c) return null;
  const s = plan.scenes.find((k) => t >= k.from && t < k.to), at = s?.view === 'split' ? SEAM - 74 : s?.view === 'under' ? plan.wide! - LIFT - 74 : 1262;
  if (s?.block?.type === 'phrase') return null;               // the line itself is on screen
  const pop = interpolate(t - c.from, [0, .1], [.86, 1], { ...clamp, easing: Easing.out(Easing.back(2)) });
  const now = c.words.reduce((a, w, i) => (t >= w.at ? i : a), 0), clean = plan.captionLook === 'clean', box = plan.captionLook === 'box';
  return <div style={{ position: 'absolute', left: 60, width: W - 120, top: at, height: 148, display: 'flex', justifyContent: 'center', alignItems: 'center', gap: c.size * .26,
    transform: `scale(${pop})`, fontFamily: 'Cap', fontWeight: 800, fontSize: c.size, whiteSpace: 'nowrap', lineHeight: 1 }}>
    {c.words.map((w, i) => <span key={i} style={{ color: i === now && !box ? plan.accent : '#fff', background: i === now && box ? plan.accent : undefined, borderRadius: 18, padding: box ? '10px 16px' : 0,
      WebkitTextStroke: clean ? undefined : `${c.size * .15}px #000`, paintOrder: 'stroke fill', textShadow: clean ? '0 4px 22px rgba(0,0,0,.75), 0 2px 5px rgba(0,0,0,.6)' : '0 6px 14px rgba(0,0,0,.45)' }}>{w.text}</span>)}</div>;
};

const HookCard: React.FC<{ plan: Plan }> = ({ plan }) => {
  const f = useCurrentFrame(), { fps } = useVideoConfig(), inn = spring({ frame: f, fps, config: { damping: 16, stiffness: 170 } });
  const out = interpolate(f / fps, [2.8, 3.2], [1, 0], clamp), size = plan.hook.length > 44 ? 60 : 70;
  const face = plan.hookFace, high = face && face.y - face.h * .75 < 480;     // a face that sits high: the hook goes under the chin
  return <div style={{ position: 'absolute', left: 90, width: W - 180, display: 'flex', justifyContent: 'center', ...(high ? { top: Math.min(1010, face!.y + face!.h * .8) } : { top: 240 }) }}>
    <div style={{ background: '#fff', color: '#121212', borderRadius: 26, padding: '24px 38px', fontWeight: 700, fontSize: size, lineHeight: 1.14, textAlign: 'center', textWrap: 'balance' as any,
      boxShadow: '0 18px 50px rgba(0,0,0,.28)', opacity: Math.min(inn * 2, out), transform: `translateY(${(1 - inn) * -60}px) scale(${.88 + .12 * inn})` }}>{plan.hook}</div></div>;
};

const Auto: React.FC<Plan> = (plan) => {
  const { fps } = useVideoConfig(), fr = (s: number) => Math.round(s * fps);
  const look = LOOKS[plan.look] || LOOKS.sky;
  return <Look.Provider value={look}><AbsoluteFill style={{ background: '#000', fontFamily: 'Inter, Cap, sans-serif' }}>
    <style>{`@font-face{font-family:Cap;src:url(${staticFile('Cap.ttf')});font-weight:800}`}</style>
    {plan.scenes.map((s, i) => <Sequence key={i} from={fr(s.from)} durationInFrames={Math.max(1, fr(s.to) - fr(s.from))}>
      {s.view !== 'full' && <Speaker s={s} plan={plan} />}
      {s.block && <Panel s={s} plan={plan} />}</Sequence>)}
    <Captions plan={plan} />
    {plan.hook && <Sequence durationInFrames={fr(3.2)}><HookCard plan={plan} /></Sequence>}
  </AbsoluteFill></Look.Provider>;
};

export const Root: React.FC = () => <Composition id="auto" component={Auto as any} fps={30} width={W} height={H} durationInFrames={30}
  defaultProps={{ duration: 1, look: 'sky', accent: '#ffd60a', captionLook: '', hook: '', face: null, scenes: [], captions: [] } as any}
  calculateMetadata={({ props }: any) => ({ durationInFrames: Math.max(1, Math.round(props.duration * 30)) })} />;
