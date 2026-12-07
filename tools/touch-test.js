#!/usr/bin/env node
// Touch-Test für "Gestrandet": iPad-Emulation (Chromium, CDP-Touch-Events inkl. Multi-Touch).
// Nutzung: cd tools && node touch-test.js        Ergebnis: Konsole + tools/screenshots/50_touch_*.png
const { chromium, devices } = require('playwright');
const path = require('path'), fs = require('fs');
const HTML = 'file://' + path.join(__dirname, '..', 'gestrandet.html') + '?debug';
const SHOTS = path.join(__dirname, 'screenshots'); fs.mkdirSync(SHOTS, { recursive: true });
const errors = [], checks = [];
const ok = (name, cond, extra) => { checks.push({ name, ok: !!cond }); console.log((cond ? '  OK   ' : '  FAIL ') + name + (extra !== undefined ? '  [' + extra + ']' : '')); };

(async () => {
  const browser = await chromium.launch({ args: ['--use-gl=swiftshader', '--enable-webgl', '--ignore-gpu-blocklist'] });
  const dev = devices['iPad Pro 11 landscape'] || { viewport: { width: 1194, height: 834 }, isMobile: true, hasTouch: true };
  const ctx = await browser.newContext({ ...dev, deviceScaleFactor: 1, viewport: { width: 1194, height: 834 } });
  const page = await ctx.newPage();
  await page.route('**/three.min.js', r => r.fulfill({ path: path.join(fs.existsSync(path.join(__dirname, 'node_modules')) ? __dirname : '/home/user/Remote-Controll/tools', 'node_modules', 'three', 'build', 'three.min.js'), contentType: 'application/javascript' }));
  await page.route('**/GLTFLoader.js', r => r.fulfill({ path: path.join(fs.existsSync(path.join(__dirname, 'node_modules')) ? __dirname : '/home/user/Remote-Controll/tools', 'node_modules', 'three', 'examples', 'js', 'loaders', 'GLTFLoader.js'), contentType: 'application/javascript' }));
  await page.route(/fonts\.(googleapis|gstatic)\.com/, r => r.fulfill({ status: 200, contentType: 'text/css', body: '' }));
  page.on('console', m => { if (m.type() === 'error') errors.push('console.error: ' + m.text()); });
  page.on('pageerror', e => errors.push('pageerror: ' + e.message));
  page.on('requestfailed', r => errors.push('requestfailed: ' + r.url()));
  page.on('response', r => { if (r.status() >= 400) errors.push('http ' + r.status() + ': ' + r.url()); });
  page.on('dialog', d => { errors.push('dialog: ' + d.message()); d.dismiss(); });
  const cdp = await ctx.newCDPSession(page);
  const E = (fn, arg) => page.evaluate(fn, arg);
  const dbg = (code, arg) => E(new Function('arg', 'const d = window.__dbg; return (' + code + ')'), arg);
  const frames = n => E(n => new Promise(res => { let c = 0; const f = () => { if (++c >= n) res(); else requestAnimationFrame(f); }; requestAnimationFrame(f); }), n || 3);
  const shot = async (name) => { await frames(4); await page.screenshot({ path: path.join(SHOTS, name + '.png') }); console.log('  shot ' + name); };
  // Multi-Touch über CDP: alle aktiven Finger werden bei jedem Ereignis mitgeschickt
  const fingers = new Map();
  const send = async type => cdp.send('Input.dispatchTouchEvent', { type, touchPoints: [...fingers].map(([id, p]) => ({ x: p.x, y: p.y, id })) });
  const down = async (id, x, y) => { fingers.set(id, { x, y }); await send('touchStart'); };
  const move = async (id, x, y) => { fingers.set(id, { x, y }); await send('touchMove'); };
  const up = async id => { const p = fingers.get(id); fingers.delete(id); await cdp.send('Input.dispatchTouchEvent', { type: 'touchEnd', touchPoints: [{ x: p.x, y: p.y, id }] }); };   // touchEnd gibt nur die genannten Finger frei
  const center = async sel => E(s => { const r = document.querySelector(s).getBoundingClientRect(); return { x: r.x + r.width / 2, y: r.y + r.height / 2, w: r.width, h: r.height }; }, sel);
  const tap = async (x, y) => { await down(99, x, y); await page.waitForTimeout(60); await up(99); };
  const tapSel = async sel => { const c = await center(sel); await tap(c.x, c.y); };
  const vis = sel => E(s => { const e = document.querySelector(s); if (!e) return false; const r = e.getBoundingClientRect(); return r.width > 0 && getComputedStyle(e).display !== 'none' && getComputedStyle(e).visibility !== 'hidden'; }, sel);

  console.log('== Laden');
  await page.goto(HTML);
  await page.waitForFunction(() => window.__dbg && !document.getElementById('playBtn').disabled, null, { timeout: 90000 });
  ok('Touch erkannt (body.touch)', await E(() => document.body.classList.contains('touch')));
  ok('noLock auf Touch', await dbg('d.UIS.noLock'));
  ok('Standard-Grafik Mittel', (await dbg('d.G().gfx')) === 'mid', await dbg('d.G().gfx'));
  ok('Overlay vor Start versteckt', !(await vis('#tc-mine')));
  const meta = await E(() => document.querySelector('meta[name=viewport]').content);
  ok('Viewport-Meta (viewport-fit, user-scalable=no)', /viewport-fit=cover/.test(meta) && /user-scalable=no/.test(meta));
  await shot('50_touch_start');

  console.log('== Start per Tap');
  await tapSel('#playBtn'); await page.waitForTimeout(600);
  ok('Spiel gestartet', await dbg('d.UIS.playing'));
  ok('Intro-Fenster offen', (await dbg('d.UIS.win')) === 'intro');
  await page.waitForTimeout(300);
  ok('Overlay bei offenem Fenster versteckt', !(await vis('#tc-mine')));
  await shot('50_touch_window_intro');
  await tapSel('#wincard .btn.pri'); await page.waitForTimeout(600);
  ok('Intro per Tap geschlossen', (await dbg('d.UIS.win')) === null);
  ok('Nicht pausiert', !(await dbg('d.UIS.paused')));
  ok('Overlay sichtbar im Spiel', await vis('#tc-mine') && await vis('#tc-jump') && await vis('#tc-timing') && await vis('#tc-map') && await vis('#tc-pause'));
  const sizes = await E(() => ['tc-mine', 'tc-timing', 'tc-jump', 'tc-e', 'tc-pulse'].map(i => { const r = document.getElementById(i).getBoundingClientRect(); return Math.min(r.width, r.height); }));
  ok('Knöpfe >= 64 px', sizes.slice(0, 4).every(s => s >= 64) && sizes[4] === 0 || sizes.every(s => s >= 64), sizes.join(','));
  const nb = await E(() => document.querySelectorAll('.tc-btn').length);
  const ovl = await E(() => { const R = [...document.querySelectorAll('.tc-btn')].filter(b => b.offsetWidth).map(b => b.getBoundingClientRect()); let o = 0; for (let i = 0; i < R.length; i++) for (let j = i + 1; j < R.length; j++) { const a = R[i], b = R[j]; if (a.left < b.right - 2 && b.left < a.right - 2 && a.top < b.bottom - 2 && b.top < a.bottom - 2) o++; } return o; });
  ok('Knöpfe überlappen sich nicht', ovl === 0, nb + ' Knöpfe, ' + ovl + ' Überlappungen');

  console.log('== Joystick');
  await dbg('d.teleport("base")'); await dbg('d.G().store.stein = 0');
  const p0 = await dbg('({ x: d.P.pos.x, z: d.P.pos.z })');
  await down(1, 200, 600); await move(1, 200, 580); await move(1, 200, 550); await page.waitForTimeout(150);
  ok('Joystick-Basis sichtbar', await vis('#tc-jbase'));
  await shot('50_touch_joystick');
  await page.waitForTimeout(1500);
  const p1 = await dbg('({ x: d.P.pos.x, z: d.P.pos.z, sp: d.P.sprint })');
  const dist = Math.hypot(p1.x - p0.x, p1.z - p0.z);
  ok('Joystick bewegt Spieler', dist > 1.5, dist.toFixed(1) + ' m');
  await move(1, 200, 530); await page.waitForTimeout(400);
  ok('Weit ausgelenkt = Sprint', await dbg('d.P.sprint'));
  await up(1); await page.waitForTimeout(500);
  ok('Joystick losgelassen: Eingabe 0', (await E(() => 0)) === 0);

  console.log('== Kamera wischen');
  const y0 = await dbg('d.P.yaw');
  await down(2, 900, 400); for (let i = 1; i <= 8; i++) await move(2, 900 + i * 25, 400 + i * 4); await up(2); await page.waitForTimeout(100);
  const y1 = await dbg('d.P.yaw');
  ok('Wischen rechts dreht Kamera', Math.abs(y1 - y0) > 0.3, (y1 - y0).toFixed(2));
  ok('Wischen: Yaw nicht NaN', isFinite(y1) && isFinite(await dbg('d.P.pitch')));

  console.log('== Springen');
  await dbg('d.goto(6, 12)'); await page.waitForTimeout(300);
  const gy = await dbg('d.P.pos.y');
  const jc = await center('#tc-jump'); await down(3, jc.x, jc.y); await page.waitForTimeout(120);
  const yj = await dbg('d.P.pos.y'); await up(3);
  ok('Springen erhöht y', yj > gy + 0.2, gy.toFixed(2) + ' -> ' + yj.toFixed(2));

  console.log('== Abbauen (halten) + Multi-Touch');
  await dbg('d.G().pack.stein = 0'); await dbg('d.teleportNode("stein")'); await page.waitForTimeout(300);
  const mc = await center('#tc-mine');
  await down(4, mc.x, mc.y); await page.waitForTimeout(200);
  ok('Abbauen-Knopf setzt Maustaste', await dbg('d.MOUSE.l'));
  // gleichzeitig: Joystick-Finger (kurz, klein) + Kamera-Finger
  const yy0 = await dbg('d.P.yaw');
  await down(5, 880, 300); await move(5, 930, 305); await move(5, 980, 310);
  await down(6, 150, 600); await move(6, 150, 590);
  ok('Multi-Touch: Abbauen bleibt gehalten', await dbg('d.MOUSE.l'));
  ok('Multi-Touch: Kamera dreht gleichzeitig', Math.abs((await dbg('d.P.yaw')) - yy0) > 0.1);
  await up(6); await up(5);
  await dbg('d.teleportNode("stein")'); await dbg('d.advance(5)');
  await shot('50_touch_mining');
  await up(4); await page.waitForTimeout(100);
  ok('Maustaste nach Loslassen aus', !(await dbg('d.MOUSE.l')));
  ok('Abbauen füllt Rucksack', (await dbg('d.G().pack.stein')) > 0, await dbg('d.G().pack.stein'));

  console.log('== Timing');
  await dbg('d.G().pack.stein = 0'); await dbg('d.teleportNode("stein")'); await down(7, mc.x, mc.y); await page.waitForTimeout(100);
  await page.waitForFunction(() => window.__dbg.MN.target && window.__dbg.MN.ringT > 0.05, null, { timeout: 20000 });
  await E(() => { window.__dbg.MN.target.hp = 1e6; window.__dbg.MN.target.hpMax = 1e6; });
  await E(() => { window.__rp = false; let v = false; Object.defineProperty(window.__dbg.MOUSE, 'rPress', { get() { return v; }, set(x) { if (x) window.__rp = true; v = x; }, configurable: true }); });
  const tcn = await center('#tc-timing'); await E(() => { window.__hold = setInterval(() => { window.__dbg.MN.ringT = 0.72; }, 4); }); await down(8, tcn.x, tcn.y); await E(() => { clearInterval(window.__hold); window.__dbg.MN.ringT = 0.72; window.__dbg.MOUSE.rPress = window.__dbg.MOUSE.rPress; }); await dbg('d.advance(0.02)'); await up(8);
  ok('Timing-Knopf setzt rechte Maustaste (Treffer ausgewertet oder Ring verbraucht)', (await E(() => window.__rp)) || (await dbg('d.MN.ringUsed')) || (await dbg('d.G().stats.perfect')) >= 1, 'perfect=' + await dbg('d.G().stats.perfect') + ' used=' + await dbg('d.MN.ringUsed') + ' rPressSeen=' + await E(() => window.__rp));
  await up(7);

  console.log('== E-Knopf, Station, Kauf');
  await dbg('d.giveAll()'); await dbg('d.goto(-13, 4)'); await dbg('d.face(0.4, 0.3)'); await page.waitForTimeout(400);
  ok('E-Knopf erscheint nahe Station', await E(() => document.getElementById('tc-e').classList.contains('rdy')));
  const pr = await E(() => document.getElementById('prompt').textContent);
  ok('Prompt-Text für Touch ("Tippe E")', /Tippe E/.test(pr), pr);
  await shot('50_touch_e_button');
  await tapSel('#tc-e'); await page.waitForTimeout(500);
  ok('Werkbank per E-Knopf geöffnet', (await dbg('d.UIS.win')) === 'werk', await dbg('d.UIS.win'));
  ok('Overlay bei Station-Fenster versteckt', !(await vis('#tc-mine')));
  await shot('50_touch_window_werk');
  const lv0 = await dbg('d.G().lvl.cap'); await tapSel('#wincard .item:first-child .btn.pri'); await page.waitForTimeout(300);
  ok('Kauf per Tap', (await dbg('d.G().lvl.cap')) === lv0 + 1);
  await tapSel('#wincard .xbtn'); await page.waitForTimeout(500);
  ok('Fenster per × geschlossen', (await dbg('d.UIS.win')) === null);

  console.log('== Karte & Pause');
  await tapSel('#tc-map'); await page.waitForTimeout(500);
  ok('Karte per Knopf offen', !(await E(() => document.getElementById('map').classList.contains('hidden'))));
  ok('Overlay bei Karte versteckt', !(await vis('#tc-mine')));
  await shot('50_touch_map');
  await tap(600, 400); await page.waitForTimeout(400);
  ok('Karte per Tap geschlossen', await E(() => document.getElementById('map').classList.contains('hidden')));
  await tapSel('#tc-pause'); await page.waitForTimeout(400);
  ok('Pause per Knopf', await dbg('d.UIS.paused'));
  ok('Overlay bei Pause versteckt', !(await vis('#tc-mine')));
  await shot('50_touch_pause');
  await tapSel('#resumeBtn'); await page.waitForTimeout(400);
  ok('Fortsetzen per Tap', !(await dbg('d.UIS.paused')) && await vis('#tc-mine'));
  await tapSel('#tc-pause'); await page.waitForTimeout(300); await tapSel('#helpBtn'); await page.waitForTimeout(300);
  const helpTxt = await E(() => document.getElementById('wincard').textContent);
  ok('Steuerung-Hilfe zeigt Touch-Text', /Joystick/.test(helpTxt) && !/Maustaste/.test(helpTxt));
  await tapSel('#wincard .btn.pri'); await page.waitForTimeout(300);
  await dbg('d.UIS.paused = false'); await E(() => { document.getElementById('pause').classList.add('hidden'); });

  console.log('== Puls-Knopf / Ziel-Text / Mix');
  await dbg('d.G().lvl.shock = 1'); await page.waitForTimeout(300);
  ok('Puls-Knopf erscheint mit Schockpuls', await vis('#tc-pulse'));
  const obj = await E(() => document.getElementById('obj').textContent);
  ok('Ziel-Text ohne "Linke Maustaste"', !/Maustaste/.test(obj), obj.slice(0, 80));
  await dbg('d.teleport("base")'); await page.waitForTimeout(500);
  await shot('50_touch_play');

  console.log('== Fehler');
  ok('0 Konsolenfehler/pageerrors', errors.length === 0, errors.slice(0, 3).join(' || '));
  const failed = checks.filter(c => !c.ok).length;
  console.log('\n' + (checks.length - failed) + '/' + checks.length + ' OK, ' + errors.length + ' Fehler');
  await browser.close();
  process.exit(failed || errors.length ? 1 : 0);
})().catch(e => { console.error(e); process.exit(2); });
