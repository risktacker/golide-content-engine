import React from 'react';
import { Audio, Composition, Series, registerRoot, staticFile } from 'remotion';
import { TurnsToDuplex } from './TurnsToDuplex';
import { Converge } from './Converge';
const Piece: React.FC = () => (<><Audio src={staticFile('voice.wav')} /><Series><Series.Sequence durationInFrames={126}><TurnsToDuplex /></Series.Sequence><Series.Sequence durationInFrames={192}><Converge /></Series.Sequence></Series></>);
registerRoot(() => <Composition id="piece" component={Piece} durationInFrames={318} fps={30} width={1920} height={1080} />);
