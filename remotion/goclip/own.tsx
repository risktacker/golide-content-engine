// The owner's own GoClip: Claude directs the edit on this screen (owner 30 Dec 2026: "shared screen, voice track and face for who is talking, big frame for
// all"). Whoever talks never leaves the picture: he fills it, or he stands in the top card with the picture of what he says under him.
// camera.json is written by the engine (goclip/talkers.py stage): who talks and where his face is. stage.json is Claude's: which layout from when.
// Captions are no part of an edit: they are laid over afterwards, on the seam of the two cards (../library/styles.tsx).
import React from 'react';
import { AbsoluteFill, OffthreadVideo, staticFile, useCurrentFrame } from 'remotion';
import { EASE, FPS, SANS, mix, ramp } from '../library/kit';
import camera from '../camera.json';
import stage from '../stage.json';

export type Mode = 'full' | 'share' | 'big';
type Shot = { from: number; to: number; h?: number; path?: number[][] };
const CARD: Record<Mode, number[]> = { full: [0, 0, 1080, 1920], share: [40, 150, 1000, 620], big: [40, 150, 1000, 430] };       // x, y, width, height of the talker
const PIC: Record<Mode, number[]> = { full: [40, 1960, 1000, 740], share: [40, 900, 1000, 740], big: [40, 710, 1000, 930] };      // of the picture under him
const SEAM: Record<Mode, number> = { full: 1285, share: 835, big: 640 };
const FACE = { full: 0, share: 2.05, big: 1.72 }, LOOK = { full: 0, share: .165, big: .05 };                                       // the card's height in faces, and how far under his face it looks
const cam = camera as unknown as { width: number; height: number; shots: Shot[] }, turns = (stage as any).turns as { from: number; mode: Mode; punch?: number }[], hook = (stage as any).hook as { lines: string[]; to: number } | undefined;
const lerp = (a: number[], b: number[], p: number) => a.map((v, i) => mix(v, b[i], p));

/** Where the wide picture stands so that he is framed for this layout: scale, centre x, centre y. */
function aim(shot: Shot | undefined, t: number, mode: Mode, punch: number) {
  const [, , w, h] = CARD[mode], cover = Math.max(w / cam.width, h / cam.height), path = shot?.path;
  if (!shot || !path?.length || !shot.h) return [cover * punch, cam.width / 2, cam.height / 2];                                    // nobody in it: the whole picture
  const k = Math.max(0, path.findIndex((q, i) => i === path.length - 1 || path[i + 1][0] > t)), a = path[k], b = path[Math.min(k + 1, path.length - 1)], p = b[0] > a[0] ? Math.max(0, Math.min(1, (t - a[0]) / (b[0] - a[0]))) : 0;
  const z = mode === 'full' ? cover * punch : Math.max(cover, Math.min(h / (FACE[mode] * shot.h), 1700 / cam.height));
  return [z, mix(a[1], b[1], p), mode === 'full' ? cam.height / 2 + (punch - 1) * (mix(a[2], b[2], p) - cam.height / 2) : mix(a[2], b[2], p) + LOOK[mode] * shot.h];
}

/** The whole screen. `children` draws the picture under him: it gets the time in the clip and the card's own size (1000 x 740, or 1000 x 930 in "big"). */
export const Stage: React.FC<{ accent: string; ground?: string; children: (card: { t: number; width: number; height: number; mode: Mode }) => React.ReactNode }> = ({ accent, ground = '#070A18', children }) => {
  const f = useCurrentFrame(), t = f / FPS, k = turns.reduce((a, s, i) => (t >= s.from - .001 ? i : a), 0), now = turns[k], was = turns[Math.max(0, k - 1)];
  const p = k === 0 ? 1 : ramp(f - Math.round(now.from * FPS), 0, 13, EASE.snappy), shot = cam.shots.find((s) => t >= s.from - .001 && t < s.to - .001) || cam.shots[cam.shots.length - 1];
  const [x, y, w, h] = lerp(CARD[was.mode], CARD[now.mode], p), [gx, gy, gw, gh] = lerp(PIC[was.mode], PIC[now.mode], p);
  const long = (turns[k + 1]?.from ?? cam.shots[cam.shots.length - 1].to) - now.from, drift = 1 + .035 * Math.min(1, (t - now.from) / Math.max(.5, long));
  const [z0, cx0, cy0] = lerp(aim(shot, t, was.mode, was.punch || 1), aim(shot, t, now.mode, now.punch || 1), p), z = Math.max(z0 * drift, w / cam.width, h / cam.height);
  const cx = Math.max(w / 2 / z, Math.min(cam.width - w / 2 / z, cx0)), cy = Math.max(h / 2 / z, Math.min(cam.height - h / 2 / z, cy0));
  const cards = 1 - Math.max(now.mode === 'full' ? p : 0, was.mode === 'full' ? 1 - p : 0), seam = mix(SEAM[was.mode], SEAM[now.mode], p), lit = (a: number) => accent + Math.round(a * 255).toString(16).padStart(2, '0');
  const under = now.mode !== 'full' ? now.mode : was.mode, glow = (a: number) => `0 0 0 2px ${lit(.55 * a)}, 0 0 46px ${lit(.22 * a)}`;
  return <AbsoluteFill style={{ background: ground }}>
    {gy < 1915 && <div style={{ position: 'absolute', left: gx, top: gy, width: gw, height: gh, borderRadius: 46, overflow: 'hidden', boxShadow: glow(1) }}>
      <div style={{ position: 'absolute', left: 0, top: 0, width: gw, height: gh }}>{children({ t, width: gw, height: gh, mode: under })}</div></div>}
    <div style={{ position: 'absolute', left: x, top: y, width: w, height: h, borderRadius: 46 * cards, overflow: 'hidden', boxShadow: glow(cards) }}>
      <OffthreadVideo muted src={staticFile('wide.mp4')} style={{ position: 'absolute', left: 0, top: 0, width: cam.width, height: cam.height, maxWidth: 'none', transformOrigin: '0 0', transform: `translate(${w / 2 - cx * z}px, ${h / 2 - cy * z}px) scale(${z})` }} /></div>
    {hook && t < hook.to + .3 && <div style={{ position: 'absolute', left: 60, width: 960, top: seam - 62, height: 124, display: 'flex', alignItems: 'center', justifyContent: 'center', textAlign: 'center', opacity: 1 - ramp(f, hook.to * FPS, 6, EASE.linear),
      font: `900 50px/1.16 ${SANS}`, letterSpacing: '-.02em', color: '#FFF6E6', textShadow: now.mode === 'full' ? '0 2px 4px rgba(0,0,0,.7), 0 0 26px rgba(0,0,0,.6)' : undefined }}><div>{hook.lines.slice(0, 2).map((line, i) => <div key={i}>{line.split(/(\*[^*]+\*)/).filter(Boolean).map((s, j) => s.startsWith('*')
        ? <span key={j} style={{ background: accent, color: '#14100A', borderRadius: 12, padding: '0 12px' }}>{s.slice(1, -1)}</span> : s)}</div>)}</div></div>}
  </AbsoluteFill>;
};

/** A part of the source's own picture (what he shows, the screen he talks about, the other man listening), filling the card it stands in. */
export const Source: React.FC<{ x: number; y: number; w: number; h: number; width: number; height: number }> = ({ x, y, w, h, width, height }) => {
  const z = Math.max(width / w, height / h);
  return <div style={{ position: 'absolute', inset: 0, overflow: 'hidden' }}><OffthreadVideo muted src={staticFile('wide.mp4')} style={{ position: 'absolute', left: 0, top: 0, width: cam.width, height: cam.height, maxWidth: 'none', transformOrigin: '0 0', transform: `translate(${width / 2 - (x + w / 2) * z}px, ${height / 2 - (y + h / 2) * z}px) scale(${z})` }} /></div>;
};
