// Sichtprüfung des Astronauten im Spiel: Frame-Sequenzen (Gehen/Laufen/Abbau/Jetpack) -> screenshots/seq_*.png (nicht Teil des Tests)
const { chromium } = require('playwright'); const path = require('path'); const fs = require('fs');
const HTML = 'file://' + path.join(__dirname, '..', 'gestrandet.html') + '?debug';
(async () => {
  const browser = await chromium.launch({ args: ['--use-gl=swiftshader', '--enable-webgl', '--ignore-gpu-blocklist'] });
  const page = await (await browser.newContext({ viewport: { width: 1280, height: 720 } })).newPage();
  await page.route('**/three.min.js', r => r.fulfill({ path: path.join(__dirname, 'node_modules/three/build/three.min.js'), contentType: 'application/javascript' }));
  await page.route('**/GLTFLoader.js', r => r.fulfill({ path: path.join(__dirname, 'node_modules/three/examples/js/loaders/GLTFLoader.js'), contentType: 'application/javascript' }));
  const errs = []; page.on('console', m => { if (m.type() === 'error') errs.push(m.text()); }); page.on('pageerror', e => errs.push('pageerror ' + e.message));
  await page.goto(HTML); await page.waitForFunction(() => window.__dbg && !document.getElementById('playBtn').disabled, null, { timeout: 60000 });
  await page.click('#playBtn'); await page.waitForTimeout(500); await page.click('#wincard .btn.pri'); await page.waitForTimeout(500);
  const E = (f, a) => page.evaluate(f, a); const dbg = (code) => E(new Function('const d = window.__dbg; return (' + code + ')'));
  const fr = n => E(n => new Promise(r => { let c = 0; const f = () => ++c >= n ? r() : requestAnimationFrame(f); requestAnimationFrame(f); }), n);
  const seq = async (name, n, dt, setup, step) => {
    const files = [];
    for (let i = 0; i < n; i++) {
      await dbg('d.advance(' + dt + ')'); await fr(2);
      const c = await E(() => { const d = window.__dbg, v = d.P.pos.clone(); v.y += 0.9; v.project(d.camera); return { x: (v.x * 0.5 + 0.5) * 1280, y: (1 - (v.y * 0.5 + 0.5)) * 720, cur: d.PM.glb && d.PM.glb.cur }; });
      const f = 'screenshots/seq_' + name + '_' + i + '.png'; const cx = Math.max(0, Math.min(1280 - 400, Math.round(c.x - 200))), cy = Math.max(0, Math.min(720 - 440, Math.round(c.y - 220)));
      await page.screenshot({ path: f, timeout: 180000 }); fs.writeFileSync(f + '.json', JSON.stringify({ cx, cy })); files.push(f);
    }
    console.log(name, 'clip', await dbg('d.PM.glb && d.PM.glb.cur'), 'v', await dbg('d.P.speedXZ'));
  };
  await dbg('d.unlockAll()'); await dbg('d.teleport("base")'); await dbg('d.setTime(0.12)'); await dbg('d.face(0.25, 0.2)');
  await E(() => { const d = window.__dbg; d.P.camDist = 4.0; d.P.camWant = 4.0; });
  await dbg('(function(){ CONFIG.upg.speed.values[0] = 3.0; d.G().lvl.speed = 0; return 0; })()');
  await page.keyboard.down('KeyD'); await dbg('d.advance(0.8)'); await seq('walk', 6, 0.1); await page.keyboard.up('KeyD');
  await dbg('d.advance(1)'); await dbg('d.goto(6, 12)'); await dbg('d.face(0.25, 0.2)');
  await dbg('(function(){ CONFIG.upg.speed.values[0] = 5.2; return 0; })()');
  await page.keyboard.down('KeyD'); await page.keyboard.down('ShiftLeft'); await dbg('d.advance(0.8)'); await seq('run', 6, 0.07); await page.keyboard.up('ShiftLeft'); await page.keyboard.up('KeyD');
  await dbg('d.advance(1)');
  await dbg('d.teleportNode("stein")'); await dbg('d.G().pack.stein = 0'); await page.mouse.move(640, 360); await dbg('d.advance(0.4)'); await page.mouse.down({ button: 'left' });
  await page.waitForFunction(() => window.__dbg.MN.beamOn, null, { timeout: 15000 }).catch(() => console.log('no beam'));
  await dbg('d.advance(0.5)'); await E(() => { const d = window.__dbg; d.P.yaw += 0.9; d.P.camDist = 3.8; d.P.camWant = 3.8; }); await seq('mine', 6, 0.05); await page.mouse.up({ button: 'left' });
  await dbg('(function(){ d.P.fuel = 4.5; d.goto(8, -10); d.face(0.4, 0.2); return 0; })()');
  await page.keyboard.down('Space'); await dbg('d.advance(0.8)'); await E(() => { const d = window.__dbg; d.P.yaw += 0.9; d.P.camDist = 4.5; d.P.camWant = 4.5; }); await seq('jet', 6, 0.1); await page.keyboard.up('Space');
  console.log('errors', errs.length, errs.slice(0, 3).join('\n')); await browser.close();
})();
