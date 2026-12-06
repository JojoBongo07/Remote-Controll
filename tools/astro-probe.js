// Schnelle Sichtprüfung des Astronauten (nicht Teil des Tests): node astro-probe.js
const { chromium } = require('playwright'); const path = require('path');
const HTML = 'file://' + path.join(__dirname, '..', 'gestrandet.html') + '?debug';
(async () => {
  const browser = await chromium.launch({ args: ['--use-gl=swiftshader', '--enable-webgl', '--ignore-gpu-blocklist'] });
  const page = await (await browser.newContext({ viewport: { width: 1280, height: 720 } })).newPage();
  await page.route('**/three.min.js', r => r.fulfill({ path: path.join(__dirname, 'node_modules/three/build/three.min.js'), contentType: 'application/javascript' }));
  await page.route('**/GLTFLoader.js', r => r.fulfill({ path: path.join(__dirname, 'node_modules/three/examples/js/loaders/GLTFLoader.js'), contentType: 'application/javascript' }));
  const errs = []; page.on('console', m => { if (m.type() === 'error' || m.type() === 'warning') errs.push(m.type() + ': ' + m.text()); }); page.on('pageerror', e => errs.push('pageerror ' + e.message));
  await page.goto(HTML); await page.waitForFunction(() => window.__dbg && !document.getElementById('playBtn').disabled, null, { timeout: 60000 });
  await page.click('#playBtn'); await page.waitForTimeout(500); await page.click('#wincard .btn.pri'); await page.waitForTimeout(500);
  const E = (f, a) => page.evaluate(f, a);
  const fr = n => E(n => new Promise(r => { let c = 0; const f = () => ++c >= n ? r() : requestAnimationFrame(f); requestAnimationFrame(f); }), n);
  console.log('glb', await E(() => ({ glb: !!window.__dbg.PM.glb, fail: window.__dbg.PM.glbFail })));
  await E(() => { const d = window.__dbg; d.teleport('base'); d.setTime(0.12); d.face(0.25, 0.28); });
  const shot = async n => { await fr(6); await page.screenshot({ path: 'screenshots/' + n + '.png' }); console.log('shot', n, await E(() => window.__dbg.PM.glb && window.__dbg.PM.glb.cur)); };
  await shot('probe_back');
  await E(() => { const d = window.__dbg; d.P.yaw += Math.PI; d.P.pitch = 0.1; d.P.camDist = 4.5; d.P.camWant = 4.5; });
  await shot('probe_front');
  console.log(errs.join('\n')); await browser.close();
})();
