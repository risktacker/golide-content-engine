// A name he says: its real logo or a real photo. Recipes: ShotCraft light-play-moves (spotlight sweep, sheen), beat-cut-moves (paparazzi flash),
// brand-frame-snap, graze-face-tour (the tilted card).
import React from 'react';
import { AbsoluteFill, Img, staticFile } from 'remotion';
import { BOX, Block, Brackets, Dim, EASE, Flash, Foot, H, Look, ShotProps, W, alpha, fit, focus, len, mix, on, ramp, reach, shake, spr, type, useF } from './kit';

const Credit: React.FC<{ b: Block; style?: React.CSSProperties }> = ({ b, style }) => b.credit ? <div style={{ position: 'absolute', right: 16, bottom: 16, background: 'rgba(0,0,0,.68)', color: '#fff', ...type(24, 600), borderRadius: 9, padding: '6px 12px', maxWidth: 'calc(100% - 52px)', whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis', ...style }}>{b.credit}</div> : null;
/** The logo on its own tile, or the photo in a frame: always the real one. */
const Tile: React.FC<{ b: Block; size: number; L: Look; sheen?: number }> = ({ b, size, L, sheen = -1 }) => <div style={{ position: 'relative', width: size, height: b.mark ? size : size * 1.08, borderRadius: b.mark ? size * .225 : 34, overflow: 'hidden', background: b.mark ? b.ink : '#fff',
  boxShadow: `inset 0 4px 0 rgba(255,255,255,.35), inset 0 0 0 3px rgba(255,255,255,.16), 0 50px 100px rgba(0,0,0,.55)`, border: b.mark ? undefined : '14px solid #fff', display: 'grid', placeItems: 'center', boxSizing: 'border-box' }}>
  {b.mark ? <svg viewBox="0 0 24 24" width="58%" height="58%"><path d={b.mark} fill="#fff" /></svg> : <Img src={staticFile(b.src!)} style={{ width: '100%', height: '100%', objectFit: b.own ? 'contain' : 'cover', objectPosition: '50% 28%' }} />}
  {b.mark && <div style={{ position: 'absolute', inset: 0, background: 'linear-gradient(160deg,rgba(255,255,255,.22),transparent 46%)' }} />}
  {sheen >= 0 && sheen <= 1 && <div style={{ position: 'absolute', top: '-30%', bottom: '-30%', left: `${mix(-70, 130, sheen)}%`, width: '38%', transform: 'rotate(18deg)', background: 'linear-gradient(90deg,transparent,rgba(255,255,255,.6),transparent)' }} />}<Credit b={b} /></div>;
/** A customer's own picture keeps its own shape: a wide screenshot is a wide frame, never a square with empty bands. */
const Thing: React.FC<{ b: Block; size: number; L: Look; sheen?: number }> = (p) => { if (!p.b.own) return <Tile {...p} />;
  const r = p.b.ratio || 1, h0 = p.size * 1.08, w = Math.min(960, h0 * r, p.size * 1.75), h = w / r;
  return <div style={{ width: p.size, height: h0, display: 'flex', alignItems: 'center', justifyContent: 'center' }}><div style={{ position: 'relative', flex: 'none', width: w, height: h, borderRadius: 26, overflow: 'hidden', background: '#fff', border: '8px solid #fff', boxSizing: 'border-box', boxShadow: '0 40px 90px rgba(0,0,0,.5)' }}><Img src={staticFile(p.b.src!)} style={{ width: '100%', height: '100%', objectFit: 'contain' }} /></div></div>; };
const Name: React.FC<{ b: Block; f: number; at: number; top: number; colour: string; max?: number }> = ({ b, f, at, top, colour, max = 130 }) => { const t = b.items[0].text; return <div style={{ position: 'absolute', left: BOX.x, width: BOX.w, top, textAlign: 'center', ...type(fit(t, BOX.w, max, 850), 850), color: colour, whiteSpace: 'nowrap' }}>{t.split(' ').map((w, i) => <span key={i} style={{ display: 'inline-block', marginRight: '.24em', transform: `translateY(${(1 - ramp(f, at + i * 3, 13)) * 60}px)`, opacity: ramp(f, at + i * 3, 7, EASE.out) }}>{w}</span>)}</div>; };

/** A dark stage; the lamp swings over, finds it, and it lights up on the word. */
export const Spotlight: React.FC<ShotProps> = ({ b, s, L }) => {
  const f = useF(), at = Math.max(9, on(b.items[0].at, s) + 3), p = ramp(f, 0, at, EASE.smooth), ang = mix(-38, 0, p) + 1.2 * Math.sin(f / 16), lit = ramp(f, at - 3, 6, EASE.out), size = 520, y = 330, push = 1 + .035 * f / len(s), r = (ang * Math.PI) / 180, x = W / 2 + Math.tan(r) * 900;
  return <AbsoluteFill style={{ background: `radial-gradient(ellipse 80% 50% at 50% 34%,${L.deep2},${L.deep} 72%)` }}><div style={{ position: 'absolute', inset: 0, transform: `scale(${push})`, transformOrigin: '50% 32%' }}>
    <div style={{ position: 'absolute', left: W / 2 - 520, top: -260, width: 1040, height: 1500, transformOrigin: '50% 0', transform: `rotate(${-ang}deg)`, clipPath: 'polygon(47% 0,53% 0,92% 100%,8% 100%)', background: `linear-gradient(180deg,${alpha('#ffffff', .5)},${alpha(L.accent, .14)} 70%,transparent)`, filter: 'blur(10px)' }} />
    <div style={{ position: 'absolute', left: x - 430, top: 905, width: 860, height: 190, borderRadius: '50%', background: `radial-gradient(closest-side,${alpha(L.accent, .55)},transparent)` }} />
    <div style={{ position: 'absolute', left: W / 2 - size / 2, top: y, filter: `brightness(${mix(.12, 1, lit)}) saturate(${lit})`, transform: `translateY(${(1 - lit) * 18}px)` }}><Thing b={b} size={size} L={L} sheen={ramp(f, at + 6, 18, EASE.smooth)} /></div></div>
    <Name b={b} f={f} at={at} top={b.mark ? 970 : 1000} colour="#fff" /></AbsoluteFill>;
};
/** The photographers' three flashes: whole, closer, there. For photos. */
export const FlashPhoto: React.FC<ShotProps> = ({ b, s, L }) => {
  const f = useF(), F = [2, 13, 24], seg = Math.max(0, F.filter((k) => f >= k).length - 1), z = [1, 1.32, 1.08][seg] * (1 + .03 * (1 - ramp(f, F[seg], 6, EASE.out))) + (seg === 2 ? .05 * ramp(f, 24, 80, EASE.linear) : 0), y = [28, 18, 28][seg], h = b.own ? Math.min(760, 872 / (b.ratio || 1) + 28) : 760;
  return <AbsoluteFill style={{ background: L.deep }}><Img src={staticFile(b.src!)} style={{ position: 'absolute', width: W, height: H, objectFit: 'cover', filter: 'blur(38px) brightness(.45)', transform: 'scale(1.15)' }} />
    <div style={{ position: 'absolute', left: 90, top: 236 + (760 - h) / 2, width: 900, height: h, background: '#fff', borderRadius: 26, overflow: 'hidden', border: '14px solid #fff', boxShadow: '0 50px 110px rgba(0,0,0,.6)', transform: `rotate(${[-2.5, 1.5, -1][seg]}deg)`, boxSizing: 'border-box' }}><Img src={staticFile(b.src!)} style={{ width: '100%', height: '100%', objectFit: b.own ? 'contain' : 'cover', objectPosition: `50% ${y}%`, transform: `scale(${b.own ? 1 : z})`, filter: `brightness(${1 + .35 * (1 - ramp(f, F[seg], 7, EASE.out))})` }} /><Credit b={b} /></div>
    <Brackets x={60} y={206 + (760 - h) / 2} w={960} h={h + 60} colour={L.accent} o={ramp(f, 24, 5, EASE.out)} width={8} /><Name b={b} f={f} at={14} top={1056} colour="#fff" max={120} />{F.map((k) => <Flash key={k} f={f} at={k} k={.95} dur={5} />)}</AbsoluteFill>;
};
/** The card swings in over him on a tilt and stands beside his words; he stays in the picture. */
export const Tilt: React.FC<ShotProps> = ({ b, s, plan, L }) => {
  const f = useF(), a = focus(plan), at = on(b.items[0].at, s), p = spr(f, Math.max(0, at - 3), 15, 150), low = a.y < 760, size = low ? 380 : 400, top = low ? 690 : 236, fy = low ? 420 : Math.max(a.y, 1010), dir = a.x > W / 2 ? -1 : 1, sway = 4 * Math.sin(f / 19);
  return <AbsoluteFill><Foot s={s} zoom={reach(a, fy) + .04 * f / len(s)} cx={a.x} cy={a.y} ty={fy} /><div style={{ position: 'absolute', inset: 0, opacity: p, background: low ? `linear-gradient(180deg,transparent 30%,${alpha(L.deep, .9)} 58%)` : `linear-gradient(180deg,${alpha(L.deep, .9)} 20%,transparent 50%)` }} />
    <div style={{ position: 'absolute', left: W / 2 - size / 2, top, perspective: 1300 }}><div style={{ transform: `translate(${(1 - p) * dir * 900}px,${(1 - p) * 120}px) rotateY(${(1 - p) * dir * -70 + sway + dir * 8}deg) rotateX(${6 - sway * .4}deg) rotate(${(1 - p) * dir * 12}deg)` }}><Thing b={b} size={size} L={L} sheen={ramp(f, at + 10, 16, EASE.smooth)} /></div></div>
    <Name b={b} f={f} at={at + 4} top={top + size + (b.mark ? 22 : 50)} colour="#fff" max={86} /></AbsoluteFill>;
};
/** A frame snaps shut round it in three hits, the ground takes its colour. */
export const Snap: React.FC<ShotProps> = ({ b, s, L }) => {
  const f = useF(), at = Math.max(8, on(b.items[0].at, s) + 2), hits = [at - 8, at - 4, at], k = hits.filter((h) => f >= h).length, pad = [330, 210, 110, 44][k] - 8 * (k ? 1 - ramp(f, hits[k - 1], 4) : 0), size = 500, y = 330, c = f >= at, [x, q] = shake(f, at, 16), wave = ramp(f, at, 14, EASE.out);
  return <AbsoluteFill style={{ background: L.paper }}><div style={{ position: 'absolute', left: W / 2, top: y + size / 2, width: 3200 * wave, height: 3200 * wave, transform: 'translate(-50%,-50%)', borderRadius: '50%', background: `linear-gradient(170deg,${L.accent} 30%,color-mix(in srgb,${L.accent} 80%,#000))` }} />
    <div style={{ position: 'absolute', inset: 0, transform: `translate(${x}px,${q}px)` }}><div style={{ position: 'absolute', left: W / 2 - size / 2, top: y, transform: `scale(${[.55, .7, .84, mix(1.14, 1, spr(f, at, 12, 260))][k]})` }}><Thing b={b} size={size} L={L} sheen={ramp(f, at + 8, 16, EASE.smooth)} /></div>
      {!b.own && <Brackets x={W / 2 - size / 2 - pad} y={y - pad} w={size + 2 * pad} h={size * (b.mark ? 1 : 1.08) + 2 * pad} colour={c ? '#fff' : L.ink} width={14} arm={110} />}</div>
    <Name b={b} f={f} at={at + 2} top={968} colour={c ? L.onAccent : L.ink} /></AbsoluteFill>;
};
