// His own picture in a scene (owner 2026-12-25). It always plays from the scene's first frame at normal speed, so his lips
// stay on his words; only the camera on it moves. Never use OffthreadVideo or Video yourself.
import React from 'react';
import { AbsoluteFill, Easing, OffthreadVideo, interpolate, staticFile, useCurrentFrame, useVideoConfig } from 'remotion';

/** The camera on his picture from a second on: scale 1 = as filmed; x, y = the point it looks at (parts of the frame);
 *  move = seconds it takes to get there (0 = a hard punch-in, on a cut or a strong word). */
export type Punch = { at: number; scale: number; x?: number; y?: number; move?: number };
/** Where his picture stands on the screen from a second on, in pixels; move = seconds of the glide (0.4 to 0.6 is right). */
export type Place = { at: number; x: number; y: number; w: number; h: number; radius?: number; move?: number };

const ease = Easing.bezier(0.22, 1, 0.36, 1);

function glide<T extends { at: number; move?: number }>(steps: T[], t: number, read: (s: T) => number): number {
  let value = read(steps[0]);
  for (const s of steps.slice(1)) {
    if (t < s.at) break;
    const m = s.move ?? 0;
    const p = m > 0 ? interpolate(t, [s.at, s.at + m], [0, 1], { extrapolateLeft: 'clamp', extrapolateRight: 'clamp', easing: ease }) : 1;
    value += (read(s) - value) * p;
  }
  return value;
}

export const Footage: React.FC<{ id: string; punches?: Punch[]; places?: Place[]; shadow?: string }> = ({ id, punches = [], places, shadow }) => {
  const { width, height, fps } = useVideoConfig();
  const t = useCurrentFrame() / fps;
  const P: Punch[] = punches.length && punches[0].at <= 0 ? punches : [{ at: 0, scale: 1 }, ...punches];
  const L: Place[] = places?.length ? (places[0].at <= 0 ? places : [{ at: 0, x: 0, y: 0, w: width, h: height, radius: 0 }, ...places]) : [{ at: 0, x: 0, y: 0, w: width, h: height, radius: 0 }];
  const scale = Math.max(1, glide(P, t, (s) => s.scale));
  const cx = glide(P, t, (s) => s.x ?? 0.5), cy = glide(P, t, (s) => s.y ?? 0.5);
  const box = { x: glide(L, t, (s) => s.x), y: glide(L, t, (s) => s.y), w: glide(L, t, (s) => s.w), h: glide(L, t, (s) => s.h), r: glide(L, t, (s) => s.radius ?? 0) };
  const cover = Math.max(box.w / width, box.h / height) * scale;
  const w = width * cover, h = height * cover;
  const left = Math.min(0, Math.max(box.w - w, box.w / 2 - cx * w)), top = Math.min(0, Math.max(box.h - h, box.h / 2 - cy * h));
  return (
    <div style={{ position: 'absolute', left: box.x, top: box.y, width: box.w, height: box.h, borderRadius: box.r, overflow: 'hidden', boxShadow: shadow }}>
      <OffthreadVideo muted src={staticFile(`footage/${id}.mp4`)} style={{ position: 'absolute', left, top, width: w, height: h, maxWidth: 'none' }} />
    </div>
  );
};

/** A soft dark side under words that stand on his picture. */
export const Shade: React.FC<{ from: 'left' | 'right' | 'bottom' | 'top'; size?: number; opacity?: number }> = ({ from, size = 0.5, opacity = 0.72 }) => (
  <AbsoluteFill style={{ background: `linear-gradient(to ${{ left: 'right', right: 'left', bottom: 'top', top: 'bottom' }[from]}, rgba(8,12,20,${opacity}), rgba(8,12,20,0) ${Math.round(size * 100)}%)` }} />
);
