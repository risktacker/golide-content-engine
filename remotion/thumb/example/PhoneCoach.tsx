// Approved by the owner 2026-12-23: Goli holds the phone that shows the story happening; one spoken word on a tag.
import React from 'react';
import {AbsoluteFill} from 'remotion';
import {Fonts, Goli, Head, Icon, Rims, Tracking} from '../kit';
const G = '#3dff8b';
export const Thumb = () => <AbsoluteFill style={{background: 'radial-gradient(ellipse at 34% 55%,#0f5a3c 0%,#07231c 38%,#04080a 78%)'}}><Fonts /><Rims id="r" l={G} r="#ffb35c" />
  <Goli n="point_left-surprised" w={740} x={494} y={168} rim="r" />
  <div style={{position: 'absolute', left: 216, top: 206, width: 330, height: 640, borderRadius: 58, background: '#0a0c10', transform: 'perspective(1500px) rotateY(16deg) rotateZ(-5deg)', boxShadow: `0 0 0 5px #59616e, 0 0 0 9px #14171d, 0 0 90px ${G}66, 40px 40px 70px rgba(0,0,0,.6)`, overflow: 'hidden'}}>
    <div style={{position: 'absolute', inset: 12, borderRadius: 48, overflow: 'hidden', background: 'radial-gradient(circle at 50% 35%,#4b7390,#13222f 80%)'}}>
      <div style={{position: 'absolute', left: 8, top: 40, width: 290, height: 335, WebkitMaskImage: 'linear-gradient(#000 84%,transparent 94%)'}}><Goli n="point_both_up-determined" w={290} x={0} y={0} /><Tracking w={290} /></div>
      <div style={{position: 'absolute', left: 105, top: 14, width: 96, height: 26, borderRadius: 14, background: '#000'}} /></div></div>
  <div style={{position: 'absolute', left: 100, top: 548, transform: 'rotate(-5deg)', background: '#ff3b3b', borderRadius: 26, padding: '8px 30px 16px', fontFamily: 'IDB', fontSize: 104, lineHeight: 1, color: '#fff', letterSpacing: '-.03em', boxShadow: '0 14px 40px rgba(0,0,0,.6), 0 0 50px #ff3b3b77'}}>STOP!</div>
  <Icon n="logo-openai-molten-2b7bff" w={200} x={14} y={-4} /><Head size={150} style={{position: 'absolute', left: 214, top: 26}}>AI <span style={{color: G}}>Coach</span></Head>
</AbsoluteFill>;
