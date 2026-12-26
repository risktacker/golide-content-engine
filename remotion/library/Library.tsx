// The library edit: goclip/library_edit.py says which finished shot stands on which spoken words; no model ever writes code for a clip.
import React from 'react';
import { AbsoluteFill, Composition, continueRender, delayRender, Easing, Img, Sequence, interpolate, spring, staticFile, useCurrentFrame } from 'remotion';
import { ProCaptions } from './captions';
import { Block, FPS, H, LOOKS, Look, alpha, branded, Plan, ShotProps, W } from './kit';
import * as footage from './footage';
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
const OWN_WORDS = new Set(['paparazzi', 'freeze', 'comic', 'wordmask', 'stack', 'marker', 'outline']);         // the line itself stands in the shot: no captions over it
const LOGO = new Set(['spotlight', 'snap', 'flashphoto', 'versusslam', 'shove', 'bars', 'tiles', 'wordmask', 'nummask']);         // graphics that fill the frame carry his logo (Pro)
const NOTHING: Block = { type: 'none', items: [{ text: '', at: 0 }] }, clamp = { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' } as const;

/** The shot shows this very word already: it is not written twice. */
const repeated = (plan: Plan, words: string[], t: number) => { const bare = (x: string) => x.toLowerCase().replace(/[^a-z0-9 ]/g, ''), scene = plan.scenes.find((k) => t >= k.from - .001 && t < k.to);
  if (OWN_WORDS.has(scene?.shot || '')) return true;
  const shown = scene?.block?.items.filter((i) => i.text && t >= i.at - .2).map((i) => ` ${bare(i.text)} `).join('') || ''; return !!shown && shown.includes(` ${bare(words.join(' '))} `); };
/** Pro's light over the whole picture: his colour from two corners, a little depth at the edges. It breathes, it never covers. */
const Light: React.FC<{ L: Look }> = ({ L }) => { const f = useCurrentFrame(), k = .5 + .5 * Math.sin(f / 38); return <AbsoluteFill style={{ pointerEvents: 'none' }}><AbsoluteFill style={{ mixBlendMode: 'screen', background: `radial-gradient(ellipse 70% 34% at ${4 + 8 * k}% 0%, ${alpha(L.accent, .46)}, transparent 70%), radial-gradient(ellipse 80% 32% at ${98 - 10 * k}% 100%, ${alpha(L.accent, .42)}, transparent 72%)` }} /><AbsoluteFill style={{ background: 'radial-gradient(ellipse 78% 66% at 50% 44%, transparent 62%, rgba(0,0,0,.42) 118%)' }} /></AbsoluteFill>; };

const Captions: React.FC<{ plan: Plan }> = ({ plan }) => {
  const t = useCurrentFrame() / FPS, c = plan.captions.find((k) => t >= k.from - .001 && t < k.to); if (!c) return null;
  if (OWN_WORDS.has(plan.scenes.find((k) => t >= k.from - .001 && t < k.to)?.shot || '')) return null;
  if (repeated(plan, c.words.map((w) => w.text), t)) return null;
  const pop = interpolate(t - c.from, [0, .1], [.84, 1], { ...clamp, easing: Easing.out(Easing.back(2)) }), now = c.words.reduce((a, w, i) => (t >= w.at - .001 ? i : a), 0), clean = plan.captionLook === 'clean', box = plan.captionLook === 'box';
  return <div style={{ position: 'absolute', left: 60, width: W - 120, top: 1252, height: 150, display: 'flex', justifyContent: 'center', alignItems: 'center', gap: c.size * .26, transform: `scale(${pop})`, fontFamily: 'Cap', fontWeight: 800, fontSize: c.size, whiteSpace: 'nowrap', lineHeight: 1 }}>
    {c.words.map((w, i) => <span key={i} style={{ color: i === now && !box ? plan.accent : '#fff', background: i === now && box ? plan.accent : undefined, borderRadius: 18, padding: box ? '10px 16px' : 0, transform: i === now ? 'scale(1.06)' : undefined, WebkitTextStroke: clean ? undefined : `${c.size * .15}px #000`, paintOrder: 'stroke fill', textShadow: clean ? '0 4px 22px rgba(0,0,0,.75), 0 2px 5px rgba(0,0,0,.6)' : '0 6px 14px rgba(0,0,0,.45)' }}>{w.text}</span>)}</div>;
};
const Hook: React.FC<{ plan: Plan }> = ({ plan }) => {
  const f = useCurrentFrame(), inn = spring({ frame: f, fps: FPS, config: { damping: 16, stiffness: 170 } }), out = interpolate(f / FPS, [2.8, 3.2], [1, 0], clamp), size = plan.hook.length > 44 ? 60 : 70, face = plan.hookFace, high = face && face.y - face.h * .75 < 480;
  return <div style={{ position: 'absolute', left: 90, width: W - 180, display: 'flex', justifyContent: 'center', top: plan.scenes[0]?.two ? 1130 : high ? Math.min(1010, face!.y + face!.h * .8) : 240 }}><div style={{ background: '#fff', color: '#121212', borderRadius: 26, padding: '24px 38px', fontWeight: 700, fontSize: size, lineHeight: 1.14, textAlign: 'center', textWrap: 'balance' as any, boxShadow: '0 18px 50px rgba(0,0,0,.28)', opacity: Math.min(inn * 2, out), transform: `translateY(${(1 - inn) * -60}px) scale(${.88 + .12 * inn})` }}>{plan.hook}</div></div>;
};
const Library: React.FC<Plan> = (plan) => { const fr = (t: number) => Math.round(t * FPS), pro = plan.tier === 'pro' || plan.tier === 'studio', L = branded(LOOKS[plan.look] || LOOKS.sky, plan.brand?.colour);
  return <AbsoluteFill style={{ background: '#000', fontFamily: 'Inter, Cap, sans-serif' }}><style>{`@font-face{font-family:Cap;src:url(${staticFile('Cap.ttf')});font-weight:800}`}</style>
    {plan.scenes.map((s, i) => { const Shot = SHOTS[s.shot]; if (!Shot) throw new Error(`no shot called ${s.shot}`); return <Sequence key={i} from={fr(s.from)} durationInFrames={Math.max(1, fr(s.to) - fr(s.from))}><AbsoluteFill style={{ overflow: 'hidden' }}><Shot b={s.block || NOTHING} s={s} plan={s.face === undefined ? plan : { ...plan, face: s.face }} L={L} />{s.two && <footage.Frames L={L} />}{plan.brand?.logo && LOGO.has(s.shot) && <Img src={staticFile(plan.brand.logo)} style={{ position: 'absolute', left: 0, right: 0, margin: '0 auto', bottom: H - 1512, height: 76, maxWidth: 420, objectFit: 'contain' }} />}</AbsoluteFill></Sequence>; })}
    {pro && <Light L={L} />}{pro ? <ProCaptions plan={plan} L={L} hidden={(w, t) => repeated(plan, w, t)} /> : <Captions plan={plan} />}{plan.hook && <Sequence durationInFrames={fr(3.2)}><Hook plan={plan} /></Sequence>}</AbsoluteFill>; };
export const Root: React.FC = () => <Composition id="library" component={Library as any} fps={FPS} width={W} height={H} durationInFrames={30} defaultProps={{ duration: 1, look: 'sky', accent: '#ffd60a', captionLook: '', hook: '', face: null, scenes: [], captions: [] } as any}
  calculateMetadata={({ props }: any) => ({ durationInFrames: Math.max(1, Math.round(props.duration * FPS)) })} />;
