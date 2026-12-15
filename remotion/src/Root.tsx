import { AbsoluteFill, Composition, interpolate, useCurrentFrame } from 'remotion';
import { Explainer, type ExplainerProps } from './Explainer';

const Check: React.FC = () => {
  const f = useCurrentFrame();
  return <AbsoluteFill style={{ background: '#0b0c10', justifyContent: 'center', alignItems: 'center' }}>
    <div style={{ color: '#e9c46a', fontSize: 96, fontFamily: 'sans-serif', opacity: interpolate(f, [0, 20], [0, 1]) }}>GOLIDE</div>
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
</>;
