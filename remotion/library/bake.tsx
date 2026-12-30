// The caption layer of a clip on a clear ground: only the strip captions ever stand in, laid over the finished edit by goclip/caption_layer.py.
import React from 'react';
import { AbsoluteFill, Composition, continueRender, delayRender, registerRoot, staticFile } from 'remotion';
import { FPS, W } from './kit';
import { Captions, Layer } from './styles';

export const STRIP = { top: 860, height: 620 };
const hold = delayRender('the caption fonts');
const face = (name: string, file: string, more = {}) => new FontFace(name, `url(${staticFile(file)})`, more);
Promise.all([face('Lit', 'Serif.woff2', { style: 'italic' }), face('Bric', 'Bricolage.woff2', { weight: '800' }), face('Arch', 'Archivo.woff2'), face('Cap', 'Cap.ttf', { weight: '800' })].map((f) => f.load()))
  .then((all) => { all.forEach((f) => (document.fonts as any).add(f)); continueRender(hold); });
type Props = { layer: Layer; look: string; accent: string; variant?: string };
const Strip: React.FC<Props> = (p) => <AbsoluteFill><div style={{ position: 'absolute', left: 0, top: -STRIP.top, width: W, height: 1920 }}><Captions {...p} /></div></AbsoluteFill>;
registerRoot(() => <Composition id="captions" component={Strip as any} fps={FPS} width={W} height={STRIP.height} durationInFrames={30} defaultProps={{ layer: { duration: 1, captions: [] }, look: 'block', accent: '#ffd60a' } as any}
  calculateMetadata={({ props }: any) => ({ durationInFrames: Math.max(1, Math.round(props.layer.duration * FPS)) })} />);
