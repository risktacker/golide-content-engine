import React from 'react';
import { Img, staticFile, useCurrentFrame } from 'remotion';
import meta from './goli.json';
import cues from './cues.json';
// GOLIDE's own Goli standing at the right, his mouth on the voice (same sprites the engine uses)
export const Goli: React.FC<{ size?: number; offset?: number }> = ({ size = 700, offset = 0 }) => {
  const t = (useCurrentFrame() + offset) / 30;
  let v = 'X';
  for (const [s, c] of cues as [number, string][]) if (s <= t) v = c;
  const k = size / 1100;
  const at = (p: number[]) => ({ position: 'absolute' as const, left: p[0] * k, top: p[1] * k });
  const m = meta as any;
  const bob = Math.sin(t * 2.1) * 3;
  return (
    <div style={{ position: 'absolute', right: -40, bottom: -70 + bob, width: 1000 * k, height: size, transform: 'scaleX(-1)', WebkitMaskImage: 'linear-gradient(90deg,transparent 0%,#000 20%,#000 80%,transparent 100%)', maskImage: 'linear-gradient(90deg,transparent 0%,#000 20%,#000 80%,transparent 100%)' }}>
      <Img src={staticFile('body-royal.webp')} style={{ ...at(m.body.royal), width: 1000 * k }} />
      <Img src={staticFile(`mouth-${v}.webp`)} style={{ ...at(m.patches[v]), width: 148 * k }} />
    </div>
  );
};
