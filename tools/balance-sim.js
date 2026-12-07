#!/usr/bin/env node
// Balancing-Simulation für "Gestrandet": liest CONFIG + CORE aus gestrandet.html und simuliert einen Spieler in 1-s-Ticks.
// Nutzung: node tools/balance-sim.js [--save]
const fs = require('fs'), path = require('path');
const HTML = path.join(__dirname, '..', 'gestrandet.html');
const html = fs.readFileSync(HTML, 'utf8');
const cfgTxt = html.match(/\/\*CONFIG_START\*\/([\s\S]*?)\/\*CONFIG_END\*\//)[1].replace(/^\s*const CONFIG\s*=\s*/, '').replace(/;\s*$/, '');
const CONFIG = JSON.parse(cfgTxt);
const coreTxt = html.match(/\/\*CORE_START\*\/([\s\S]*?)\/\*CORE_END\*\//)[1];
const CORE = new Function('CONFIG', coreTxt + '\nreturn {RES,meteorTier,machMul,energySupply,energyDemand,energyEff,produceTick,canPay,pay};')(CONFIG);
const { produceTick, energyEff, canPay, pay, meteorTier } = CORE;
const U = CONFIG.upg, M = CONFIG.mach, R = CONFIG.res, MI = CONFIG.mining, PL = CONFIG.player, SIM = CONFIG.sim;

function mulberry(a) { return () => { a |= 0; a = a + 0x6D2B79F5 | 0; let t = Math.imul(a ^ a >>> 15, 1 | a); t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t; return ((t ^ t >>> 14) >>> 0) / 4294967296; }; }

const GOALS = [
  { k: 'part', i: 0 }, { k: 'upg', id: 'thermo' }, { k: 'part', i: 1 }, { k: 'upg', id: 'kuehl' }, { k: 'part', i: 2 },
  { k: 'upg', id: 'filter' }, { k: 'part', i: 3 }, { k: 'upg', id: 'jetpack' }, { k: 'upg', id: 'lampe' }, { k: 'part', i: 4 }, { k: 'launch' }
];
const goalName = g => g.k === 'part' ? CONFIG.rocket[g.i].name : g.k === 'upg' ? U[g.id].name : 'START DER RAKETE';
const goalCost = g => g.k === 'part' ? CONFIG.rocket[g.i].cost : g.k === 'upg' ? U[g.id].costs[0] : CONFIG.launch.cost;
const ECON = ['cap', 'dps', 'speed', 'stamina', 'drone'];
const HANDRES = ['stein', 'erz', 'faser', 'eis', 'glut', 'spore', 'leere'];

function run(opt) {
  const rng = mulberry(opt.seed || 1234);
  const pf = opt.perfect, catchP = opt.catch;
  const S = { t: 0, store: {}, lvl: {}, ms: Array(CONFIG.world.padCount).fill(null), log: [], handItems: 0, handTime: 0, trips: 0, lastBuy: 0, maxGap: 0, gapAt: 0, meteors: 0, caught: 0, stolen: 0, combo: 0 };
  for (const r in R) S.store[r] = 0;
  for (const id in U) S.lvl[id] = 0;
  let gi = 0, busy = 0, trip = null, nextMeteor = CONFIG.meteor.first, nightDone = -1;
  const has = id => S.lvl[id] > 0;
  const partsDone = () => GOALS.slice(0, gi).filter(g => g.k === 'part').length;
  const zoneUnlocked = zid => { const z = CONFIG.zones.find(z => z.id === zid); return !z.req || has(z.req); };
  const zoneOk = r => { const z = R[r].zone; return z === undefined ? false : zoneUnlocked(CONFIG.zones[z].id); };
  const stats = () => ({ cap: U.cap.values[S.lvl.cap], dps: MI.dps * U.dps.values[S.lvl.dps], speed: U.speed.values[S.lvl.speed], stam: U.stamina.values[S.lvl.stamina] });
  const isNight = t => (t % CONFIG.time.day) / CONFIG.time.day >= CONFIG.time.dayFrac;
  const mark = (txt, kind) => { const gap = S.t - S.lastBuy; if (gap > S.maxGap) { S.maxGap = gap; S.gapAt = S.lastBuy; } S.lastBuy = S.t; S.log.push({ t: S.t, txt, kind }); };

  function travelSpeed(st) { const f = Math.min(0.9, 0.25 + 0.06 * st.stam); return st.speed * (1 + (PL.sprint - 1) * f); }
  function nodeSample(res, st, night, r) {
    const hp = R[res].node.hp; let prog = 0, t = 0, ring = MI.ring, perfect = false, combo = S.combo || 0, slow = 0;
    while (prog < hp) {
      prog += st.dps * (slow > 0 ? MI.missSlow : 1) * 0.1; t += 0.1; if (slow > 0) slow -= 0.1;
      if (t >= ring) { ring += MI.ring; if (r() < pf) { prog += MI.perfectBoost * hp; perfect = true; combo++; } else { slow = MI.missTime; combo = 0; } }
    }
    S.combo = combo;
    let y = R[res].node.yield * (perfect ? Math.min(MI.comboMax, MI.perfectMult + MI.comboAdd * (combo - 1)) : 1);
    if (night && R[res].night) y *= MI.night;
    return { time: t + MI.switchTime, items: y };
  }
  const droneBoost = nd => has('drone') ? 1 + CONFIG.drone.rate / Math.max(0.2, nd.items / nd.time) : 1;
  const cache = {};
  function handRate(res, st) { // erwartete Items/s einer Fahrt
    const z = CONFIG.zones[R[res].zone];
    const key = [res, st.cap, st.dps, st.speed, st.stam, has('drone')].join('|');
    if (cache[key] !== undefined) return cache[key];
    const local = mulberry(77); let it = 0, tt = 0;
    for (let k = 0; k < 120; k++) { const s = nodeSample(res, st, false, local); it += s.items; tt += s.time; }
    const perNode = it / 120; let tNode = tt / 120; tNode /= droneBoost({ items: perNode, time: tNode });
    const n = Math.ceil(st.cap / perNode);
    const r = (n * perNode) / (n * tNode + 2 * z.dist / travelSpeed(st) + 3);
    cache[key] = r; return r;
  }
  function rateVec() { // Netto-Rate der Maschinen pro Sekunde
    const store = {}; for (const r in R) store[r] = 1e9; const before = { ...store };
    produceTick(S.ms, zoneOk, store, 1, null);
    const v = {}; for (const r in R) v[r] = store[r] - before[r]; return v;
  }
  function valueRate(ms, lvl) {
    const saveMs = S.ms, saveLvl = S.lvl; S.ms = ms; S.lvl = lvl;
    const rv = rateVec(); let V = 0; for (const r in rv) V += rv[r] * val(r);
    const st = stats(); let hv = 0, w = 0;
    for (const r of HANDRES) { const z = CONFIG.zones[R[r].zone]; if (!zoneUnlocked(z.id)) continue; const wt = z.id === 'krater' ? 1 : 0.5; hv += wt * val(r) * handRate(r, st); w += wt; }
    V += hv / Math.max(1, w) * 3;
    S.ms = saveMs; S.lvl = saveLvl; return V;
  }
  let boost = {};
  const val = r => R[r].value * (boost[r] || 1);
  const costValue = c => { let v = 0; for (const r in c) v += c[r] * R[r].value; return v; };
  function updateBoost() { boost = {}; const fut = new Set(); for (let k = gi; k < GOALS.length; k++) for (const r in goalCost(GOALS[k])) { fut.add(r); if (r === 'stahl') fut.add('erz'); if (r === 'legierung') { fut.add('glut'); fut.add('erz'); } } for (const r in R) boost[r] = fut.has(r) ? 1 : 0.3; for (let k = 0; k < 2 && GOALS[gi + k]; k++) { const c = goalCost(GOALS[gi + k]); for (const r in c) if (S.store[r] < c[r] && r !== 'stern') boost[r] = Math.max(boost[r], k === 0 ? 4 : 2); } }

  function goalETA(ms, lvl, store) {
    const saveMs = S.ms, saveLvl = S.lvl; S.ms = ms; S.lvl = lvl;
    const g = GOALS[gi]; let T = 0;
    if (g) {
      const c = {}; for (let k = 0; k < (SIM.horizon || 1) && GOALS[gi + k]; k++) { const gc = goalCost(GOALS[gi + k]); for (const r in gc) c[r] = (c[r] || 0) + gc[r]; }
      const rv = rateVec(), st = stats(), hd = [];
      for (const r in c) {
        const def = c[r] - store[r]; if (def <= 0) continue;
        if (r === 'stern') { const tr = meteorTier(partsDone()), sr = (2 + tr.cnt) * catchP * R.stern.node.yield * tr.yd * 1.4 / (((CONFIG.meteor.min + CONFIG.meteor.max) / 2) * tr.iv) + Math.max(0, rv.stern || 0); T = Math.max(T, def / sr); continue; }
        if (!HANDRES.includes(r)) { T = Math.max(T, rv[r] > 0 ? def / rv[r] : 1e5); continue; }
        const ok = R[r].zone === 0 || zoneOk(r);
        hd.push({ def, m: Math.max(0, rv[r]), h: ok ? handRate(r, st) : 1e-4 });
      }
      let lo = 0, hi = 1e5;
      for (let i = 0; i < 40; i++) { const mid = (lo + hi) / 2; let need = 0; for (const d of hd) need += Math.max(0, d.def - d.m * mid) / d.h; if (need <= mid) hi = mid; else lo = mid; }
      T = Math.max(T, hd.length ? hi : 0);
    }
    S.ms = saveMs; S.lvl = saveLvl; return T;
  }
  function candidates() {
    const out = [];
    const counts = {}; S.ms.forEach(m => { if (m) counts[m.type] = (counts[m.type] || 0) + 1; });
    const free = S.ms.findIndex(m => !m);
    let sternNeed = -S.store.stern; for (let k = gi; k < GOALS.length; k++) sternNeed += goalCost(GOALS[k]).stern || 0;
    for (const t in M) {
      if (t === 'fanger' && sternNeed <= 2) continue;   // Spieler baut/verbessert den Fänger nur, solange Sternmetall noch fehlt
      if (free >= 0 && (counts[t] || 0) < M[t].maxCount && partsDone() >= (M[t].reqParts || 0)) out.push({ kind: 'build', t, cost: M[t].costs[0], name: M[t].name + ' bauen' });
      S.ms.forEach((m, i) => { if (m && m.type === t && m.level < M[t].max) out.push({ kind: 'mup', i, t, cost: M[t].costs[m.level], name: M[t].name + ' → Stufe ' + (m.level + 1) }); });
    }
    for (const id of ECON) { const u = U[id]; if (S.lvl[id] < u.costs.length) out.push({ kind: 'upg', id, cost: u.costs[S.lvl[id]], name: u.name + ' Stufe ' + (S.lvl[id] + 1) }); }
    return out;
  }
  function forcedCandidate() { // Infrastruktur, die der Spieler fuer das aktuelle/naechste Ziel zwingend braucht
    const need = new Set(); for (let k = 0; k < 2 && GOALS[gi + k]; k++) for (const r in goalCost(GOALS[gi + k])) need.add(r);
    const all = candidates(); const find = f => all.find(f);
    const m = t => S.ms.find(x => x && x.type === t);
    if ((need.has('stahl') || need.has('legierung')) && !m('raff') && m('bohrer')) return find(c => c.kind === 'build' && c.t === 'raff');
    if (need.has('legierung') && m('raff') && m('raff').level < M.raff.alloyLevel) return find(c => c.kind === 'mup' && c.t === 'raff');
    const hz = ['eis', 'glut', 'spore', 'leere'].filter(r => need.has(r) && zoneOk(r));
    if (hz.length && !m('hangar')) return find(c => c.kind === 'build' && c.t === 'hangar');
    if (hz.length && m('hangar')) { const lv = Math.min(...hz.map(r => M.hangar.unlock[r])); if (m('hangar').level < lv) return find(c => c.kind === 'mup' && c.t === 'hangar'); }
    // Meteoritenfaenger: nach dem Triebwerk, solange Sternmetall fuer die naechsten Ziele fehlt (bis Stufe 4)
    if (need.has('stern') && partsDone() >= M.fanger.reqParts && S.store.stern < Math.max(...[0, 1, 2].map(k => GOALS[gi + k] ? goalCost(GOALS[gi + k]).stern || 0 : 0))) {
      if (!m('fanger') && S.ms.some(x => !x)) return find(c => c.kind === 'build' && c.t === 'fanger');
      if (m('fanger') && m('fanger').level < 4) return find(c => c.kind === 'mup' && c.t === 'fanger');
    }
    return null;
  }
  function apply(c) {
    if (c.kind === 'build') { const i = S.ms.findIndex(m => !m); S.ms[i] = { type: c.t, level: 1 }; }
    else if (c.kind === 'mup') S.ms[c.i].level++;
    else if (c.kind === 'upg') S.lvl[c.id]++;
  }
  function simulate(c) {
    const ms = S.ms.map(m => m && { ...m }), lvl = { ...S.lvl };
    if (c.kind === 'build') { const i = ms.findIndex(m => !m); ms[i] = { type: c.t, level: 1 }; } else if (c.kind === 'mup') ms[c.i].level++; else lvl[c.id]++;
    return { ms, lvl };
  }
  const needVec = g => {
    const c = goalCost(g), n = {}; const add = (r, q) => n[r] = (n[r] || 0) + q;
    for (const r in c) { if (r === 'stahl') add('erz', c[r] * M.raff.inQty); else if (r === 'legierung') { add('glut', c[r]); add('erz', c[r] * 2 * M.raff.inQty); } else add(r, c[r]); }
    return n;
  };

  function purchases() {
    let n = 0;
    for (let guard = 0; guard < 80; guard++) {
      const g = GOALS[gi];
      if (g && canPay(S.store, goalCost(g))) {
        pay(S.store, goalCost(g));
        if (g.k === 'upg') S.lvl[g.id]++;
        mark('★ ' + goalName(g), 'goal'); n++; gi++; if (g.k === 'launch') { S.done = true; return n; }
        continue;
      }
      updateBoost(); let best = null;
      const fc = forcedCandidate();
      if (fc && canPay(S.store, fc.cost)) { pay(S.store, fc.cost); apply(fc); mark(fc.name, 'buy'); n++; continue; }
      const base = valueRate(S.ms, S.lvl), eta0 = goalETA(S.ms, S.lvl, S.store);
      for (const c of candidates()) {
        if (!canPay(S.store, c.cost)) continue;
        if (fc) { let bad = false; for (const r in fc.cost) if (c.cost[r] && S.store[r] - c.cost[r] < fc.cost[r]) bad = true; if (bad) continue; }
        const ns = simulate(c); const st2 = { ...S.store }; pay(st2, c.cost);
        const eta1 = goalETA(ns.ms, ns.lvl, st2);
        const save = eta0 - eta1; const dV = valueRate(ns.ms, ns.lvl) - base;
        const pb = dV > 0 ? costValue(c.cost) / dV : 1e9;
        const score = save > 5 ? 1e6 + save : (pb <= SIM.payback ? 1e5 - pb : -1);
        if (score < 0) continue;
        if (!best || score > best.score) best = { ...c, score };
      }
      if (!best) break;
      pay(S.store, best.cost); apply(best); mark(best.name, 'buy'); n++;
    }
    return n;
  }

  function planTrip() {
    const st = stats(); const rv = rateVec();
    let pick = null; const fc = forcedCandidate();
    for (let k = -1; k < 3 && gi + k < GOALS.length && !pick; k++) {
      if (k < 0 && !fc) continue;
      const nv = k < 0 ? fc.cost : needVec(GOALS[gi + k]); let bestT = 0;
      for (const r in nv) {
        if (!HANDRES.includes(r)) continue;
        if (R[r].zone !== 0 && !zoneOk(r)) continue;
        if (r === 'leere' && !has('jetpack')) continue;
        const def = nv[r] - S.store[r]; if (def <= 0) continue;
        const prod = Math.max(0, rv[r] || 0) + 0.02; const tc = def / prod * (k <= 0 ? 1 : 0.5);
        if (tc > bestT) { bestT = tc; pick = { r, def }; }
      }
    }
    if (!pick) {
      const cs = candidates(); let r0 = 'stein';
      outer: for (const c of cs) for (const r in c.cost) if (HANDRES.includes(r) && (R[r].zone === 0 || zoneOk(r)) && S.store[r] < c.cost[r]) { r0 = r; break outer; }
      pick = { r: r0, def: st.cap };
    }
    const res = pick.r, z = CONFIG.zones[R[res].zone];
    // Mischfahrt im Krater: Restplatz mit weiteren Defiziten füllen
    const plan = [{ r: res, n: Math.max(Math.min(st.cap, Math.ceil(pick.def)), Math.min(st.cap, 6)) }];
    if (R[res].zone === 0 && plan[0].n < st.cap) {
      let left = st.cap - plan[0].n; const defs = [];
      for (let k = 0; k < 2 && GOALS[gi + k]; k++) { const nv = needVec(GOALS[gi + k]); for (const r in nv) if (R[r].zone === 0 && r !== res) defs.push({ r, d: nv[r] - S.store[r] }); }
      for (const c of candidates()) for (const r in c.cost) if (R[r].zone === 0 && r !== res) defs.push({ r, d: c.cost[r] - S.store[r] });
      defs.sort((a, b) => b.d - a.d);
      for (const d of defs) { if (left <= 0 || d.d <= 0 || plan.find(p => p.r === d.r)) continue; const n = Math.min(left, Math.ceil(d.d)); plan.push({ r: d.r, n }); left -= n; }
    }
    let time = z.dist / travelSpeed(st) + (res === 'leere' ? 6 : 0); const night = isNight(S.t);
    const travel = time; const gain = {}; let total = 0;
    for (const p of plan) { let items = 0; while (items < p.n) { const nd = nodeSample(p.r, st, night, rng); items += nd.items; time += nd.time / droneBoost(nd); } gain[p.r] = Math.min(items, p.n + 2); total += gain[p.r]; }
    time += travel + 3;
    time *= (opt.eff || 1);
    S.handItems += total; S.handTime += time; S.trips++;
    return { gain, time: Math.ceil(time) };
  }

  while (S.t < SIM.maxMin * 60 && !S.done) {
    S.t++;
    const night = isNight(S.t);
    { // Raffinerie-Modus: Legierung nur, solange sie fuer die naechsten Ziele fehlt
      let nl = false; for (let k = 0; k < 2 && GOALS[gi + k]; k++) { const c = goalCost(GOALS[gi + k]); if (c.legierung && S.store.legierung < c.legierung) nl = true; }
      for (const m of S.ms) if (m && m.type === 'raff') m.alloy = nl;
    }
    produceTick(S.ms, zoneOk, S.store, 1, null);
    const nightIdx = Math.floor(S.t / CONFIG.time.day);
    if (night && nightDone !== nightIdx) {
      nightDone = nightIdx;
      if (rng() < SIM.theftChance) { const rs = Object.keys(S.store).filter(r => S.store[r] > 20 && r !== 'stern'); if (rs.length) { const r = rs[Math.floor(rng() * rs.length)]; S.store[r] -= S.store[r] * CONFIG.kru.steal; } }
    }
    if (S.t >= nextMeteor) {
      const tr = meteorTier(partsDone()), k = CONFIG.meteor.countMin + Math.floor(rng() * (CONFIG.meteor.countMax - CONFIG.meteor.countMin + 1)) + tr.cnt;
      let sNeed = -S.store.stern; for (let q = gi; q < Math.min(GOALS.length, gi + 3); q++) sNeed += goalCost(GOALS[q]).stern || 0;   // Spieler sammelt Sternmetall nur fuer die naechsten Ziele
      for (let i = 0; i < k; i++) { S.meteors++; if (sNeed > 0 && rng() < catchP) { sNeed -= R.stern.node.yield * tr.yd; S.caught++; S.store.stern += R.stern.node.yield * tr.yd * (1 + (rng() < pf ? 1 : 0.2)); busy += SIM.meteorDetour; } }
      nextMeteor = S.t + (CONFIG.meteor.min + rng() * (CONFIG.meteor.max - CONFIG.meteor.min)) * tr.iv;
    }
    if (busy > 0) { busy--; if (busy > 0) continue; }
    if (trip) {
      for (const r in trip.gain) S.store[r] += trip.gain[r]; trip = null;
      const n = purchases(); if (S.done) break;
      busy = n ? SIM.stationTime + SIM.itemTime * n : 0; if (busy > 0) continue;
    }
    if (!S.started) { S.started = true; purchases(); }
    trip = planTrip(); busy = trip.time;
  }
  S.rates = rateVec(); S.eff = energyEff(S.ms);
  S.gi = gi; return S;
}

function report(name, S, full) {
  const L = [];
  const mm = t => (t / 60).toFixed(1).padStart(5) + ' min';
  L.push('=== ' + name + ' ===');
  if (!S.done) { L.push('!! NICHT GESTARTET innerhalb ' + SIM.maxMin + ' min; Ziel ' + (GOALS[S.gi] ? goalName(GOALS[S.gi]) : '-') + ' Lager ' + JSON.stringify(Object.fromEntries(Object.entries(S.store).map(([k, v]) => [k, Math.round(v)])))); }
  L.push('Start (Launch): ' + mm(S.t) + '   größte Kaufpause: ' + (S.maxGap / 60).toFixed(1) + ' min (ab Minute ' + (S.gapAt / 60).toFixed(1) + ')');
  const list = full ? S.log : S.log.filter(e => e.kind === 'goal');
  for (const e of list) L.push('  ' + mm(e.t) + '  ' + e.txt);
  if (full) {
    L.push('Handarbeit: ' + Math.round(S.handItems) + ' Items in ' + (S.handTime / 60).toFixed(1) + ' min, ' + S.trips + ' Fahrten; Meteore ' + S.caught + '/' + S.meteors + ' gefangen');
    const rs = Object.keys(S.rates).filter(r => Math.abs(S.rates[r]) > 0.001).map(r => R[r].name + ' ' + S.rates[r].toFixed(1) + '/s');
    L.push('Endraten (Maschinen, netto): ' + rs.join(', '));
    L.push('Energie-Effizienz am Ende: ' + (S.eff * 100).toFixed(0) + '%');
    L.push('Maschinen: ' + S.ms.filter(Boolean).map(m => CONFIG.mach[m.type].name + ' L' + m.level).join(', '));
    L.push('Upgrades: ' + ECON.map(id => U[id].name + ' ' + S.lvl[id]).join(', '));
  }
  return L.join('\n');
}

const out = [];
const normal = run({ perfect: SIM.perfect, catch: SIM.catch });
out.push(report('Normaler Spieler (Perfekt ' + SIM.perfect * 100 + '%, Meteore ' + SIM.catch * 100 + '%)', normal, true));
const fast = run({ perfect: 0.6, catch: 1.0, eff: 0.85 });
out.push(report('Schneller Spieler (Perfekt 60%, Meteore 100%, 15% effizientere Wege)', fast, false));
const slow = run({ perfect: 0.1, catch: 0.3, eff: 1.25 });
out.push(report('Langsamer Spieler (Perfekt 10%, Meteore 30%, 25% langsamere Wege)', slow, false));
const seeds = [1, 2, 3, 4, 5].map(s => run({ perfect: SIM.perfect, catch: SIM.catch, seed: s * 99 }).t / 60);
out.push('Normal, 5 Seeds (Minuten bis Start): ' + seeds.map(x => x.toFixed(1)).join(', '));
const text = out.join('\n\n') + '\n';
console.log(text);
if (process.argv.includes('--save')) fs.writeFileSync(path.join(__dirname, 'balance-report.txt'), text);
