// Plays one GOLIDE 3D block in a loop (marketplace.golidee.com/free and the free kit). The same players the videos
// use: the move lands at 1 s, the object turns slowly, and the loop starts again every `loop` seconds.
//   play(canvas, block, { base: './', overlay: <svg>, loop: 6, at: 1, autoplay: true }) -> { stop(), start(), still(t) }
// `at` is the second the move lands (match it to your own narration), `loop` the length of one play.
export async function play(canvas, block, opts = {}) {
  const base = opts.base || './';
  const overlay = opts.overlay;
  if (overlay) { overlay.setAttribute('viewBox', `0 0 ${canvas.width} ${canvas.height}`); }
  const loop = Math.max(1, +opts.loop || 6), at = Math.min(loop - 0.3, Math.max(0, opts.at ?? 1.0));
  const m = Math.round(canvas.width * 0.11), safe = [m, m, m, m];     // labels stay inside the card
  const ease = (x) => { x = Math.min(1, Math.max(0, x)); return x * x * (3 - 2 * x); };
  let draw;
  if (block.group === 'glass') {
    const { mount } = await import(`${base}g3d/glass3d.js`);
    const r = mount(canvas, block.args.name, { overlay, move: 'own', at, view: 0, safe });
    draw = (t) => r(ease((t - at) / 1.2), -0.6 + 0.55 * t / loop, t);
  } else if (block.group === 'hero') {
    const { mount } = await import(`${base}g3d/hero3d.js`);
    const r = await mount(canvas, block.args.name, { overlay, at, base: `${base}hero`, safe });
    draw = (t) => r(ease((t - at) / 1.2), -0.6 + 0.55 * t / loop, t);
  } else {
    const { mount } = await import(`${base}g3d/metaphor3d.js`);
    const r = await mount(canvas, block.args.kind, block.args.inputs || {}, { at, base: `${base}hero`, overlay, colors: block.args.colors || {}, pictures: {}, safe });
    draw = (t) => r(t);
  }
  let stopped = true, t0 = performance.now();
  const tick = (now) => {
    if (stopped) return;
    draw(((now - t0) / 1000) % loop);
    requestAnimationFrame(tick);
  };
  const start = () => { if (stopped) { stopped = false; t0 = performance.now(); requestAnimationFrame(tick); } };
  if (opts.autoplay !== false) start();
  return { stop() { stopped = true; }, start, still(t) { draw(t); }, at, loop };
}
