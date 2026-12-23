// The thumbnail kit (owner 2026-12-23): what every GOLIDE long-video thumbnail is written with. Pictures come from
// public/: goli/<pose>-<face>.png (Goli in this video's kit) and ic/<name>.png (icons and logo tiles from thumb_icons.py,
// ONE finish per thumbnail).
import React, {useEffect, useState} from 'react';
import {continueRender, delayRender, Img, staticFile} from 'remotion';

export const Fonts = () => {
  const [h] = useState(() => delayRender('fonts'));
  useEffect(() => { new FontFace('IDB', `url(${staticFile('InterDisplay-Black.otf')})`).load().then((f) => { document.fonts.add(f); continueRender(h); }); }, [h]);
  return null;
};
/** Big words. */
export const Head = ({children, size, style}: {children: React.ReactNode; size: number; style?: React.CSSProperties}) =>
  <div style={{fontFamily: 'IDB', fontSize: size, color: '#fff', letterSpacing: '-.035em', lineHeight: 0.95, whiteSpace: 'nowrap', textShadow: '0 6px 22px rgba(0,0,0,.6)', ...style}}>{children}</div>;
/** Coloured light on the edges of Goli, from the left and from the right. Put one in the picture, give its id to <Goli rim>. */
export const Rims = ({id, l, r}: {id: string; l: string; r: string}) => (
  <svg width="0" height="0" style={{position: 'absolute'}}><defs><filter id={id} x="-10%" y="-10%" width="120%" height="120%" colorInterpolationFilters="sRGB">
    <feComponentTransfer in="SourceAlpha" result="a"><feFuncA type="linear" slope="3" intercept="-1.9" /></feComponentTransfer>
    {([['L', 11, l], ['R', -11, r]] as const).map(([n, dx, c]) => <React.Fragment key={n}>
      <feOffset in="a" dx={dx} dy="7" result={`o${n}`} /><feGaussianBlur in={`o${n}`} stdDeviation="7" result={`b${n}`} />
      <feComposite in="a" in2={`b${n}`} operator="out" result={`e${n}`} /><feFlood floodColor={c} /><feComposite in2={`e${n}`} operator="in" result={`c${n}`} />
    </React.Fragment>)}
    <feBlend in="cL" in2="SourceGraphic" mode="screen" result="m1" /><feBlend in="cR" in2="m1" mode="screen" result="m2" />
    <feComposite in="m2" in2="SourceAlpha" operator="in" />
  </filter></defs></svg>);
/** Goli. In every picture the middle of his head is at 0.65 of the width (0.59 for point_both_up, 0.5 for point) and 0.22 of the height. */
export const Goli = ({n, w, x, y, rim}: {n: string; w: number; x: number; y: number; rim?: string}) =>
  <Img src={staticFile(`goli/${n}.png`)} style={{position: 'absolute', left: x, top: y, width: w, maxWidth: 'none', filter: rim ? `url(#${rim}) contrast(1.06) saturate(1.12)` : undefined}} />;
/** An icon or a logo tile. glow only on a dark background. */
export const Icon = ({n, w, x, y, r = 0, glow, style}: {n: string; w: number; x?: number; y?: number; r?: number; glow?: string; style?: React.CSSProperties}) =>
  <Img src={staticFile(`ic/${n}.png`)} style={{position: x === undefined ? 'relative' : 'absolute', left: x, top: y, width: w, maxWidth: 'none', transform: `rotate(${r}deg)`, filter: `${glow ? `drop-shadow(0 0 26px ${glow}) ` : ''}drop-shadow(0 12px 16px rgba(0,0,0,.42))`, ...style}} />;
/** The body tracking on Goli in point_both_up (w = his width). */
export const Tracking = ({w, c = '#3dff8b'}: {w: number; c?: string}) => {
  const h = w * 1.156;
  const P: Record<string, [number, number]> = {sl: [.36, .43], sr: [.79, .43], el: [.235, .335], er: [.945, .335], hl: [.225, .2], hr: [.94, .2], pl: [.48, .72], pr: [.68, .72], fl: [.49, .84], fr: [.70, .84]};
  return <svg width={w} height={h} style={{position: 'absolute', left: 0, top: 0, overflow: 'visible', filter: `drop-shadow(0 0 7px ${c})`}}>
    {['sl sr', 'sl el', 'el hl', 'sr er', 'er hr', 'sl pl', 'sr pr', 'pl pr', 'pl fl', 'pr fr'].map((l) => { const [a, b] = l.split(' ').map((k) => P[k]); return <line key={l} x1={a[0] * w} y1={a[1] * h} x2={b[0] * w} y2={b[1] * h} stroke={c} strokeWidth={5} strokeLinecap="round" />; })}
    {Object.values(P).map((p, i) => <circle key={i} cx={p[0] * w} cy={p[1] * h} r={8} fill="#fff" stroke={c} strokeWidth={5} />)}
  </svg>;
};
/** A lit card with its label on the lower edge. Its children are placed from the card's own top left corner. */
export const Panel = ({x, y = 188, w, h = 470, label, c, bg, children}: {x: number; y?: number; w: number; h?: number; label: string; c: string; bg: string; children?: React.ReactNode}) => (
  <div style={{position: 'absolute', left: x, top: y, width: w, height: h}}>
    <div style={{position: 'absolute', inset: 0, borderRadius: 30, overflow: 'hidden', background: bg, boxShadow: `0 0 0 4px ${c}, 0 0 46px ${c}99`}}>{children}</div>
    <div style={{position: 'absolute', left: '50%', bottom: -34, transform: 'translateX(-50%)', background: '#0a0c12', borderRadius: 22, boxShadow: `0 0 0 4px ${c}, 0 0 26px ${c}88`, padding: '9px 38px 13px', fontFamily: 'IDB', color: '#fff', fontSize: 54, letterSpacing: '-.03em', lineHeight: 1, whiteSpace: 'nowrap'}}>{label}</div>
  </div>);
