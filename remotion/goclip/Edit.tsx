// GoClip's edit for customers (owner 2026-12-26): the pictures are the shots the model wrote from the repo's recipes (shots.ts, made per clip);
// this file only lays them over the clip, with the speaker between them, the captions and the hook. It draws no graphic of its own.
import React from 'react';
import { AbsoluteFill, Composition, Easing, Img, OffthreadVideo, Sequence, interpolate, spring, staticFile, useCurrentFrame, useVideoConfig } from 'remotion';
import { SHOTS } from './shots';

type Scene = { from: number; to: number; view: 'speaker' | 'shot'; zoom?: number; push?: number; block?: { n: number; split?: boolean } };
type Cap = { from: number; to: number; size: number; words: { text: string; at: number }[]; key?: { text: string; at: number; size: number; object: string } };
type Face = { x: number; y: number; h: number } | null;
export type Plan = { duration: number; accent: string; captionLook: string; hook: string; face: Face; hookFace?: Face; wide?: number; scenes: Scene[]; captions: Cap[] };
const W = 1080, H = 1920, clamp = { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' } as const;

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

// a shot on the upper part and the speaker under it, his face in the middle of what is left
const Under: React.FC<{ s: Scene; plan: Plan }> = ({ s, plan }) => {
  const { fps } = useVideoConfig(), top = Math.max(0, Math.min(H - 1312, (plan.face ? plan.face.y : H * .4) - 620));
  return <div style={{ position: 'absolute', left: 0, top: 608, width: W, height: 1312, overflow: 'hidden' }}>
    <OffthreadVideo muted src={staticFile('clip.mp4')} startFrom={Math.round(s.from * fps)} style={{ position: 'absolute', left: 0, top: -top, width: W, height: H }} /></div>;
};

// The captions: every word lands when it is said; the key word lands under them, bigger, and its object jumps out of it.
const Captions: React.FC<{ plan: Plan }> = ({ plan }) => {
  const f = useCurrentFrame(), { fps } = useVideoConfig(), t = f / fps;
  const c = plan.captions.find((k) => t >= k.from && t < k.to); if (!c) return null;
  const split = plan.scenes.some((s) => s.block?.split && t >= s.from && t < s.to), clean = plan.captionLook === 'clean', box = plan.captionLook === 'box', k = c.key;
  const hit = (at: number, stiffness = 420, damping = 17) => t < at - .001 ? 0 : spring({ frame: f - Math.round(at * fps) + 1, fps, config: { damping, stiffness, mass: .7 } });
  const ink = (size: number) => ({ fontSize: size, lineHeight: 1, WebkitTextStroke: clean ? undefined : `${size * .15}px #000`, paintOrder: 'stroke fill' as const,
    textShadow: clean ? '0 4px 22px rgba(0,0,0,.75), 0 2px 5px rgba(0,0,0,.6)' : '0 7px 16px rgba(0,0,0,.5)' });
  const p = k ? hit(k.at, 380, 14) : 0, o = k?.object ? hit(k.at, 260, 11) : 0, since = k ? t - k.at : 0, side = (plan.face ? plan.face.x : W) > W / 2 ? -1 : 1;     // the object stands on the side his face leaves free, never on his mouth
  return <div style={{ position: 'absolute', left: 60, width: W - 120, top: split ? 548 : 1250, transform: split ? 'scale(.78)' : undefined, transformOrigin: '50% 0', fontFamily: 'Cap', fontWeight: 800, whiteSpace: 'nowrap',
    display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 14 }}>
    {c.words.length > 0 && <div style={{ display: 'flex', gap: c.size * .26, minHeight: k ? 0 : 130, alignItems: 'center' }}>
      {c.words.map((w, i) => { const q = hit(w.at), now = !k && t >= w.at && (i === c.words.length - 1 || t < c.words[i + 1].at);
        return <span key={i} style={{ ...ink(c.size), color: now ? plan.accent : '#fff', opacity: Math.min(1, q * 3), transform: `translateY(${(1 - q) * 34}px) scale(${.8 + .2 * q})` }}>{w.text}</span>; })}</div>}
    {k && <div style={{ position: 'relative' }}>
      <span style={{ ...ink(k.size), display: 'inline-block', color: box ? '#111' : plan.accent, ...(box ? { background: plan.accent, WebkitTextStroke: '0', textShadow: 'none', borderRadius: 22, padding: '10px 26px' } : {}),
        opacity: Math.min(1, p * 3), transform: `scale(${1.7 - .7 * p}) rotate(${(1 - p) * -5}deg)` }}>{k.text}</span></div>}
    {k?.object && !split && o > 0 && <Img src={staticFile(k.object)} style={{ position: 'absolute', top: c.words.length ? -66 : -168, left: `calc(50% + ${side * 385}px)`, width: 176, height: 176, objectFit: 'contain',
      borderRadius: /\.jpe?g$/.test(k.object) ? 34 : 0, filter: 'drop-shadow(0 16px 18px rgba(0,0,0,.45))',
      transform: `translate(-50%, ${(1 - o) * 190 + Math.sin(since * 4) * 5 * Math.min(1, since)}px) rotate(${side * (9 - 3 * o + Math.sin(since * 3) * 3)}deg) scale(${.25 + .75 * o})` }} />}
  </div>;
};

const HookCard: React.FC<{ plan: Plan }> = ({ plan }) => {
  const f = useCurrentFrame(), { fps } = useVideoConfig(), inn = spring({ frame: f, fps, config: { damping: 16, stiffness: 170 } });
  const out = interpolate(f / fps, [2.8, 3.2], [1, 0], clamp), size = plan.hook.length > 44 ? 60 : 70;
  const face = plan.hookFace, high = face && face.y - face.h * .75 < 480;     // a face that sits high: the hook goes under the chin
  return <div style={{ position: 'absolute', left: 90, width: W - 180, display: 'flex', justifyContent: 'center', ...(high ? { top: Math.min(945, face!.y + face!.h * .8) } : { top: 240 }) }}>
    <div style={{ background: '#fff', color: '#121212', borderRadius: 26, padding: '24px 38px', fontWeight: 700, fontSize: size, lineHeight: 1.14, textAlign: 'center', textWrap: 'balance' as any,
      boxShadow: '0 18px 50px rgba(0,0,0,.28)', opacity: Math.min(inn * 2, out), transform: `translateY(${(1 - inn) * -60}px) scale(${.88 + .12 * inn})` }}>{plan.hook}</div></div>;
};

const Edit: React.FC<Plan> = (plan) => {
  const { fps } = useVideoConfig(), fr = (s: number) => Math.round(s * fps);
  return <AbsoluteFill style={{ background: '#000', fontFamily: 'Inter, sans-serif' }}>
    <style>{`@font-face{font-family:Cap;src:url(${staticFile('Cap.ttf')});font-weight:800}`}</style>
    {plan.scenes.map((s, i) => { const Shot = s.block ? SHOTS[s.block.n] : null;
      return <Sequence key={i} from={fr(s.from)} durationInFrames={Math.max(1, fr(s.to) - fr(s.from))}>{Shot ? <>{s.block!.split && <Under s={s} plan={plan} />}<Shot /></> : <Speaker s={s} plan={plan} />}</Sequence>; })}
    <Captions plan={plan} />
    {plan.hook && <Sequence durationInFrames={fr(3.2)}><HookCard plan={plan} /></Sequence>}
  </AbsoluteFill>;
};

// Where every text of a shot stands, told to the machine that films it: it checks what is cut, covered, too small or never said.
const Measure: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const f = useCurrentFrame(), { durationInFrames: n } = useVideoConfig(), box = React.useRef<HTMLDivElement>(null);
  React.useLayoutEffect(() => {
    if (!box.current || ![.15, .4, .65, .92].some((k) => Math.round(k * n) === f)) return;
    const root = box.current.getBoundingClientRect(), k = 1080 / root.width, out: object[] = [], walk = document.createTreeWalker(box.current, NodeFilter.SHOW_TEXT);
    for (let t = walk.nextNode(); t; t = walk.nextNode()) {
      const s = (t.textContent || '').trim(), el = t.parentElement; if (!s || !el || /^(STYLE|SCRIPT|TITLE)$/i.test(el.tagName)) continue;
      let o = 1; for (let e: Element | null = el; e && e !== box.current; e = e.parentElement) { const c = getComputedStyle(e); o *= Number(c.opacity); if (c.visibility === 'hidden' || c.display === 'none') o = 0; }
      const r = document.createRange(); r.selectNodeContents(t); const b = r.getBoundingClientRect();
      if (o < .25 || b.width < 2) continue;
      out.push({ s: s.slice(0, 80), x: Math.round((b.left - root.left) * k), y: Math.round((b.top - root.top) * k), r: Math.round((b.right - root.left) * k), b: Math.round((b.bottom - root.top) * k), h: Math.round(b.height * k) });
    }
    console.log('GATE' + JSON.stringify({ f, t: out.slice(0, 60) }) + 'ENDGATE');
  });
  return <div ref={box} style={{ position: 'absolute', inset: 0 }}>{children}</div>;
};
const Probe: React.FC<{ n: number; frames: number }> = ({ n }) => { const Shot = SHOTS[n]; return <Measure>{Shot && <Shot />}</Measure>; };

export const Root: React.FC = () => <>
  <Composition id="edit" component={Edit as any} fps={30} width={W} height={H} durationInFrames={30}
    defaultProps={{ duration: 1, accent: '#ffd60a', captionLook: '', hook: '', face: null, scenes: [], captions: [] } as any}
    calculateMetadata={({ props }: any) => ({ durationInFrames: Math.max(1, Math.round(props.duration * 30)) })} />
  <Composition id="probe" component={Probe as any} fps={30} width={W} height={H} durationInFrames={30} defaultProps={{ n: 0, frames: 30 } as any}
    calculateMetadata={({ props }: any) => ({ durationInFrames: props.frames })} />
</>;
