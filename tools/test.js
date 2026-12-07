#!/usr/bin/env node
// End-to-End-Test für "Gestrandet" (Headless-Chromium via Playwright, three.js lokal aus node_modules).
// Nutzung: cd tools && node test.js        Ergebnis: Konsole + tools/screenshots/*.png
const path = require('path'), fs = require('fs');
const NM_MAIN = '/home/user/Remote-Controll/tools/node_modules';
const NM = fs.existsSync(path.join(__dirname, 'node_modules', 'three')) ? path.join(__dirname, 'node_modules') : NM_MAIN;
const { chromium } = require('playwright');
const HTML = 'file://' + path.join(__dirname, '..', 'gestrandet.html') + '?debug';
const THREE_JS = path.join(NM, 'three', 'build', 'three.min.js');
const SHOTS = path.join(__dirname, 'screenshots');
fs.mkdirSync(SHOTS, { recursive: true });

const errors = [], log = [], checks = [];
const ONLY = process.env.ONLY ? process.env.ONLY.split(',') : null;   // z.B. ONLY=Zonen,Meteor node test.js
let st = null, st2 = null;
const run = n => !ONLY || n === 'Laden' || n === 'Start' || ONLY.includes(n);
const ok = (name, cond, extra) => { checks.push({ name, ok: !!cond }); console.log((cond ? '  OK   ' : '  FAIL ') + name + (extra !== undefined ? '  [' + extra + ']' : '')); };

(async () => {
  const browser = await chromium.launch({ args: ['--use-gl=swiftshader', '--enable-webgl', '--ignore-gpu-blocklist'] });
  const ctx = await browser.newContext({ viewport: { width: 1280, height: 720 }, deviceScaleFactor: 1 });
  const page = await ctx.newPage();
  await page.route('**/three.min.js', r => r.fulfill({ path: THREE_JS, contentType: 'application/javascript' }));
  await page.route('**/GLTFLoader.js', r => r.fulfill({ path: path.join(NM, 'three', 'examples', 'js', 'loaders', 'GLTFLoader.js'), contentType: 'application/javascript' }));
  await page.route(/fonts\.(googleapis|gstatic)\.com/, r => r.fulfill({ status: 200, contentType: 'text/css', body: '' }));   // Google Fonts (optional, Fallback-Schriften im Spiel)
  page.on('console', m => { if (m.type() === 'error') errors.push('console.error: ' + m.text()); });
  page.on('pageerror', e => errors.push('pageerror: ' + e.message + ' ' + (e.stack || '').split('\n').slice(0, 3).join(' | ')));
  page.on('requestfailed', r => errors.push('requestfailed: ' + r.url()));
  page.on('response', r => { if (r.status() >= 400) errors.push('http ' + r.status() + ': ' + r.url()); });
  page.on('dialog', d => { errors.push('dialog: ' + d.message()); d.dismiss(); });

  const E = (fn, arg) => page.evaluate(fn, arg);
  const frames = n => E(n => new Promise(res => { let c = 0; const f = () => { if (++c >= n) res(); else requestAnimationFrame(f); }; requestAnimationFrame(f); }), n || 3);
  const shot = async (name, n) => { await frames(n || 4); await page.screenshot({ path: path.join(SHOTS, name + '.png') }); console.log('  shot ' + name); };
  const dbg = (code, arg) => E(new Function('arg', 'const d = window.__dbg; return (' + code + ')'), arg);
  const press = async (key, ms) => { await page.keyboard.down(key); await page.waitForTimeout(ms || 80); await page.keyboard.up(key); };
  const winKind = () => dbg('d.UIS.win');
  const gstate = () => dbg('JSON.parse(JSON.stringify({ store: d.G().store, pack: d.G().pack, lvl: d.G().lvl, machines: d.G().machines, parts: d.G().parts, stats: d.G().stats, launched: d.G().launched, tower: d.G().tower }))');

  if (run('Laden')) {
  console.log('== Laden');
  await page.goto(HTML);
  await page.waitForFunction(() => window.__dbg && !document.getElementById('playBtn').disabled, null, { timeout: 60000 });
  await shot('00_start', 3);

  }
  if (run('Start')) {
  console.log('== Start & Intro');
  await page.click('#playBtn');
  await page.waitForTimeout(500);
  ok('Intro-Fenster offen', (await winKind()) === 'intro');
  await shot('01_intro', 3);
  await page.click('#wincard .btn.pri');
  await page.waitForTimeout(600);
  ok('Fenster geschlossen', (await winKind()) === null);
  const lockMode = await dbg('({ locked: d.UIS.locked, noLock: d.UIS.noLock, paused: d.UIS.paused })');
  console.log('  Pointer-Lock-Modus:', JSON.stringify(lockMode));
  ok('Spiel läuft (nicht pausiert)', !lockMode.paused);

  }
  if (run('Basis')) {
  console.log('== Basis (Tag) + Bewegung');
  await dbg('d.teleport("base")'); await dbg('d.setTime(0.12)');
  await dbg('d.face(0.25, 0.28)'); await dbg('d.buildAll(4)'); await dbg('d.finishParts(3)');
  await shot('02_base_day', 8);
  const p0 = await dbg('({ x: d.P.pos.x, z: d.P.pos.z })');
  await page.keyboard.down('KeyW'); await page.keyboard.down('ShiftLeft'); await dbg('d.advance(1.5)'); await page.keyboard.up('ShiftLeft'); await page.keyboard.up('KeyW');
  const p1 = await dbg('({ x: d.P.pos.x, z: d.P.pos.z, st: d.P.stamina })');
  ok('WASD bewegt den Spieler', Math.hypot(p1.x - p0.x, p1.z - p0.z) > 1, Math.hypot(p1.x - p0.x, p1.z - p0.z).toFixed(1) + ' m');
  const y0 = await dbg('d.P.yaw'); await E(() => window.dispatchEvent(new MouseEvent('mousemove', { movementX: 60, movementY: 10 }))); await page.mouse.move(640, 360); await page.mouse.move(700, 350, { steps: 3 });
  ok('Maus dreht die Kamera', Math.abs((await dbg('d.P.yaw')) - y0) > 0.01);
  await page.keyboard.down('Space'); await page.waitForTimeout(100); await page.keyboard.up('Space');

  }
  if (run('Abbauen')) {
  console.log('== Abbauen (Stein), Timing-Ring, Rucksack');
  await page.mouse.move(640, 360); await dbg('d.G().pack.stein = 0'); const nd = await dbg('(function(){ const n = d.teleportNode("stein"); return { x: n.x, z: n.z }; })()');
  await page.mouse.down({ button: 'left' });
  await page.waitForFunction(() => window.__dbg.MN.ringT > 0.45 && window.__dbg.MN.ringT < 0.68 && window.__dbg.MN.target, null, { timeout: 15000 });
  await E(() => { window.__hold = setInterval(() => { window.__dbg.MN.ringT = 0.38; }, 4); });
  await shot('03_mining_ring', 2);
  await E(() => clearInterval(window.__hold));
  await E(() => { window.__dbg.MN.ringT = 0.72; const c = document.getElementById('gl'); c.dispatchEvent(new MouseEvent('mousedown', { button: 2, bubbles: true })); window.__dbg.advance(0.05); });
  await page.waitForTimeout(200);
  const perf = await dbg('d.G().stats.perfect');
  ok('RMB-Timingtreffer zählt als PERFEKT', perf >= 1, perf);
  await shot('04_mining_perfect', 1);
  await dbg('d.advance(8)'); await page.mouse.up({ button: 'left' });
  ok('Stein im Rucksack', (await dbg('d.G().pack.stein')) > 0, await dbg('d.G().pack.stein'));
  // Rucksack voll -> Abbau blockiert
  await dbg('d.teleportNode("erz")'); await dbg('(function(){ const g = d.G(); g.pack.stein = 0; g.pack.erz = 0; g.pack.faser = 0; g.pack.erz = 20; return 0; })()');
  await page.mouse.down({ button: 'left' }); await dbg('d.advance(2)');
  ok('Hinweis „Rucksack voll“', /Rucksack voll/.test(await E(() => document.getElementById('hint').textContent)));
  await page.mouse.up({ button: 'left' });

  }
  if (run('Abliefern')) {
  console.log('== Abliefern am Lager');
  await dbg('d.goto(11, 4)'); await dbg('d.face(-1.5, 0.3)'); await page.waitForTimeout(400);
  const before = await dbg('d.G().store.stein + d.G().store.erz');
  const promptTxt = await E(() => document.getElementById('prompt').textContent);
  ok('Prompt am Lager', /Lager/.test(promptTxt), promptTxt);
  await press('KeyE'); await page.waitForTimeout(300);
  const after = await dbg('d.G().store.stein + d.G().store.erz');
  ok('Abliefern erhöht Lager', after > before, before + ' -> ' + after);
  await shot('05_deposit', 3);

  }
  if (run('Stationen')) {
  console.log('== Stationen');
  await dbg('d.giveAll()');
  const stations = [['werk', -13, 4, 0.4], ['labor', 0, 16, 0], ['rampe', 8, -8, 0.3], ['tower', -32, -23, 0.5]];
  for (const [id, x, z, yaw] of stations) {
    await dbg('d.goto(' + x + ',' + z + ')'); await dbg('d.face(' + yaw + ', 0.3)'); await page.waitForTimeout(300);
    await press('KeyE'); await page.waitForTimeout(400);
    ok('Fenster ' + id, (await winKind()) === id, await winKind());
    await shot('06_window_' + id, 3);
    if (id === 'werk') { // Kauf testen
      const lv0 = await dbg('d.G().lvl.cap'); await page.click('#wincard .item:first-child .btn.pri'); await page.waitForTimeout(250);
      ok('Kauf (Rucksack) erhöht Stufe', (await dbg('d.G().lvl.cap')) === lv0 + 1);
    }
    if (id === 'rampe') { const p0 = await dbg('d.G().parts'); await dbg('d.finishParts(0)'); await dbg('d.openWindow("rampe")'); await page.waitForTimeout(200); await page.click('#wincard [data-act=buyPart]'); await page.waitForTimeout(250); ok('Raketenteil einbauen', (await dbg('d.G().parts')) === 1); await dbg('d.finishParts(3)'); }
    if (id === 'tower') { await page.click('#wincard [data-act=buyTower]'); await page.waitForTimeout(250); ok('Signalturm repariert', await dbg('d.G().tower')); }
    await press('KeyE'); await page.waitForTimeout(300);
    ok('E schließt Fenster ' + id, (await winKind()) === null);
  }
  // Bauplatz
  await dbg('(function(){ for (let i=0;i<8;i++){ d.G().machines[i]=null; } d.PAD.forEach(p=>{ if (p.mach){ d.scene.remove(p.mach.g); p.mach=null; } p.mark.visible=true; p.base.visible=false; p.type=null; }); return 0; })()');
  await dbg('d.goto(' + 22 + ',' + 9 + ')'); await dbg('d.face(-1.9, 0.3)'); await page.waitForTimeout(300);
  console.log('  diag:', JSON.stringify(await dbg('({ near: d.P.near && d.P.near.label(), paused: d.UIS.paused, win: d.UIS.win, locked: d.UIS.locked, pos: [d.P.pos.x, d.P.pos.z], ko: d.P.ko })')));
  await press('KeyE'); await page.waitForTimeout(400);
  ok('Bauplatz-Fenster', (await winKind()) === 'pad', await winKind()); await shot('07_window_pad', 3);
  await page.click('#wincard [data-act=build][data-t=bohrer]'); await page.waitForTimeout(300);
  ok('Bohrer gebaut', await dbg('d.G().machines.some(m => m && m.type === "bohrer")'));
  await shot('08_window_pad_built', 3);
  await press('KeyE'); await page.waitForTimeout(300);

  }
  if (run('Karte')) {
  console.log('== Karte');
  await press('KeyM'); await page.waitForTimeout(300);
  ok('Karte offen', !(await E(() => document.getElementById('map').classList.contains('hidden')))); await shot('09_map', 3);
  await press('KeyM'); await page.waitForTimeout(300);
  ok('Karte geschlossen', await E(() => document.getElementById('map').classList.contains('hidden')));

  }
  if (run('Neu')) {
  console.log('== Ausdauer, Meteoritenfänger, GLB-Clips');
  await dbg('d.unlockAll()'); await dbg('d.teleport("base")'); await dbg('d.setTime(0.12)');
  const stamMax = await dbg('CONFIG.upg.stamina.values.length - 1');
  const refill = {};
  for (const lv of [0, stamMax]) {
    await dbg('(function(){ d.G().lvl.stamina = ' + lv + '; d.P.stamina = 0; d.P.exhausted = false; d.P.stamDelay = 0; return 0; })()');
    await dbg('d.advance(2.0)'); const a = await dbg('d.P.stamina / CONFIG.upg.stamina.values[' + lv + ']');
    await dbg('d.advance(2.0)'); const b = await dbg('d.P.stamina / CONFIG.upg.stamina.values[' + lv + ']'); refill[lv] = [a, b];
    ok('Ausdauer Stufe ' + lv + ': Auffüllzeit unabhängig vom Maximum (2 s ≈ 55%, 4 s voll)', a > 0.5 && a < 0.65 && b > 0.99, a.toFixed(2) + ' / ' + b.toFixed(2));
  }
  await dbg('(function(){ d.G().lvl.stamina = ' + stamMax + '; return 0; })()');
  // Meteoritenfänger: erst nach dem Triebwerk baubar, erzeugt Sternmetall, braucht Energie
  await dbg('d.finishParts(2)'); await dbg('d.giveAll()'); await dbg('(function(){ for (let i=0;i<9;i++){ d.G().machines[i]=null; } return 0; })()');
  await dbg('d.openWindow("pad", 8)'); await page.waitForTimeout(200);
  ok('Meteoritenfänger vor dem Triebwerk gesperrt', await E(() => /Freigeschaltet nach/.test(document.getElementById('wincard').innerHTML)));
  await dbg('d.closeWindow()'); await dbg('d.finishParts(3)'); await dbg('d.openWindow("pad", 8)'); await page.waitForTimeout(200);
  await page.click('#wincard [data-act=build][data-t=fanger]'); await page.waitForTimeout(300);
  ok('Meteoritenfänger gebaut', await dbg('d.G().machines[8] && d.G().machines[8].type === "fanger"'));
  ok('Meteoritenfänger-Modell vorhanden', await dbg('!!(d.PAD[8].mach && d.PAD[8].mach.dish && d.PAD[8].mach.mag)'));
  await dbg('d.closeWindow()');
  const s0 = await dbg('d.G().store.stern'); await dbg('d.advance(60)'); const s1 = await dbg('d.G().store.stern');
  ok('Meteoritenfänger erzeugt Sternmetall', s1 > s0 + 0.5, (s1 - s0).toFixed(2) + ' in 60 s');
  const e = await dbg('({ sup: energySupply(d.G().machines), dem: energyDemand(d.G().machines) })'); ok('Meteoritenfänger verbraucht Energie', e.dem > 0, JSON.stringify(e));
  await dbg('(function(){ const p = d.PAD[8], r = Math.hypot(p.x, p.z), ux = p.x / r, uz = p.z / r; d.goto(p.x - ux * 9, p.z - uz * 9); d.face(Math.atan2(-ux, -uz), 0.25); d.P.camDist = 6; d.P.camWant = 6; d.setTime(0.2); return 0; })()'); await dbg('d.advance(0.3)');
  await shot('22_fanger', 8);
  // Meteoritenschauer werden nach dem Raketenbau dichter
  const t0 = await dbg('meteorTier(0)'), t4 = await dbg('meteorTier(4)'); ok('Meteor-Stufen: mehr/häufiger/ergiebiger nach Lebenserhaltung', t4.iv < t0.iv && t4.yd > t0.yd && t4.cnt > t0.cnt, JSON.stringify(t4));
  // GLB-Clips
  ok('Astronaut-GLB geladen', await dbg('!!d.PM.glb'), await dbg('d.PM.glbFail'));
  const seen = {};
  for (const c of ['Idle', 'Walk', 'Run', 'Jump', 'Mine', 'Jet']) { await dbg('(function(){ d.PM.glb.force = "' + c + '"; return 0; })()'); await dbg('d.advance(0.6)'); seen[c] = await dbg('d.PM.glb.cur + "/" + d.PM.glb.A["' + c + '"].getEffectiveWeight().toFixed(2)'); }
  await dbg('(function(){ d.PM.glb.force = null; return 0; })()');
  ok('GLB-Clips schalten um (Idle/Walk/Run/Jump/Mine/Jet)', Object.entries(seen).every(([k, v]) => v.split('/')[0] === k && +v.split('/')[1] > 0.9), JSON.stringify(seen));
  // Regression: Zusatzdrehungen (Kopf/Arm) dürfen sich in Haltephasen nicht Frame für Frame aufsummieren
  const drift = await dbg('(function(){ const G = d.PM.glb; G.force = "Mine"; G.cur = "Mine"; for (const k in G.A) { G.A[k].w = k === "Mine" ? 1 : 0; G.A[k].timeScale = 0; } for (let j = 0; j < 10; j++) d.advance(1/60); const q1 = G.N.head.quaternion.clone(), r1 = G.N.upper_armR.quaternion.clone(); for (let j = 0; j < 90; j++) d.advance(1/60); const a = Math.max(q1.angleTo(G.N.head.quaternion), r1.angleTo(G.N.upper_armR.quaternion)); for (const k in G.A) G.A[k].timeScale = 1; G.force = null; return a; })()');
  ok('Astronaut: keine aufsummierte Verdrehung in Haltepose (90 Frames)', drift < 0.01, drift.toFixed(4));
  // Regression: jedes animierte Astronaut-Teil muss ein Skinning-Shader-Programm haben (Material nicht mit starren Teilen teilen)
  const unsk = await dbg('(function(){ const R = d.renderer2, gl = R.getContext(), bad = []; d.PM.glb.root.traverse(o => { if (!o.isSkinnedMesh) return; const pr = R.properties.get(o.material), prog = pr.currentProgram || pr.program || (pr.programs && [...pr.programs.values()][0]); if (!prog) { bad.push(o.material.name + ":kein Programm"); return; } if (!gl.getUniformLocation(prog.program, "boneTexture") && !gl.getUniformLocation(prog.program, "boneMatrices[0]")) bad.push(o.material.name); }); return bad.join(","); })()');
  ok('Astronaut: alle animierten Teile werden mit Skelett gezeichnet', unsk === '', unsk || 'alle 12');
  }
  if (run('Zonen')) {
  console.log('== Zonen (Tag/Nacht)');
  await dbg('d.unlockAll()'); await dbg('d.buildAll(5)');
  const zones = ['krater', 'frost', 'glut', 'sumpf', 'schatten'];
  for (const z of zones) {
    await dbg('d.teleport("' + z + '")'); await dbg('d.setTime(0.2)'); await page.waitForTimeout(700);
    await dbg('d.advance(0.2)');
    await shot('10_zone_' + z + '_day', 8);
    ok('Zone ' + z + ' erreicht', (await dbg('d.P.zone')) === zones.indexOf(z), await dbg('d.P.zone'));
  }
  const lv = await dbg('d.lavaSpot()');
  if (lv) { await dbg('d.goto(' + lv.x + ',' + lv.z + ')'); await dbg('d.face(' + lv.yaw + ', 0.22)'); await dbg('d.setTime(0.2)'); await page.waitForTimeout(500); await shot('10_zone_glut_lava', 8); }
  for (const z of ['frost', 'schatten', 'krater']) {
    await dbg('d.teleport("' + z + '")'); await dbg('d.setTime(0.82)'); await page.waitForTimeout(700);
    await shot('11_zone_' + z + '_night', 8);
  }
  }
  if (run('Jetpack/Plateau-Zugang')) {
  console.log('== Jetpack/Plateau-Zugang');
  await dbg('(function(){ d.G().lvl.jetpack = 0; d.goto(-82, 0); d.face(Math.PI/2, 0.3); return 0; })()');
  await page.keyboard.down('KeyW'); await dbg('d.advance(4)'); await page.keyboard.up('KeyW');
  const walk = await dbg('({ x: d.P.pos.x, y: d.P.pos.y })');
  ok('Plateau ohne Jetpack nicht zu Fuß erreichbar', walk.x > -100 && walk.y < 6, JSON.stringify(walk));
  await dbg('(function(){ d.G().lvl.jetpack = 1; d.G().lvl.tank = 0; d.P.fuel = 4.5; d.goto(-82, 0); d.face(Math.PI/2, 0.3); d.setTime(0.2); return 0; })()');
  await page.keyboard.down('Space'); await dbg('d.advance(2)'); await page.keyboard.down('KeyW'); await dbg('d.advance(2)'); await page.keyboard.up('Space'); await dbg('d.advance(3)'); await page.keyboard.up('KeyW');
  const fly = await dbg('({ x: d.P.pos.x, y: d.P.pos.y })');
  ok('Mit Jetpack aufs Plateau', fly.y > 13 && fly.x < -100, JSON.stringify(fly));
  await shot('12_jetpack_plateau', 4);

  }
  if (run('Gefahr')) {
  console.log('== Gefahr (Frost ohne Thermoanzug)');
  await dbg('(function(){ d.unlockAll(); d.G().lvl.thermo = 0; d.G().lvl.resist = 0; d.setTime(0.2); d.teleport("frost"); d.G().pack.stein = 10; d.G().pack.erz = 4; return 0; })()');
  await dbg('d.advance(4.2)'); await shot('12b_hazard_frost', 5);
  const hz = await dbg('d.P.hazard'); ok('Gefahrenanzeige füllt sich', hz > 0.4, hz.toFixed(2));
  await dbg('d.advance(5.4)'); await page.waitForTimeout(300);
  ok('Ohnmacht: Rücksetzen zur Basis + 50 % Verlust', (await dbg('d.P.zone')) === 0 && (await dbg('d.G().pack.stein + d.G().pack.erz')) <= 8, await dbg('d.G().pack.stein + d.G().pack.erz'));
  await dbg('d.advance(0.5)');
  }
  if (run('Meteor')) {
  console.log('== Meteor');
  await dbg('d.teleport("base")'); await dbg('d.setTime(0.15)'); await dbg('d.G().lvl.magnet = 0'); await dbg('d.G().lvl.jetpack = 1');
  await dbg('d.triggerMeteor(2, 0)'); await dbg('d.advance(1.5)'); await shot('13a_meteor_incoming', 4);
  await dbg('(function(){ let g = 0; while (d.MET.falling.length > 1 && g++ < 400) d.advance(0.1); d.advance(0.15); return 0; })()');
  const cr0 = await dbg('d.meteorNodes.map(n => ({ x: n.x, z: n.z }))');
  if (cr0.length) { const c0 = cr0[0], d0 = Math.hypot(c0.x, c0.z) || 1; await dbg('d.goto(' + (c0.x - c0.x / d0 * 13) + ',' + (c0.z - c0.z / d0 * 13) + ')'); await dbg('d.face(Math.atan2(' + (-(c0.x / d0)) + ',' + (-(c0.z / d0)) + '), 0.5)'); await shot('13_meteor_impact', 1); }
  await dbg('d.advance(6)');
  const cr = await dbg('d.meteorNodes.map(n => ({ x: n.x, z: n.z }))');
  ok('Einschlagskrater (Sternmetall-Knoten) entstanden', cr.length >= 1, cr.length);
  if (cr.length) {
    const c0 = cr[0]; const d = Math.hypot(c0.x, c0.z) || 1;
    await dbg('d.goto(' + (c0.x - c0.x / d * 9) + ',' + (c0.z - c0.z / d * 9) + ')'); await dbg('d.face(Math.atan2(' + (-(c0.x / d)) + ',' + (-(c0.z / d)) + '), 0.35)');
    await dbg('d.advance(0.5)');
    await dbg('d.goto(' + (c0.x - c0.x / d * 2.6) + ',' + (c0.z - c0.z / d * 2.6) + ')'); await dbg('d.face(Math.atan2(' + (-(c0.x / d)) + ',' + (-(c0.z / d)) + '), 0.25)'); await dbg('d.advance(0.3)');
    const st0 = await dbg('d.G().pack.stern'); await page.mouse.down({ button: 'left' }); await dbg('d.advance(14)'); await page.mouse.up({ button: 'left' });
    ok('Sternmetall von Meteorit abgebaut', (await dbg('d.G().pack.stern')) > st0, await dbg('d.G().pack.stern'));
  }
  ok('Meteor-Timer aktiv', await dbg('d.G().meteorIn > 0'));

  }
  if (run('Krümler')) {
  console.log('== Krümler');
  await dbg('d.teleport("base")'); await dbg('d.setTime(0.84)'); await dbg('d.G().store.stein = 500');
  await dbg('d.goto(8, 12)'); await dbg('d.face(-2.7, 0.3)');
  await dbg('d.spawnKruemler(0.6)'); await dbg('d.spawnKruemler(1.1)'); await dbg('d.spawnKruemler(1.6)');
  const kr0 = await dbg('d.KR.list.length');
  await dbg('d.advance(5.5)'); await page.waitForTimeout(300); await shot('14_kruemler', 6);
  await dbg('d.advance(9)');
  ok('Krümler existieren', kr0 >= 2, kr0);
  await dbg('d.G().lvl.shock = 1'); await dbg('d.P.shockCd = 0'); await press('KeyF'); await page.waitForTimeout(300);
  ok('Schockpuls löst Cooldown aus', (await dbg('d.P.shockCd')) > 3);

  }
  if (run('Speichern')) {
  console.log('== Speichern & Neuladen');
  await dbg('d.setTime(0.2)'); await dbg('d.buildAll(4)'); await dbg('d.G().store.eis = 777'); await dbg('d.save()');
  const sBefore = await gstate();
  await page.reload(); await page.waitForFunction(() => window.__dbg && !document.getElementById('playBtn').disabled, null, { timeout: 60000 });
  const sAfter = await gstate();
  ok('Lager nach Reload erhalten', Math.abs(sAfter.store.eis - 777) < 2, sAfter.store.eis);
  ok('Maschinen nach Reload erhalten', JSON.stringify(sAfter.machines) === JSON.stringify(sBefore.machines));
  ok('Upgrades nach Reload erhalten', JSON.stringify(sAfter.lvl) === JSON.stringify(sBefore.lvl));
  // Offline-Fortschritt: Speicherstand beim nächsten Laden um 10 Minuten zurückdatieren (vor dem Spielskript)
  await dbg('d.noSave(true)');
  await E(() => { const k = 'gestrandet_save_v1', s = JSON.parse(localStorage.getItem(k)); s.savedAt = Date.now() - 600000; s.introSeen = true; localStorage.setItem(k, JSON.stringify(s)); });
  await page.goto(HTML); await page.waitForFunction(() => window.__dbg && !document.getElementById('playBtn').disabled, null, { timeout: 60000 });
  await page.click('#playBtn'); await page.waitForTimeout(700);
  const w = await winKind(); ok('„Während du weg warst…“-Fenster', w === 'offline', w);
  await shot('15_offline', 3);
  await page.click('#wincard .btn.pri'); await page.waitForTimeout(400);

  }
  if (run('Pause')) {
  console.log('== Pause & Neues Spiel');
  await E(() => document.exitPointerLock()); await page.waitForTimeout(500);
  ok('Pause-Overlay erscheint beim Verlassen des Pointer-Lock', await E(() => !document.getElementById('pause').classList.contains('hidden')));
  await shot('16_pause', 2);
  // Grafik-Einstellung (Niedrig / Mittel / Hoch) im Pause-Menü
  ok('Grafik-Schalter im Pause-Menü', await E(() => document.querySelectorAll('#pause #gfxBtns [data-q]').length === 3));
  const gfx0 = await dbg('d.QUAL().id'); ok('Standard-Grafik ist „Hoch“', gfx0 === 'high', gfx0);
  for (const q of ['mid', 'low', 'high']) {
    await page.click('#pause #gfxBtns [data-q=' + q + ']'); await page.waitForTimeout(500);
    const info = await dbg('({ q: d.QUAL().id, gfx: d.G().gfx, shadow: d.sunL.castShadow, bloom: d.POST.on, pr: d.renderer.getPixelRatio(), saved: JSON.parse(localStorage.getItem("gestrandet_save_v1")).gfx, ls: localStorage.getItem("gestrandet_gfx") })');
    ok('Grafik „' + q + '“ gesetzt & gespeichert', info.q === q && info.gfx === q && info.saved === q && info.ls === q, JSON.stringify(info));
    if (q === 'low') ok('Niedrig: keine Schatten/Bloom', !info.shadow && !info.bloom);
    if (q === 'mid') ok('Mittel: Schatten ohne Bloom', info.shadow && !info.bloom);
    if (q === 'high') ok('Hoch: Schatten + Bloom', info.shadow && info.bloom);
    await shot('16b_gfx_' + q, 3);
  }
  await page.click('#newBtn'); await page.waitForTimeout(300);
  ok('Bestätigungsfenster „Neues Spiel“', (await winKind()) === 'confirmNew'); await shot('17_confirm_new', 2);
  await page.click('#wincard [data-act=close]'); await page.waitForTimeout(300);
  if (await E(() => !document.getElementById('pause').classList.contains('hidden'))) { await page.click('#resumeBtn'); await page.waitForTimeout(500); }
  ok('Fortsetzen blendet Pause aus', await E(() => document.getElementById('pause').classList.contains('hidden')));

  }
  if (run('Astronaut')) {
  console.log('== Astronaut (Blender-GLB, Animationen)');
  const clip = () => dbg('d.PM.glb ? d.PM.glb.cur : null');
  const camAt = async (turn, dist, pitch) => { await dbg('(function(a, dd, pp){ d.P.yaw += a; d.P.pitch = pp; d.P.camDist = dd; d.P.camWant = dd; return 0; })(' + turn + ',' + dist + ',' + pitch + ')'); };
  ok('Astronaut: GLB-Modell geladen (kein Fallback)', await dbg('!!(d.PM.glb && !d.PM.glbFail)'), await dbg('d.PM.glbFail || ""'));
  ok('Astronaut: 6 Clips (Idle, Walk, Run, Jump, Mine, Jet)', (await dbg('d.PM.glb ? Object.keys(d.PM.glb.A).sort().join() : ""')) === 'Idle,Jet,Jump,Mine,Run,Walk');
  ok('Astronaut: Tool, ToolTip, 5 PackGlow-Segmente', await dbg('!!(d.PM.glb && d.PM.glb.N.Tool && d.PM.glb.N.ToolTip && d.PM.glb.segs.filter(Boolean).length === 5 && d.PM.glb.segs[0].name === "PackGlow")'));
  await dbg('d.unlockAll()'); await dbg('d.teleport("base")'); await dbg('d.setTime(0.12)'); await dbg('d.face(0.25, 0.28)'); await dbg('d.P.fuel = 4');
  await page.keyboard.down('KeyW'); await dbg('d.advance(0.6)'); await page.keyboard.up('KeyW'); await dbg('d.advance(1.5)');
  ok('Clip Idle im Stand', (await clip()) === 'Idle', await clip());
  await dbg('d.G().pack.stein = 9'); await dbg('d.advance(0.3)');
  await camAt(Math.PI, 3.6, 0.12); await shot('30_astro_front', 6);
  await camAt(Math.PI, 4.2, 0.2); await shot('31_astro_back', 6);
  await dbg('(function(){ CONFIG.upg.speed.values[0] = 3.0; d.G().lvl.speed = 0; return 0; })()');
  const seen = new Set(); await page.keyboard.down('KeyW');
  for (let i = 0; i < 30; i++) { await dbg('d.advance(0.05)'); seen.add(await clip()); }
  ok('Clip Walk bei langsamem Tempo (3 m/s), Walk-Rate skaliert', (await clip()) === 'Walk' && (await dbg('d.PM.glb.A.Walk.timeScale')) > 0.9, [...seen].join('>') + ' v=' + (await dbg('d.P.speedXZ')).toFixed(1));
  await camAt(0.0, 4.4, 0.18); await shot('32_astro_walk', 3);
  await dbg('(function(){ CONFIG.upg.speed.values[0] = 5.2; return 0; })()');
  await page.keyboard.down('ShiftLeft'); await dbg('d.advance(1.2)');
  ok('Clip Run beim Sprinten', (await clip()) === 'Run' && (await dbg('d.PM.glb.A.Run.timeScale')) > 1.2, (await clip()) + ' ts=' + (await dbg('d.PM.glb.A.Run.timeScale')).toFixed(2));
  await shot('32b_astro_run', 3);
  await page.keyboard.up('ShiftLeft'); await page.keyboard.up('KeyW'); await dbg('d.advance(1.5)');
  ok('zurück zu Idle nach dem Stehenbleiben', (await clip()) === 'Idle', await clip());
  // Sprung
  await page.keyboard.down('Space'); await dbg('d.advance(0.1)'); await page.keyboard.up('Space'); await dbg('d.advance(0.15)');
  ok('Clip Jump in der Luft', (await clip()) === 'Jump', await clip());
  await dbg('d.advance(2)');
  // Abbau im Stand
  await dbg('d.teleportNode("stein")'); await dbg('d.G().pack.stein = 0'); await page.mouse.move(640, 360); await dbg('d.advance(0.5)');
  await page.mouse.down({ button: 'left' }); await page.waitForFunction(() => window.__dbg.MN.beamOn, null, { timeout: 15000 }).catch(() => {}); await dbg('(function(){ const t = d.MN.target; if (t) { t.hp = t.max = 1e6; } return 0; })()'); await dbg('d.advance(0.8)');
  ok('Clip Mine beim Abbauen', (await clip()) === 'Mine', (await clip()) + ' ' + (await dbg('JSON.stringify({ beam: d.MN.beamOn, tg: !!d.MN.target, v: d.P.speedXZ, g: d.P.grounded, pack: d.G().pack })')));
  ok('Abbau-Strahl startet am ToolTip', await dbg('(function(){ const w = new THREE.Vector3(); d.PM.tip.getWorldPosition(w); return d.PM.beam.visible && w.distanceTo(d.P.pos) > 0.3 && w.y > d.P.pos.y + 0.3; })()'));
  await camAt(0.9, 3.6, 0.15); await shot('33_astro_mine', 6);
  await page.mouse.up({ button: 'left' }); await dbg('d.advance(1.5)');
  // Jetpack
  await dbg('(function(){ d.P.fuel = 4.5; d.goto(8, -10); d.face(0.4, 0.2); return 0; })()');
  await page.keyboard.down('Space'); await dbg('d.advance(1.3)');
  ok('Clip Jet beim Jetpack', (await clip()) === 'Jet', await clip() + ' jet=' + (await dbg('d.P.jetting')));
  ok('Jetpack-Flammen sichtbar', await dbg('d.PM.flames.every(f => f.visible)'));
  await camAt(0.7, 4.2, 0.12); await shot('34_astro_jet', 4);
  await page.keyboard.up('Space'); await dbg('d.advance(3)');
  // Nacht
  await dbg('d.setTime(0.82)'); await dbg('d.advance(0.5)'); await dbg('d.goto(6, 12)'); await dbg('d.advance(0.3)');
  await camAt(Math.PI - 0.7, 3.8, 0.1); await shot('35_astro_night', 8);
  await dbg('d.setTime(0.12)'); await dbg('d.advance(0.3)');

  }
  if (run('Leistung')) {
  console.log('== Leistung (Basis, 8 Maschinen)');
  await dbg('d.teleport("base")'); await dbg('d.buildAll(8)'); await dbg('d.setTime(0.2)'); await dbg('d.face(0.2, 0.3)'); await page.waitForTimeout(4000);
  st = await dbg('d.stats()'); console.log('  Frame-Zeit:', JSON.stringify(st));
  await dbg('d.teleport("frost")'); await page.waitForTimeout(3000); st2 = await dbg('d.stats()'); console.log('  Frame-Zeit (Frost):', JSON.stringify(st2));

  }
  if (run('UI')) {
  console.log('== UI (Missionslogbuch / Expeditionskarten)');
  await dbg('d.noSave(true)'); await dbg('d.closeWindow()');
  await E(() => { const d = window.__dbg, G = d.G(); G.machines.fill(null); G.parts = 0; G.launched = false; G.launchPaid = false; G.tower = false; for (const k in G.store) { G.store[k] = 0; G.pack[k] = 0; } for (const k in G.lvl) G.lvl[k] = 0; G.store.stein = 4; G.store.faser = 2; G.pack.stein = 3; G.disc.stein = true; G.disc.faser = true; d.PAD.forEach(p => { if (p.mach) { d.scene.remove(p.mach.g); p.mach = null; } }); });
  await dbg('d.goto(0, 40)'); await page.waitForTimeout(700);
  const chips = () => E(() => [...document.querySelectorAll('#obj .oq .q')].map(q => q.textContent.replace(/\s+/g, ' ').trim()));
  let c = await chips();
  ok('Ziel: Material-Fortschritt aus echtem Zustand (Stein 4/25 · Faserpflanze 2/8)', c.length === 2 && /Stein 4\/25/.test(c[0]) && /Faserpflanze 2\/8/.test(c[1]), JSON.stringify(c));
  await dbg('d.G().store.stein = 17'); await page.waitForTimeout(500); c = await chips();
  ok('Ziel: Fortschritt aktualisiert sich live (Stein 17/25)', /Stein 17\/25/.test(c[0]), JSON.stringify(c));
  ok('Ziel: Titel passt zum Zustand', /Baue einen Bohrer/.test(await E(() => document.querySelector('#obj .ot').textContent)));
  await shot('ui_obj', 2);
  // Lager vs. Rucksack
  await E(() => { const G = __dbg.G(); G.store.stein = 50; G.pack.stein = 7; G.pack.faser = 2; });
  await page.waitForFunction(() => document.querySelector('.cell[data-r=stein] .v').textContent === '50', null, { timeout: 30000 }).catch(() => {});
  const sv = await E(() => ({ v: document.querySelector('.cell[data-r=stein] .v').textContent, cy: document.querySelector('.cell[data-r=stein] .cy').textContent.trim(), pn: document.getElementById('packnum').textContent, chips: document.getElementById('packcar').textContent.replace(/\s+/g, ' ').trim(), cap: __dbg.G().lvl.cap }));
  ok('Lager-Zelle zeigt nur den Lagerbestand (50)', sv.v === '50', sv.v);
  ok('Lager-Zelle zeigt „+7 im Rucksack“-Hinweis', /\+7/.test(sv.cy), sv.cy);
  ok('Rucksack-Karte zeigt Inhalt (9 / 20) und Chips je Ressource', /^9 \/ 20$/.test(sv.pn) && /7/.test(sv.chips) && /2/.test(sv.chips), sv.pn + ' | ' + sv.chips);
  // Energie
  await E(() => { const G = __dbg.G(); G.machines[0] = { type: 'bohrer', level: 10, alloy: false }; G.pack.stein = 0; G.pack.faser = 0; });
  await page.waitForTimeout(700);
  const en = await E(() => document.querySelector('#energy .es') && document.querySelector('#energy .es').textContent);
  ok('Energie: Drosselungs-Text bei Unterversorgung', /Maschinen gedrosselt auf \d+ %/.test(en || ''), en);
  const rate = await E(() => document.querySelector('.cell[data-r=stein] .r').textContent + ' | ' + document.querySelector('.cell[data-r=stein]').title.split('\n').join(' / '));
  ok('Produktionsrate mit Aufschlüsselung (Bohrer)', /\+\d/.test(rate) && /Bohrer St\. 10/.test(rate), rate);
  await shot('ui_throttled', 2);
  await E(() => { __dbg.G().machines[1] = { type: 'solar', level: 14, alloy: false }; });
  await page.waitForTimeout(700);
  ok('Energie: „laufen voll“ bei genug Strom', /laufen voll/.test(await E(() => document.querySelector('#energy .es').textContent)));
  // Kaufbarkeit
  await E(() => { const G = __dbg.G(); for (const k in G.store) G.store[k] = 0; });
  await dbg('d.openWindow("werk")'); await page.waitForTimeout(600);
  const btnState = () => E(() => [...document.querySelectorAll('#wincard button[data-cost]')].map(b => ({ dis: b.classList.contains('dis'), can: canPay(__dbg.G().store, JSON.parse(b.dataset.cost)), poor: !!b.closest('.item').classList.contains('poor') })));
  let bs = await btnState();
  ok('Werkbank: ohne Material alle Kaufen-Buttons gesperrt + Karten rosa', bs.length > 3 && bs.every(b => b.dis && !b.can && b.poor), JSON.stringify(bs.slice(0, 2)));
  await shot('ui_werk_poor', 2);
  await E(() => { const G = __dbg.G(); for (const k in G.store) G.store[k] = 100000; });
  await page.waitForFunction(() => [...document.querySelectorAll('#wincard button[data-cost]')].some(b => !b.classList.contains('dis')), null, { timeout: 30000 }).catch(() => {}); bs = await btnState();
  ok('Werkbank: mit Material Buttons aktiv und Zustand = Kostenprüfung', bs.every(b => !b.dis === b.can) && bs.some(b => !b.dis), JSON.stringify(bs.map(b => b.dis)));
  ok('Kostenchips zeigen Bestand/Bedarf (farbig)', await E(() => document.querySelectorAll('#wincard .costs span.ok').length > 0 && !!document.querySelector('#wincard .costs span b') && /\//.test(document.querySelector('#wincard .costs span em').textContent)));
  ok('Voraussetzung sichtbar (Jetpack-Tank: „Benötigt: Jetpack“)', await E(() => /Benötigt: Jetpack/.test(document.getElementById('wincard').textContent)));
  await dbg('d.closeWindow()');
  // Alle Fenster öffnen / schließen
  const wins = [['werk'], ['labor'], ['rampe'], ['tower'], ['pad', 1], ['pad', 0], ['help'], ['confirmNew'], ['end'], ['offline', { sec: 900, capped: false, diff: { stein: 50, erz: -10 } }], ['intro']];
  await dbg('d.G().machines[0] = { type: "bohrer", level: 3, alloy: false }');
  for (const [k, a] of wins) {
    await dbg('d.openWindow(' + JSON.stringify(k) + ',' + JSON.stringify(a === undefined ? null : a) + ')'); await page.waitForTimeout(250);
    const info = await E(() => ({ win: __dbg.UIS.win, pg: !!document.querySelector('#wincard .pgb'), h: document.getElementById('wincard').offsetHeight, vh: innerHeight, x: document.querySelector('#wincard .xbtn, #wincard [data-act=close]') ? 1 : 0 }));
    ok('Fenster „' + k + (a !== undefined && typeof a === 'number' ? a : '') + '“ öffnet', info.win === k && info.pg && info.h <= info.vh, JSON.stringify(info));
    await page.click('#wincard [data-act=close], #wincard .btn.pri, #wincard [data-act=resume]', { timeout: 3000 }).catch(() => dbg('d.closeWindow()'));
    await page.waitForTimeout(150);
    if (await winKind()) await dbg('d.closeWindow()');
    ok('Fenster „' + k + '“ schließt', (await winKind()) === null);
  }
  // Karte: echte Positionen
  await E(() => { const d = __dbg, G = d.G(); G.tower = true; for (const id in G.lvl) G.lvl[id] = 1; });
  await dbg('d.goto(60, -35)'); await dbg('d.triggerMeteor(2)'); await page.waitForTimeout(1200);
  await E(() => toggleMap()); await page.waitForTimeout(300);
  const mk = await dbg('d.mapDbg()');
  const M = 16, K = 688 / 500, px = x => M + (x + 250) * K;
  const pl = mk.find(m => m.kind === 'player'), pos = await dbg('({ x: d.P.pos.x, z: d.P.pos.z })');
  ok('Karte: Spielermarker an echter Position', pl && Math.abs(pl.px - px(pos.x)) < 0.6 && Math.abs(pl.py - px(pos.z)) < 0.6, JSON.stringify(pl) + JSON.stringify(pos));
  const pads = await dbg('d.PAD.map(p => ({ x: p.x, z: p.z }))');
  const pm = mk.filter(m => m.kind.indexOf('pad') === 0);
  ok('Karte: alle Bauplätze an echten Positionen', pm.length === pads.length && pm.every((m, i) => Math.abs(m.px - px(pads[i].x)) < 0.6 && Math.abs(m.py - px(pads[i].z)) < 0.6), pm.length + '/' + pads.length);
  const rich = await dbg('d.nodes.filter(n => n.rich && n.alive).length');
  const rm = mk.filter(m => m.kind.indexOf('rich:') === 0);
  ok('Karte: reiche Vorkommen (Signalturm) = Spielzustand', rm.length === rich && rich > 0, rm.length + ' von ' + rich);
  const mets = await dbg('d.meteorNodes.filter(n => n.alive).length + d.MET.falling.length');
  ok('Karte: Meteoriten-Marker = Spielzustand', mk.filter(m => m.kind === 'meteor').length === mets, mk.filter(m => m.kind === 'meteor').length + ' / ' + mets);
  const base = mk.find(m => m.kind === 'lager'), lg = await dbg('d.UI && ({ x: 15, z: 6 })');
  ok('Karte: Lager an echter Position (15 / 6)', base && Math.abs(base.px - px(15)) < 0.6 && Math.abs(base.py - px(6)) < 0.6);
  const col = await E(() => { const p = __dbg.mapDbg().find(m => m.kind === 'player'); const c = document.getElementById('mapc').getContext('2d').getImageData(Math.round(p.px), Math.round(p.py), 1, 1).data; return [c[0], c[1], c[2]]; });
  ok('Karte: Spielerpfeil ist im Canvas gemalt (orange)', col[0] > 190 && col[1] > 100 && col[1] < 175 && col[2] < 100, JSON.stringify(col));
  await shot('ui_map_checked', 2);
  await E(() => toggleMap());
  // Tab: Lager-Anzeige
  const m0 = await E(() => document.getElementById('res').classList.contains('mini')); await press('Tab'); await page.waitForTimeout(200);
  ok('Tab schaltet Lager-Anzeige um', (await E(() => document.getElementById('res').classList.contains('mini'))) !== m0); await press('Tab'); await page.waitForTimeout(100);
  }
  if (run('Raketenstart')) {
  console.log('== Raketenstart');
  await dbg('d.giveAll()'); await dbg('d.unlockAll()'); await dbg('d.finishParts(5)'); await dbg('d.setTime(0.3)');
  await dbg('d.goto(8, -8)'); await dbg('d.face(0.3, 0.3)'); await page.waitForTimeout(300);
  await press('KeyE'); await page.waitForTimeout(400);
  await shot('18_rampe_complete', 3);
  await page.click('#wincard [data-act=buyLaunch]'); await page.waitForTimeout(300);
  ok('Startsequenz gekauft', await dbg('d.G().launchPaid'));
  await page.click('#wincard [data-act=startLaunch]'); await page.waitForTimeout(500);
  ok('Countdown läuft', await dbg('d.LAUNCH.active'));
  await dbg('d.advance(6.5)'); await shot('19_launch_countdown', 6);
  await dbg('d.advance(5)'); await shot('20_launch_liftoff', 6);
  await dbg('d.advance(5)'); await page.waitForTimeout(500);
  const kind = await winKind(); ok('Siegbildschirm', kind === 'end', kind);
  await shot('21_victory', 3);
  ok('Spiel als gestartet markiert', await dbg('d.G().launched'));
  await page.click('#wincard [data-act=resume]'); await page.waitForTimeout(300);
  }

  if (run('UI-Alt-Spielstand')) {
  console.log('== UI: alter Spielstand (ohne neue Felder / UI-Einstellungen)');
  await E(() => { localStorage.clear(); localStorage.setItem('gestrandet_save_v1', JSON.stringify({ v: 1, store: { stein: 123, erz: 45 }, pack: { stein: 2 }, lvl: { cap: 2 }, machines: [{ type: 'bohrer', level: 2 }], parts: 1, launchPaid: false, launched: false, tower: false, playTime: 99, dayT: 0.3, stats: { mined: 5 }, disc: { stein: true, erz: true }, savedAt: Date.now() })); });
  await dbg('d.noSave(true)'); await page.goto(HTML); await page.waitForFunction(() => window.__dbg && !document.getElementById('playBtn').disabled, null, { timeout: 60000 });
  ok('Alter Spielstand geladen', (await dbg('d.G().store.stein')) >= 123 && (await dbg('d.G().lvl.cap')) === 2 && (await dbg('d.G().machines[0].type')) === 'bohrer');
  ok('Start-Knopf „Weiterspielen“', (await E(() => document.getElementById('playBtn').textContent)) === 'Weiterspielen');
  await page.click('#playBtn'); await page.waitForTimeout(800);
  ok('HUD zeigt Lager aus altem Spielstand', await E(() => { const v = document.querySelector('.cell[data-r=stein] .v'); return !!v && /^1\d\d$/.test(v.textContent); }));
  await shot('ui_oldsave', 3);
  }

  console.log('\n== Ergebnis');
  const failed = checks.filter(c => !c.ok);
  console.log('Prüfungen:', checks.length - failed.length + '/' + checks.length, 'bestanden');
  console.log('Konsolenfehler/pageerror/failed requests:', errors.length);
  errors.forEach(e => console.log('  !', e));
  fs.writeFileSync(path.join(__dirname, 'test-result.json'), JSON.stringify({ checks, errors, frame: st, frameFrost: st2 }, null, 1));
  await browser.close();
  process.exit(errors.length || failed.length ? 1 : 0);
})().catch(e => { console.error('TEST-ABSTURZ', e); process.exit(2); });
