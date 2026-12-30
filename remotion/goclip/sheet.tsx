import React from 'react';
import { AbsoluteFill, Composition, Img, staticFile } from 'remotion';
import { Cap, FPS, H, W } from '../library/kit';
import { CaptionLook, Captions } from './captions';
const One: React.FC<{ look: CaptionLook; captions: Cap[]; accent: string; cards?: { from: number; to: number }[]; bg?: string }> = ({ bg, ...p }) => <AbsoluteFill style={{ background: 'linear-gradient(180deg,#6b4a35,#2a1a12)' }}>{bg && <Img src={staticFile(bg)} style={{ width: W, height: H, objectFit: 'cover' }} />}<Captions {...p} /></AbsoluteFill>;
export const Sheet: React.FC = () => <Composition id="captions" component={One as any} fps={FPS} width={W} height={H} durationInFrames={600} defaultProps={{ look: 'pill', captions: [], accent: '#ffc46b' } as any} />;
