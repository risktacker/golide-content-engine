// GoClip's ready edit (owner 2026-12-23: "we can't be doing 5 edits, this is users"): the motion graphics are made once, here;
// goclip/auto_edit.py says which one shows on which spoken words. No model writes code for a clip, so an edit costs cents.
import React from 'react';
import { AbsoluteFill, Composition, Easing, OffthreadVideo, Sequence, interpolate, spring, staticFile, useCurrentFrame, useVideoConfig } from 'remotion';
import { Block, LOOKS, Look, Scene as SceneOf, Stage, clamp } from './Scenes';

type Scene = { from: number; to: number; view: 'speaker' | 'full'; zoom?: number; push?: number; block?: Block };
type Cap = { from: number; to: number; size: number; words: { text: string; at: number; key?: boolean }[] };
export type Plan = { duration: number; look: string; accent: string; captionLook: string; hook: string; face: { x: number; y: number; h: number } | null; hookFace?: { x: number; y: number; h: number } | null; wide?: number; wideTop?: number;
  scenes: Scene[]; captions: Cap[] };

const W = 1080, H = 1920;
const SAFE = { left: 110, right: 140, top: 236, bottom: 1206 };             // the phone's own buttons and bars, and the captions under it

const Panel: React.FC<{ s: Scene; plan: Plan }> = ({ s, plan }) => {
  const f = useCurrentFrame(), { fps } = useVideoConfig(), n = Math.round((s.to - s.from) * fps);
  // it comes in under a fast push and leaves the same way: no empty stage at either end
  const inn = interpolate(f, [0, 6], [1.14, 1], { ...clamp, easing: Easing.out(Easing.cubic) }), out = interpolate(f, [n - 4, n], [1, 1.06], clamp);
  return <Stage><div style={{ position: 'absolute', left: SAFE.left, top: SAFE.top, width: W - SAFE.left - SAFE.right, height: SAFE.bottom - SAFE.top, display: 'grid', placeItems: 'center', transform: `scale(${inn * out})` }}>
    <SceneOf b={s.block!} from={s.from} w={W - SAFE.left - SAFE.right} h={SAFE.bottom - SAFE.top} wide={plan.wide ? { top: plan.wideTop || 400, end: plan.wide } : null} /></div></Stage>;
};

const Speaker: React.FC<{ s: Scene; plan: Plan }> = ({ s, plan }) => {
  const f = useCurrentFrame(), { fps } = useVideoConfig(), face = plan.face || { x: W / 2, y: plan.wide ? (400 + plan.wide) / 2 : H * .4, h: 300 };
  const start = Math.round(s.from * fps);
  let scale = 1, x = 0, y = 0;
  {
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
  const s = plan.scenes.find((k) => t >= k.from && t < k.to), at = 1262;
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
  return <div style={{ position: 'absolute', left: 90, width: W - 180, display: 'flex', justifyContent: 'center', ...(high ? { bottom: H - 1236 } : { top: 240 }) }}>
    <div style={{ background: '#fff', color: '#121212', borderRadius: 26, padding: '24px 38px', fontWeight: 700, fontSize: size, lineHeight: 1.14, textAlign: 'center', textWrap: 'balance' as any,
      boxShadow: '0 18px 50px rgba(0,0,0,.28)', opacity: Math.min(inn * 2, out), transform: `translateY(${(1 - inn) * -60}px) scale(${.88 + .12 * inn})` }}>{plan.hook}</div></div>;
};

const Auto: React.FC<Plan> = (plan) => {
  const { fps } = useVideoConfig(), fr = (s: number) => Math.round(s * fps);
  const look = LOOKS[plan.look] || LOOKS.night;
  return <Look.Provider value={look}><AbsoluteFill style={{ background: '#000', fontFamily: 'Inter, Cap, sans-serif' }}>
    <style>{`@font-face{font-family:Cap;src:url(${staticFile('Cap.ttf')});font-weight:800}`}</style>
    {plan.scenes.map((s, i) => <Sequence key={i} from={fr(s.from)} durationInFrames={Math.max(1, fr(s.to) - fr(s.from))}>
      {s.block ? <Panel s={s} plan={plan} /> : <Speaker s={s} plan={plan} />}</Sequence>)}
    <Captions plan={plan} />
    {plan.hook && <Sequence durationInFrames={fr(3.2)}><HookCard plan={plan} /></Sequence>}
  </AbsoluteFill></Look.Provider>;
};

export const Root: React.FC = () => <Composition id="auto" component={Auto as any} fps={30} width={W} height={H} durationInFrames={30}
  defaultProps={{ duration: 1, look: 'night', accent: '#ffd60a', captionLook: '', hook: '', face: null, scenes: [], captions: [] } as any}
  calculateMetadata={({ props }: any) => ({ durationInFrames: Math.max(1, Math.round(props.duration * 30)) })} />;
