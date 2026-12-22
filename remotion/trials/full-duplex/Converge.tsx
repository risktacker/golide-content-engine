// Written from the recipe card bezier-source-converge-merge (video-shotcraft, Apache-2.0): curves drawn one after another,
// packets on two whole cycles, nodes travel their own curve and are taken in (44 -> 15 -> 0), one ripple, curves erased from the start.
// The line: "but it's also seeing everything and using vision at the same time, too. Now, OpenAI already had that for audio."
import React from 'react';
import { AbsoluteFill, useCurrentFrame } from 'remotion';
import { E, lerp, seg } from './_fixtures/Motion';
import { EASE, FONT, softShadow } from './_fixtures/Polish';
import { LOOKS, Stage, TextReveal, alpha, type } from './_fixtures/Look';
import { Goli } from './Goli';

const L = LOOKS.porcelain;
// frames of the spoken words: listen 10, talk 33, seeing 97, same time 144
const D = 192;
const XC = 1170, YC = 575, X0 = 470, BEND1 = 830, BEND2 = 900, START = -40;
const SRC = [
  { y: 380, name: 'Listens', c: '#2f5bff', at: 6, icon: <path d="M7 9.500a5 5 0 0 1 10 0c0 3.200-2.800 3.900-3.300 6.300-.4 2-1.500 3.200-3.200 3.200-1.500 0-2.500-1-2.700-2.300M9.800 10a2.200 2.200 0 0 1 4.400 0c0 1.300-1.200 1.600-1.600 2.700" /> },
  { y: 575, name: 'Talks', c: '#00a08a', at: 30, icon: <path d="M4 12h.01M7.400 9.200v5.600M10.600 5.800v12.400M13.800 8.400v7.200M17 10.400v3.200M20 12h.01" /> },
  { y: 770, name: 'Sees', c: '#e0562b', at: 94, icon: <><path d="M2.800 12S6 5.800 12 5.800 21.200 12 21.200 12 18 18.200 12 18.200 2.800 12 2.800 12z" /><circle cx="12" cy="12" r="2.900" /></> },
];
type Pt = { x: number; y: number };
const cubic = (y0: number, u: number): Pt => {
  const v = 1 - u;
  return { x: v * v * v * X0 + 3 * v * v * u * BEND1 + 3 * v * u * u * BEND2 + u * u * u * XC, y: v * v * v * y0 + 3 * v * v * u * y0 + 3 * v * u * u * YC + u * u * u * YC };
};
const LINE = X0 - START;
const geom = (y0: number) => {
  const cum = [0]; let p = { x: X0, y: y0 }, acc = 0;
  for (let k = 1; k <= 1600; k++) { const q = cubic(y0, k / 1600); acc += Math.hypot(q.x - p.x, q.y - p.y); cum.push(acc); p = q; }
  const len = LINE + acc;
  const at = (s: number): Pt => {
    const sc = Math.max(0, Math.min(len, s));
    if (sc <= LINE) return { x: START + sc, y: y0 };
    let lo = 0, hi = 1600; const t = sc - LINE;
    while (lo < hi) { const m = (lo + hi) >> 1; if (cum[m] < t) lo = m + 1; else hi = m; }
    return cubic(y0, lo / 1600);
  };
  return { len, at, f0: LINE / len };
};
const G = SRC.map((s) => geom(s.y));

export const Converge: React.FC = () => {
  const f = useCurrentFrame();
  const conv = seg(f, 122, 164, E.inOutCubic);
  const erase = seg(f, 168, 186, E.outQuad);
  const badge = lerp(seg(f, 0, 12, E.outCubic), 0.7, 1) * (1 + seg(f, 158, 168, E.outBack) * 0.12 - seg(f, 168, 180, E.outQuad) * 0.12);
  const badgeO = seg(f, 0, 8);
  const ripple = seg(f, 162, 186, EASE.out);
  const pan = seg(f, 166, 190, EASE.smooth);
  return (
    <AbsoluteFill style={{ fontFamily: FONT.sans }}>
      <Stage look={L} keyLight={{ x: 0.55, y: 0.1 }} fill={{ x: 0.2, y: 0.9 }} breathe={0.4} />
      <div style={{ position: 'absolute', inset: 0, transform: `translateX(${-pan * 420}px)` }}>
        <svg width={1920} height={1080} style={{ position: 'absolute', overflow: 'visible' }}>
          {SRC.map((s, i) => {
            const draw = seg(f, s.at, s.at + 26, E.outQuad);
            const off = erase > 0 ? -erase * G[i].len : G[i].len * (1 - draw);
            return <path key={i} d={`M ${START},${s.y} L ${X0},${s.y} C ${BEND1},${s.y} ${BEND2},${YC} ${XC},${YC}`} fill="none" stroke={alpha(s.c, 0.55)} strokeWidth={5} strokeLinecap="round" strokeDasharray={G[i].len} strokeDashoffset={off} opacity={draw * (1 - seg(erase, 0.85, 1))} />;
          })}
        </svg>
        {SRC.map((s, i) => {
          const { len, at, f0 } = G[i];
          const p = at(len * (f0 + (1 - f0) * conv));
          const size = conv < 0.75 ? lerp(conv / 0.75, 160, 60) : lerp((conv - 0.75) / 0.25, 60, 0);
          const on = seg(f, s.at, s.at + 16, EASE.overshoot), op = seg(f, s.at, s.at + 8);
          const ph = Math.max(0, (f - s.at - 22) / 46) % 1, pk = seg(f, s.at + 22, s.at + 30) * (1 - seg(f, 152, 160)) * (1 - Math.abs(ph - 0.5) * 0.6);
          return (
            <React.Fragment key={i}>
              {Array.from({ length: 10 }, (_, j) => 9 - j).map((j) => {
                const u = ph - j * 0.0055; if (u < 0) return null;
                const q = at(len * (f0 + (1 - f0) * u)), r = 11 * (1 - j / 10);
                return <div key={j} style={{ position: 'absolute', left: q.x - r, top: q.y - r, width: r * 2, height: r * 2, borderRadius: '50%', background: s.c, opacity: pk * (j ? 0.38 * (1 - j / 10) : 1) }} />;
              })}
              <div style={{ position: 'absolute', left: p.x - size / 2, top: p.y - size / 2, width: size, height: size, borderRadius: '50%', background: 'linear-gradient(180deg,#fff,#f3f6fb)', boxShadow: `inset 0 1.5px 0 #fff, inset 0 0 0 1px ${L.line}, ${softShadow(18, { color: L.shadow })}`, display: 'flex', alignItems: 'center', justifyContent: 'center', opacity: op, transform: `scale(${on})` }}>
                <svg width={size * 0.52} height={size * 0.52} viewBox="0 0 24 24" fill="none" stroke={s.c} strokeWidth={1.7} strokeLinecap="round" strokeLinejoin="round">{s.icon}</svg>
              </div>
              <div style={{ position: 'absolute', left: 96, top: s.y - 78, ...type(60, 740), color: s.c, opacity: op * (1 - seg(f, 122, 134)) }}>{s.name}</div>
            </React.Fragment>
          );
        })}
        {ripple > 0 && ripple < 1 && <div style={{ position: 'absolute', left: XC - 110 * (1 + 1.1 * ripple), top: YC - 110 * (1 + 1.1 * ripple), width: 220 * (1 + 1.1 * ripple), height: 220 * (1 + 1.1 * ripple), borderRadius: '50%', border: `4px solid ${L.accent}`, opacity: 1 - ripple, boxSizing: 'border-box' }} />}
        <div style={{ position: 'absolute', left: XC - 110, top: YC - 110, width: 220, height: 220, borderRadius: '50%', background: 'linear-gradient(160deg,#4f76ff,#2448d8)', boxShadow: `inset 0 2px 0 rgba(255,255,255,.35), ${softShadow(30, { color: '#2448d8', strength: 1.4 })}`, transform: `scale(${badge})`, opacity: badgeO, display: 'flex', alignItems: 'center', justifyContent: 'center', color: '#fff', ...type(96, 780) }}>AI</div>
      </div>
      <div style={{ position: 'absolute', left: 96, top: 130, ...type(124, 760), color: L.ink }}>
        <TextReveal text="At the same time" start={142} by="word" variant="rise" />
      </div>
      <Goli offset={126} />
    </AbsoluteFill>
  );
};
