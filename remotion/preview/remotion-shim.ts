// What the caption styles use of Remotion, for a browser page: the frame comes from the clip's own player (preview.tsx).
import React from 'react';
export const Frame = React.createContext(0);
export const useCurrentFrame = () => React.useContext(Frame);
export const useVideoConfig = () => ({ fps: 30, width: 1080, height: 1920, durationInFrames: 1 });
const c01 = (x: number) => Math.max(0, Math.min(1, x));
export const Easing = { cubic: (t: number) => t ** 3, out: (f: (t: number) => number) => (t: number) => 1 - f(1 - t), back: (s = 1.70158) => (t: number) => t * t * ((s + 1) * t - s) };
export const interpolate = (x: number, [a, b]: number[], [p, q]: number[], o: { easing?: (t: number) => number } = {}) => p + (q - p) * (o.easing || ((t) => t))(c01((x - a) / (b - a)));
export const spring = () => 1;
export const staticFile = (f: string) => f;
export const AbsoluteFill: React.FC<any> = ({ style, ...p }) => React.createElement('div', { ...p, style: { position: 'absolute', inset: 0, ...style } });
export const Freeze = () => null, OffthreadVideo = () => null;
