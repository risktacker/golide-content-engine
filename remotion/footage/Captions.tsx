// The spoken words on a Short, the same in every scene: 2 to 4 at a time, the one being said lit. Give it the scene's own
// `words` from scenes.json as they are; hide it only where the same words stand large in the scene.
import React from 'react';
import { interpolate, useCurrentFrame, useVideoConfig } from 'remotion';

type Word = { w: string; at: number };

export function groups(words: Word[]): Word[][] {
  const out: Word[][] = [];
  let row: Word[] = [];
  words.forEach((w, i) => {
    row.push(w);
    const next = words[i + 1];
    if (!next || row.length >= 4 || /[.!?,;:]["')\]]*$/.test(w.w) || next.at - w.at > 0.9 || row.map((x) => x.w).join(' ').length + next.w.length > 20) {
      out.push(row);
      row = [];
    }
  });
  return out;
}

export const Captions: React.FC<{ words: Word[]; accent: string; y?: number; hide?: [number, number][] }> = ({ words, accent, y = 1400, hide = [] }) => {
  const { fps, width } = useVideoConfig();
  const t = useCurrentFrame() / fps;
  const rows = groups(words);
  const k = rows.findIndex((r, i) => t >= r[0].at - 0.04 && (i + 1 === rows.length || t < rows[i + 1][0].at - 0.04));
  if (k < 0 || hide.some(([a, b]) => t >= a && t < b)) return null;
  const row = rows[k];
  const last = row[row.length - 1].at + 1.1;
  if (t > last && k + 1 < rows.length) return null;
  const pop = interpolate(t, [row[0].at - 0.04, row[0].at + 0.08], [0.92, 1], { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' });
  return (
    <div style={{ position: 'absolute', left: 110, width: width - 270, top: y, display: 'flex', justifyContent: 'center', flexWrap: 'wrap', gap: '0 20px', transform: `scale(${pop})`,
      fontFamily: 'Inter, sans-serif', fontWeight: 800, fontSize: 84, lineHeight: 1.12, letterSpacing: -1.5 }}>
      {row.map((w, i) => {
        const on = t >= w.at - 0.03 && (i + 1 === row.length || t < row[i + 1].at - 0.03);
        return <span key={i} style={{ color: on ? accent : '#fff', textShadow: '0 3px 14px rgba(0,0,0,.55), 0 0 3px rgba(0,0,0,.7)' }}>{w.w}</span>;
      })}
    </div>
  );
};
