import { AbsoluteFill, Composition, interpolate, useCurrentFrame } from "remotion";

// Each explainer is written fresh per video as its own composition here (owner 2026-12-15: no block library).
// This one only proves the install renders.
const Check: React.FC = () => {
  const f = useCurrentFrame();
  return <AbsoluteFill style={{ background: "#0b0c10", justifyContent: "center", alignItems: "center" }}>
    <div style={{ color: "#e9c46a", fontSize: 96, fontFamily: "sans-serif", opacity: interpolate(f, [0, 20], [0, 1]) }}>GOLIDE</div>
  </AbsoluteFill>;
};

export const Root: React.FC = () => <>
  <Composition id="check" component={Check} durationInFrames={60} fps={30} width={1920} height={1080} />
</>;
