// Shots made of the speaker's own footage. Recipes: ShotCraft crash-zoom-punch, shot-transitions (whip brake), beat-cut-moves (paparazzi flash),
// speed-ramp-freeze (freeze and annotate), panel-grid-moves (comic panels), text-as-mask.
import React from 'react';
import { AbsoluteFill, useCurrentFrame } from 'remotion';
import { BOX, Blur, Brackets, EASE, Flash, Foot, H, Rise, ShotProps, W, alpha, fit, focus, follow, len, mix, on, ramp, reach, shake, spr, type, useF, wrap } from './kit';

/** The plain speaker between the shots: a new framing each time, slowly closer. */
export const Plain: React.FC<ShotProps> = ({ s, plan }) => {
  const f = useF(), a = follow(s, f, focus(plan)), pro = !!plan.tier && plan.tier !== 'starter' && plan.tier !== 'free', z = (s.zoom || 1) + (s.push || 0) * (pro ? 1.5 * EASE.smooth(f / Math.max(1, len(s))) : f / Math.max(1, len(s))), pop = (s.zoom || 1) > 1 ? mix(.965, 1, ramp(f, 0, 6, EASE.out)) : 1;
  return <Foot s={s} zoom={z * pop} cx={a.x} cy={a.y} tx={pro && plan.face ? mix(a.x, W / 2, .8) : a.x} ty={pro && plan.face ? mix(a.y, 690, .5) : a.y} />;
};
/** Corners lock on the face, a breath back, then a 6-frame push with one overshoot. The scene starts 12 frames before the word that is hit. */
export const Crash: React.FC<ShotProps> = ({ s, plan, L }) => {
  const f = useF(), a = focus(plan), HIT = 18, lock = ramp(f, 0, 10), wind = ramp(f, 8, 4, EASE.smooth), rest = Math.max(1.22, Math.min(1.62, 860 / a.h)), peak = rest * 1.09;
  const wide = mix(1.06, 1.0, wind); let z = wide;
  if (f >= 12 && f < HIT) z = Math.exp(mix(Math.log(wide), Math.log(peak), ramp(f, 12, HIT - 12, EASE.exit)));
  if (f >= HIT) { const t = f - HIT; z = (rest + (peak - rest) * Math.exp(-t / 2.4) * Math.cos(Math.PI * t / 5.2)) * (1 + .03 * Math.min(1, t / 90)); }
  const fast = f >= 14 && f <= HIT, ty = mix(a.y, 720, f >= HIT ? 1 : ramp(f, 12, 6, EASE.exit)), pad = mix(1.9, 1.05, lock), w = a.h * 1.25 * pad * z, h = a.h * 1.7 * pad * z;
  const gone = 1 - ramp(f, HIT + 5, 8, EASE.out), [sx, sy] = shake(f, HIT, 14);
  return <AbsoluteFill><div style={{ position: 'absolute', inset: 0, transform: `translate(${sx}px,${sy}px) scale(1.012)` }}>
    {[0, 1, 2].slice(0, fast ? 3 : 1).map((k) => <Foot key={k} s={s} zoom={z * (1 - k * .055)} cx={a.x} cy={a.y} tx={mix(a.x, W / 2, Math.min(1, (z - 1) * 1.6))} ty={ty} style={{ opacity: k ? .42 : 1 }} filter={fast ? 'blur(3px)' : undefined} />)}</div>
    <div style={{ position: 'absolute', inset: 0, opacity: ramp(f, HIT, 10, EASE.out) * .8, background: `radial-gradient(ellipse 66% 50% at 50% 38%, transparent 55%, ${alpha(L.deep, .85)} 130%)` }} />
    {gone > 0 && f < 26 && <Brackets x={mix(a.x, W / 2, Math.min(1, (z - 1) * 1.6)) - Math.min(w, 900) / 2} y={Math.max(180, ty - h / 2)} w={Math.min(w, 900)} h={Math.min(h, 1050)} colour={f > 9 ? L.accent : '#fff'} o={Math.min(1, lock * 3) * gone} width={9} />}
    <Flash f={f} at={HIT} k={.4} colour={L.accent} dur={6} /></AbsoluteFill>;
};
/** The camera is thrown sideways and brakes on a new framing. */
export const Whip: React.FC<ShotProps> = ({ s, plan }) => {
  const f = useF(), a = focus(plan), D = 11, x = (g: number) => W * 2 * (1 - ramp(g, 0, D, EASE.out)), v = Math.abs(x(f) - x(f - 1)), z = (s.zoom || 1.2) + (s.push || .03) * f / Math.max(1, len(s));
  return <Blur vx={f < D ? v * .16 : 0}>{[0, -1, -2].slice(0, f < D ? 3 : 1).map((k) => <div key={k} style={{ position: 'absolute', inset: 0, transform: `translateX(${x(f) + k * W}px) scaleX(${k % 2 ? -1 : 1})` }}>
    <Foot s={s} zoom={z} cx={a.x} cy={a.y} /></div>)}</Blur>;
};
/** Three camera flashes, each a frozen closer crop, the line's words landing with them. */
export const Paparazzi: React.FC<ShotProps> = ({ b, s, plan, L }) => {
  const f = useF(), a = focus(plan), n = len(s), step = Math.min(14, Math.floor(n / 5)), F = [4, 4 + step, 4 + 2 * step], seg = F.filter((k) => f >= k).length - 1;
  const close = Math.max(1.06, Math.min(1.95, 880 / a.h)), up = Math.max(430, Math.min(660, 1010 - .56 * a.h * close)), zs = [1.04, 1 + (close - 1) * .5, close], live = seg < 0, z = live ? 1 : zs[seg] * (1 + .03 * (1 - ramp(f, F[seg], 6, EASE.out))) * (1 + .015 * (seg === 2 ? ramp(f, F[2], 60, EASE.linear) : 0));
  const next = seg < 2 ? F[seg + 1] : 999, near = f >= next - 7, words = b.items.map((i) => i.text).join(' '), t = wrap(words, BOX.w, 330, 128);
  return <AbsoluteFill style={{ background: '#000' }}>
    <Foot s={s} still={live ? undefined : F[seg]} zoom={live ? 1 : Math.max(z, reach(a, mix(a.y, up, seg / 2), 1))} cx={a.x} cy={a.y} tx={mix(a.x, W / 2, seg / 2)} ty={live ? a.y : mix(a.y, up, seg / 2)} filter={live ? undefined : `saturate(.72) contrast(1.1) brightness(${1 + .25 * (1 - ramp(f, F[seg], 8, EASE.out))})`} />
    <div style={{ position: 'absolute', inset: 0, background: `linear-gradient(180deg, transparent 42%, ${alpha(L.deep, .88)} 64%, ${alpha(L.deep, .5)} 100%)`, opacity: ramp(f, F[0], 8, EASE.out) }} />
    <Brackets x={90} y={210} w={900} h={1230} colour="#ffffff" o={.75} width={5} arm={90} />
    {near && <Brackets x={W / 2 - 260 * mix(1.5, 1, ramp(f, next - 7, 6))} y={690 - 330 * mix(1.4, 1, ramp(f, next - 7, 6))} w={520 * mix(1.5, 1, ramp(f, next - 7, 6))} h={660 * mix(1.4, 1, ramp(f, next - 7, 6))} colour={f > next - 3 ? L.accent : '#fff'} width={7} />}
    <div style={{ position: 'absolute', left: BOX.x, top: 1400 - t.lines.length * t.size * 1.03, width: BOX.w, textAlign: 'center' }}>{t.lines.map((l, i) => <div key={i} style={{ ...type(t.size, 850), color: i === t.lines.length - 1 ? L.accent : '#fff', opacity: f >= F[Math.min(2, i)] ? 1 : 0,
      transform: `scale(${mix(1.18, 1, ramp(f, F[Math.min(2, i)], 8))})`, textShadow: '0 6px 30px rgba(0,0,0,.5)' }}>{l}</div>)}</div>
    {F.map((k) => <Flash key={k} f={f} at={k} k={.95} dur={5} />)}</AbsoluteFill>;
};
/** The picture stops, a marker rings the face, the line is written beside it; then life goes on. */
export const FreezeNote: React.FC<ShotProps> = ({ b, s, plan, L }) => {
  const f = useF(), a = focus(plan), n = len(s), out = ramp(f, n - 9, 8, EASE.exit), id = 'r' + React.useId().replace(/[^a-zA-Z0-9]/g, ''), FZ = 3;
  const z = 1.0 + .1 * ramp(f, FZ, 10) - .1 * out, ty = 820, cy = Math.min(ty, Math.max(560, ty)), rx = Math.min(330, a.h * .78 * z), ry = Math.min(400, a.h * .84 * z);
  const fx = Math.min(0, Math.max(W - W * z, mix(a.x, W / 2, .3) - a.x * z)) + a.x * z, fy = Math.min(0, Math.max(H - H * z, cy - a.y * z)) + a.y * z;
  const ring = Array.from({ length: 121 }, (_, i) => { const u = i / 120, q = -2.3 + u * Math.PI * 2 * 1.08, k = 1 - .05 * u; return `${i ? 'L' : 'M'}${(fx + Math.cos(q) * rx * k).toFixed(1)} ${(fy + Math.sin(q) * ry * k).toFixed(1)}`; }).join(' ');
  const top = Math.max(230, Math.min(fy - ry - 60, 640)), room = Math.max(170, top - 230), t = wrap(b.items.map((i) => i.text).join(' '), BOX.w, fy - ry < 420 ? Math.max(190, 1290 - fy - ry) : Math.max(room, 250), 160, 850, 3), low = fy - ry < 420;
  const tall = t.lines.length * t.size * 1.03, textTop = low ? Math.min(1340 - tall, fy + ry + 50) : Math.max(205, fy - ry - 46 - tall);
  return <AbsoluteFill><Foot s={s} still={f >= FZ && f < n - 9 ? FZ : undefined} zoom={z} cx={a.x} cy={a.y} tx={mix(a.x, W / 2, .3)} ty={cy} filter={f >= FZ ? `saturate(${mix(.25, 1, out)}) contrast(1.08) brightness(.92)` : undefined} />
    <div style={{ position: 'absolute', inset: 0, opacity: (1 - out) * ramp(f, FZ, 6, EASE.out), background: low ? `linear-gradient(180deg, transparent 38%, ${alpha(L.deep, .9)} 62%)` : `linear-gradient(180deg, ${alpha(L.deep, .92)} 0%, ${alpha(L.deep, .72)} 26%, transparent 46%)` }} />
    <svg width={W} height={H} style={{ position: 'absolute', inset: 0, opacity: 1 - out }}><filter id={id}><feTurbulence type="fractalNoise" baseFrequency=".02" numOctaves="2" seed="11" result="n" /><feDisplacementMap in="SourceGraphic" in2="n" scale="9" /></filter>
      <path d={ring} transform={`rotate(-4 ${fx} ${fy})`} filter={`url(#${id})`} fill="none" stroke={L.accent} strokeWidth={17} strokeLinecap="round" pathLength={1} strokeDasharray="1 1" strokeDashoffset={1 - ramp(f, 9, 12, EASE.swift)} /></svg>
    <div style={{ position: 'absolute', left: BOX.x, top: textTop, width: BOX.w, textAlign: 'center', opacity: 1 - out, transform: 'rotate(-2deg)' }}>{t.lines.map((l, i) => <div key={i} style={{ overflow: 'hidden', paddingBottom: '.12em', marginBottom: '-.12em' }}><div style={{ ...type(t.size, 850), color: '#fff', transform: `translateY(${(1 - ramp(f, 12 + i * 4, 13)) * 115}%)` }}>{l}</div></div>)}</div>
    <Flash f={f} at={FZ} k={.75} /></AbsoluteFill>;
};
/** Three slanted panels cut in on the beat, three framings of him at once, the line in comic boxes. */
export const Comic: React.FC<ShotProps> = ({ b, s, plan, L }) => {
  const f = useF(), a = focus(plan), words = b.items, n = words.length, cut = [0, Math.ceil(n / 3), Math.ceil(2 * n / 3), n], S = 130;
  const edge = [-S - 20, 640, 1130, H + S + 20], z = [1.0, 1.35, 1.12].map((k) => k * Math.min(1.25, 420 / a.h)), x = [.64, .34, .64], mid = [400, 890, 1390];
  const boxes = [0, 1, 2].map((k) => ({ ...wrap(words.slice(cut[k], cut[k + 1]).map((w) => w.text).join(' '), 330, 190, 84, 850, 3), at: on(words[Math.min(n - 1, cut[k])].at, s) }));
  return <AbsoluteFill><Foot s={s} zoom={1.06} cx={a.x} cy={a.y} />{[0, 1, 2].map((k) => {
    const at = k ? Math.min(boxes[k].at, 6 + k * 10) : 1, p = ramp(f, at, 5, EASE.out), top = edge[k], bot = edge[k + 1], up = k % 2 ? 1 : -1;
    if (f < at) return null;
    const cutAt = (g: number) => `polygon(0 ${top + (k ? up * -S / 2 : 0) + g}px, ${W}px ${top + (k ? up * S / 2 : 0) + g}px, ${W}px ${bot + (k < 2 ? -up * S / 2 : 0) - g}px, 0 ${bot + (k < 2 ? up * S / 2 : 0) - g}px)`;
    return <React.Fragment key={k}><div style={{ position: 'absolute', inset: 0, clipPath: cutAt(-9), background: L.paper }} /><div style={{ position: 'absolute', inset: 0, clipPath: cutAt(9) }}>
      <Foot s={s} loose={k > 0} zoom={Math.max(k === 1 ? 1.2 : 1.04, z[k]) * mix(1.07, 1, p) * (1 + .0006 * f)} cx={a.x} cy={a.y} tx={W * x[k]} ty={mid[k]} filter={k === 1 ? 'saturate(.2) contrast(1.15)' : undefined} />
      {k === 1 && <div style={{ position: 'absolute', inset: 0, background: L.accent, mixBlendMode: 'multiply', opacity: .8 }} />}<Flash f={f} at={at} k={.8} dur={4} /></div></React.Fragment>; })}
    {boxes.map((q, k) => q.lines[0] && f >= q.at ? <div key={k} style={{ position: 'absolute', left: k === 1 ? undefined : 76, right: k === 1 ? 150 : undefined, top: [420, 930, 1230][k], background: k === 1 ? L.ink : L.paper, color: k === 1 ? L.paper : L.ink, padding: '14px 26px 20px',
      boxShadow: `10px 10px 0 ${alpha(L.ink, .9)}`, border: `6px solid ${L.ink}`, ...type(q.size, 850), whiteSpace: 'nowrap', transformOrigin: k === 1 ? '100% 50%' : '0 50%', transform: `rotate(${k === 1 ? 2 : -2}deg) scale(${mix(.4, 1, spr(f, q.at, 13, 300))})` }}>{q.lines.map((l, i) => <div key={i}>{l}</div>)}</div> : null)}</AbsoluteFill>;
};
/** The key word is a window: the speaker is seen through its letters, then the letters open and he takes the frame back. */
export const WordMask: React.FC<ShotProps> = ({ b, s, plan, L }) => {
  const k = b.key ?? b.items.length - 1, word = (b.items[k]?.text || '').replace(/[.,!?]$/, ''), rest = b.items.filter((_, i) => i < k).map((i) => i.text).join(' '), after = b.items.filter((_, i) => i > k).map((i) => i.text).join(' ');
  return <Mask words text={word.toUpperCase()} top={rest} bottom={after} s={s} plan={plan} L={L} />;
};
export const Mask: React.FC<Omit<ShotProps, 'b'> & { text: string; top?: string; bottom?: string; words?: boolean }> = ({ text, top, bottom, words, s, plan, L }) => {
  const f = useF(), a = focus(plan), n = len(s), id = 'm' + React.useId().replace(/[^a-zA-Z0-9]/g, ''), Y = words ? 820 : 690, size = fit(text, 960, 620, 900), RUSH = n - 13, wipe = ramp(f, 0, 14), settle = mix(1.06, 1, ramp(f, 0, 18, EASE.out));
  const breath = 1 - .04 * ramp(f, RUSH - 7, 7, EASE.smooth), go = ramp(f, RUSH, 13, EASE.linear), tall = Math.max(1, Math.min(2.9, (words ? 640 : 520) / (size * .73))), half = size * .365 * tall, S = settle * breath * Math.exp(Math.log(40) * Math.pow(go, 1.9)), base = Y + size * .365, gone = 1 - ramp(f, RUSH - 6, 6, EASE.exit);
  return <AbsoluteFill><Foot s={s} zoom={mix(1.25, 1.04, ramp(f, RUSH, 13, EASE.out))} cx={a.x} cy={a.y} tx={W / 2} ty={mix(Y, a.y, ramp(f, RUSH, 13, EASE.out))} filter="contrast(1.06) saturate(1.1)" />
    {go < 1 && <svg width={W} height={H} style={{ position: 'absolute', inset: 0, opacity: 1 - ramp(f, n - 5, 5, EASE.linear) }}><defs><mask id={id}><rect width={W} height={H} fill="#fff" /><g transform={`translate(${W / 2} ${Y}) scale(${S} ${S * tall}) translate(${-W / 2} ${-Y})`}><clipPath id={id + 'c'}><rect x={0} y={base + size * .1 - (size * 1.1) * wipe} width={W} height={size * 1.1} /></clipPath>
      <text x={W / 2} y={base} textAnchor="middle" fontFamily={'"Inter Display", Inter, Cap, sans-serif'} fontWeight={900} fontSize={size} letterSpacing={-size * .035} fill="#000" clipPath={`url(#${id}c)`}>{text}</text></g></mask>
      <linearGradient id={id + 'g'} x1="0" y1="0" x2="0" y2="1"><stop offset="0" stopColor={L.paper} /><stop offset="1" stopColor={L.paper2} /></linearGradient></defs><rect width={W} height={H} fill={`url(#${id}g)`} mask={`url(#${id})`} /></svg>}
    <div style={{ opacity: gone }}>{top && <div style={{ position: 'absolute', left: BOX.x, top: Y - half - 270, height: 240, width: BOX.w, display: 'flex', alignItems: 'flex-end' }}><Rise text={top} f={f} at={4} size={words ? 112 : 80} colour={L.ink} /></div>}
      {bottom && <div style={{ position: 'absolute', left: BOX.x, top: Y + half + 34 }}><Rise text={bottom} f={f} at={9} size={words ? 112 : 80} colour={L.ink} /></div>}</div></AbsoluteFill>;
};
/** Pro: the picture stands in a frame of light over its own blurred ground, the camera follows him inside it. */
export const Halo: React.FC<ShotProps> = ({ s, plan, L }) => {
  const f = useF(), n = len(s), p = ramp(f, 0, 13), a = follow(s, f, focus(plan)), g = f / Math.max(1, n), X = 70 * p, T = 150 * p, w = W - 2 * X, h = H - T - 330 * p, beat = .8 + .2 * Math.sin(f / 7), z = 1.06 + .07 * EASE.smooth(g);
  return <AbsoluteFill style={{ background: L.deep }}><Foot s={s} zoom={1.35} cx={a.x} cy={a.y} filter="blur(34px) brightness(.5) saturate(1.35)" />
    <div style={{ position: 'absolute', left: X, top: T, width: w, height: h, borderRadius: 64 * p, overflow: 'hidden', boxShadow: `0 0 0 ${7 * p}px ${L.accent}, 0 0 ${44 * beat}px ${8 * p}px ${alpha(L.accent, .9)}, 0 0 ${190 * beat}px ${30 * p}px ${alpha(L.accent, .5)}` }}>
      <div style={{ position: 'absolute', left: -X, top: -T, width: W, height: H }}><Foot s={s} zoom={z} cx={a.x} cy={a.y} tx={plan.face ? W / 2 : a.x} ty={plan.face ? 690 : a.y} filter="contrast(1.05) saturate(1.1)" /></div>
      <div style={{ position: 'absolute', inset: 0, borderRadius: 64 * p, boxShadow: `inset 0 0 90px ${alpha(L.accent, .28)}, inset 0 3px 0 rgba(255,255,255,.5)` }} /></div></AbsoluteFill>;
};

/** Two frames in one picture (goclip/talkers.py): the glow round the talker and round what he talks about, in the customer's colour. */
export const Frames: React.FC<{ L: Look }> = ({ L }) => { const f = useCurrentFrame(), inn = Math.min(1, f / 6), k = .5 + .5 * Math.sin(f / 30);
  const box = (y: number, h: number, lit: number) => <div style={{ position: 'absolute', left: 40, top: y, width: 1000, height: h, borderRadius: 46, boxSizing: 'border-box', border: `${4 + lit * 2}px solid ${alpha(L.accent, .55 + .45 * lit)}`, boxShadow: `0 0 ${26 + 20 * lit + 10 * k * lit}px ${alpha(L.accent, .38 + .3 * lit)}, 0 0 ${90 + 40 * lit}px ${alpha(L.accent, .22 + .16 * lit)}, inset 0 0 34px ${alpha(L.accent, .16 + .1 * lit)}` }} />;
  return <AbsoluteFill style={{ opacity: inn, pointerEvents: 'none' }}>{box(1050, 660, .15)}{box(150, 760, 1)}</AbsoluteFill>; };
