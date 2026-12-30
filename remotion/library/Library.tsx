// The library edit: goclip/library_edit.py says which finished shot stands on which spoken words; no model ever writes code for a clip.
// Captions are laid over the finished picture afterwards (bake.tsx), so their style and colour can change on their own.
import React from 'react';
import { AbsoluteFill, Composition, continueRender, delayRender, Easing, Img, Sequence, interpolate, spring, staticFile, useCurrentFrame } from 'remotion';
import { Block, EASE, FPS, H, InCard, LOOKS, Look, alpha, branded, Plan, ShotProps, W, ramp } from './kit';
import * as footage from './footage';
import { PIC, Talker, glow } from './screen';
import * as number from './number';
import * as name from './name';
import * as versus from './versus';
import * as moments from './moments';

const wait = delayRender('the serif of the captions'), lit = new FontFace('Lit', `url(${staticFile('Serif.woff2')})`, { style: 'italic' });      // measured before it is drawn, so it must be there
lit.load().then((f) => { document.fonts.add(f); }).finally(() => continueRender(wait));

export const SHOTS: Record<string, React.FC<ShotProps>> = {
  plain: footage.Plain, crash: footage.Crash, whip: footage.Whip, paparazzi: footage.Paparazzi, freeze: footage.FreezeNote, comic: footage.Comic, wordmask: footage.WordMask, halo: footage.Halo,
  slam: number.Slam, nummask: number.NumMask, wheel: number.Wheel, needle: number.Needle, dots: number.Dots, tape: number.Tape,
  spotlight: name.Spotlight, flashphoto: name.FlashPhoto, tilt: name.Tilt, snap: name.Snap,
  versusslam: versus.VersusSlam, versusframe: versus.VersusFrame, slider: versus.Slider, shove: versus.Shove,
  chips: moments.Chips, tiles: moments.Tiles, drum: moments.Drum, climb: moments.Climb, bars: moments.Bars, stack: moments.Stack, marker: moments.Marker, outline: moments.Outline,
  card: moments.Card, lock: moments.Lock, strips: moments.Strips,
};
const LOGO = new Set(['spotlight', 'snap', 'flashphoto', 'versusslam', 'shove', 'bars', 'tiles', 'wordmask', 'nummask']);         // graphics that fill the frame carry his logo (Pro)
const NOTHING: Block = { type: 'none', items: [{ text: '', at: 0 }] }, clamp = { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' } as const;

/** Pro's light over the whole picture: his colour from two corners, a little depth at the edges. It breathes, it never covers. */
const Light: React.FC<{ L: Look }> = ({ L }) => { const f = useCurrentFrame(), k = .5 + .5 * Math.sin(f / 38); return <AbsoluteFill style={{ pointerEvents: 'none' }}><AbsoluteFill style={{ mixBlendMode: 'screen', background: `radial-gradient(ellipse 70% 34% at ${4 + 8 * k}% 0%, ${alpha(L.accent, .46)}, transparent 70%), radial-gradient(ellipse 80% 32% at ${98 - 10 * k}% 100%, ${alpha(L.accent, .42)}, transparent 72%)` }} /><AbsoluteFill style={{ background: 'radial-gradient(ellipse 78% 66% at 50% 44%, transparent 62%, rgba(0,0,0,.42) 118%)' }} /></AbsoluteFill>; };

/** The shared screen: a graphic that would cover him stands in the lower card, and he keeps talking in the one above (owner 30 Dec 2026). */
const Shared: React.FC<{ s: Plan['scenes'][number]; plan: Plan; L: Look; children: React.ReactNode }> = ({ s, plan, L, children }) => {
  const f = useCurrentFrame(), p = s.grow ? ramp(f, 0, 13, EASE.snappy) : 1, [x, y, w, h] = PIC.big, k = w / W, top = y + (PIC.full[1] - y) * (1 - p);
  return <AbsoluteFill style={{ background: `radial-gradient(1000px 760px at 50% 42%, ${L.deep2}, ${L.deep} 80%)` }}>
    <div style={{ position: 'absolute', left: x, top, width: w, height: h, borderRadius: 46, overflow: 'hidden', boxShadow: glow(L.accent, 1) }}>
      <div style={{ position: 'absolute', left: 0, top: h / 2 - 705 * k, width: W, height: H, transformOrigin: '0 0', transform: `scale(${k})` }}><InCard.Provider value={L}>{children}</InCard.Provider></div></div>
    <Talker cam={plan.camera!} t={s.from + f / FPS} start={Math.round(s.from * FPS)} was="full" now="big" p={p} accent={L.accent} />
    {plan.brand?.logo && <Img src={staticFile(plan.brand.logo)} style={{ position: 'absolute', right: 76, top: 508, height: 50, maxWidth: 260, objectFit: 'contain', opacity: p }} />}</AbsoluteFill>;
};

const Hook: React.FC<{ plan: Plan }> = ({ plan }) => {
  const f = useCurrentFrame(), inn = spring({ frame: f, fps: FPS, config: { damping: 16, stiffness: 170 } }), out = interpolate(f / FPS, [2.8, 3.2], [1, 0], clamp), size = plan.hook.length > 44 ? 60 : 70, face = plan.hookFace, high = face && face.y - face.h * .75 < 480;
  return <div style={{ position: 'absolute', left: 90, width: W - 180, display: 'flex', justifyContent: 'center', top: plan.scenes[0]?.two ? 1130 : high ? Math.min(1010, face!.y + face!.h * .8) : 240 }}><div style={{ background: '#fff', color: '#121212', borderRadius: 26, padding: '24px 38px', fontWeight: 700, fontSize: size, lineHeight: 1.14, textAlign: 'center', textWrap: 'balance' as any, boxShadow: '0 18px 50px rgba(0,0,0,.28)', opacity: Math.min(inn * 2, out), transform: `translateY(${(1 - inn) * -60}px) scale(${.88 + .12 * inn})` }}>{plan.hook}</div></div>;
};
const Library: React.FC<Plan> = (plan) => { const fr = (t: number) => Math.round(t * FPS), pro = plan.tier === 'pro' || plan.tier === 'studio', L = branded(LOOKS[plan.look] || LOOKS.sky, plan.brand?.colour);
  return <AbsoluteFill style={{ background: '#000', fontFamily: 'Inter, Cap, sans-serif' }}><style>{`@font-face{font-family:Cap;src:url(${staticFile('Cap.ttf')});font-weight:800}`}</style>
    {plan.scenes.map((s, i) => { const Shot = SHOTS[s.shot]; if (!Shot) throw new Error(`no shot called ${s.shot}`); return <Sequence key={i} from={fr(s.from)} durationInFrames={Math.max(1, fr(s.to) - fr(s.from))}><AbsoluteFill style={{ overflow: 'hidden' }}>{s.stage && plan.camera ? <Shared s={s} plan={plan} L={L}><Shot b={s.block || NOTHING} s={s} plan={{ ...plan, face: null }} L={L} /></Shared> : <Shot b={s.block || NOTHING} s={s} plan={s.face === undefined ? plan : { ...plan, face: s.face }} L={L} />}{s.two && <footage.Frames L={L} />}{plan.brand?.logo && !s.stage && LOGO.has(s.shot) && <Img src={staticFile(plan.brand.logo)} style={{ position: 'absolute', left: 0, right: 0, margin: '0 auto', bottom: H - 1512, height: 76, maxWidth: 420, objectFit: 'contain' }} />}</AbsoluteFill></Sequence>; })}
    {pro && <Light L={L} />}{plan.hook && <Sequence durationInFrames={fr(3.2)}><Hook plan={plan} /></Sequence>}</AbsoluteFill>; };
export const Root: React.FC = () => <Composition id="library" component={Library as any} fps={FPS} width={W} height={H} durationInFrames={30} defaultProps={{ duration: 1, look: 'sky', accent: '#ffd60a', captionLook: '', hook: '', face: null, scenes: [], captions: [] } as any}
  calculateMetadata={({ props }: any) => ({ durationInFrames: Math.max(1, Math.round(props.duration * FPS)) })} />;
