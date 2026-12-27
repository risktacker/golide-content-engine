// The owner's own GoClip (27 Dec 2026): Claude directs the edit; these two finished parts are handed to it. The second caption font and the
// two cards are the customers' own (../library), so both look the same everywhere.
import React from 'react';
import { AbsoluteFill, OffthreadVideo, continueRender, delayRender, staticFile } from 'remotion';
import { ProCaptions } from '../library/captions';
import { Frames } from '../library/footage';
import { Cap, FPS, LOOKS, Plan, Scene, branded } from '../library/kit';

const wait = delayRender('the serif of the captions'), lit = new FontFace('Lit', `url(${staticFile('Serif.woff2')})`, { style: 'italic' });
lit.load().then((f) => { (document.fonts as any).add(f); continueRender(wait); });

export type Span = { from: number; to: number };
/** The second caption font. `captions` = captions.json. `pictures` = the stretches where your picture or graphic stands above the line (`light` when
 *  its ground is light). `cards` = the stretches where the two cards stand. `without` = the stretches where your picture writes the line itself. Times in seconds. */
export const SerifCaptions: React.FC<{ captions: Cap[]; accent: string; pictures?: (Span & { light?: boolean })[]; cards?: Span[]; without?: Span[] }> = ({ captions, accent, pictures = [], cards = [], without = [] }) => {
  const L = branded(LOOKS.night, accent), scenes = [...pictures.map((p) => ({ from: p.from, to: p.to, shot: p.light ? 'snap' : '', block: { type: 'picture', items: [{ text: '', at: p.from }] } })), ...cards.map((c) => ({ from: c.from, to: c.to, shot: '', two: true }))] as Scene[];
  return <ProCaptions plan={{ tier: 'pro', duration: 0, look: 'night', accent, captionLook: '', hook: '', face: null, scenes, captions } as Plan} L={L} hidden={(_, t) => without.some((w) => t >= w.from - .001 && t < w.to)} />;
};
/** The two cards: who talks on top, what they talk about below, lit in the accent colour. Put it in a Sequence that starts at `from`. */
export const Cards: React.FC<{ from: number; accent: string }> = ({ from, accent }) => <AbsoluteFill><OffthreadVideo src={staticFile('cards.mp4')} startFrom={Math.round(from * FPS)} muted /><Frames L={branded(LOOKS.night, accent)} /></AbsoluteFill>;
