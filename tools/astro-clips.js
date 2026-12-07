// Debug: jeden GLB-Clip erzwingen und Frames aus Seiten-/Vorderansicht schiessen -> screenshots/clip_<name>_<view>_<i>.png
const { chromium } = require('playwright'); const T = __dirname + '/';
(async () => {
  const browser = await chromium.launch({ args: ['--use-gl=swiftshader', '--enable-webgl', '--ignore-gpu-blocklist'] });
  const page = await (await browser.newContext({ viewport: { width: 960, height: 600 } })).newPage();
  await page.route('**/three.min.js', r => r.fulfill({ path: T + 'node_modules/three/build/three.min.js', contentType: 'application/javascript' }));
  await page.route('**/GLTFLoader.js', r => r.fulfill({ path: T + 'node_modules/three/examples/js/loaders/GLTFLoader.js', contentType: 'application/javascript' }));
  page.on('pageerror', e => console.log('pageerror ' + e.message));
  await page.goto('file://' + T + '../gestrandet.html?debug'); await page.waitForFunction(() => window.__dbg && !document.getElementById('playBtn').disabled, null, { timeout: 90000 });
  await page.click('#playBtn'); await page.waitForTimeout(500); await page.click('#wincard .btn.pri'); await page.waitForTimeout(500);
  const E = (f, a) => page.evaluate(f, a);
  const clips = (process.argv[2] || 'Idle,Walk,Run,Jump,Mine,Jet').split(','); const views = (process.argv[3] || 'side,front').split(',');
  await E(() => { const d = window.__dbg; d.unlockAll(); d.teleport('base'); d.setTime(0.12); d.P.camDist = 4; d.P.camWant = 4; });
  for (const c of clips) for (const v of views) {
    const files = [];
    for (let i = 0; i < 4; i++) {
      await E(([c, v, i]) => { const d = window.__dbg, G = d.PM.glb; G.force = c; d.P.vel.set(0, 0, 0);
        d.P.yaw = v === 'side' ? Math.PI / 2 : v === 'front' ? 0 : Math.PI; d.P.body = 0; d.P.pitch = c === 'Mine' ? 0.35 : 0.1;
        d.P.speedXZ = c === 'Walk' ? 3 : c === 'Run' ? 6.6 : 0; d.P.jetting = false;
        if (i === 0) { for (let k = 0; k < 12; k++) d.advance(0.05); } d.advance(i === 0 ? 0 : 0.17); }, [c, v, i]);
      await E(() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r))));
      const f = 'screenshots/clip_' + c + '_' + v + '_' + i + '.png';
      const p = await E(() => { const d = window.__dbg, q = d.P.pos.clone(); q.y += 0.9; q.project(d.camera); return { x: (q.x * 0.5 + 0.5) * 960, y: (1 - (q.y * 0.5 + 0.5)) * 600 }; });
      await page.screenshot({ timeout: 240000, path: f, clip: { x: Math.max(0, Math.min(560, p.x - 200)), y: Math.max(0, Math.min(160, p.y - 220)), width: 400, height: 440 } }); files.push(f);
    }
  }
  await browser.close();
})();
