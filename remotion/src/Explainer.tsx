import React from 'react';
import { AbsoluteFill, Audio, Img, Sequence, interpolate, staticFile, useCurrentFrame, Easing } from 'remotion';
import { PageCam, type CamKey } from './shotcraft/PageCam';
import { crashZoomFor, type CrashZoomData } from './shotcraft/demos/CrashZoomReal';
import { PaperTitleCard } from './shotcraft/PaperTitleCard';
import { DigitRoll } from './shotcraft/DigitRoll';
import { FlashCut } from './shotcraft/FlashCut';
import { VisualThemeProvider, useVisualTheme } from './shotcraft/themes/visual-theme';

// An explainer is DATA (owner 2026-12-15): one storyboard call picks a shot per line, our code
// (src/golide_engine/edit/shotcraft.py) fills it from real page captures, word timings and the music's beats, and
// this composition plays it with Video ShotCraft's own components. No code is written per video.

export type Shot =
  | { kind: 'page'; from: number; dur: number; src: string; pageW: number; pageH: number; keys: CamKey[]; label?: string }
  | { kind: 'title'; from: number; dur: number; words: { text: string; accent?: boolean }[]; sub?: string; subDigits?: string }
  | { kind: 'number'; from: number; dur: number; value: string; label: string }
  | { kind: 'image'; from: number; dur: number; src: string; label?: string }
  | { kind: 'crashzoom'; from: number; dur: number; data: CrashZoomData };

export type ExplainerProps = {
  theme: string;
  voice?: string;
  music?: { src: string; volume: number };
  shots: Shot[];
  captions: { from: number; dur: number; text: string }[];
  flashes: number[];
  goli?: { src: string; x: number; y: number; h: number };
  layout: 'short' | 'long';
};

const src = (s: string) => (s.startsWith('http') || s.startsWith('data:') ? s : staticFile(s));

// 9:16 floors (CLAUDE.md "Floors"): the proof ends above 1040, captions own 1062-1205, Goli starts under them.
const SHORT = { proofH: 1040, capTop: 1062, capBottom: 1205 };

const Frame: React.FC<{ children: React.ReactNode; w: number; h: number }> = ({ children, w, h }) => {
  const theme = useVisualTheme();
  return <div style={{ position: 'absolute', left: 0, top: 0, width: w, height: h, overflow: 'hidden', background: theme.page }}>{children}</div>;
};

const Label: React.FC<{ text: string }> = ({ text }) => {
  const theme = useVisualTheme();
  const f = useCurrentFrame();
  const t = interpolate(f, [4, 14], [0, 1], { extrapolateLeft: 'clamp', extrapolateRight: 'clamp', easing: Easing.bezier(0.2, 0.75, 0.3, 1) });
  return <div style={{ position: 'absolute', left: 36, top: 36, padding: '10px 18px', borderRadius: 12, background: theme.surface,
    color: theme.text, border: `2px solid ${theme.accent}`, fontFamily: theme.font, fontWeight: 700, fontSize: 34,
    opacity: t, transform: `translateY(${(1 - t) * -16}px)` }}>{text}</div>;
};

const NumberShot: React.FC<{ value: string; label: string }> = ({ value, label }) => {
  const theme = useVisualTheme();
  return <AbsoluteFill style={{ background: theme.page, justifyContent: 'center', alignItems: 'center', flexDirection: 'column', gap: 24 }}>
    <DigitRoll value={value} delay={4} fontSize={220} color={theme.accent} />
    <div style={{ fontFamily: theme.font, fontSize: 54, color: theme.text, fontWeight: 700, textAlign: 'center', maxWidth: 900 }}>{label}</div>
  </AbsoluteFill>;
};

// ShotCraft's crash-zoom-punch demo, played as made (1920x1080 stage, scaled to the frame's width).
const zoomCache = new Map<string, React.FC>();
const CrashZoomShot: React.FC<{ data: CrashZoomData; w: number; h: number }> = ({ data, w, h }) => {
  const key = JSON.stringify(data);
  if (!zoomCache.has(key)) zoomCache.set(key, crashZoomFor(data));
  const Comp = zoomCache.get(key)!;
  const k = w / 1920;
  return <AbsoluteFill style={{ background: '#0e0603' }}>
    <div style={{ position: 'absolute', left: 0, top: (h - 1080 * k) / 2, width: 1920, height: 1080, transform: `scale(${k})`, transformOrigin: '0 0' }}><Comp /></div>
  </AbsoluteFill>;
};

const ShotView: React.FC<{ shot: Shot; w: number; h: number }> = ({ shot, w, h }) => {
  const theme = useVisualTheme();
  if (shot.kind === 'crashzoom') return <CrashZoomShot data={shot.data} w={w} h={h} />;
  if (shot.kind === 'page') return <>
    <PageCam src={shot.src} pageW={shot.pageW} pageH={shot.pageH} keys={shot.keys} vw={w} vh={h} bg={theme.page} />
    {shot.label ? <Label text={shot.label} /> : null}
  </>;
  if (shot.kind === 'title') return <PaperTitleCard duration={shot.dur} words={shot.words} sub={shot.sub} subDigits={shot.subDigits} fontSize={w < 1200 ? 92 : 116} />;
  if (shot.kind === 'number') return <NumberShot value={shot.value} label={shot.label} />;
  return <AbsoluteFill style={{ background: theme.page, justifyContent: 'center', alignItems: 'center' }}>
    <Img src={src(shot.src)} style={{ maxWidth: '92%', maxHeight: '88%', borderRadius: 18, border: `2px solid ${theme.border}` }} />
    {shot.label ? <Label text={shot.label} /> : null}
  </AbsoluteFill>;
};

const CaptionBand: React.FC<{ text: string; top: number; bottom: number }> = ({ text, top, bottom }) => {
  const theme = useVisualTheme();
  return <div style={{ position: 'absolute', left: 60, right: 60, top, height: bottom - top, display: 'flex', alignItems: 'center',
    justifyContent: 'center', textAlign: 'center', fontFamily: theme.font, fontWeight: 800, fontSize: 56, lineHeight: 1.12,
    color: theme.text, textShadow: '0 4px 18px rgba(0,0,0,.55)' }}>{text}</div>;
};

export const Explainer: React.FC<ExplainerProps & { width: number; height: number }> = (p) => {
  const short = p.layout === 'short';
  const w = p.width, h = short ? SHORT.proofH : p.height;
  return <VisualThemeProvider theme={p.theme}>
    <AbsoluteFill style={{ background: '#0b0c10' }}>
      <Frame w={w} h={h}>
        {p.shots.map((s, i) => <Sequence key={i} from={s.from} durationInFrames={s.dur}><ShotView shot={s} w={w} h={h} /></Sequence>)}
        {p.flashes.map((f, i) => <Sequence key={`f${i}`} from={Math.max(0, f - 5)} durationInFrames={10}><FlashCut duration={10} /></Sequence>)}
      </Frame>
      {p.captions.map((c, i) => <Sequence key={`c${i}`} from={c.from} durationInFrames={c.dur}>
        <CaptionBand text={c.text} top={short ? SHORT.capTop : p.height - 220} bottom={short ? SHORT.capBottom : p.height - 80} />
      </Sequence>)}
      {p.goli ? <Img src={src(p.goli.src)} style={{ position: 'absolute', left: p.goli.x, top: p.goli.y, height: p.goli.h }} /> : null}
      {p.voice ? <Audio src={src(p.voice)} /> : null}
      {p.music ? <Audio src={src(p.music.src)} volume={p.music.volume} /> : null}
    </AbsoluteFill>
  </VisualThemeProvider>;
};
