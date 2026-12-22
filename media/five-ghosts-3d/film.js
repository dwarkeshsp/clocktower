// The film: everything on screen is a function of time, so play, scrub and frame-by-frame export all give the same picture.
{
const S = STORY, ID = S.id, TAU = Math.PI * 2, RING = 6.2, $ = q => document.querySelector(q);
const clamp = (x, a = 0, b = 1) => Math.min(b, Math.max(a, x)), lerp = (a, b, k) => a + (b - a) * k;
const ss = (a, b, x) => { x = clamp((x - a) / (b - a)); return x * x * (3 - 2 * x); };
const V = (x, y, z) => new THREE.Vector3(x, y, z), C = h => new THREE.Color(h);
const A = (deg, r, h = 0) => V(r * Math.sin(deg * TAU / 360), h, -r * Math.cos(deg * TAU / 360));   // clockwise from the tower
let seed = 11; const rnd = (a = 0, b = 1) => (seed = seed * 16807 % 2147483647, a + (b - a) * seed / 2147483647);
const still = matchMedia('(prefers-reduced-motion: reduce)').matches;

let renderer;
try { renderer = new THREE.WebGLRenderer({ antialias: true, preserveDrawingBuffer: location.hash === '#export' }); }
catch (e) { $('#card p').textContent = 'This film is drawn with WebGL, which this browser has turned off.'; throw e; }
renderer.shadowMap.enabled = true; renderer.shadowMap.type = THREE.PCFSoftShadowMap;
renderer.toneMapping = THREE.ACESFilmicToneMapping; $('#stage').append(renderer.domElement);
const scene = new THREE.Scene(), camera = new THREE.PerspectiveCamera(45, 1, .1, 260);
scene.fog = new THREE.Fog('#000', 18, 90);

// ---------- textures ----------
const canvasTex = (w, h, draw, srgb = true) => { const c = document.createElement('canvas'); c.width = w; c.height = h; draw(c.getContext('2d'), w, h);
  const t = new THREE.CanvasTexture(c); if (srgb) t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = 8; return t; };
const glowTex = canvasTex(128, 128, (g) => { const r = g.createRadialGradient(64, 64, 0, 64, 64, 64);
  [[0, 1], [.12, .75], [.3, .28], [.6, .07], [1, 0]].forEach(([s, a]) => r.addColorStop(s, `rgba(255,255,255,${a})`)); g.fillStyle = r; g.fillRect(0, 0, 128, 128); });
const plazaDraw = bump => (g, w) => {
  const m = w / 2, u = w / 26; g.fillStyle = bump ? '#222' : '#2b2733'; g.fillRect(0, 0, w, w); g.translate(m, m); seed = 5;
  for (let r = 1.5; r < 13; r += .46) for (let n = Math.round(r * TAU / .62), i = 0; i < n; i++) {
    const a = (i + (r * 7 % 1)) / n * TAU, s = rnd(.75, 1.1), l = rnd(38, 58);
    g.save(); g.rotate(a); g.translate(0, -r * u); g.fillStyle = bump ? `hsl(0 0% ${l + 30}%)` : `hsl(${rnd(245, 290)} ${rnd(4, 12)}% ${l}%)`;
    g.beginPath(); g.roundRect(-.27 * u * s, -.19 * u, .54 * u * s, .38 * u, .1 * u); g.fill(); g.restore();
  }
  g.lineWidth = .1 * u; g.strokeStyle = bump ? '#fff' : '#d9ac55';
  for (const r of [4.55, 5.2]) { g.beginPath(); g.arc(0, 0, r * u, 0, TAU); g.stroke(); }
  g.fillStyle = bump ? '#fff' : '#e6bb63'; g.textAlign = 'center'; g.textBaseline = 'middle'; g.font = `600 ${.62 * u}px Georgia,serif`;
  for (let i = 0; i < 60; i++) { g.save(); g.rotate(i / 60 * TAU); g.fillRect(-.03 * u, -5.12 * u, .06 * u, .24 * u);
    if (i % 6 === 0) { g.fillStyle = bump ? '#222' : '#2b2733'; g.beginPath(); g.arc(0, -4.87 * u, .5 * u, 0, TAU); g.fill(); g.fillStyle = bump ? '#fff' : '#e6bb63';
      g.fillText(['X', 'I', 'II', 'III', 'IV', 'V', 'VI', 'VII', 'VIII', 'IX'][i / 6], 0, -4.85 * u); } g.restore(); }
};
const stoneTex = canvasTex(256, 256, (g, w) => { g.fillStyle = '#777'; g.fillRect(0, 0, w, w); seed = 3;
  for (let y = 0, k = 0; y < 256; y += 32, k++) for (let x = -32; x < 256; x += 64) { const l = rnd(48, 66); g.fillStyle = `hsl(260 5% ${l}%)`; g.fillRect(x + (k % 2) * 32 + 1.5, y + 1.5, 61, 29); } });
stoneTex.wrapS = stoneTex.wrapT = THREE.RepeatWrapping;
const dialTex = canvasTex(512, 512, (g) => { const r = g.createRadialGradient(256, 256, 30, 256, 256, 256); r.addColorStop(0, '#fff3cf'); r.addColorStop(1, '#eebc62');
  g.fillStyle = r; g.beginPath(); g.arc(256, 256, 254, 0, TAU); g.fill(); g.translate(256, 256); g.fillStyle = g.strokeStyle = '#2a1a12'; g.lineWidth = 9; g.beginPath(); g.arc(0, 0, 244, 0, TAU); g.stroke();
  g.lineWidth = 3; g.beginPath(); g.arc(0, 0, 168, 0, TAU); g.stroke(); g.font = '600 56px Georgia,serif'; g.textAlign = 'center'; g.textBaseline = 'middle';
  ['XII', 'I', 'II', 'III', 'IIII', 'V', 'VI', 'VII', 'VIII', 'IX', 'X', 'XI'].forEach((n, i) => { g.save(); g.rotate(i / 12 * TAU); g.fillText(n, 0, -204); g.restore(); }); });

// ---------- sky and light ----------
const sky = new THREE.ShaderMaterial({ side: THREE.BackSide, depthWrite: false, fog: false,
  uniforms: { top: { value: C(0) }, mid: { value: C(0) }, low: { value: C(0) }, stars: { value: 1 }, t: { value: 0 } },
  vertexShader: 'varying vec3 d;void main(){d=normalize(position);gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);}',
  fragmentShader: `varying vec3 d;uniform vec3 top,mid,low;uniform float stars,t;
  float h(vec3 p){return fract(sin(dot(p,vec3(12.9,78.2,37.7)))*43758.5);}
  float n(vec2 p){vec2 i=floor(p),f=fract(p);f=f*f*(3.-2.*f);return mix(mix(h(i.xyy),h((i+vec2(1,0)).xyy),f.x),mix(h((i+vec2(0,1)).xyy),h((i+1.).xyy),f.x),f.y);}
  void main(){vec3 v=normalize(d);float y=max(v.y,0.);vec3 c=mix(low,mid,smoothstep(0.,.28,y));c=mix(c,top,smoothstep(.2,.8,y));
  vec2 q=v.xz/(y+.12);float cl=n(q*1.1+t*.012)*.6+n(q*2.7-t*.017)*.3+n(q*6.)*.12;c=mix(c,mix(low,mid,.35)*1.12,smoothstep(.52,.85,cl)*.65*smoothstep(.02,.2,y));
  vec3 g=floor(v*150.);float s=step(.9972,h(g))*(1.-smoothstep(.1,.5,length(fract(v*150.)-.5)));c+=s*stars*smoothstep(.05,.3,y)*(.6+.4*sin(t*2.+h(g)*90.))*(1.-smoothstep(.45,.65,cl));
  gl_FragColor=vec4(c,1.);
  #include <colorspace_fragment>
  }` });
scene.add(new THREE.Mesh(new THREE.SphereGeometry(200, 32, 20), sky));
const hemi = new THREE.HemisphereLight(), key = new THREE.DirectionalLight(); scene.add(hemi, key, key.target);
key.castShadow = true; key.shadow.mapSize.set(2048, 2048); key.shadow.bias = -.0006; key.shadow.normalBias = .03;
Object.assign(key.shadow.camera, { left: -17, right: 17, top: 17, bottom: -17, near: 5, far: 90 });
const PAL = {   // top, mid, low sky; fog; hemisphere sky, ground, strength; key colour, strength, position; windows; stars
  night: ['#080a24', '#1a2356', '#3d4c86', '#1c2550', '#7088d8', '#2a2038', 1.15, '#a9c0ff', 1.9, V(-16, 24, 6), 1, 1],
  day:   ['#3d6fae', '#8fb4cf', '#f2cf9c', '#c9b79f', '#cfe0ff', '#80664e', 1.5, '#ffdca4', 3.3, V(18, 20, 12), .12, 0],
  storm: ['#2a2550', '#5a4a7c', '#c07a72', '#5d4a70', '#a594d6', '#4a3340', 1.2, '#ffab7a', 2.2, V(17, 13, 10), .75, .15],
  dawn:  ['#4d78b8', '#e8a99a', '#ffdf9e', '#e0ab91', '#ffe0cf', '#8a6350', 1.55, '#ffd08c', 3.4, V(13, 13, -15), .1, 0],
};
const PK = [[0, 'night'], [17, 'night'], [20, 'day'], [30.5, 'day'], [33.4, 'night'], [40.8, 'night'], [43.6, 'day'], [52.4, 'day'], [55, 'night'], [58.8, 'night'],
  [61.4, 'day'], [71.8, 'day'], [74.4, 'night'], [79, 'night'], [82, 'storm'], [90, 'storm'], [97, 'night'], [113.2, 'night'], [119.5, 'dawn'], [200, 'dawn']];
for (const k in PAL) PAL[k] = PAL[k].map(v => typeof v === 'string' ? C(v) : v);
const mix = (a, b, k) => typeof a === 'number' ? lerp(a, b, k) : a.clone().lerp(b, k);
const palette = t => { let i = PK.length - 1; while (i && PK[i][0] > t) i--; const [a, p] = PK[i], [b, q] = PK[i + 1] || PK[i], k = ss(a, b, t); return PAL[p].map((v, j) => mix(v, PAL[q][j], k)); };
const sprite = (col, size, x, y, z, o = 1, fog = false) => { const s = new THREE.Sprite(new THREE.SpriteMaterial({ map: glowTex, color: col, blending: THREE.AdditiveBlending, depthWrite: false, transparent: true, opacity: o, fog })); s.scale.setScalar(size); s.position.set(x, y, z); return s; };
const moon = new THREE.Group(), sun = sprite('#ffca80', 70, 26, 8, -110); scene.add(moon, sun);
moon.position.set(-42, 52, -120); const disc = new THREE.Mesh(new THREE.CircleGeometry(6.5, 48), new THREE.MeshBasicMaterial({ color: '#f5efd8', fog: false, transparent: true })); moon.add(disc, sprite('#9db4ff', 52, 0, 0, -1, .8));

// ---------- the village ----------
const std = (color, o = {}) => new THREE.MeshStandardMaterial({ color, roughness: .85, ...o });
const mesh = (geo, mat, x = 0, y = 0, z = 0, p = scene) => { const m = new THREE.Mesh(geo, mat); m.position.set(x, y, z); m.castShadow = m.receiveShadow = true; p.add(m); return m; };
const box = new THREE.BoxGeometry(1, 1, 1);
const ground = mesh(new THREE.CircleGeometry(130, 64), std('#3e4a35', { roughness: 1 }), 0, -.02, 0); ground.rotation.x = -Math.PI / 2; ground.castShadow = false;
const plaza = mesh(new THREE.CircleGeometry(12.6, 96), std('#fff', { map: canvasTex(2048, 2048, plazaDraw(false)), bumpMap: canvasTex(1024, 1024, plazaDraw(true), false), bumpScale: 3, roughness: .72 }), 0, .01, 0); plaza.rotation.x = -Math.PI / 2; plaza.castShadow = false;
const kinds = { wall: [], beam: [], glass: [], roof: [], stone: [], pine: [], trunk: [] };   // instanced: matrix + colour
const M = (parent, x, y, z, sx, sy, sz, ry = 0, rz = 0) => parent.clone().multiply(new THREE.Matrix4().compose(V(x, y, z), new THREE.Quaternion().setFromEuler(new THREE.Euler(0, ry, rz)), V(sx, sy, sz)));
const put = (k, m, c) => kinds[k].push([m, C(c)]);
seed = 23;
for (let deg = 32; deg <= 328; deg += 18.5) {
  if (Math.abs(deg - 180) < 24) continue;
  const p = A(deg, rnd(15.4, 17), 0), w = rnd(3.6, 4.5), d = rnd(3.4, 4.4), h1 = rnd(2.1, 2.6), h2 = rnd(1.8, 2.3), rh = rnd(1.9, 2.7);
  const base = new THREE.Matrix4().makeRotationY(-deg * TAU / 360 + rnd(-.1, .1)).setPosition(p), wall = ['#e9d8b8', '#d9c39c', '#e6c9b0', '#cfc4b0', '#dcb58c'][rnd(0, 5) | 0], ov = .28, dark = '#3b2820';
  put('stone', M(base, 0, .25, 0, w + .12, .5, d + .12), '#8d8796'); put('wall', M(base, 0, h1 / 2 + .2, 0, w, h1, d), wall); put('wall', M(base, 0, h1 + h2 / 2, 0, w + ov * 2, h2, d + ov * 2), wall);
  put('roof', M(base, 0, h1 + h2 - .04, 0, w + ov * 2 + .7, rh, d + ov * 2 + .6), ['#8c4636', '#6c4f6b', '#7d5138', '#5a5872'][rnd(0, 4) | 0]);
  const zf = d / 2 + ov + .03, W = w + ov * 2, bx = (x, y, sx, sy, rz = 0, z = zf) => put('beam', M(base, x, y, z, sx, sy, .1, 0, rz), dark);
  bx(0, h1 + .08, W + .1, .2); bx(0, h1 + h2 - .08, W + .1, .16); for (const s of [-1, 1]) { bx(s * (W / 2 - .06), h1 + h2 / 2, .16, h2); bx(s * W * .19, h1 + h2 / 2, .1, h2); bx(s * W * .345, h1 + h2 * .5, .1, h2 * .98, s * .5); bx(s * (w / 2 - .06), h1 / 2 + .2, .16, h1, 0, d / 2 + .03); }
  bx(0, h1 + h2 + rh * .36, .12, rh * .74); bx(0, h1 + h2 + rh * .4, W * .55, .12);
  const lit = () => rnd() < .78 ? '#ffb95c' : '#3a4468', win = (x, y, sx, sy, z) => { put('glass', M(base, x, y, z, sx, sy, .06), lit()); put('beam', M(base, x, y, z + .03, .05, sy, .05), dark); put('beam', M(base, x, y, z + .03, sx, .05, .05), dark); put('beam', M(base, x, y - sy / 2 - .05, z + .04, sx + .2, .09, .16), dark); };
  win(0, h1 + h2 / 2, W * .26, h2 * .5, zf); win(-w * .28, h1 * .56 + .1, w * .22, h1 * .36, d / 2 + .04); win(w * .28, h1 * .56 + .1, w * .22, h1 * .36, d / 2 + .04);
  put('beam', M(base, 0, .85, d / 2 + .04, .85, 1.7, .1), '#5b3a26'); put('stone', M(base, W * .3, h1 + h2 + rh * .7, -d * .1, .55, rh * 1.1, .55), '#9a7f78');
}
for (let i = 0; i < 90; i++) { const deg = rnd(0, 360), r = rnd(23, 60), s = rnd(2.4, 5); if (Math.abs(deg - 180) < 20 && r < 44) continue; const m = new THREE.Matrix4().setPosition(A(deg, r));
  put('trunk', M(m, 0, s * .15, 0, .3, s * .5, .3), '#3a2a24'); for (let k = 0; k < 3; k++) put('pine', M(m, 0, s * (.5 + k * .32), 0, s * (.36 - k * .09), s * .62, s * (.36 - k * .09), rnd(0, 3)), ['#26432f', '#2d4a3a', '#1f3a33'][k]); }
const gable = new THREE.BufferGeometry(); { const a = [-.5, 0, .5], b = [.5, 0, .5], c = [0, 1, .5], d = [-.5, 0, -.5], e = [.5, 0, -.5], f = [0, 1, -.5];
  gable.setAttribute('position', new THREE.Float32BufferAttribute([a, b, c, e, d, f, b, e, f, b, f, c, d, a, c, d, c, f, a, d, e, a, e, b].flat(), 3)); gable.computeVertexNormals(); }
const glass = new THREE.MeshStandardMaterial({ color: '#fff', emissive: '#fff', roughness: .3 });   // each pane's own colour drives its glow
glass.onBeforeCompile = s => { s.fragmentShader = s.fragmentShader.replace('#include <emissivemap_fragment>', 'totalEmissiveRadiance*=vColor*step(.5,vColor.r)*1.9;'); };
const instMat = { wall: std('#fff'), beam: std('#fff'), glass, roof: std('#fff', { roughness: .95, flatShading: true }), stone: std('#fff', { map: stoneTex }), pine: std('#fff', { flatShading: true }), trunk: std('#fff') };
const instGeo = { roof: gable, pine: new THREE.ConeGeometry(1, 1, 8), trunk: new THREE.CylinderGeometry(.5, .6, 1, 6) };
for (const k in kinds) { const m = new THREE.InstancedMesh(instGeo[k] || box, instMat[k], kinds[k].length); kinds[k].forEach(([a, c], i) => { m.setMatrixAt(i, a); m.setColorAt(i, c); }); m.castShadow = k !== 'glass'; m.receiveShadow = true; m.frustumCulled = false; scene.add(m); }
for (let i = 0; i < 16; i++) { const m = mesh(new THREE.SphereGeometry(rnd(16, 28), 20, 10), std('#2f3d38', { roughness: 1 })); m.position.copy(A(i * 22.5 + rnd(-6, 6), rnd(84, 104), rnd(-13, -7))); m.scale.y = rnd(.6, 1.1); m.castShadow = false; }

// clock tower
const tower = new THREE.Group(), hands = []; tower.position.set(0, 0, -18); scene.add(tower);
{ const st = t => { const x = stoneTex.clone(); x.repeat.set(...t); x.needsUpdate = true; return std('#a79fb4', { map: x }); }, slate = std('#4a4668', { flatShading: true }), trim = std('#8a8098'), gold = std('#d9a441', { metalness: .7, roughness: .35 }), dark = std('#15101f');
  mesh(box, st([2, 5]), 0, 6, 0, tower).scale.set(4.4, 12, 4.4); mesh(box, trim, 0, .5, 0, tower).scale.set(5.2, 1, 5.2);
  for (const [y, s] of [[4.2, 4.8], [8.2, 4.8], [12.1, 5.2], [15.7, 4.7]]) mesh(box, trim, 0, y, 0, tower).scale.set(s, .34, s);
  for (const x of [-1, 1]) for (const z of [-1, 1]) { mesh(box, st([.5, 6]), x * 2.15, 6, z * 2.15, tower).scale.set(.8, 12.2, .8); mesh(box, trim, x * 1.75, 13.9, z * 1.75, tower).scale.set(.75, 3.5, .75);
    mesh(new THREE.ConeGeometry(.6, 1.9, 4), slate, x * 2.05, 16.7, z * 2.05, tower).rotation.y = Math.PI / 4; }
  mesh(new THREE.ConeGeometry(3.05, 6.6, 4), slate, 0, 19.1, 0, tower).rotation.y = Math.PI / 4; mesh(new THREE.SphereGeometry(.22, 12, 8), gold, 0, 22.5, 0, tower); mesh(box, gold, 0, 23.1, 0, tower).scale.set(.07, 1.2, .07); mesh(box, gold, 0, 23.2, 0, tower).scale.set(.6, .07, .07);
  tower.bell = mesh(new THREE.LatheGeometry([[0, 1.3], [.3, 1.25], [.45, .9], [.55, .4], [.85, 0], [.8, -.05]].map(p => new THREE.Vector2(...p)), 20), gold, 0, 13.6, 0, tower); tower.bell.material = std('#b98a3c', { metalness: .6, roughness: .4, side: THREE.DoubleSide });
  tower.dial = mesh(new THREE.CircleGeometry(1.65, 48), new THREE.MeshStandardMaterial({ map: dialTex, emissiveMap: dialTex, emissive: '#fff', roughness: .6 }), 0, 10.1, 2.25, tower); mesh(new THREE.TorusGeometry(1.7, .13, 10, 48), gold, 0, 10.1, 2.25, tower);
  tower.glow = sprite('#ffbf66', 8, 0, 10.1, 2.8, .4); tower.add(tower.glow);
  for (const [l, w] of [[.85, .13], [1.25, .08]]) { const h = new THREE.Group(); h.position.set(0, 10.1, 2.32 + w / 4); mesh(box, dark, 0, l / 2 - .12, 0, h).scale.set(w, l, .03); tower.add(h); hands.push(h); }
  for (const y of [2.4, 6.4]) { const g = mesh(box, glass, 0, y, 2.23, tower); g.scale.set(.6, 1.3, .05); g.material = new THREE.MeshStandardMaterial({ color: '#ffb95c', emissive: '#ff9d3c' }); tower['w' + y] = g; }
}
const lamps = [];
[54, 126, 234, 306].forEach(d => { const p = A(d, 10.2), post = std('#1d1a26', { metalness: .5, roughness: .5 }); mesh(new THREE.CylinderGeometry(.06, .11, 3, 8), post, p.x, 1.5, p.z); mesh(new THREE.ConeGeometry(.3, .3, 6), post, p.x, 3.5, p.z);
  const g = sprite('#ffb45e', 2.6, p.x, 3.15, p.z), l = new THREE.PointLight('#ff9e4a', 30, 16, 1.7), b = new THREE.Mesh(new THREE.SphereGeometry(.15, 10, 8), new THREE.MeshBasicMaterial({ color: '#ffd9a0' })); b.position.set(p.x, 3.18, p.z); l.position.set(p.x * .93, 3.1, p.z * .93); scene.add(g, l, b); lamps.push([g, l]); });

// dais, seats and the counting hand
const pale = std('#a9a0b5', { map: stoneTex });
mesh(new THREE.CylinderGeometry(1.25, 1.35, .22, 40), pale, 0, .11, 0); mesh(new THREE.CylinderGeometry(.95, 1.02, .16, 40), pale, 0, .3, 0);
for (let i = 0; i < 10; i++) { const p = A(i * 36, RING); mesh(new THREE.CylinderGeometry(.72, .8, .18, 24), pale, p.x, .09, p.z); }
const hand = new THREE.Group(); scene.add(hand);
{ const s = new THREE.Shape(); [[-.1, 1.2], [-.16, 2.5], [-.42, 2.95], [-.12, 3.35], [0, 4.3], [.12, 3.35], [.42, 2.95], [.16, 2.5], [.1, 1.2]].forEach((p, i) => i ? s.lineTo(...p) : s.moveTo(...p));
  const g = new THREE.ExtrudeGeometry(s, { depth: .07, bevelEnabled: true, bevelSize: .025, bevelThickness: .02, bevelSegments: 1 }); hand.m = mesh(g, std('#e2ac45', { metalness: .55, roughness: .32, emissive: '#c07a1c' }), 0, .06, 0, hand); hand.m.rotation.x = -Math.PI / 2; hand.glow = sprite('#ffcf70', 1.6, 0, .3, -4.1, 0); hand.add(hand.glow); }

// ---------- the players ----------
const NOISE = `float hh(vec3 p){return fract(sin(dot(p,vec3(127.1,311.7,74.7)))*43758.5);}
float nn(vec3 p){vec3 i=floor(p),f=fract(p);f=f*f*(3.-2.*f);return mix(mix(mix(hh(i),hh(i+vec3(1,0,0)),f.x),mix(hh(i+vec3(0,1,0)),hh(i+vec3(1,1,0)),f.x),f.y),mix(mix(hh(i+vec3(0,0,1)),hh(i+vec3(1,0,1)),f.x),mix(hh(i+vec3(0,1,1)),hh(i+1.),f.x),f.y),f.z);}
`;
function solid(color, burn, o = {}) {   // a standard material that can burn away
  const m = std(color, o); m.customProgramCacheKey = () => 'burn';
  m.onBeforeCompile = s => { s.uniforms.uBurn = burn;
    s.vertexShader = 'varying vec3 vW;\n' + s.vertexShader.replace('#include <project_vertex>', '#include <project_vertex>\nvW=(modelMatrix*vec4(transformed,1.)).xyz;');
    s.fragmentShader = 'varying vec3 vW;uniform float uBurn;\n' + NOISE + s.fragmentShader.replace('#include <emissivemap_fragment>', `if(uBurn>0.){float b=nn(vW*7.)*.45+nn(vW*17.)*.2+(2.3-vW.y)*.16;float e=b-uBurn*1.12;if(e<0.)discard;totalEmissiveRadiance+=vec3(2.,.5,.08)*(1.-smoothstep(0.,.07,e));}`); };
  return m;
}
const spirit = (inner, rim, additive) => new THREE.ShaderMaterial({ transparent: true, depthWrite: !additive, blending: additive ? THREE.AdditiveBlending : THREE.NormalBlending,
  uniforms: { o: { value: 0 }, t: { value: 0 }, base: { value: 0 }, a: { value: C(inner) }, b: { value: C(rim) }, body: { value: additive ? .16 : .93 } },
  vertexShader: `uniform float t,base;varying vec3 n,v;varying float h;void main(){vec4 w=modelMatrix*vec4(position,1.);h=w.y-base;float k=1.-smoothstep(0.,1.5,h);w.x+=sin(h*5.+t*2.2)*.09*k;w.z+=cos(h*4.+t*1.9)*.09*k;n=normalize(normalMatrix*normal);vec4 m=viewMatrix*w;v=-m.xyz;gl_Position=projectionMatrix*m;}`,
  fragmentShader: `uniform float o,body;uniform vec3 a,b;varying vec3 n,v;varying float h;void main(){float f=pow(1.-abs(dot(normalize(n),normalize(v))),1.7);gl_FragColor=vec4(mix(a,b,f),(body+f*.9)*o*smoothstep(-.02,.75,h));
  #include <colorspace_fragment>
  }` });
const G = {   // shared shapes
  cloak: (() => { const g = new THREE.LatheGeometry([[.66, 0], [.64, .05], [.56, .4], [.46, .8], [.36, 1.15], [.29, 1.38], [.17, 1.52], [0, 1.54]].map(p => new THREE.Vector2(...p)), 48), p = g.attributes.position;
    for (let i = 0; i < p.count; i++) { const x = p.getX(i), y = p.getY(i), z = p.getZ(i), a = Math.atan2(x, z), k = 1 + .075 * Math.sin(a * 9) * clamp(1.2 - y); p.setXYZ(i, x * k, y, z * k * .9); } g.computeVertexNormals(); return g; })(),
  cape: new THREE.LatheGeometry([[.47, .98], [.42, 1.16], [.33, 1.36], [.2, 1.54]].map(p => new THREE.Vector2(...p)), 32), head: new THREE.SphereGeometry(.25, 28, 20), ball: new THREE.SphereGeometry(1, 16, 12),
  sleeve: new THREE.CylinderGeometry(.085, .15, .56, 12).translate(0, -.28, 0), cyl: new THREE.CylinderGeometry(1, 1, 1, 28), cone: new THREE.ConeGeometry(1, 1, 24), ring: new THREE.TorusGeometry(1, .12, 8, 28),
  hood: new THREE.SphereGeometry(.315, 26, 18, 0, TAU, 0, 1.92).rotateX(-1.02), dome: new THREE.SphereGeometry(1, 24, 12, 0, TAU, 0, Math.PI / 2), horn: (() => { const g = new THREE.TorusGeometry(.2, .055, 8, 14, 1.5), p = g.attributes.position;   // tapers to a point
    for (let i = 0; i < p.count; i++) { const a = Math.atan2(p.getY(i), p.getX(i)), k = 1 - clamp(a / 1.5) * .92, x = Math.cos(a) * .2, y = Math.sin(a) * .2; p.setXYZ(i, x + (p.getX(i) - x) * k, y + (p.getY(i) - y) * k, p.getZ(i) * k); } g.computeVertexNormals(); return g; })() };
function build(p, mat) {   // one figure, facing +z; mat(kind, colour, options) supplies materials, so bodies, ghosts and the Imp's shade share it
  const g = new THREE.Group(), head = new THREE.Group(); head.position.y = 1.72; g.add(head);
  const add = (par, geo, kind, col, x, y, z, sx = 1, sy = sx, sz = sx, o) => { const m = new THREE.Mesh(geo, mat(kind, col, o)); m.position.set(x, y, z); m.scale.set(sx, sy, sz); m.castShadow = kind !== 'eye'; m.receiveShadow = true; par.add(m); return m; };
  const dark = '#' + C(p.cloak).multiplyScalar(.5).getHexString(), gold = ['cloth', '#e0a93f', undefined], metal = { metalness: .7, roughness: .3 };
  add(g, G.cloak, 'main', p.cloak, 0, 0, 0); add(g, G.cape, 'cloth', dark, 0, 0, 0, 1, 1, .95); add(head, G.head, 'skin', p.skin, 0, 0, 0, 1, 1.12, 1); if (p.hat !== 'none') add(head, G.ball, 'skin', p.skin, 0, -.03, .26, .045, .05, .05);
  const eyes = [-1, 1].map(s => add(head, G.ball, 'eye', '#1a1016', s * .095, .045, .222, .032, .046, .025));
  const arms = [-1, 1].map(s => { const a = new THREE.Group(); a.position.set(s * .3, 1.33, 0); add(a, G.sleeve, 'main', p.cloak, 0, 0, 0); add(a, G.ball, 'skin', p.skin, 0, -.6, 0, .078, .095, .06); g.add(a); return a; });
  const H = (...a) => add(head, ...a);
  ({
    bowler() { H(G.dome, 'cloth', '#20202c', 0, .12, 0, .25, .25, .25); H(G.cyl, 'cloth', '#20202c', 0, .12, 0, .37, .03, .37); for (const s of [-1, 1]) add(g, G.cone, 'cloth', '#f4f0e6', s * .075, 1.45, .29, .055, .13, .04).rotation.z = s * Math.PI / 2; },
    mayor() { H(G.cyl, 'cloth', '#1d2547', 0, .38, 0, .235, .46, .235); H(G.cyl, 'cloth', '#1d2547', 0, .15, 0, .38, .035, .38); H(G.cyl, ...gold, 0, .22, 0, .242, .08, .242); const c = add(g, G.ring, 'cloth', '#e8b445', 0, 1.22, .13, .29, .3, .29, metal); c.rotation.x = -.42; add(g, G.ball, 'cloth', '#f3c75c', 0, .95, .43, .1, .1, .035, metal); },
    cap() { H(G.cone, 'cloth', '#2f5e3a', 0, .24, -.02, .28, .4, .33).rotation.x = -.25; H(G.cyl, 'cloth', '#254b30', 0, .1, .03, .29, .04, .38); H(G.ball, 'cloth', '#d8453c', .23, .3, -.08, .025, .24, .06).rotation.z = -.4; const b = add(g, G.cyl, 'cloth', '#7a5230', 0, 1.15, -.37, .035, 1.3, .035); b.rotation.z = .7; add(g, G.ring, 'cloth', '#9aa3ad', .27, 1.46, -.37, .28, .12, .28, metal).rotation.z = -.87; },
    hood() { H(G.hood, 'cloth', dark, 0, .02, -.02, 1.02, 1.1, 1.05); const v = add(g, G.ball, 'glow', '#7dff6a', .2, .84, .44, .06, .085, .06); v.name = 'vial'; },
    deerstalker() { H(G.dome, 'cloth', '#7c5527', 0, .07, 0, .275, .26, .275); for (const s of [-1, 1]) { H(G.ball, 'cloth', '#66441e', 0, .09, s * .25, .17, .025, .16); H(G.ball, 'cloth', '#7c5527', s * .255, -.03, -.01, .045, .16, .11); } H(G.ball, 'cloth', '#66441e', 0, .34, 0, .04); H(G.cyl, 'cloth', '#3b2418', .08, -.13, .32, .014, .16, .014).rotation.x = 1.2; H(G.cyl, 'cloth', '#3b2418', .08, -.13, .4, .034, .08, .034); },
    beard() { H(G.hood, 'cloth', '#5c3f2a', 0, .02, -.02, 1.05, 1.12, 1.08); const b = H(G.cone, 'cloth', '#c9c0b2', 0, -.27, .14, .19, .48, .12); b.rotation.x = Math.PI - .15; H(G.ball, 'cloth', '#c9c0b2', 0, -.09, .23, .12, .035, .05); },
    glasses() { H(G.dome, 'cloth', '#8b8f99', 0, .03, -.03, .275, .27, .27); H(G.ball, 'cloth', '#8b8f99', 0, .3, -.12, .13); for (const s of [-1, 1]) H(G.ring, 'cloth', '#e0b04a', s * .1, .045, .25, .075, .075, .075, metal); add(arms[0], box, 'cloth', '#8a3434', .02, -.6, .1, .34, .42, .1); add(arms[0], box, 'cloth', '#efe6cf', .035, -.6, .1, .33, .38, .07); },
    bonnet() { const b = H(G.ring, 'cloth', '#fffaf2', 0, .03, -.02, .31, .33, .8); H(G.hood, 'cloth', '#f7ece2', 0, .02, -.03, 1, 1.08, 1.05); for (const s of [-1, 1]) add(g, G.cone, 'cloth', '#d99aa0', s * .08, 1.45, .29, .055, .13, .04).rotation.z = s * Math.PI / 2; },
    wide() { H(G.cyl, 'cloth', '#191a3a', 0, .15, 0, .5, .03, .46); H(G.cone, 'cloth', '#191a3a', 0, .38, 0, .27, .5, .27); H(G.cyl, 'cloth', '#8f94e8', 0, .2, 0, .25, .06, .25); },
    top() { H(G.cyl, 'cloth', '#24141c', 0, .42, 0, .24, .56, .24); H(G.cyl, 'cloth', '#24141c', 0, .15, 0, .37, .035, .37); H(G.cyl, 'cloth', '#b03a48', 0, .22, 0, .246, .08, .246); for (const s of [-1, 1]) H(G.cone, 'cloth', '#3a2320', s * .08, -.085, .245, .035, .19, .03).rotation.z = s * 1.9; H(G.ring, 'cloth', '#e0b04a', .1, .045, .25, .07, .07, .07, metal); },
    none() {},
  })[p.hat]();
  let horns = []; if (p.hat === 'bonnet' || p.hat === 'none') horns = [-1, 1].map(s => { const h = new THREE.Group(); const m = add(h, G.horn, 'cloth', '#3a0d12', -.2, 0, 0); h.position.set(s * .15, .22, .04); h.rotation.y = s > 0 ? Math.PI : 0; m.rotation.z = -.25; head.add(h); return h; });
  return { g, head, arms, eyes, horns };
}
const cast = S.players.map((p, i) => {
  const burn = { value: 0 }, main = [], eye = std('#1a1016', { emissive: '#ff2a16', emissiveIntensity: 0, roughness: .3 });
  const body = build(p, (k, c, o) => { if (k === 'eye') return eye; const m = solid(c, burn, k === 'glow' ? { emissive: c, emissiveIntensity: .7 } : o); if (k === 'main' || (i === ID.HARPER && k === 'cloth')) main.push([m, C(c), C(k === 'main' ? '#7a0c0c' : '#1c0507')]); return m; });
  const veil = spirit('#3f7dff', '#dcecff', true), soul = build(p, () => veil); soul.g.traverse(m => { if (m.isMesh) m.castShadow = m.receiveShadow = false; });
  const candle = new THREE.Group(), wax = new THREE.Mesh(new THREE.CylinderGeometry(.045, .05, .24, 10), new THREE.MeshBasicMaterial({ color: '#e8e2ff', transparent: true })), flame = new THREE.Mesh(new THREE.SphereGeometry(.05, 10, 10), new THREE.MeshBasicMaterial({ color: '#fff0c0', transparent: true }));
  flame.scale.y = 2; flame.position.y = .22; const halo = sprite('#ffbb55', 1, 0, .24, 0); candle.add(wax, flame, halo); scene.add(candle, body.g, soul.g);
  const palm = sprite('#ffd98a', .9, 0, 0, 0, 0); scene.add(palm);
  return { p, i, burn, main, eye, body, soul, veil, candle, wax, flame, halo, palm, deg: i * 36, seat: A(i * 36, RING, .18), yaw: -i * TAU / 10, death: S.deaths.find(d => d.who === i), col: C(p.cloak) };
});
const shadeMat = spirit('#07040c', '#ff3a20', false), shade = build({ cloak: '#000', skin: '#000', hat: 'none' }, k => k === 'eye' ? new THREE.MeshBasicMaterial({ color: '#ff5030' }) : shadeMat); scene.add(shade.g); shade.g.traverse(m => m.castShadow = m.receiveShadow = false);
const shadeGlow = sprite('#ff3018', 3, 0, 0, 0, .5); scene.add(shadeGlow);
const raven = new THREE.Group(), wings = []; { const m = std('#15141f', { roughness: .45, side: THREE.DoubleSide }); mesh(G.ball, m, 0, 0, 0, raven).scale.set(.09, .1, .2); mesh(G.ball, m, 0, .09, .16, raven).scale.setScalar(.075); mesh(G.cone, std('#4a4452'), 0, .08, .27, raven).scale.set(.025, .11, .025); raven.children[2].rotation.x = Math.PI / 2; mesh(box, m, 0, 0, -.24, raven).scale.set(.1, .02, .2);
  for (const s of [-1, 1]) { const w = new THREE.Group(), g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute([0, 0, .13, s * .3, .02, .16, 0, 0, -.12, s * .3, .02, .16, s * .5, 0, -.12, 0, 0, -.12], 3)); g.computeVertexNormals(); mesh(g, m, 0, 0, 0, w); w.position.x = s * .06; raven.add(w); wings.push([w, s]); } scene.add(raven); }
const reveal = sprite('#a45cff', 5, 0, 0, 0, 0); scene.add(reveal);

// ---------- light effects ----------
const fill = new THREE.PointLight('#ffe6cf', 0, 11, 1.4); scene.add(fill);   // follows the camera so faces read in close-ups
const spot = new THREE.SpotLight('#fff0cc', 0, 30, .2, .6, 1.2); spot.position.set(0, 14, 1.5); spot.target.position.set(0, 0, 0); scene.add(spot, spot.target);
const ray = new THREE.Mesh(new THREE.CylinderGeometry(.5, 1.35, 13, 40, 1, true), new THREE.ShaderMaterial({ transparent: true, depthWrite: false, side: THREE.DoubleSide, blending: THREE.AdditiveBlending, uniforms: { o: { value: 0 }, c: { value: C('#ffe2a6') } },
  vertexShader: 'varying float y;varying vec3 n,v;void main(){y=uv.y;n=normalMatrix*normal;vec4 m=modelViewMatrix*vec4(position,1.);v=-m.xyz;gl_Position=projectionMatrix*m;}',
  fragmentShader: 'uniform float o;uniform vec3 c;varying float y;varying vec3 n,v;void main(){float f=pow(abs(dot(normalize(n),normalize(v))),1.6);gl_FragColor=vec4(c,f*o*(1.-y)*.5);}' })); ray.position.y = 6.8; scene.add(ray);
const last = S.votes[3], beams = last.yes.map((w, n) => { const a = A(w * 36, RING - .1, 2.7), b = A(ID.HARPER * 36, RING, 1.5), m = a.clone().lerp(b, .5); m.y = 4.6;
  const mat = new THREE.ShaderMaterial({ transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, uniforms: { k: { value: 0 }, o: { value: 0 }, t: { value: 0 }, c: { value: C(w === ID.BLAIR ? '#ffc558' : '#8fc0ff') } }, vertexShader: 'varying vec2 u;void main(){u=uv;gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);}',
    fragmentShader: 'uniform float k,o,t;uniform vec3 c;varying vec2 u;void main(){if(u.x>k)discard;float h=smoothstep(k-.12,k,u.x)*step(k,.999);gl_FragColor=vec4(c*(1.+h*2.),o*(.55+.45*sin(u.x*40.-t*9.)+h));}' });
  const x = new THREE.Mesh(new THREE.TubeGeometry(new THREE.QuadraticBezierCurve3(a, m, b), 50, .028, 6), mat); x.frustumCulled = false; scene.add(x); return { mat, t: last.start + ((w - last.who + 10) % 10 || 10) * last.step }; });
// embers: every spark knows its birth time, so the whole system is one draw call driven by the clock
const embers = (() => { const pos = [], vel = [], col = [], tm = []; seed = 77;
  const burst = (o, n, t0, dur, c, up, sp, life) => { for (let i = 0; i < n; i++) { const a = rnd(0, TAU), h = rnd(0, 2), r = lerp(.6, .22, h / 2) * Math.sqrt(rnd(.4, 1)), k = C(c).lerp(C('#fff2b0'), rnd(0, .5)); pos.push(o.x + r * Math.sin(a), o.y + h, o.z + r * Math.cos(a)); vel.push(Math.sin(a) * rnd(0, sp), rnd(up * .4, up), Math.cos(a) * rnd(0, sp)); col.push(k.r, k.g, k.b); tm.push(t0 + (1 - h / 2) * dur * .75 + rnd(0, dur * .25), rnd(life * .5, life), rnd(.5, 1.4)); } };
  for (const d of S.deaths) { const o = d.walk ? V(0, .38, 0) : cast[d.who].seat; d.who === ID.HARPER ? (burst(o, 2600, d.t, 2.4, '#ff3d14', 2.6, 1.5, 4), burst(o, 900, d.t + 1.8, .5, '#ffb347', 1.5, 6, 2.4)) : burst(o, 650, d.t, 1.7, '#ff7a24', 1.3, .5, 2.6); }
  for (let i = 0; i < 420; i++) { const p = A(rnd(0, 360), rnd(1, 11), rnd(.1, .8)); burst(p, 1, rnd(115, 127), .1, '#ffd67a', .8, .3, 7); }
  const g = new THREE.BufferGeometry(); [['position', pos], ['vel', vel], ['col', col], ['tm', tm]].forEach(([n, a]) => g.setAttribute(n, new THREE.Float32BufferAttribute(a, 3)));
  const m = new THREE.ShaderMaterial({ transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, uniforms: { t: { value: 0 }, s: { value: 1 }, map: { value: glowTex } },
    vertexShader: 'attribute vec3 vel,col,tm;uniform float t,s;varying vec4 c;void main(){float a=t-tm.x,k=a/tm.y;vec3 p=position+vel*a*(1.-.25*k);p.x+=sin(a*3.+tm.z*20.)*.12*a*.5;p.z+=cos(a*2.6+tm.z*30.)*.12*a*.5;vec4 m=modelViewMatrix*vec4(p,1.);bool on=k>0.&&k<1.;c=vec4(col,on?(1.-k)*min(1.,k*12.):0.);gl_Position=on?projectionMatrix*m:vec4(2.,2.,2.,1.);gl_PointSize=on?s*tm.z*.15/-m.z:0.;}',
    fragmentShader: 'uniform sampler2D map;varying vec4 c;void main(){gl_FragColor=vec4(c.rgb,c.a*texture2D(map,gl_PointCoord).a);}' }); const p = new THREE.Points(g, m); p.frustumCulled = false; scene.add(p); return m; })();
const mist = Array.from({ length: 22 }, (_, i) => { const s = new THREE.Sprite(new THREE.SpriteMaterial({ map: glowTex, transparent: true, depthWrite: false, fog: false })); s.scale.set(rnd(9, 15), rnd(1.6, 3), 1); s.d = rnd(0, 360); s.r = rnd(8, 15); s.y = rnd(.2, .9); s.v = rnd(.5, 1.6); scene.add(s); return s; });

// ---------- camera: a list of shots, cut together ----------
const P = (i, r, h) => A(i * 36, r, h), O = (x, y, z) => V(x, y, z);
const SHOTS = [   // from, to, camera start → end, look-at start → end, field of view
  [0, 8.2, O(13, 17, 27), O(5, 6.5, 13.5), O(0, 8, -14), O(0, 3.2, -5), 42],
  [8.2, 13, A(214, 10.4, 3.9), A(196, 10, 3.3), O(0, 1.5, -1), O(0, 1.6, -1.2), 42],
  [13, 15.1, A(263, 2.7, 1.85), A(259, 3.1, 1.75), P(7, 6.2, 1.6), P(7, 6.2, 1.65), 36],
  [15.1, 16.5, A(98, 3.0, 1.7), A(100, 3.2, 1.7), P(3, 6.2, 1.6), P(3, 6.2, 1.6), 36],
  [16.5, 18, A(334, 3.0, 1.7), A(331, 3.2, 1.7), P(9, 6.2, 1.7), P(9, 6.2, 1.7), 36],
  [18, 22.4, A(148, 1.2, 2.5), A(156, .4, 2.3), A(144, 6.2, 1.1), A(147, 6.2, 1.25), 58],
  [22.4, 27.2, O(-1.5, 15.5, 11), O(1, 14, 10.5), O(0, 0, 1.3), O(0, 0, 1.2), 50],
  [27.2, 32.4, A(14, 5.4, 1.6), A(8, 4.9, 2), O(0, 1.6, .4), O(0, 1.9, .8), 48],
  [32.4, 36.3, A(92, 2.2, 2.3), A(88, 1.4, 2.1), A(262, 6.2, 1.2), A(272, 6.2, 1.4), 46],
  [36.3, 38.8, A(279, 2.7, 1.6), A(283, 2.9, 1.8), P(8, 6.2, 1.5), P(8, 6.2, 1.8), 42],
  [38.8, 42, A(288, 3.4, 2.4), A(285, .6, 2.1), O(0, 3, 0), P(3, 6.2, 1.8), 44],
  [42, 46, A(236, 11.2, 5), A(218, 10.4, 4), O(0, 1.2, 0), O(0, 1.4, 0), 42],
  [46, 50.2, O(-5, 13.5, 11), O(3, 13, 11), O(0, 0, 1.2), O(0, 0, 1.2), 50],
  [50.2, 54, A(163, 5, 1.4), A(170, 4.2, 1.8), O(0, 1.5, 0), O(0, 1.8, 0), 42],
  [54, 60, A(128, 2.0, 1.9), A(137, 2.7, 1.7), P(4, 6.4, 1.5), P(4, 6.4, 1.8), 44],
  [60, 65, A(48, 2.6, 1.7), A(43, 3.1, 1.65), P(1, 6.2, 1.55), P(1, 6.2, 1.65), 36],
  [65, 69.6, O(4, 12.5, -12), O(-3, 11.5, -11.5), O(0, 0, -1), O(0, .3, -.8), 50],
  [69.6, 73.6, A(342, 5.6, 1.7), A(350, 5, 2), O(0, 1.6, .5), O(0, 1.8, .8), 48],
  [73.6, 76, A(262, 3, 1.5), A(258, 3.5, 1.6), P(7, 6.2, 1.65), P(7, 6.2, 1.7), 34],
  [76, 80, A(202, 2.1, 1.9), A(210, 2.8, 1.7), P(6, 6.4, 1.5), P(6, 6.4, 1.8), 44],
  [80, 85.2, A(166, 11.4, 4.6), A(190, 10.6, 3.8), O(0, 1.5, -1), O(0, 1.6, -1), 43],
  [85.2, 91.4, A(24, 2.8, 1.65), A(30, 3.5, 1.6), P(1, 6.2, 1.6), P(1, 6.2, 1.65), 37],
  [91.4, 95, O(0, 14, 11), O(-1, 12.5, 10.4), O(0, 0, 1.2), O(0, .3, .9), 50],
  [95, 97, A(350, 3, 1.4), A(353, 3.1, 1.5), P(0, 6.2, 1.95), P(0, 6.2, 2), 44],
  [97, 98.4, A(46, 3, 1.4), A(43, 3.1, 1.5), P(1, 6.2, 1.95), P(1, 6.2, 2), 44],
  [98.4, 99.9, A(62, 3, 1.4), A(65, 3.1, 1.5), P(2, 6.2, 1.95), P(2, 6.2, 2), 44],
  [99.9, 101.2, A(118, 3, 1.6), A(116, 3.2, 1.6), P(3, 6.2, 1.6), P(3, 6.2, 1.65), 40],
  [101.2, 103.9, A(150, 2.2, 1.4), A(166, 2.2, 1.5), A(148, 6.2, 1.95), A(174, 6.2, 1.95), 46],
  [103.9, 105.2, A(226, 3, 1.4), A(223, 3.1, 1.5), P(6, 6.2, 1.95), P(6, 6.2, 2), 44],
  [105.2, 107.6, A(257, 10.6, 4), A(253, 9.9, 3.7), O(0, 1.5, 0), O(0, 1.6, 0), 50],
  [107.6, 111.3, A(203, 5.6, 1.4), A(196, 4.4, 1.55), O(0, 1.6, 0), O(0, 1.75, 0), 44],
  [111.3, 114.6, A(196, 4.6, 1.6), A(199, 8.2, 2.8), O(0, 1.8, 0), O(0, 2.4, 0), 48],
  [114.6, 130.5, O(1.5, 2.6, 9), O(-2, 13, 25), O(0, 3, -4), O(0, 8, -14), 44],
];
const FOCUS = [[0, null], [18.6, ID.DREW], [20.5, ID.FRANKIE], [27, null], [42.5, ID.JULES], [46, ID.CASEY], [50, null], [60, ID.BLAIR], [65, ID.ALEX], [69.6, null], [80.4, ID.HARPER], [85, ID.BLAIR], [91.4, ID.HARPER], [107.4, null], [116, 'tower']];
let user = { yaw: 0, pitch: 0, at: -9 };

// ---------- the frame ----------
const doom = S.deaths[6], tmpV = V(0, 0, 0), E = new THREE.Euler();
const alive = (i, t) => !cast[i].death || t < cast[i].death.t + .4;
function handAngle(t) { let a = S.votes[0].who * 36; for (const v of S.votes) { let to = v.who * 36; while (to < a - 1) to += 360; if (t < v.start) return lerp(a, to, ss(v.start - 2.4, v.start - .4, t)); const k = (t - v.start) / v.step, n = Math.floor(k); if (k < 10) return to + (n + ss(.35, 1, k - n)) * 36; a = to + 360; } return a; }
const raised = (i, t) => { let r = 0; for (const v of S.votes) if (v.yes.includes(i)) { const k = v.start + ((i - v.who + 10) % 10 || 10) * v.step; r = Math.max(r, ss(k - .12, k + (v.slow ? .5 : .3), t) * (1 - ss(v.end, v.end + .9, t))); } return r; };
function figureAt(c, t, out) {   // where a player's body stands, and which way it faces
  const d = c.death; out.pos.copy(c.seat); out.yaw = c.yaw; out.hop = 0;
  if (d && d.walk) { const k = ss(d.walk, d.t - .5, t), on = ss(.8, 1, k); out.pos.lerp(tmpV.set(0, .38, 0), k); out.pos.y = lerp(.18 * (1 - ss(0, .15, k)), .38, on); if (k > 0 && k < 1) out.hop = Math.abs(Math.sin(k * 22)) * .07; let to = d.face * TAU / 360, y = c.yaw; while (to - y > Math.PI) to -= TAU; while (to - y < -Math.PI) to += TAU; out.yaw = lerp(y, to, ss(.6, 1, k)); }
  return out;
}
const at = { pos: V(0, 0, 0), yaw: 0, hop: 0 };
function frame(t, now = t) {
  const pal = palette(t), night = pal[11], [w, h] = [innerWidth, innerHeight];
  ['top', 'mid', 'low'].forEach((k, i) => sky.uniforms[k].value.copy(pal[i])); sky.uniforms.stars.value = night; sky.uniforms.t.value = t;
  scene.fog.color.copy(pal[3]); hemi.color.copy(pal[4]); hemi.groundColor.copy(pal[5]); hemi.intensity = pal[6]; key.color.copy(pal[7]); key.intensity = pal[8]; key.position.copy(pal[9]);
  glass.emissiveIntensity = pal[10]; tower.dial.material.emissiveIntensity = .15 + pal[10] * .75; tower.glow.material.opacity = pal[10] * .4; for (const y of [2.4, 6.4]) tower['w' + y].material.emissiveIntensity = pal[10] * 1.6;
  lamps.forEach(([g, l], i) => { const f = pal[10] * (1 + .07 * Math.sin(t * 11 + i * 2) * Math.sin(t * 7.3 + i)); g.material.opacity = f; l.intensity = 34 * f; });
  disc.material.opacity = night; moon.children[1].material.opacity = night * .7; moon.visible = night > .01; sun.material.opacity = ss(114.5, 120, t); sun.position.y = lerp(-8, 24, ss(114, 130, t)); moon.lookAt(camera.position);
  mist.forEach((s, i) => { const p = A(s.d + t * s.v, s.r, s.y); s.position.copy(p); s.material.color.copy(pal[2]); s.material.opacity = .07 + night * .1; });
  let hour = 0; { const K = [[0, 23.6], [8, 24], [17, 28.5], [20, 36], [30.5, 42], [33.4, 48], [40.8, 53], [43.6, 60], [52.4, 66], [55, 72], [58.8, 77], [61.4, 84], [71.8, 90], [74.4, 96], [79, 101], [82, 109], [91.4, 115], [113, 120], [120, 126], [131, 126.5]]; let i = 0; while (i < K.length - 2 && K[i + 1][0] < t) i++; hour = lerp(K[i][1], K[i + 1][1], ss(K[i][0], K[i + 1][0], t)); } hands[0].rotation.z = -hour / 12 * TAU; hands[1].rotation.z = -hour * TAU;
  tower.bell.rotation.x = S.deaths.reduce((a, d) => a + (d.walk && t > d.t - .7 ? Math.sin((t - d.t + .7) * 4) * .5 * Math.exp(-(t - d.t + .7) * .5) : 0), 0) + (t > 115 ? .5 * Math.sin((t - 115) * 3.7) : 0);

  const ha = handAngle(t), v = S.votes.find(v => t > v.start - 1.2 && t < v.end), hot = v ? ss(v.start - 1.2, v.start, t) * (1 - ss(v.end - 1, v.end, t)) : 0;
  hand.rotation.y = -ha * TAU / 360; hand.m.material.emissiveIntensity = .12 + hot * 1.1; hand.glow.material.opacity = hot * .9;
  let fi = 0; while (fi < FOCUS.length - 1 && FOCUS[fi + 1][0] <= t) fi++; const look = [FOCUS[Math.max(0, fi - 1)][1], FOCUS[fi][1]].map(f => f === 'tower' ? V(0, 9, -18) : f == null ? V(0, 1.7, 0) : P(f, RING, 1.7)); const focus = look[0].lerp(look[1], ss(0, .8, t - FOCUS[fi][0]));
  const evilEyes = Math.max(ss(13, 13.6, t) * (1 - ss(17.6, 19, t)), ...[[33, 41], [54.5, 59.5], [73.8, 79.6]].map(([a, b]) => ss(a, a + .6, t) * (1 - ss(b - .6, b, t)))), turn = ss(108.6, 110.6, t);

  for (const c of cast) {
    const { p, i, body, soul, death: d } = c; figureAt(c, t, at); const r = raised(i, t), burn = d ? clamp((t - d.t) / (i === ID.HARPER ? 2.6 : 1.8)) : 0, ph = i * 1.7, isHarper = i === ID.HARPER;
    const slump = p.evil && !isHarper ? ss(113, 115, t) : 0, tremble = isHarper ? turn * .02 : d && !d.walk ? ss(d.t - 1, d.t, t) * .015 : 0;
    body.g.visible = burn < 1; c.burn.value = burn; body.g.position.copy(at.pos); body.g.position.y += at.hop; body.g.position.x += Math.sin(t * 41) * tremble; body.g.rotation.set(slump * .3, at.yaw + Math.sin(t * .6 + ph) * .04, at.hop * Math.sin(t * 9) * .6);
    body.g.scale.set(1 + slump * .06, (1 + Math.sin(t * 1.7 + ph) * .008) * (1 - slump * .22), 1); body.g.traverse(m => { if (m.isMesh && m.material !== c.eye) m.castShadow = burn < .45; });
    const nod = (f, src, ref, down) => { let y = Math.hypot(focus.x - src.x, focus.z - src.z) < .8 ? 0 : Math.atan2(focus.x - src.x, focus.z - src.z) - ref; while (y > Math.PI) y -= TAU; while (y < -Math.PI) y += TAU; f.head.rotation.set(down - clamp((focus.y - 1.7) / 14) * .8, clamp(y, -1.05, 1.05) * .85, Math.sin(t * .8 + ph) * .03); };
    nod(body, at.pos, at.yaw, slump * .7 + (at.hop ? .15 : 0)); if (d && d.walk && t > d.walk + .8) body.head.rotation.set(.12 * (1 - turn), 0, 0);
    body.arms[1].rotation.set(-.12, 0, lerp(.2, Math.PI - .28, r)); body.arms[0].rotation.set(-.12 - (p.hat === 'glasses' ? .7 : 0), 0, -.2); if (isHarper) { body.arms[0].rotation.z -= turn * 1.1; body.arms[1].rotation.z += turn * 1.1; }
    body.eyes.forEach(e => e.visible = burn < .3); c.eye.emissiveIntensity = p.evil ? Math.max(evilEyes * 3, isHarper ? turn * 5 : 0) : 0;
    if (isHarper) { c.main.forEach(([m, a, b]) => { m.color.copy(a).lerp(b, turn); m.emissive.copy(hell); m.emissiveIntensity = turn * .07; }); body.g.scale.multiplyScalar(1 + turn * .16); body.horns.forEach(x => x.scale.setScalar(Math.max(.001, turn * 1.5))); }
    c.palm.position.copy(at.pos).add(tmpV.set(Math.cos(at.yaw) * .47, 1.93, -Math.sin(at.yaw) * .47)); c.palm.material.opacity = burn ? 0 : r * .95; c.palm.scale.setScalar(1.25 + (v && v.slow ? .7 : 0));
    // the ghost
    const born = d && !isHarper ? ss(d.t + .8, d.t + 2.4, t) : 0; soul.g.visible = c.candle.visible = born > 0; if (!born) continue;
    const back = d.walk ? ss(d.t + 1.9, d.t + 4.4, t) : 1, up = ss(116.5 + i * .35, 127 + i * .35, t), fade = 1 - ss(121 + i * .3, 126 + i * .3, t);
    figureAt(c, 1e4, at); if (!d.walk) at.pos.copy(c.seat); const from = d.walk ? V(0, .38, 0) : c.seat; soul.g.position.copy(from).lerp(c.seat, back); soul.g.position.y = from.y + .3 + born * .22 + Math.sin(back * Math.PI) * 1.3 + Math.sin(t * 1.3 + ph) * .07 + up * up * 9;
    const sy = d.walk ? lerp(at.yaw, c.yaw, back) : c.yaw; soul.g.rotation.y = sy; nod(soul, soul.g.position, sy, 0); soul.arms[1].rotation.set(lerp(-1.15, -.1, r) - up * 1.2, 0, lerp(.05, Math.PI - .3, r)); soul.arms[0].rotation.set(-.25, 0, -.3);
    const spent = i === ID.INDIGO ? 1 - ss(70.6, 71.4, t) : 1, flare = r * (v ? 1 : .5); c.veil.uniforms.o.value = born * fade * (.62 + .5 * flare) * (spent < 1 && t < 114 ? lerp(.72, 1, spent) : 1) * lerp(.72, 1, night); c.veil.uniforms.t.value = t + ph; c.veil.uniforms.base.value = soul.g.position.y;
    c.veil.uniforms.a.value.set(up ? '#ffb45a' : '#3f7dff').lerp(blue, 1 - ss(0, .15, up));
    soul.g.updateMatrixWorld(true); c.candle.position.set(0, -.66, 0).applyMatrix4(soul.arms[1].matrixWorld); c.candle.position.y += .1; const lit = Math.max(spent, up ? ss(0, .1, up) : 0) * born * fade, fl = 1 + .1 * Math.sin(t * 13 + ph) + .06 * Math.sin(t * 23 + ph);
    c.wax.material.opacity = born * fade * .9; c.wax.material.transparent = true; c.flame.material.opacity = lit; c.flame.scale.set(.9, 2 * fl * (1 + flare * .6), .9); c.halo.material.opacity = lit * .95; c.halo.scale.setScalar((1 + flare * 1.9) * fl);
  }
  // the Imp's shade slips round the outside of the circle at night
  { const d = S.deaths.find(d => !d.walk && t > d.t - 3.4 && t < d.t + 1.8), on = d ? ss(d.t - 3.4, d.t - 2.8, t) * (1 - ss(d.t + .7, d.t + 1.8, t)) : 0; shade.g.visible = shadeGlow.visible = on > 0;
    if (on) { const k = ss(d.t - 3.2, d.t - .7, t), a = lerp(252, d.who * 36 + (d.who > 7 ? -7 : 7), k), q = A(a, lerp(6.6, 7.3, ss(0, .2, k)), .1); shade.g.position.copy(q); const s = 1.05 + .3 * ss(.7, 1, k); shade.g.scale.setScalar(s); shade.g.rotation.y = -a * TAU / 360; shade.arms.forEach((m, n) => m.rotation.set(-.35, 0, (n ? 1 : -1) * (.3 + 2.1 * ss(.7, 1, k)))); shade.horns.forEach(x => x.scale.setScalar(1.3)); shadeMat.uniforms.o.value = on; shadeMat.uniforms.t.value = t * 2; shadeMat.uniforms.base.value = .1; shadeGlow.position.copy(q).setY(1.6); shadeGlow.material.opacity = on * .4; shade.eyes[0].visible = shade.eyes[1].visible = on > .5; } }
  // the raven: waits on Indigo's shoulder, then finds the Poisoner
  { const t0 = S.revealIndigo, k = ss(t0, t0 + 1.7, t), perch = P(8, RING, 1.75).add(V(-.11, 0, .35)), over = P(3, RING - .3, 3.1), away = ss(t0 + 2.8, t0 + 4.4, t); let q = perch.clone().lerp(over, k); q.y += Math.sin(k * Math.PI) * 1.3; if (k === 1) { const a = (t - t0 - 1.7) * 3.4; q.x += Math.sin(a) * .7; q.z += (Math.cos(a) - 1) * .7; } q.lerp(V(1.9, 16, -16), away); raven.visible = t < t0 + 4.4; const fly = k > 0; if (!fly) q.y = P(8, RING, 1.68).y + (body8().visible ? 0 : .35 * ss(37, 38, t)); raven.position.copy(q);
    raven.rotation.y = fly ? (k < 1 ? Math.atan2(over.x - perch.x, over.z - perch.z) : (t - t0 - 1.7) * 3.4 + Math.PI / 2) : cast[8].yaw; wings.forEach(([w, s]) => w.rotation.z = s * (fly || t > 36.6 ? Math.sin(t * 17) * .8 : -1.25)); raven.scale.setScalar(1.5); reveal.position.copy(P(3, RING - .2, 1.5)); reveal.material.opacity = ss(t0 + 1.5, t0 + 2, t) * (1 - ss(t0 + 2.6, t0 + 3.3, t)) * .8; }
  const ex = S.deaths.find(d => d.walk && t > d.walk && t < d.t + 3.6), lit = ex ? ss(ex.walk + .3, ex.t - .5, t) * (1 - ss(ex.t + 1.8, ex.t + 3.4, t)) : 0, red = ex === doom ? turn : 0; spot.intensity = lit * lerp(45, 34, red); ray.material.uniforms.o.value = lit * lerp(.8, .75, red) * lerp(.22, 1, night); spot.color.set('#fff0cc').lerp(hot2, red); ray.material.uniforms.c.value.copy(spot.color);
  beams.forEach(b => { b.mat.uniforms.k.value = ss(b.t + .15, b.t + 1.1, t); b.mat.uniforms.o.value = t < b.t ? 0 : .8 * (1 - ss(107.2, 108.2, t)); b.mat.uniforms.t.value = t; });
  embers.uniforms.t.value = t;

  let n = SHOTS.length - 1; while (n && SHOTS[n][0] > t) n--; const s = SHOTS[n], k0 = clamp((t - s[0]) / (s[1] - s[0])), k = lerp(k0, ss(0, 1, k0), .6), eye = s[2].clone().lerp(s[3], k), aim = s[4].clone().lerp(s[5], k), asp = w / h;
  { const off = eye.sub(aim), sp = new THREE.Spherical().setFromVector3(off); sp.theta += user.yaw; sp.phi = clamp(sp.phi + user.pitch, .15, 1.62); eye.setFromSpherical(sp).add(aim); eye.y = Math.max(eye.y, .4); }
  if (!still) { eye.x += Math.sin(t * .7) * .025; eye.y += Math.sin(t * .9 + 1) * .02; } if (t > doom.t && t < doom.t + 1.6) { const q = .05 * (1 - (t - doom.t) / 1.6); eye.x += Math.sin(t * 71) * q; eye.y += Math.sin(t * 83) * q; }
  camera.position.copy(eye); camera.lookAt(aim); fill.position.copy(eye).y += .5; fill.intensity = lerp(3, 6, night); const half = Math.tan(s[6] * Math.PI / 360), need = asp < 1.5 ? half * lerp(1, 1.5 / asp, .8) : half; camera.fov = Math.min(88, Math.atan(need) * 360 / Math.PI); camera.aspect = asp; camera.updateProjectionMatrix();
  embers.uniforms.s.value = renderer.domElement.height / Math.tan(camera.fov * Math.PI / 360) / 2;
  renderer.toneMappingExposure = lerp(1.02, 1.22, night); renderer.render(scene, camera); overlay(t, w, h, n);
}
const hell = C('#ff2008'), blue = C('#3f7dff'), hot2 = C('#ff5a30'), body8 = () => cast[8].body.g;

// ---------- words over the picture ----------
const tags = S.players.map(p => { const d = document.createElement('div'); d.className = p.evil ? 'evil' : ''; d.append(p.name, Object.assign(document.createElement('span'), { textContent: p.role })); $('#labels').append(d); return d; });
const set = (el, s) => { if (el.textContent !== s) el.textContent = s; }, WHO = {   // whose names show in each shot
  0: [], 1: 'all', 2: [7], 3: [3], 4: [9], 5: [3, 5], 6: 'all', 7: [5], 8: [7, 8], 9: [8], 10: [3], 11: 'all', 12: 'all', 13: [2], 14: [4], 15: [1], 16: 'all', 17: [0], 18: [7], 19: [6], 20: [1, 3, 7, 9], 21: [1], 22: 'all', 23: [0], 24: [1], 25: [2], 26: [3], 27: [4, 5], 28: [6], 29: [], 30: [7], 31: [], 32: [] };
function overlay(t, w, h, shot) {
  tags.forEach((el, i) => { const c = cast[i], g = c.soul.g.visible && (!c.body.g.visible || t > c.death.t + 1) ? c.soul.g : c.body.g, on = (WHO[shot] === 'all' || WHO[shot].includes(i)) && (g.visible) && t < 114; el.hidden = !on; if (!on) return;
    tmpV.copy(g.position); tmpV.y += g.scale.y * (['mayor', 'top', 'wide'].includes(c.p.hat) ? 2.5 : 2.2) + (raised(i, t) > .3 ? .5 : 0); tmpV.project(camera); el.style.transform = `translate(${((tmpV.x + 1) / 2 * w).toFixed(1)}px,${Math.max(40, (1 - tmpV.y) / 2 * h).toFixed(1)}px) translate(-50%,-100%)`; el.style.opacity = tmpV.z < 1 && Math.abs(tmpV.x) < .97 ? 1 : 0; el.lastChild.hidden = WHO[shot] === 'all' && w < 700; });
  let ci = 0; while (ci < S.chapters.length - 1 && S.chapters[ci + 1].t <= t) ci++; const ch = S.chapters[ci]; set($('#phase'), ch.name); const live = S.players.filter((_, i) => alive(i, t)).length; set($('#alive'), ch.name ? `${live} alive${live < 10 && t < 111 ? `, ${10 - live} dead` : ''}` : '');
  $('#doubt').hidden = !ch.doubt || t > 107; if (ch.doubt) { set($('#doubt b'), ch.doubt + '%'); set($('#doubt span'), ch.doubt === 62 ? 'Blair’s own estimate that Harper is the Imp' : 'how likely living villagers think it is that Harper is the Imp'); }
  const c = S.captions.find(c => t >= c.a && t < c.b), cap = $('#cap'); cap.hidden = !c; if (c) { cap.style.opacity = Math.min(ss(c.a, c.a + .3, t), 1 - ss(c.b - .25, c.b, t)); const p = c.who == null ? null : S.players[c.who]; $('#cap b').hidden = !p; if (p) { set($('#cap b'), `${p.name}, ${p.role}`); $('#cap b').className = p.evil ? 'evil' : ''; } $('#cap p').className = c.q ? 'q' : ''; set($('#cap p'), c.q ? `“${c.text}”` : c.text); }
  const v = S.votes.find(v => t >= v.start && t < v.start + v.step * 10 + 1.4), n = v ? v.yes.filter(i => t >= v.start + ((i - v.who + 10) % 10 || 10) * v.step).length : 0; $('#tally').hidden = !v || !n; if (n) { set($('#tally b'), '' + n); set($('#tally span'), `${n === 1 ? 'vote' : 'votes'} to execute ${S.players[v.who].name}, ${v.need} needed`); }
  const card = $('#card'), end = t > 119.8; card.hidden = t > 7.6 && !end; card.style.opacity = end ? ss(120, 121.6, t) : 1 - ss(6.6, 7.6, t); if (!card.hidden && card.dataset.end !== '' + end) { card.dataset.end = end; if (end) { $('#card h1').textContent = 'Good wins'; const p = $('#card p'); p.textContent = 'One living Mayor and five of the dead, who had kept their only votes for this. Game v17/f6b-fable52-v-gpt56sol/game-01, from '; p.append(Object.assign(document.createElement('a'), { href: 'https://clocktowerbench.com', target: '_blank', rel: 'noopener', textContent: 'Clocktower Bench' }), '.'); } else { $('#card h1').textContent = intro[0]; $('#card p').textContent = intro[1]; } }
}
const intro = [$('#card h1').textContent, $('#card p').textContent]; $('#card').dataset.end = 'false';

// ---------- player ----------
let time = 0, playing = false, prev = 0, ctx = null, bus = null, cue = 0, sound = false, ratio = Math.min(devicePixelRatio || 1, 1.75), slow = 0;
const size = () => { renderer.setPixelRatio(ratio); renderer.setSize(innerWidth, innerHeight); };
const ICON = { play: '<svg viewBox="0 0 16 16"><path d="M3 1l11 7-11 7z"/></svg>', pause: '<svg viewBox="0 0 16 16"><path d="M3 1h3.5v14H3zM9.5 1H13v14H9.5z"/></svg>' };
function hush() { if (bus) { bus.gain.setTargetAtTime(0, ctx.currentTime, .05); const b = bus; setTimeout(() => b.disconnect(), 400); bus = null; } cue = SCORE.cues.findIndex(c => c.t >= time); if (cue < 0) cue = SCORE.cues.length; }
function voice() { if (!sound || !playing) return; if (!bus) { bus = ctx.createGain(); bus.gain.value = .9; bus.connect(ctx.destination); } while (cue < SCORE.cues.length && SCORE.cues[cue].t <= time + .06) { const c = SCORE.cues[cue++]; if (c.t > time - .3) SCORE.play(ctx, bus, c, ctx.currentTime + Math.max(0, c.t - time) + .02); } }
function go(on) { playing = on; $('#play').innerHTML = ICON[on ? 'pause' : 'play']; $('#play').setAttribute('aria-label', on ? 'Pause' : 'Play'); hush(); }
function seek(t) { time = clamp(t, 0, S.length); hush(); }
$('#play').onclick = () => { if (!playing && time >= S.length) seek(0); go(!playing); };
$('#seek').oninput = e => seek(e.target.value / 1000 * S.length);
$('#sound').onclick = () => { ctx ||= new (window.AudioContext || webkitAudioContext)(); ctx.resume(); sound = !sound; $('#sound').textContent = sound ? 'Sound off' : 'Sound on'; hush(); };
$('#ticks').innerHTML = S.chapters.slice(1).map(c => `<i style="left:calc(8px + (100% - 16px)*${c.t / S.length})"></i>`).join('');
addEventListener('keydown', e => { if (e.target.closest('button,a')) return; if (e.key === ' ') { e.preventDefault(); $('#play').click(); } else if (e.target.id !== 'seek' && /^Arrow(Left|Right)$/.test(e.key)) seek(time + (e.key === 'ArrowLeft' ? -5 : 5)); });
let drag = null; const cv = renderer.domElement;
cv.onpointerdown = e => { drag = [e.clientX, e.clientY]; cv.setPointerCapture(e.pointerId); }; cv.onpointerup = cv.onpointercancel = () => { drag = null; };
cv.onpointermove = e => { if (!drag) return; user.yaw -= (e.clientX - drag[0]) * .005; user.pitch -= (e.clientY - drag[1]) * .004; user.pitch = clamp(user.pitch, -1.2, 1.2); user.at = performance.now(); drag = [e.clientX, e.clientY]; };
addEventListener('resize', size); size();
function loop(ms) {
  const dt = Math.min(.1, (ms - prev) / 1000 || 0); prev = ms; if (playing) { time = Math.min(S.length, time + dt); if (time >= S.length) go(false); }
  if (playing && !drag && ms - user.at > 1800) { const k = Math.exp(-dt * 2); user.yaw *= k; user.pitch *= k; }
  if (playing && dt > .034) { if (++slow > 40 && ratio > .7) { ratio = Math.max(.7, ratio * .8); slow = 0; size(); } } else slow = Math.max(0, slow - .5);
  voice(); frame(time); const s = $('#seek'); s.value = time / S.length * 1000; s.style.setProperty('--p', time / S.length * 100 + '%'); s.setAttribute('aria-valuetext', `${Math.round(time)} of ${S.length} seconds`); requestAnimationFrame(loop);
}
if (location.hash === '#export') { document.body.classList.add('export'); window.film = { frame, length: S.length }; frame(0); }
else { go(!still); if (still) time = 5; const boot = d => { if (d && d.time) { time = d.time; go(d.playing); } requestAnimationFrame(loop); }; const h = window.claude?.hot; h?.snapshot?.(() => ({ time, playing })); h?.ready ? h.ready(boot) : boot(h?.data); }
}
