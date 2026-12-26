// A figure he says. Recipes: ShotCraft slam-entrance-moves (score slam), text-as-mask, shot-transitions (wheel counter), gauge-readout-moves
// (needle sweep, tape scroll), chart-live-moves (unit dots).
import React from 'react';
import { AbsoluteFill } from 'remotion';
import { BOX, Burst, Dim, EASE, Flash, Foot, H, Rise, ShotProps, W, alpha, fit, focus, mix, on, ramp, reach, rnd, say, shake, spr, type, useF } from './kit';
import { Mask } from './footage';

const MID = 640;
/** The figure hangs in front of the lens and is thrown at the frame on the word. */
export const Slam: React.FC<ShotProps> = ({ b, s, plan, L }) => {
  const f = useF(), a = focus(plan), hit = Math.max(9, on(b.items[0].at, s) + 2), text = say(b), size = fit(text, BOX.w + 40, 430, 900), drop = ramp(f, hit - 7, 7, EASE.exit), z = f < hit ? mix(2.7, .95, drop) : mix(.95, 1, spr(f, hit, 12, 260)), [x, y] = shake(f, hit, 26);
  return <AbsoluteFill><div style={{ position: 'absolute', inset: 0, transform: `translate(${x}px,${y}px) scale(1.02)` }}>
    <Foot s={s} zoom={1.06 + .06 * ramp(f, hit, 5, EASE.out)} cx={a.x} cy={a.y} filter={`saturate(${mix(1, .5, ramp(f, 0, 8, EASE.out))})`} /><Dim L={L} k={ramp(f, 0, hit, EASE.out)} />
    <Burst f={f} hit={hit} x={W / 2} y={MID} L={L} />
    <div style={{ position: 'absolute', left: 0, width: W, top: MID - size / 2, textAlign: 'center', opacity: ramp(f, hit - 7, 4, EASE.linear), transform: `scale(${z}) rotate(${mix(6, 0, drop)}deg)`, filter: f < hit ? `blur(${(1 - drop) * 12}px)` : undefined, ...type(size, 900), lineHeight: 1, color: L.accent, fontVariantNumeric: 'tabular-nums', textShadow: `0 10px 0 ${alpha(L.deep, .9)}, 0 34px 70px rgba(0,0,0,.55)` }}>{text}</div></div>
    {b.label && <div style={{ position: 'absolute', left: BOX.x, top: MID + size / 2 + 40 }}><Rise text={b.label} f={f} at={hit + 7} size={82} colour="#fff" /></div>}<Flash f={f} at={hit} k={.5} dur={3} /></AbsoluteFill>;
};
/** He is seen through the figure itself. */
export const NumMask: React.FC<ShotProps> = ({ b, s, plan, L }) => <Mask text={say(b)} bottom={b.label} s={s} plan={plan} L={L} />;
const Digit: React.FC<{ d: number; f: number; at: number; i: number; size: number }> = ({ d, f, at, i, size }) => {
  const turns = 10 + d, D = 20 + i * 4, p = (g: number) => turns * ramp(g, at - 14, D, EASE.out), v = Math.abs(p(f) - p(f - 1)), id = 'w' + React.useId().replace(/[^a-zA-Z0-9]/g, '');
  return <span style={{ display: 'inline-block', width: '.63em', height: '1em', overflow: 'hidden', position: 'relative', verticalAlign: 'top', maskImage: 'linear-gradient(180deg,transparent,#000 14%,#000 86%,transparent)', WebkitMaskImage: 'linear-gradient(180deg,transparent,#000 14%,#000 86%,transparent)' }}>
    {v > .06 && <svg width={0} height={0} style={{ position: 'absolute' }}><filter id={id}><feGaussianBlur stdDeviation={`0 ${Math.min(16, v * size * .16)}`} /></filter></svg>}
    <span style={{ position: 'absolute', left: 0, right: 0, top: 0, transform: `translateY(${-p(f)}em)`, filter: v > .06 ? `url(#${id})` : undefined }}>{Array.from({ length: turns + 1 }, (_, k) => <span key={k} style={{ display: 'block', height: '1em', lineHeight: 1, textAlign: 'center' }}>{k % 10}</span>)}</span></span>;
};
/** A counter's wheels spin and brake on the figure, on a plate over him. */
export const Wheel: React.FC<ShotProps> = ({ b, s, plan, L }) => {
  const f = useF(), a = focus(plan), at = Math.max(12, on(b.items[0].at, s) + 8), text = say(b), size = Math.min(330, fit(text, BOX.w - 90, 330, 850) * .96), inn = spr(f, 0, 17, 190), low = a.y < 830, fy = low ? 500 : a.y, top = low ? 1190 - size - (b.label ? 190 : 90) : 240;
  let k = 0;
  return <AbsoluteFill><Foot s={s} zoom={reach(a, fy)} cx={a.x} cy={a.y} ty={fy} />
    <div style={{ position: 'absolute', inset: 0, background: low ? `linear-gradient(180deg,transparent 34%,${alpha(L.deep, .7)} 66%)` : `linear-gradient(180deg,${alpha(L.deep, .75)},transparent 46%)`, opacity: inn }} />
    <div style={{ position: 'absolute', left: BOX.x, width: BOX.w, top, borderRadius: 44, background: `linear-gradient(170deg,${L.deep2},${L.deep})`, boxShadow: `inset 0 3px 0 rgba(255,255,255,.22), inset 0 0 0 3px rgba(255,255,255,.10), 0 40px 90px rgba(0,0,0,.5)`, padding: '34px 30px 36px', transform: `translateY(${(1 - inn) * (low ? 900 : -900)}px) rotate(${(1 - inn) * -4}deg)`, textAlign: 'center' }}>
      <div style={{ ...type(size, 850), lineHeight: 1, letterSpacing: '-.03em', color: '#fff', whiteSpace: 'nowrap', fontVariantNumeric: 'tabular-nums' }}>{[...text].map((c, i) => /\d/.test(c) ? <Digit key={i} d={Number(c)} f={f} at={at} i={k++} size={size} /> : <span key={i} style={{ color: L.accent }}>{c}</span>)}</div>
      {b.label && <div style={{ marginTop: 18 }}><Rise text={b.label} f={f} at={at + 4} size={62} colour={L.paper2} width={BOX.w - 60} /></div>}</div></AbsoluteFill>;
};
/** Percent: a needle swings up its dial, passes and settles. */
export const Needle: React.FC<ShotProps> = ({ b, s, plan, L }) => {
  const f = useF(), a = focus(plan), at = Math.max(8, on(b.items[0].at, s)), t = f - at, v = Math.min(100, b.value!) / 100, go = ramp(f, at - 8, 15, EASE.snappy), wob = t > 4 ? .05 * Math.exp(-(t - 4) / 5) * Math.sin((t - 4) / 2) : 0, p = Math.max(0, v * go + wob);
  const cx = W / 2, cy = 800, R = 380, ang = (q: number) => Math.PI * (1 + q), pt = (q: number, r: number) => [cx + Math.cos(ang(q)) * r, cy + Math.sin(ang(q)) * r], arc = (q: number) => { const [x0, y0] = pt(0, R), [x, y] = pt(q, R); return `M${x0} ${y0}A${R} ${R} 0 0 1 ${x} ${y}`; }, inn = ramp(f, 0, 12), nd = pt(p, R - 70);
  return <AbsoluteFill><Foot s={s} zoom={1.08} cx={a.x} cy={a.y} filter="saturate(.55)" /><Dim L={L} k={inn} />
    <svg width={W} height={H} style={{ position: 'absolute', inset: 0, opacity: inn, transform: `scale(${mix(.9, 1, inn)})`, transformOrigin: '50% 40%' }}><path d={arc(1)} fill="none" stroke="rgba(255,255,255,.16)" strokeWidth={62} /><path d={arc(Math.max(.002, Math.min(1, p)))} fill="none" stroke={L.accent} strokeWidth={62} />
      {Array.from({ length: 21 }, (_, i) => { const [x1, y1] = pt(i / 20, R - 52), [x2, y2] = pt(i / 20, R - (i % 5 ? 70 : 88)); return <line key={i} x1={x1} y1={y1} x2={x2} y2={y2} stroke="#fff" strokeWidth={i % 5 ? 4 : 8} opacity={i / 20 <= p ? 1 : .4} />; })}
      <line x1={cx} y1={cy} x2={nd[0]} y2={nd[1]} stroke="#fff" strokeWidth={18} strokeLinecap="round" /><circle cx={cx} cy={cy} r={36} fill={L.accent} stroke="#fff" strokeWidth={10} /></svg>
    <div style={{ position: 'absolute', left: BOX.x, width: BOX.w, top: 856, textAlign: 'center', ...type(190, 900), lineHeight: 1, color: '#fff', fontVariantNumeric: 'tabular-nums' }}>{say(b, Math.min(b.value!, b.value! * go))}</div>
    {b.label && <div style={{ position: 'absolute', left: BOX.x, top: 1064 }}><Rise text={b.label} f={f} at={at + 6} size={62} colour={L.paper2} /></div>}</AbsoluteFill>;
};
/** Percent: a hundred dots, and the share of them that he means. */
export const Dots: React.FC<ShotProps> = ({ b, s, plan, L }) => {
  const f = useF(), a = focus(plan), at = Math.max(10, on(b.items[0].at, s)), lit = Math.round(Math.min(100, b.value!)), step = 66, x0 = W / 2 - 4.5 * step, y0 = 250;
  return <AbsoluteFill><Foot s={s} zoom={1.08} cx={a.x} cy={a.y} filter="saturate(.55)" /><Dim L={L} k={ramp(f, 0, 10, EASE.out)} />
    <svg width={W} height={H} style={{ position: 'absolute', inset: 0 }}>{Array.from({ length: 100 }, (_, i) => { const r = 9 - Math.floor(i / 10), c = i % 10, p = ramp(f, (i % 17) * .5, 12), q = i < lit ? spr(f, at - 4 + i * 12 / Math.max(1, lit), 12, 280) : 0, x = mix(W / 2 + (rnd(i) - .5) * 1500, x0 + c * step, p), y = mix(560 + (rnd(i + 200) - .5) * 1700, y0 + r * step, p); return <circle key={i} cx={x} cy={y} r={20 + 6 * q} fill={q > .02 ? L.accent : 'rgba(255,255,255,.25)'} opacity={p} />; })}</svg>
    <div style={{ position: 'absolute', left: BOX.x, width: BOX.w, top: 916, textAlign: 'center', ...type(170, 900), lineHeight: 1, color: '#fff', fontVariantNumeric: 'tabular-nums' }}>{say(b, b.value! * ramp(f, at - 4, 14, EASE.out))}</div>
    {b.label && <div style={{ position: 'absolute', left: BOX.x, top: 1098 }}><Rise text={b.label} f={f} at={at + 6} size={56} colour={L.paper2} /></div>}</AbsoluteFill>;
};
/** A measuring tape runs past a fixed pointer beside him and brakes on the figure. */
export const Tape: React.FC<ShotProps> = ({ b, s, plan, L }) => {
  const f = useF(), a = focus(plan), at = Math.max(10, on(b.items[0].at, s) + 6), v = b.value!, unit = Math.pow(10, Math.floor(Math.log10(Math.max(1, v)) - .3)), step = v / unit > 12 ? unit * 2 : unit, PX = 170, pos = (g: number) => v * ramp(g, 0, at, EASE.out), now = pos(f), sp = Math.abs(pos(f) - pos(f - 1)) / step * PX, inn = ramp(f, 0, 10), y = 700, side = a.x > W / 2 ? 1 : -1, X = side === 1 ? 0 : W - 290;
  const text = say(b), size = fit(text, BOX.w - 90, 210, 900), first = Math.floor(now / step) - 6, short = (n: number) => n >= 1e6 ? n / 1e6 + 'M' : n >= 1e4 ? n / 1e3 + 'K' : String(Math.round(n * 100) / 100);
  return <AbsoluteFill><Foot s={s} zoom={reach(a, Math.min(a.y, 560), 1.12)} cx={a.x} cy={a.y} tx={side === 1 ? W * .66 : W * .36} ty={Math.min(a.y, 560)} />
    <div style={{ position: 'absolute', left: X, top: 0, width: 290, height: H, background: `linear-gradient(90deg,${L.paper2},${L.paper} 40%,${L.paper2})`, boxShadow: '0 0 70px rgba(0,0,0,.45)', transform: `translateX(${(1 - inn) * -side * 320}px)`, overflow: 'hidden', filter: sp > 24 ? `blur(${Math.min(5, sp / 24)}px)` : undefined }}>
      {Array.from({ length: 14 }, (_, i) => first + i).filter((i) => i >= 0).map((i) => <div key={i} style={{ position: 'absolute', left: 0, right: 0, top: y + (now - i * step) / step * PX - 28 }}>
        <div style={{ position: 'absolute', [side === 1 ? 'right' : 'left']: 0, top: 24, width: 76, height: 9, background: L.ink }} /><div style={{ position: 'absolute', [side === 1 ? 'left' : 'right']: 24, top: 0, ...type(50, 750), color: L.ink }}>{short(i * step)}</div>
        {[1, 2, 3, 4].map((k) => <div key={k} style={{ position: 'absolute', [side === 1 ? 'right' : 'left']: 0, top: 26 - k * PX / 5, width: 40, height: 5, background: alpha(L.ink, .5) }} />)}</div>)}</div>
    <svg width={W} height={H} style={{ position: 'absolute', inset: 0, opacity: inn }}><path d={side === 1 ? `M250 ${y} l70 -44 v88 z` : `M${W - 250} ${y} l-70 -44 v88 z`} fill={L.accent} /></svg>
    <div style={{ position: 'absolute', left: BOX.x, width: BOX.w, top: 912, borderRadius: 36, background: L.accent, color: L.onAccent, padding: '16px 30px 26px', textAlign: 'center', boxShadow: '0 30px 70px rgba(0,0,0,.45)', transform: `scale(${spr(f, at - 4, 13, 260)}) rotate(-2deg)` }}><div style={{ ...type(size, 900), lineHeight: 1.14 }}>{text}</div>{b.label && <Rise text={b.label} f={f} at={at + 2} size={48} colour={L.onAccent} width={BOX.w - 60} />}</div></AbsoluteFill>;
};
