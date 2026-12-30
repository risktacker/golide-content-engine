// The owner's own GoClip: Claude directs the edit; this finished part is handed to it. Captions are no part of an edit any more: they are laid over
// it afterwards (../library/styles.tsx, owner 30 Dec 2026), so their style and colour can change on any clip.
import React from 'react';
import { AbsoluteFill, OffthreadVideo, staticFile } from 'remotion';
import { Frames } from '../library/footage';
import { FPS, LOOKS, branded } from '../library/kit';

/** The two cards: who talks on top, what they talk about below, lit in the accent colour. Put it in a Sequence that starts at `from`. */
export const Cards: React.FC<{ from: number; accent: string }> = ({ from, accent }) => <AbsoluteFill><OffthreadVideo src={staticFile('cards.mp4')} startFrom={Math.round(from * FPS)} muted /><Frames L={branded(LOOKS.night, accent)} /></AbsoluteFill>;
