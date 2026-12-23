// Approved by the owner 2026-12-23: Goli acts out each point on his own card; the logo is a molten tile. An icon appears only where a card needs one.
import React from 'react';
import {AbsoluteFill} from 'remotion';
import {Fonts, Goli, Head, Icon, Panel, Rims, Tracking} from '../kit';
export const Thumb = () => <AbsoluteFill style={{background: 'radial-gradient(ellipse at 50% 60%,#1b2333 0%,#090b11 62%,#040507 100%)'}}><Fonts /><Rims id="r" l="#7fb4ff" r="#ffb35c" />
  <Icon n="logo-openai-molten-2b7bff" w={196} x={162} y={-6} /><Head size={142} style={{position: 'absolute', left: 368, top: 24}}>GPT Live 1.2</Head>
  <Panel x={36} w={384} label="Sees" c="#3dff8b" bg="radial-gradient(circle at 50% 35%,#31506a,#0e1722 75%)"><div style={{position: 'absolute', left: 8, top: 14}}><Goli n="point_both_up-determined" w={364} x={0} y={0} rim="r" /><Tracking w={364} /></div></Panel>
  <Panel x={448} w={384} label="Hears" c="#5aa9ff" bg="radial-gradient(circle at 50% 40%,#2b478f,#0b1230 78%)"><Goli n="talk-surprised" w={500} x={-133} y={124} rim="r" /><Icon n="wave-molten-2b7bff" w={260} x={62} y={-59} glow="#2b7bff" /></Panel>
  <Panel x={860} w={384} label="Talks" c="#ff9a3d" bg="radial-gradient(circle at 50% 40%,#8a4a1c,#22100a 78%)"><Goli n="talk-happy" w={500} x={-133} y={124} rim="r" />
    <div style={{position: 'absolute', left: 26, top: 20, right: 26, background: 'linear-gradient(#fff,#dfe4ee)', borderRadius: 26, padding: '14px 0 18px', textAlign: 'center', fontFamily: 'IDB', fontSize: 50, letterSpacing: '-.03em', color: '#0b0d12', lineHeight: 1, boxShadow: '0 10px 22px rgba(0,0,0,.4), inset 0 -6px 10px rgba(60,70,110,.25)'}}>“Too shallow.”</div></Panel>
</AbsoluteFill>;
