// The living studio (owner 2026-11-26): Goli's office as ONE 3D set (assets/goli3d/live/studio.glb, built once by
// tools/goli3d_studio_live.py with the room's Cycles light baked into every piece) and the live Goli in it
// (goli_live.js). The camera is the plates' own camera, so the default shot looks like today's studio; the pieces
// move (the chair rolls and turns, the mug lifts) and he can get up, walk, turn and sit down again.
//
// plan: everything goli_live.js reads, plus
//   props: [{at, piece: 'chair'|'mug'|'laptop'|'mic', dx, dy, turn, dur}]   (metres, degrees; each move adds on)
//   screens: {tv: url, laptop: url}                                         (the video's pictures on the screens)
import * as THREE from 'three';
import { GLTFLoader } from '../examples/jsm/loaders/GLTFLoader.js';
import { mount as mountGoli } from './goli_live.js';

const V = (b) => new THREE.Vector3(b[0], b[2], -b[1]);
const ease = (t) => { t = Math.min(1, Math.max(0, t)); return t * t * (3 - 2 * t); };
// where Goli sits so the default shot matches the sprite studio (solved against the plates, 2026-11-26)
export const SEAT = { x: -0.574, y: -0.95, scale: 0.55, seatZ: 0.606, floorZ: 0.135 };

export async function mountStudio(canvas, opts = {}) {
  const base = opts.base || './goli3d';
  const W = canvas.width, H = canvas.height;
  const renderer = new THREE.WebGLRenderer({ canvas, antialias: true, preserveDrawingBuffer: true });
  renderer.setPixelRatio(1); renderer.setSize(W, H, false);
  renderer.outputColorSpace = THREE.SRGBColorSpace;
  const scene = new THREE.Scene();
  const [set, gltf] = await Promise.all([fetch(`${base}/studio-set.json`).then((r) => r.json()), new GLTFLoader().loadAsync(`${base}/studio.glb`)]);

  // the camera of the plates: lens, sensor on the wide side, lens shift
  const c = set.camera, big = c.sensor / 2 / c.lens;
  const vfov = W >= H ? 2 * Math.atan(big * H / W) : 2 * Math.atan(big);   // Blender's AUTO sensor fit
  const cam = new THREE.PerspectiveCamera(vfov * 180 / Math.PI, W / H, 0.05, 100);
  cam.position.copy(V(c.pos)); cam.lookAt(V([c.pos[0], c.pos[1] + 1, c.pos[2]]));
  cam.setViewOffset(W, H, 0, -c.shift_y * Math.max(W, H), W, H);

  // the room: baked pictures drawn as they are (no light, no tone mapping: they ARE the Cycles render)
  const pieces = { chair: new THREE.Group(), mug: new THREE.Group(), laptop: new THREE.Group(), mic: new THREE.Group() };
  const room = gltf.scene; scene.add(room);
  const screens = {};
  const meshes = []; room.traverse((o) => { if (o.isMesh) meshes.push(o); });
  for (const o of meshes) {
    const m = o.material;
    if (o.name === 'tv_screen' || o.name === 'laptop_screen') {
      o.material = new THREE.MeshBasicMaterial({ color: 0x05060a, toneMapped: false });
      screens[o.name === 'tv_screen' ? 'tv' : 'laptop'] = o;
      // 2026-11-27 (root cause of the garbled TV): the screens are thin boxes with Blender's default cube UVs (a cross
      // of six faces), so a picture landed as a cropped, zoomed piece. The face is mapped flat across its own width
      // and height (u along its widest side, v up), so a picture or words fill it the way they should.
      {
        const g = o.geometry, pos = g.attributes.position; g.computeBoundingBox();
        const bb = g.boundingBox, ext = [bb.max.x - bb.min.x, bb.max.y - bb.min.y, bb.max.z - bb.min.z];
        const thin = ext.indexOf(Math.min(...ext)), axes = [0, 1, 2].filter((a) => a !== thin);
        const ua = axes[0] === 1 ? axes[1] : axes[0], va = ua === axes[0] ? axes[1] : axes[0];
        const get = (i, a) => [pos.getX(i), pos.getY(i), pos.getZ(i)][a], lo = [bb.min.x, bb.min.y, bb.min.z];
        const uv = new Float32Array(pos.count * 2);
        for (let i = 0; i < pos.count; i++) { uv[2 * i] = (get(i, ua) - lo[ua]) / ext[ua]; uv[2 * i + 1] = (get(i, va) - lo[va]) / ext[va]; }
        g.setAttribute('uv', new THREE.BufferAttribute(uv, 2));
      }
    } else {
      // solid from every side (owner 2026-11-26: the chair "phasing" into the wall when the camera rose): some pieces
      // were built with their faces turned inward, so drawn one-sided they vanished from other angles
      if (m.map) m.map.format = THREE.RGBAFormat;
      o.material = new THREE.MeshBasicMaterial({ map: m.map || null, color: m.map ? 0xffffff : m.color, toneMapped: false,
        side: THREE.DoubleSide, transparent: false, opacity: 1, alphaTest: 0, depthWrite: true });
    }
    o.receiveShadow = true; o.frustumCulled = false;
    const part = (o.name.match(/^(chair|mug|laptop|mic)__/) || [])[1] || (o.name === 'laptop_screen' ? 'laptop' : null);
    if (part) pieces[part].attach(o);
  }
  // the laptop's lid on its hinge: the parts standing up from the base (lid, screen, our mark) turn about the hinge line
  {
    const lap = pieces.laptop, kids = [...lap.children];
    const box = new THREE.Box3().setFromObject(lap), baseTop = box.min.y + 0.02;
    const lid = new THREE.Group();
    const upright = kids.filter((o) => { const b = new THREE.Box3().setFromObject(o); return b.max.y - b.min.y > 0.08; });
    if (upright.length) {
      // owner 2026-11-26 ("when closed the back is joined with the keyboard"): the hinge is the lid's real bottom
      // edge (it was the middle of the leaning lid, so the lid swung into the keys), raised by half the lid's
      // thickness so the closed lid rests ON the keys; the close stops where the lid lies flat
      const pts = []; const v = new THREE.Vector3();
      for (const o of upright) {
        o.updateMatrixWorld(); const pos = o.geometry.attributes.position;
        for (let i = 0; i < pos.count; i++) pts.push(v.fromBufferAttribute(pos, i).applyMatrix4(o.matrixWorld).clone());
      }
      const lowY = Math.min(...pts.map((q) => q.y)), topY = Math.max(...pts.map((q) => q.y));
      const low = pts.filter((q) => q.y < lowY + 0.004), high = pts.filter((q) => q.y > topY - 0.004);
      const avg = (a) => a.reduce((s, q) => s.add(q), new THREE.Vector3()).multiplyScalar(1 / a.length);
      const bottom = avg(low), top = avg(high);
      let keysTop = -Infinity;
      for (const o of kids) if (!upright.includes(o)) keysTop = Math.max(keysTop, new THREE.Box3().setFromObject(o).max.y);
      const thick = Math.max(0.004, Math.min(...upright.map((o) => { o.geometry.computeBoundingBox(); const s = new THREE.Vector3();
        o.geometry.boundingBox.getSize(s); s.multiply(o.getWorldScale(new THREE.Vector3())); return Math.min(s.x, s.y, s.z) || 1; })));
      const hinge = new THREE.Vector3(bottom.x, Math.max(keysTop, baseTop) + thick / 2 + 0.0015, bottom.z);
      lid.position.copy(hinge); scene.add(lid); upright.forEach((o) => lid.attach(o)); lap.attach(lid);
      // how far it turns to lie flat: from its lean to level over the keys
      const keys = new THREE.Box3(); kids.filter((o) => !upright.includes(o)).forEach((o) => keys.expandByObject(o));
      const toKeys = keys.getCenter(new THREE.Vector3()).sub(hinge).setY(0).normalize();
      const up = top.clone().sub(bottom).normalize();
      lid.userData.close = Math.acos(Math.max(-1, Math.min(1, up.dot(toKeys)))) * 180 / Math.PI;
      pieces.lid = lid;
    }
  }
  for (const [name, g] of Object.entries(pieces)) {    // each piece turns and slides about its own base
    if (name === 'lid') continue;
    const pv = set.pieces[name]; if (!pv) continue;
    const pivot = new THREE.Group(); pivot.position.copy(V(pv.base)); scene.add(pivot);
    pivot.attach(g); pieces[name] = pivot;
  }
  // Goli's shadow on the room (desk top, floor, chair): a shadow-only layer over the baked pictures
  const catcher = new THREE.Mesh(new THREE.PlaneGeometry(12, 8), new THREE.ShadowMaterial({ opacity: 0.28 }));
  catcher.rotation.x = -Math.PI / 2; catcher.position.y = SEAT.floorZ + 0.002; catcher.receiveShadow = true; scene.add(catcher);
  const deskTop = new THREE.Mesh(new THREE.PlaneGeometry(set.desk.x[1] - set.desk.x[0], 0.95), new THREE.ShadowMaterial({ opacity: 0.22 }));
  deskTop.rotation.x = -Math.PI / 2; deskTop.position.set((set.desk.x[0] + set.desk.x[1]) / 2, set.desk.top_z + 0.003, -(set.desk.front_y + 0.475));
  deskTop.receiveShadow = true; scene.add(deskTop);

  // 9:16 (owner 2026-12-01, "push the living studio into Shorts... nothing overrides, nothing collides"): the room has
  // its TV beside Goli, which a tall frame cannot hold with both readable. On a tall canvas the TV (screen, bezel,
  // mount: every room part at the TV's depth inside its outline) is lifted onto the wall ABOVE Goli at 0.61 of its size,
  // with a soft glow behind it in place of the baked one; the camera (PORTRAIT below) frames TV on top, the caption
  // band in the middle (1062-1205 px) and Goli at his desk under it. Pieces and Goli are untouched.
  const portrait = H > W;
  const PX = SEAT.x - 0.05;                        // the tall frame's centre line: Goli's seat
  if (portrait && screens.tv) {
    const sb = new THREE.Box3().setFromObject(screens.tv), c0 = sb.getCenter(new THREE.Vector3());
    const reach = new THREE.Box3(sb.min.clone().add(new THREE.Vector3(-0.25, -0.35, -0.3)), sb.max.clone().add(new THREE.Vector3(0.25, 0.25, 0.3)));
    const tvg = new THREE.Group(); tvg.position.copy(c0); scene.add(tvg);
    const inPiece = (o) => { for (let p = o.parent; p; p = p.parent) if (Object.values(pieces).includes(p)) return true; return false; };
    for (const o of meshes) {
      if (inPiece(o) || o === screens.laptop) continue;
      const b = new THREE.Box3().setFromObject(o);
      if (o === screens.tv || (reach.containsBox(b) && b.min.z > sb.min.z - 0.3)) tvg.attach(o);
    }
    const k = 0.55, cx = PX - 0.03, cy = 2.86;    // inside the phone crop (130 px left, 160 right) in every 9:16 shot            // three.js y is height
    tvg.scale.setScalar(k); tvg.position.set(cx, cy, c0.z);
    const gc = document.createElement('canvas'); gc.width = gc.height = 256;
    const gx = gc.getContext('2d'), gr = gx.createRadialGradient(128, 128, 10, 128, 128, 128);
    gr.addColorStop(0, 'rgba(150,190,255,0.85)'); gr.addColorStop(0.45, 'rgba(90,140,255,0.35)'); gr.addColorStop(1, 'rgba(60,100,255,0)');
    gx.fillStyle = gr; gx.fillRect(0, 0, 256, 256);
    const tex = new THREE.CanvasTexture(gc); tex.colorSpace = THREE.SRGBColorSpace;
    const sw = (sb.max.x - sb.min.x) * k, sh = (sb.max.y - sb.min.y) * k;
    const glow = new THREE.Mesh(new THREE.PlaneGeometry(sw * 1.7, sh * 2.1),
      new THREE.MeshBasicMaterial({ map: tex, transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, toneMapped: false }));
    glow.position.set(cx, cy, Math.min(c0.z - 0.08, 0.1)); glow.frustumCulled = false; scene.add(glow);
  }

  const centre = (o) => { const b = new THREE.Box3().setFromObject(o); const v = b.getCenter(new THREE.Vector3()); return [v.x, -v.z, v.y]; };
  const targets = { camera: c.pos, screen: screens.tv ? centre(screens.tv) : [1.2, 0, 2.2], laptop: screens.laptop ? centre(screens.laptop) : [SEAT.x, -1.5, 1.2],
    mug: centre(pieces.mug), chair: (() => { const b = new THREE.Box3().setFromObject(pieces.chair); return [(b.min.x + b.max.x) / 2, -b.max.z + 0.05, b.max.y - 0.25]; })(),
    mic: (() => { const b = new THREE.Box3().setFromObject(pieces.mic); return [(b.min.x + b.max.x) / 2 + 0.05, -(b.min.z + b.max.z) / 2, b.max.y - 0.12]; })(),
    lid: pieces.lid ? (() => { const b = new THREE.Box3().setFromObject(pieces.lid); return [(b.min.x + b.max.x) / 2, -(b.min.z + b.max.z) / 2, b.max.y]; })() : c.pos,
    desk_r: [SEAT.x + 0.28, set.desk.front_y + 0.9, set.desk.top_z + 0.02], desk_l: [SEAT.x - 0.28, set.desk.front_y + 0.9, set.desk.top_z + 0.02],
    up: [SEAT.x + 0.4, -3, 3.2], down: [SEAT.x, -2.2, 0.6], left: [-3, -2, 1.6], right: [2, -2, 1.6] };

  // the mug's own measure (owner 2026-11-26, "cup cutting and handling"): its body radius, height and where its handle
  // points from the middle of its base, so he holds it BY THE HANDLE and the rim meets the front of his muzzle
  const cup = (() => {
    const g = pieces.mug, pts = [], v = new THREE.Vector3(); g.updateMatrixWorld(true);
    g.traverse((o) => { if (!o.isMesh) return; const pos = o.geometry.attributes.position;
      for (let i = 0; i < pos.count; i++) pts.push(v.fromBufferAttribute(pos, i).applyMatrix4(o.matrixWorld).clone()); });
    if (!pts.length) return null;
    const lowY = Math.min(...pts.map((q) => q.y)), topY = Math.max(...pts.map((q) => q.y));
    const base = pts.filter((q) => q.y < lowY + 0.006), mid = base.reduce((s, q) => s.add(q), new THREE.Vector3()).multiplyScalar(1 / base.length);
    const r = Math.max(...base.map((q) => Math.hypot(q.x - mid.x, q.z - mid.z)));
    let far = pts[0], fd = 0;
    for (const q of pts) { const d = Math.hypot(q.x - mid.x, q.z - mid.z); if (d > fd) { fd = d; far = q; } }
    const dir = new THREE.Vector3(far.x - mid.x, 0, far.z - mid.z).normalize();
    // the handle's grip: halfway out along the handle, at mid height; in the piece's own frame (its pivot is the base)
    const grip = mid.clone().addScaledVector(dir, (r + fd) / 2).setY(lowY + (topY - lowY) * 0.5);
    return { r, h: topY - lowY, reach: fd, dir, grip: g.worldToLocal(grip.clone()), yaw: Math.atan2(dir.x, dir.z) };
  })();
  targets.cup = cup;
  if (cup) {                                      // he reaches for the handle, not the middle of the mug
    const gw = pieces.mug.localToWorld(cup.grip.clone()); targets.mug = [gw.x, -gw.z, gw.y];
  }

  const plan = opts.plan || {};
  plan.path = plan.path || [{ at: 0, x: SEAT.x, y: SEAT.y, face: 0 }];
  if (!plan.sit) plan.sit = [[0, 1]];
  const goli = await mountGoli(canvas, { ...opts, renderer, scene, cameraObj: cam, noRender: true, targets,
    place: { scale: SEAT.scale, floorZ: SEAT.floorZ, seatZ: SEAT.seatZ } });

  // pictures on the screens (the real page or picture the line names)
  const loader = new THREE.TextureLoader();
  for (const [k, url] of Object.entries(plan.screens || {})) {
    if (!screens[k] || !url) continue;
    const tex = await loader.loadAsync(url); tex.colorSpace = THREE.SRGBColorSpace;
    screens[k].material = new THREE.MeshBasicMaterial({ map: tex, toneMapped: false });
  }
  // the TV's picture over time (plan.tv = [[t, url | null]]): the scene's own picture is ON the 3D screen, so it stays
  // right when the camera moves (the page's overlay only matches the main shot)
  const tvAt = [];
  const blank = screens.tv ? screens.tv.material : null;
  // 2026-11-27 (owner: never a black TV): a line with no picture puts its own words on the 3D screen, the key word lit
  // in gold, drawn into the screen itself so it sits right in every camera shot
  async function wordsTexture(w) {
    const sb = new THREE.Box3().setFromObject(screens.tv), aspect = (sb.max.x - sb.min.x) / Math.max(1e-6, sb.max.y - sb.min.y);
    const cw = 1600, ch = Math.round(cw / Math.max(1, aspect)), cv = document.createElement('canvas');
    cv.width = cw; cv.height = ch;
    const g = cv.getContext('2d');
    const bg = g.createLinearGradient(0, 0, cw, ch); bg.addColorStop(0, '#0E1B3D'); bg.addColorStop(1, '#050913');
    g.fillStyle = bg; g.fillRect(0, 0, cw, ch);
    try { await document.fonts.load('900 120px Poppins'); } catch (e) {}
    const words = (w.words || []).map(String).filter(Boolean), key = String(w.punch || '').toLowerCase();
    const pad = cw * 0.08, maxW = cw - 2 * pad;
    let size = 190, lines = [];
    for (; size >= 60; size -= 8) {                 // the biggest size whose lines fit the screen
      g.font = `900 ${size}px Poppins, sans-serif`;
      lines = [[]]; let x = 0; const sp = size * 0.26;
      for (const wd of words) {
        const ww = g.measureText(wd).width;
        if (x && x + ww > maxW) { lines.push([]); x = 0; }
        lines[lines.length - 1].push(wd); x += ww + sp;
      }
      if (lines.length * size * 1.08 <= ch * 0.8 && words.every((wd) => g.measureText(wd).width <= maxW)) break;
    }
    const lh = size * 1.08, sp = size * 0.26;
    let y = (ch - lines.length * lh) / 2 + size * 0.82;
    g.textBaseline = 'alphabetic';
    for (const ln of lines) {
      let x = pad;
      for (const wd of ln) {
        const lit = key && wd.toLowerCase().replace(/[.,!?:;"']/g, '') === key;
        g.fillStyle = lit ? '#E8C268' : '#FFFFFF'; g.fillText(wd, x, y); x += g.measureText(wd).width + sp;
      }
      y += lh;
    }
    const tex = new THREE.CanvasTexture(cv); tex.colorSpace = THREE.SRGBColorSpace;
    return new THREE.MeshBasicMaterial({ map: tex, toneMapped: false });
  }
  // 2026-12-01 (owner: "objects rather than text on the TV"): the thing the sentence names, its logo or icon big on a
  // glossy tile with its name under it
  async function thingTexture(w) {
    const sb = new THREE.Box3().setFromObject(screens.tv), aspect = (sb.max.x - sb.min.x) / Math.max(1e-6, sb.max.y - sb.min.y);
    const cw = 1600, ch = Math.round(cw / Math.max(1, aspect)), cv = document.createElement('canvas');
    cv.width = cw; cv.height = ch;
    const g = cv.getContext('2d');
    const bg = g.createRadialGradient(cw / 2, ch * 0.42, 40, cw / 2, ch * 0.5, cw * 0.7);
    bg.addColorStop(0, '#1B2A55'); bg.addColorStop(1, '#050913');
    g.fillStyle = bg; g.fillRect(0, 0, cw, ch);
    const ts = Math.round(ch * 0.5), tx = (cw - ts) / 2, ty = ch * 0.12, r = ts * 0.22;
    g.save(); g.shadowColor = 'rgba(0,0,0,0.55)'; g.shadowBlur = 40; g.shadowOffsetY = 18;
    const tg = g.createLinearGradient(tx, ty, tx, ty + ts); tg.addColorStop(0, '#2E3B63'); tg.addColorStop(1, '#121A33');
    g.fillStyle = tg; g.beginPath(); g.roundRect(tx, ty, ts, ts, r); g.fill(); g.restore();
    g.strokeStyle = 'rgba(232,194,104,0.85)'; g.lineWidth = 6; g.beginPath(); g.roundRect(tx, ty, ts, ts, r); g.stroke();
    const col = w.color || '#E8C268';
    let svg = String(w.icon).replace(/currentColor/g, col);
    if (!/fill=/.test(svg.slice(0, 200)) && /role="img"/.test(svg)) svg = svg.replace('<svg ', `<svg fill="${col}" `);
    const img = new Image(); img.src = 'data:image/svg+xml;charset=utf-8,' + encodeURIComponent(svg);
    try { await img.decode(); g.drawImage(img, tx + ts * 0.2, ty + ts * 0.2, ts * 0.6, ts * 0.6); } catch (e) {}
    try { await document.fonts.load('900 120px Poppins'); } catch (e) {}
    let size = 120; g.font = `900 ${size}px Poppins, sans-serif`;
    while (g.measureText(w.name).width > cw * 0.84 && size > 50) { size -= 6; g.font = `900 ${size}px Poppins, sans-serif`; }
    g.fillStyle = '#FFFFFF'; g.textAlign = 'center'; g.textBaseline = 'alphabetic';
    g.fillText(w.name, cw / 2, ty + ts + size * 1.25);
    const tex = new THREE.CanvasTexture(cv); tex.colorSpace = THREE.SRGBColorSpace;
    return new THREE.MeshBasicMaterial({ map: tex, toneMapped: false });
  }
  for (const [t, url] of (plan.tv || [])) {
    if (!screens.tv) break;
    if (!url) { tvAt.push([t, blank]); continue; }
    if (typeof url === 'object') { tvAt.push([t, await (url.icon ? thingTexture(url) : wordsTexture(url))]); continue; }
    const tex = await loader.loadAsync(url); tex.colorSpace = THREE.SRGBColorSpace;
    // cover the screen like the overlay does (object-fit: cover, top aligned)
    const sb = new THREE.Box3().setFromObject(screens.tv), sw = sb.max.x - sb.min.x, sh = sb.max.y - sb.min.y;
    const ia = tex.image.width / tex.image.height, sa = sw / sh;
    if (ia > sa) { tex.repeat.set(sa / ia, 1); tex.offset.set((1 - sa / ia) / 2, 0); } else { tex.repeat.set(1, ia / sa); tex.offset.set(0, 1 - ia / sa); }
    tvAt.push([t, new THREE.MeshBasicMaterial({ map: tex, toneMapped: false })]);
  }
  tvAt.sort((a, b) => a[0] - b[0]);

  // camera shots (plan.camera = [{at, shot: 'main'|'wide'|'close'|'screen'|{pos, target, lens}, dur}]): 'main' is the
  // plates' own shot; the others are real camera positions in the room; the camera travels between them (eased)
  const SHOTS = {
    main: { pos: c.pos, target: [c.pos[0], c.pos[1] + 1, c.pos[2]], lens: c.lens, shift: c.shift_y },
    wide: { pos: [0.35, -8.6, 2.75], target: [0.1, -1.2, 0.75], lens: 30, shift: 0 },
    // close (2026-11-27, owner's review: the TV's words were cut at the frame's edge in the close shot): Goli on the
    // right third, the camera turned a little left so the TV is out of the shot, never half a sentence
    close: { pos: [SEAT.x - 0.1, -4.1, 1.66], target: [SEAT.x - 0.58, -1.0, 1.4], lens: 55, shift: 0 },
    screen: { pos: [-1.6, -5.6, 2.4], target: [1.3, 0, 1.55], lens: 30, shift: 0 },   // over his shoulder when he stands at the screen
  };
  // the tall frame (owner 2026-12-01: "the same flow as long form... fast clips"): every shot has its 9:16 station,
  // each measured so the TV stays whole inside the phone crop above the caption band (1062-1205 px), Goli's head
  // starts under the band and the wall's top stays under the phone's top crop: main (straight), close (from his left,
  // the TV behind), wide (low and wide on the desk; when he is up, the camera follows him at 4.75 m), screen (him
  // standing at the front of the desk under the TV, his back to us, pointing up at it)
  const PORTRAIT = {
    main: { pos: [PX, -6.0, 2.36], target: [PX, -5.0, 2.36], lens: 64, shift: 0 },
    close: { pos: [-2.4, -4.5, 1.8], target: [-0.8, -0.95, 2.5], lens: 56, shift: 0 },
    wide: { pos: [-0.6, -5.0, 1.7], target: [-0.6, 1.0, 2.6], lens: 56, shift: 0 },
    screen: { pos: [-0.5, -7.5, 3.3], target: [-0.5, -1.5, 2.0], lens: 64, shift: 0 },
  };
  const walk = (plan.path || []).slice().sort((p1, p2) => p1.at - p2.at);
  const whereAt = (t) => {
    if (!walk.length) return [SEAT.x, SEAT.y];
    if (t <= walk[0].at) return [walk[0].x, walk[0].y];
    for (let i = 1; i < walk.length; i++) if (t <= walk[i].at) {
      const a = walk[i - 1], b = walk[i], f = (t - a.at) / Math.max(1e-6, b.at - a.at);
      return [a.x + (b.x - a.x) * f, a.y + (b.y - a.y) * f];
    }
    const e = walk[walk.length - 1]; return [e.x, e.y];
  };
  let nowT = 0;
  const portraitShot = (name) => {
    const st = PORTRAIT[name] || PORTRAIT.main;
    if (name !== 'wide') return st;
    const [gx, gy] = whereAt(nowT);
    if (Math.hypot(gx - SEAT.x, gy - SEAT.y) < 0.25) return st;      // still at his desk: the wide desk shot
    return { pos: [gx, gy - 4.75, 2.8], target: [gx, gy + 1.25, 1.8], lens: 50, shift: 0 };   // up: follow him
  };
  const shotOf = (s) => (portrait ? portraitShot(typeof s === 'string' ? s : 'main') : typeof s === 'string' ? SHOTS[s] || SHOTS.main : { shift: 0, ...s });
  const camKeys = (plan.camera || [{ at: 0, shot: 'main' }]).slice().sort((a, b) => a.at - b.at);
  const dir = (sh) => V(sh.target).sub(V(sh.pos)).normalize();
  function placeCamera(t) {
    nowT = t;
    let a = shotOf(camKeys[0].shot), b = a, f = 1;
    for (let k = 0; k < camKeys.length && camKeys[k].at <= t; k++) {
      a = k ? shotOf(camKeys[k - 1].shot) : shotOf(camKeys[k].shot); b = shotOf(camKeys[k].shot);
      f = ease((t - camKeys[k].at) / (camKeys[k].dur || 1.4));
    }
    const pos = V(a.pos).lerp(V(b.pos), f), d = dir(a).lerp(dir(b), f).normalize();
    const lens = a.lens + (b.lens - a.lens) * f, shift = a.shift + (b.shift - a.shift) * f;
    const bg = c.sensor / 2 / lens;
    cam.fov = (W >= H ? 2 * Math.atan(bg * H / W) : 2 * Math.atan(bg)) * 180 / Math.PI;
    cam.position.copy(pos); cam.lookAt(pos.clone().add(d));
    cam.setViewOffset(W, H, 0, -shift * Math.max(W, H), W, H);
    cam.updateProjectionMatrix();
  }

  // speed (owner 2026-11-26): the room's fixed pieces are drawn ONCE per camera position into a picture with its depth,
  // and every frame only lays that picture down (one draw, depth included so the desk still hides Goli's legs) and
  // draws what moves on top: Goli, the moving pieces, the shadows. When the camera moves, the picture is redrawn.
  const rt = new THREE.WebGLRenderTarget(W, H, { depthTexture: new THREE.DepthTexture(W, H), samples: 4 });
  rt.texture.colorSpace = THREE.SRGBColorSpace;
  const quadScene = new THREE.Scene(), quadCam = new THREE.OrthographicCamera(-1, 1, 1, -1, 0, 1);
  const quad = new THREE.Mesh(new THREE.PlaneGeometry(2, 2), new THREE.ShaderMaterial({
    uniforms: { tColor: { value: rt.texture }, tDepth: { value: rt.depthTexture } },
    vertexShader: 'varying vec2 vUv; void main(){ vUv = uv; gl_Position = vec4(position.xy, 0.0, 1.0); }',
    fragmentShader: 'uniform sampler2D tColor; uniform sampler2D tDepth; varying vec2 vUv; void main(){ gl_FragColor = texture2D(tColor, vUv); gl_FragDepth = texture2D(tDepth, vUv).x;\n#include <colorspace_fragment>\n}',
    depthTest: true, depthWrite: true }));
  quad.frustumCulled = false; quadScene.add(quad);
  let cacheKey = '';
  function draw() {
    cam.updateMatrixWorld();
    // the TV is part of the fixed room: a new picture on it draws the room again too (2026-11-27: it stayed stale)
    const key = cam.matrixWorld.elements.join(',') + '|' + cam.projectionMatrix.elements.join(',') + '|' + (screens.tv ? screens.tv.material.id : 0);
    if (key !== cacheKey) {                       // the camera moved: draw the fixed room again
      const shown = scene.children.map((c) => c.visible);
      scene.children.forEach((c) => { c.visible = c === room; });
      renderer.setRenderTarget(rt); renderer.render(scene, cam); renderer.setRenderTarget(null);
      scene.children.forEach((c, i) => { c.visible = shown[i]; });
      cacheKey = key;
    }
    room.visible = false;
    renderer.autoClear = true; renderer.render(quadScene, quadCam);
    renderer.autoClear = false; renderer.render(scene, cam); renderer.autoClear = true;
    room.visible = true;
  }

  const props = (plan.props || []).slice().sort((a, b) => a.at - b.at);
  const home = {}; for (const [k, g] of Object.entries(pieces)) home[k] = { p: g.position.clone(), r: g.rotation.y, x: g.rotation.x };
  function frame(t) {
    for (const [k, g] of Object.entries(pieces)) { g.rotation.set(home[k].x, home[k].r, 0); g.position.copy(home[k].p); }
    for (const pr of props) {
      const g = pieces[pr.piece]; if (!g || t < pr.at) continue;
      const f = ease((t - pr.at) / (pr.dur || 0.8));
      g.position.x += (pr.dx || 0) * f; g.position.z -= (pr.dy || 0) * f; g.rotation.y -= (pr.turn || 0) * Math.PI / 180 * f;
      // the lid: a positive tilt closes it onto the keys (never further than flat), a negative one opens it again
      let tilt = pr.tilt || 0;
      if (pr.piece === 'lid' && g.userData.close) tilt = Math.sign(tilt) * Math.min(Math.abs(tilt), g.userData.close);
      g.rotation.x -= tilt * Math.PI / 180 * f;
    }
    placeCamera(t);
    if (tvAt.length) { let m = blank; for (const [tt, mm] of tvAt) { if (tt > t) break; m = mm; } screens.tv.material = m; }
    goli(t);
    const hold = goli.holding(t);
    if (hold && pieces[hold.piece]) {             // the thing travels in his paw
      const g = pieces[hold.piece], m = goli.hand(hold.side);
      const palm = new THREE.Vector3(0, 0.12, 0).applyMatrix4(m);   // hand space (his scale is in the matrix)
      if (hold.piece === 'mug' && cup) {
        // held by the handle: the handle points from the cup back to his paw, the cup on the inside of the paw; near
        // his mouth it tips toward him (the rim to the lips, never the cup through his face)
        const body = goli.mouth(), toward = body.clone().sub(palm).setY(0);
        const inward = toward.lengthSq() > 1e-6 ? toward.normalize() : new THREE.Vector3(0, 0, -1);
        const yaw = Math.atan2(-inward.x, -inward.z) - Math.atan2(cup.dir.x, cup.dir.z) + home.mug.r;
        const tip = goli.sipping(t) * 0.55;                  // radians at the lips
        const q = new THREE.Quaternion().setFromAxisAngle(new THREE.Vector3(0, 1, 0), yaw);
        const axis = new THREE.Vector3().crossVectors(inward, new THREE.Vector3(0, 1, 0)).normalize();
        q.premultiply(new THREE.Quaternion().setFromAxisAngle(axis, -tip));  // its top toward his lips
        g.quaternion.copy(q);
        g.position.copy(palm).sub(cup.grip.clone().applyQuaternion(q));
      } else {
        g.position.copy(palm).add(new THREE.Vector3(0, -0.05, 0)); g.rotation.set(0, home[hold.piece].r, 0);
      }
    }
    draw();
  }
  frame(0);
  frame.mainShot = (t) => { let k = camKeys[0]; for (const c2 of camKeys) { if (c2.at > t) break; k = c2; }
    return k.shot === 'main' && (k === camKeys[0] || t - k.at >= (k.dur || 1.4)); };
  frame.camera = cam; frame.pieces = pieces; frame.renderer = renderer; frame.scene = scene;
  return frame;
}
