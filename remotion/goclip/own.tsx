// The owner's own GoClip: Claude directs the edit on this screen (owner 30 Dec 2026: "shared screen, voice track and face for who is talking, big frame for
// all"). Whoever talks never leaves the picture: he fills it, or he stands in the top card with the picture of what he says under him.
// camera.json is written by the engine (goclip/talkers.py stage): who talks and where his face is. stage.json is Claude's: which layout from when.
// Captions are no part of an edit: they are laid over afterwards, on the seam of the two cards (../library/styles.tsx).
import React from 'react';
import { AbsoluteFill, OffthreadVideo, staticFile, useCurrentFrame } from 'remotion';
import { EASE, FPS, SANS, mix, ramp } from '../library/kit';
import { Camera, Mode, PIC, SEAM, Talker, glow, lerp } from '../library/screen';
import camera from '../camera.json';
import stage from '../stage.json';

const cam = camera as unknown as Camera, turns = (stage as any).turns as { from: number; mode: Mode; punch?: number }[], hook = (stage as any).hook as { lines: string[]; to: number } | undefined;

/** The whole screen. `children` draws the picture under him: it gets the time in the clip and the card's own size (1000 x 740, or 1000 x 930 in "big"). */
export const Stage: React.FC<{ accent: string; ground?: string; children: (card: { t: number; width: number; height: number; mode: Mode }) => React.ReactNode }> = ({ accent, ground = '#070A18', children }) => {
  const f = useCurrentFrame(), t = f / FPS, k = turns.reduce((a, s, i) => (t >= s.from - .001 ? i : a), 0), now = turns[k], was = turns[Math.max(0, k - 1)];
  const p = k === 0 ? 1 : ramp(f - Math.round(now.from * FPS), 0, 13, EASE.snappy), [gx, gy, gw, gh] = lerp(PIC[was.mode], PIC[now.mode], p), seam = mix(SEAM[was.mode], SEAM[now.mode], p), under = now.mode !== 'full' ? now.mode : was.mode;
  const long = (turns[k + 1]?.from ?? cam.shots[cam.shots.length - 1].to) - now.from, drift = 1 + .035 * Math.min(1, (t - now.from) / Math.max(.5, long));
  return <AbsoluteFill style={{ background: ground }}>
    {gy < 1915 && <div style={{ position: 'absolute', left: gx, top: gy, width: gw, height: gh, borderRadius: 46, overflow: 'hidden', boxShadow: glow(accent, 1) }}>
      <div style={{ position: 'absolute', left: 0, top: 0, width: gw, height: gh }}>{children({ t, width: gw, height: gh, mode: under })}</div></div>}
    <Talker cam={cam} t={t} was={was.mode} now={now.mode} p={p} punch={[was.punch || 1, now.punch || 1]} drift={drift} accent={accent} />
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
