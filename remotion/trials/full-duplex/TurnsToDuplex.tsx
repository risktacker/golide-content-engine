// Written from the recipe card voice-waveform-live (video-shotcraft, Apache-2.0): 64 bars, 1.6 frames a sample, scrolling right
// to left, speech envelope x syllable noise x centre weight, silence collapses to a 6 px dotted line.
// The line: "Normally with voice AI, you're taking turns. It's more like a phone call because it can listen and it can talk
// at the same time": two voices, first one after the other, then both live together.
import React from 'react';
import { AbsoluteFill, interpolate, useCurrentFrame } from 'remotion';
import { EASE, FONT, mix, ramp } from './_fixtures/Polish';
import { LOOKS, Stage, TextReveal, alpha, type } from './_fixtures/Look';
import { Goli } from './Goli';

const L = LOOKS.porcelain;
const mulberry32 = (a: number) => () => {
  let t = (a += 0x6d2b79f5);
  t = Math.imul(t ^ (t >>> 15), t | 1);
  t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
  return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
};
const noiseAt = (x: number) => {
  const i = Math.floor(x), fr = x - i;
  const a = mulberry32(i * 7919 + 13)(), b = mulberry32((i + 1) * 7919 + 13)();
  return a + (b - a) * (fr * fr * (3 - 2 * fr));
};
const N = 64, SCROLL = 1.6, MAX_H = 150;
type Seg = [number, number];
const env = (t: number, segs: Seg[], seed: number) => {
  const talk = Math.max(...segs.map(([a, b]) => interpolate(t, [a, a + 5, b - 7, b], [0, 1, 1, 0], { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' })));
  return talk * (0.55 + 0.45 * noiseAt(t / 4.5 + seed));
};
// frames, from the voice: "turns" ends 72, "phone" 100, "listen" 137, "talk" 160, "same time" 174
const YOU: Seg[] = [[6, 40], [92, 230]];
const AI: Seg[] = [[44, 78], [92, 230]];

const Mic = () => (
  <svg width={52} height={52} viewBox="0 0 24 24" fill="none" stroke="#fff" strokeWidth={1.9} strokeLinecap="round">
    <rect x={8.5} y={3} width={7} height={12} rx={3.5} fill="#fff" stroke="none" />
    <path d="M5.5 11.5a6.5 6.5 0 0 0 13 0M12 18v3M9 21h6" />
  </svg>
);
const Spark = () => (
  <svg width={56} height={56} viewBox="0 0 24 24" fill="#fff"><path d="M12 2.5l2.2 7.3 7.3 2.2-7.3 2.2L12 21.5l-2.2-7.3L2.500 12l7.3-2.200z" /></svg>
);

const Voice: React.FC<{ y: number; name: string; segs: Seg[]; seed: number; color: string; hi: string; at: number; icon: React.ReactNode; state: string }> = ({ y, name, segs, seed, color, hi, at, icon, state }) => {
  const f = useCurrentFrame();
  const inT = ramp(f, at, 14, EASE.snappy);
  const now = env(f, segs, seed);
  const W = 1240, H = 196;
  return (
    <div style={{ position: 'absolute', left: 90, top: y, width: W, height: H, borderRadius: H / 2, opacity: inT, transform: `scale(${mix(1.04, 1, inT)})`,
      background: 'linear-gradient(180deg,#ffffff,#f3f6fb)', boxShadow: `inset 0 1.5px 0 #fff, inset 0 0 0 1px ${L.line}, 0 40px 80px -30px ${alpha(L.shadow, 0.4)}, 0 14px 30px -12px ${alpha(L.shadow, 0.2)}`,
      display: 'flex', alignItems: 'center', gap: 30, padding: '0 44px 0 38px', boxSizing: 'border-box' }}>
      <div style={{ position: 'relative', width: 120, height: 120, flex: 'none' }}>
        {[0, 1].map((k) => <div key={k} style={{ position: 'absolute', inset: -(8 + (14 + k * 14) * now), borderRadius: '50%', background: alpha(color, (0.16 - k * 0.07) * Math.min(1, now * 1.6)) }} />)}
        <div style={{ position: 'absolute', inset: 0, borderRadius: '50%', background: color, display: 'flex', alignItems: 'center', justifyContent: 'center', boxShadow: `inset 0 1.5px 0 rgba(255,255,255,.35), 0 8px 20px -8px ${alpha(color, 0.6)}` }}>{icon}</div>
      </div>
      <div style={{ width: 250, flex: 'none' }}>
        <div style={{ ...type(52, 740), color: L.ink }}>{name}</div>
        <div style={{ ...type(34, 560), color: now > 0.08 ? color : L.ink3, marginTop: 4, whiteSpace: 'nowrap' }}>{state}</div>
      </div>
      <div style={{ flex: 1, height: 160, display: 'flex', alignItems: 'center', gap: 5, overflow: 'hidden', WebkitMaskImage: 'linear-gradient(90deg,transparent 0%,#000 14%)', maskImage: 'linear-gradient(90deg,transparent 0%,#000 14%)' }}>
        {Array.from({ length: N }, (_, i) => {
          const s = f - (N - 1 - i) * SCROLL;
          const h = Math.max(6, (s < 0 ? 0 : env(s, segs, seed)) * Math.pow(Math.sin((i / (N - 1)) * Math.PI), 0.8) * (0.35 + 0.65 * noiseAt(s * 1.7 + i * 0.13 + seed)) * MAX_H);
          const age = i / (N - 1);
          return <div key={i} style={{ flex: 1, height: h, borderRadius: 99, background: h <= 7 ? alpha(L.ink3, 0.55) : `linear-gradient(180deg,${alpha(hi, 0.6 + 0.4 * age)},${alpha(color, 0.65 + 0.35 * age)} 50%,${alpha(hi, 0.6 + 0.4 * age)})` }} />;
        })}
      </div>
    </div>
  );
};

export const TurnsToDuplex: React.FC = () => {
  const f = useCurrentFrame();
  const both = f >= 92;
  return (
    <AbsoluteFill style={{ fontFamily: FONT.sans }}>
      <Stage look={L} keyLight={{ x: 0.3, y: 0 }} fill={{ x: 0.78, y: 0.9 }} breathe={0.4} />
      {([['Normally', 2, 40], ['Taking turns', 46, 80], ['Like a phone call', 90, 999]] as [string, number, number][]).map(([text, on, off]) => (
        <div key={text} style={{ position: 'absolute', left: 96, top: 130, ...type(124, 760), color: L.ink }}>
          <TextReveal text={text} start={on} by="word" variant="rise" out={{ start: off, dur: 8 }} />
        </div>
      ))}
      <Voice y={360} name="You" segs={YOU} seed={200} color="#2f5bff" hi="#7d9bff" at={0} icon={<Mic />} state={both ? 'talking' : f < 42 ? 'talking' : 'waiting'} />
      <Voice y={610} name="AI" segs={AI} seed={640} color="#00a08a" hi="#5fd6c5" at={6} icon={<Spark />} state={both ? 'talking' : f >= 42 && f < 80 ? 'talking' : 'waiting'} />
      <Goli />
    </AbsoluteFill>
  );
};
