// One WebGL renderer for every 3D block of a video (owner 2026-12-01: "the first minute had 3 blocks of white").
// A browser keeps at most 16 WebGL contexts; a video with 19 metaphors plus the studio made 20, and the browser threw
// away the oldest ones, which filmed as white boards. Every block (metaphors, glass objects, hero models) now draws
// with this one shared renderer into its own plain 2D canvas, so a video can hold any number of 3D blocks.
import * as THREE from 'three';

export function blockRenderer(canvas, setup) {
  if (!window.__blockGL) {
    const c = document.createElement('canvas'); c.width = 2; c.height = 2;
    const r = new THREE.WebGLRenderer({ canvas: c, antialias: true, alpha: true, preserveDrawingBuffer: true });
    r.setPixelRatio(1);
    window.__blockGL = r;
  }
  const r = window.__blockGL, W = canvas.width, H = canvas.height;
  const ctx = canvas.getContext('2d');
  const apply = () => {
    r.toneMapping = THREE.NoToneMapping; r.toneMappingExposure = 1; r.outputColorSpace = THREE.SRGBColorSpace;
    r.shadowMap.enabled = false;
    setup(r);
    if (r.domElement.width !== W || r.domElement.height !== H) r.setSize(W, H, false);
  };
  apply();
  return {
    renderer: r,
    draw(scene, cam) {
      apply();
      r.setClearColor(0x000000, 0); r.clear();
      r.render(scene, cam);
      ctx.clearRect(0, 0, W, H);
      ctx.drawImage(r.domElement, 0, 0);
    },
  };
}
