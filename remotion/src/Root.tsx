import React from 'react';
import { crashZoomFor, type CrashZoomData } from './shotcraft/demos/CrashZoomReal';
import { AbsoluteFill, Composition, interpolate, useCurrentFrame } from 'remotion';
import { Explainer, type ExplainerProps } from './Explainer';

const Check: React.FC = () => {
  const f = useCurrentFrame();
  return <AbsoluteFill style={{ background: '#0b0c10', justifyContent: 'center', alignItems: 'center' }}>
    <div style={{ color: '#e9c46a', fontSize: 96, fontFamily: 'sans-serif', opacity: interpolate(f, [0, 20], [0, 1]) }}>GOLIDE</div>
  </AbsoluteFill>;
};

// ShotCraft's crash-zoom-punch demo as one clip (edit/shotcraft.py apply_to_edit): its data and length from props.
const CrashZoomClip: React.FC<{ data: CrashZoomData }> = ({ data }) => {
  const Comp = React.useMemo(() => crashZoomFor(data), [JSON.stringify(data)]);
  return <Comp />;
};

// Shorts (owner 2026-12-15: finish the Short framing): the same demo, played as made on its 1920x1080 stage, seen
// through a 1080x1080 window that follows the demo's own target position (its camAt sx), so the target stays centred
// in the Short's square proof area. The right-hand readout stays outside the window; the Short's captions carry words.
const CrashZoomSquare: React.FC<{ data: CrashZoomData }> = ({ data }) => {
  const Comp = React.useMemo(() => crashZoomFor(data), [JSON.stringify(data)]);
  const f = useCurrentFrame();
  const cam = (Comp as any).camAt(f) as { sx: number; zoom: number };
  // wide: the demo's window is centred (960); as its camera pushes in, the window follows the target (sx)
  const t = Math.max(0, Math.min(1, (cam.zoom - 0.72) / (2.34 - 0.72)));
  const cx = 960 + (cam.sx - 960) * t;
  const left = Math.max(0, Math.min(1920 - 1080, cx - 540));
  return <AbsoluteFill style={{ overflow: 'hidden', background: '#0e0603' }}>
    <div style={{ position: 'absolute', left: -left, top: 0, width: 1920, height: 1080 }}><Comp /></div>
  </AbsoluteFill>;
};

const EMPTY: ExplainerProps = { theme: 'golide', shots: [], captions: [], flashes: [], layout: 'short' };

// The explainer's size and length come from its props (written by edit/shotcraft.py).
export const Root: React.FC = () => <>
  <Composition id="check" component={Check} durationInFrames={60} fps={30} width={1920} height={1080} />
  <Composition id="explainer" component={Explainer as any} fps={30} width={1080} height={1920} durationInFrames={30}
    defaultProps={{ ...EMPTY, width: 1080, height: 1920 }}
    calculateMetadata={({ props }: any) => ({
      durationInFrames: Math.max(30, ...props.shots.map((s: any) => s.from + s.dur)),
      width: props.layout === 'long' ? 1920 : 1080, height: props.layout === 'long' ? 1080 : 1920,
      props: { ...props, width: props.layout === 'long' ? 1920 : 1080, height: props.layout === 'long' ? 1080 : 1920 },
    })} />
  <Composition id="crashzoom-square" component={CrashZoomSquare as any} fps={30} width={1080} height={1080} durationInFrames={132}
    defaultProps={{ data: { src: '', pageH: 1080, card: { x: 700, y: 300, w: 520, h: 400 }, hires: '', url: '', eyebrow: '', big: '', line1: '', line2: '' } }}
    calculateMetadata={({ props }: any) => ({ durationInFrames: Math.max(30, props.frames || 132) })} />
  <Composition id="crashzoom" component={CrashZoomClip as any} fps={30} width={1920} height={1080} durationInFrames={132}
    defaultProps={{ data: { src: '', pageH: 1080, card: { x: 700, y: 300, w: 520, h: 400 }, hires: '', url: '', eyebrow: '', big: '', line1: '', line2: '' } }}
    calculateMetadata={({ props }: any) => ({ durationInFrames: Math.max(30, props.frames || 132) })} />
</>;
