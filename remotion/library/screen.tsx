// The shared screen (owner 30 Dec 2026): whoever talks stays in the picture, filling it or in the top card with the picture of what he says under him.
// The owner's own edits (../goclip/own.tsx) and the customers' library edits (Library.tsx) stand on the same numbers.
import React from 'react';
import { OffthreadVideo, staticFile } from 'remotion';
import { mix } from './kit';

export type Mode = 'full' | 'share' | 'big';
export type CamShot = { from: number; to: number; h?: number; path?: number[][] };
export type Camera = { width: number; height: number; shots: CamShot[]; low?: number };      // low: how high the video was before its repair
export const CARD: Record<Mode, number[]> = { full: [0, 0, 1080, 1920], share: [40, 150, 1000, 620], big: [40, 150, 1000, 430] };       // x, y, width, height of the talker
export const PIC: Record<Mode, number[]> = { full: [40, 1960, 1000, 740], share: [40, 900, 1000, 740], big: [40, 710, 1000, 930] };      // of the picture under him
export const SEAM: Record<Mode, number> = { full: 1285, share: 835, big: 640 };
const FACE = { full: 0, share: 2.05, big: 1.72 }, LOOK = { full: 0, share: .165, big: .05 };                                       // the card's height in faces, and how far under his face it looks
export const lerp = (a: number[], b: number[], p: number) => a.map((v, i) => mix(v, b[i], p));
export const shotAt = (cam: Camera, t: number) => cam.shots.find((s) => t >= s.from - .001 && t < s.to - .001) || cam.shots[cam.shots.length - 1];
export const lit = (accent: string, a: number) => accent + Math.round(Math.max(0, Math.min(1, a)) * 255).toString(16).padStart(2, '0');
export const glow = (accent: string, a: number) => `0 0 0 2px ${lit(accent, .55 * a)}, 0 0 46px ${lit(accent, .22 * a)}`;

/** Where the wide picture stands so that he is framed for this layout: scale, centre x, centre y. */
export function aim(cam: Camera, shot: CamShot | undefined, t: number, mode: Mode, punch: number) {
  const [, , w, h] = CARD[mode], cover = Math.max(w / cam.width, h / cam.height), path = shot?.path;
  if (!shot || !path?.length || !shot.h) return [cover * punch, cam.width / 2, cam.height / 2];                                    // nobody in it: the whole picture
  const k = Math.max(0, path.findIndex((q, i) => i === path.length - 1 || path[i + 1][0] > t)), a = path[k], b = path[Math.min(k + 1, path.length - 1)], p = b[0] > a[0] ? Math.max(0, Math.min(1, (t - a[0]) / (b[0] - a[0]))) : 0;
  const z = mode === 'full' ? cover * punch : Math.max(cover, Math.min(h / (FACE[mode] * shot.h), cam.low ? 3.9 * cam.low / cam.height : 1700 / cam.height));      // a repaired picture is never blown up past 3.9 times what was filmed
  return [z, mix(a[1], b[1], p), mode === 'full' ? cam.height / 2 + (punch - 1) * (mix(a[2], b[2], p) - cam.height / 2) : mix(a[2], b[2], p) + LOOK[mode] * shot.h];
}

/** The talker on his way from one layout to another (p 0 to 1), framed from the uncropped picture. */
export const Talker: React.FC<{ cam: Camera; t: number; was: Mode; now: Mode; p: number; punch?: [number, number]; drift?: number; accent: string; start?: number }> = ({ cam, t, was, now, p, punch = [1, 1], drift = 1, accent, start = 0 }) => {
  const [x, y, w, h] = lerp(CARD[was], CARD[now], p), shot = shotAt(cam, t), [z0, cx0, cy0] = lerp(aim(cam, shot, t, was, punch[0]), aim(cam, shot, t, now, punch[1]), p), z = Math.max(z0 * drift, w / cam.width, h / cam.height);
  const cx = Math.max(w / 2 / z, Math.min(cam.width - w / 2 / z, cx0)), cy = Math.max(h / 2 / z, Math.min(cam.height - h / 2 / z, cy0)), cards = 1 - Math.max(now === 'full' ? p : 0, was === 'full' ? 1 - p : 0);
  return <div style={{ position: 'absolute', left: x, top: y, width: w, height: h, borderRadius: 46 * cards, overflow: 'hidden', boxShadow: glow(accent, cards) }}>
    <OffthreadVideo muted src={staticFile('wide.mp4')} startFrom={start} style={{ position: 'absolute', left: 0, top: 0, width: cam.width, height: cam.height, maxWidth: 'none', transformOrigin: '0 0', transform: `translate(${w / 2 - cx * z}px, ${h / 2 - cy * z}px) scale(${z})` }} /></div>;
};
