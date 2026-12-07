// Generiert den CONFIG-Block (rein JSON) und schreibt ihn in gestrandet.html zwischen die Marker.
// Nutzung: node tools/gen-config.js   (danach: node tools/balance-sim.js)
const fs = require('fs'), path = require('path');
const HTML = path.join(__dirname, '..', 'gestrandet.html');
const nice = x => { if (x < 12) return Math.max(1, Math.round(x)); const p = Math.pow(10, Math.floor(Math.log10(x)) - 1); return Math.round(x / p) * p; };
const scale = (o, m) => { const r = {}; for (const k in o) r[k] = nice(o[k] * m); return r; };
const geo = (b, g, i) => b * Math.pow(g, i);
const costs = (n, fn) => Array.from({ length: n }, (_, i) => { const o = fn(i), r = {}; for (const k in o) if (o[k] > 0) r[k] = nice(o[k]); return r; });

const P = JSON.parse(process.env.GP || '{}'); // optionale Overrides fuer Experimente
const cfg = {};
cfg.world = { size: 500, baseR: 92, plateauH: 16, zoneR: 165, padCount: 9 };
cfg.time = { day: 360, dayFrac: 0.6667, start: 0.1 };
cfg.player = { speed: 5.2, sprint: 1.55, stamina: 5, refill: 3.5, regenDelay: 0.4, jump: 6.6, gravity: 19, cap: 20, range: 4, jetV: 8, fuel: 4.5, fuelRegen: 0.9, hazardTime: 6, hazardRecover: 3, loss: 0.5 };
cfg.mining = { dps: 1, ring: 1.2, window: 0.17, perfectBoost: 0.38, perfectMult: 2, comboAdd: 0.25, comboMax: 3, missSlow: 0.55, missTime: 1.1, night: 2, switchTime: 1.6 };
cfg.res = {
  stein:  { name: 'Stein',         color: '#aab0b8', value: 1,   zone: 0, node: { hp: 4,  yield: 4, regrow: 40, count: 70 } },
  erz:    { name: 'Eisenerz',      color: '#d9763a', value: 1.3, zone: 0, node: { hp: 5,  yield: 3, regrow: 45, count: 56 } },
  faser:  { name: 'Faserpflanze',  color: '#7fd66a', value: 1.2, zone: 0, night: true, node: { hp: 3, yield: 4, regrow: 35, count: 60 } },
  stahl:  { name: 'Stahlplatten',  color: '#b9d3e6', value: 4 },
  eis:    { name: 'Eiskristall',   color: '#8fe3ff', value: 7,   zone: 1, night: true, node: { hp: 8, yield: 3, regrow: 60, count: 44 } },
  glut:   { name: 'Glutgestein',   color: '#ff6a2a', value: 9,   zone: 2, node: { hp: 10, yield: 3, regrow: 65, count: 44 } },
  spore:  { name: 'Sporenkapsel',  color: '#b4e84a', value: 11,  zone: 3, node: { hp: 12, yield: 3, regrow: 70, count: 44 } },
  leere:  { name: 'Leerenkristall', color: '#c07bff', value: 16, zone: 4, night: true, node: { hp: 15, yield: 3, regrow: 75, count: 40 } },
  legierung: { name: 'Legierung',  color: '#ffd36b', value: 22 },
  stern:  { name: 'Sternmetall',   color: '#ffee88', value: 45,  node: { hp: 8, yield: 7, regrow: 0, count: 0 } }
};
cfg.zones = [
  { id: 'krater',   name: 'Absturzkrater',  hazard: null,      req: null,     dist: 48,  dx: 0,  dz: 0 },
  { id: 'frost',    name: 'Frosttundra',    hazard: 'kaelte',  req: 'thermo', dist: 150, dx: 0,  dz: -1 },
  { id: 'glut',     name: 'Glutschlucht',   hazard: 'hitze',   req: 'kuehl',  dist: 150, dx: 1,  dz: 0 },
  { id: 'sumpf',    name: 'Sporensumpf',    hazard: 'gift',    req: 'filter', dist: 150, dx: 0,  dz: 1 },
  { id: 'schatten', name: 'Schattenhöhlen', hazard: 'dunkel',  req: 'lampe',  dist: 165, dx: -1, dz: 0 }
];
cfg.hazards = { kaelte: 'Kälte', hitze: 'Hitze', gift: 'Giftgas', dunkel: 'Dunkelheit' };

// Upgrades: values[0] = Startwert, costs[i] = Kosten fuer Stufe i+1
const U = {};
U.cap = { station: 'werk', name: 'Rucksack', desc: 'Mehr Platz im Rucksack.', unit: 'Plätze', values: [20, 30, 42, 58, 78, 104, 136, 175, 220],
  costs: costs(8, i => ({ stein: geo(40, P.capG || 1.62, i), faser: geo(22, P.capG || 1.62, i), stahl: i >= 2 ? geo(8, 1.7, i - 2) : 0, eis: i >= 4 ? geo(14, 1.6, i - 4) : 0, glut: i >= 6 ? geo(20, 1.6, i - 6) : 0 })) };
U.dps = { station: 'werk', name: 'Abbautempo', desc: 'Schneller abbauen.', unit: '×', values: [1, 1.3, 1.7, 2.2, 2.9, 3.8, 5, 6.6, 8.6],
  costs: costs(8, i => ({ erz: geo(45, 1.62, i), stein: geo(35, 1.62, i), stahl: i >= 2 ? geo(10, 1.7, i - 2) : 0, eis: i >= 4 ? geo(14, 1.6, i - 4) : 0, spore: i >= 6 ? geo(20, 1.6, i - 6) : 0 })) };
U.stamina = { station: 'werk', name: 'Sprint-Ausdauer', desc: 'Länger sprinten.', unit: 's', values: [5, 6.5, 8, 10, 12.5, 15],
  costs: costs(5, i => ({ faser: geo(40, 1.75, i), stein: geo(30, 1.75, i), stahl: i >= 1 ? geo(10, 1.8, i - 1) : 0, eis: i >= 3 ? geo(15, 1.6, i - 3) : 0 })) };
U.speed = { station: 'werk', name: 'Lauftempo', desc: 'Schneller laufen.', unit: 'm/s', values: [5.2, 5.8, 6.4, 7.1, 7.8, 8.6],
  costs: costs(5, i => ({ erz: geo(50, 1.8, i), faser: geo(35, 1.8, i), stahl: i >= 1 ? geo(12, 1.8, i - 1) : 0, glut: i >= 3 ? geo(18, 1.6, i - 3) : 0 })) };
U.jetpack = { station: 'werk', name: 'Jetpack', desc: 'Space gedrückt halten in der Luft: fliegen. Nötig für die Schattenhöhlen.', unit: '', values: [0, 1],
  costs: [{ stahl: 500, legierung: 120, spore: 150, stern: 8 }] };
U.tank = { station: 'werk', name: 'Jetpack-Tank', desc: 'Mehr Treibstoff für den Jetpack.', unit: 's', values: [4.5, 6, 8, 10.5], req: { jetpack: 1 },
  costs: costs(3, i => ({ stahl: geo(150, 1.8, i), legierung: geo(40, 1.8, i), spore: geo(60, 1.6, i) })) };
U.drone = { station: 'werk', name: 'Begleitdrohne', desc: 'Folgt dir und baut Rohstoffe in der Nähe langsam ab.', unit: '', values: [0, 1],
  costs: [{ stahl: P.droneStahl || 70, eis: 40, faser: 140, erz: 120 }] };
U.shock = { station: 'werk', name: 'Schockpuls', desc: 'F: Druckwelle, die Krümler vertreibt.', unit: '', values: [0, 1],
  costs: [{ stahl: 40, erz: 150, eis: 30 }] };
U.magnet = { station: 'werk', name: 'Magnet', desc: 'Meteoriten-Beute wird automatisch eingesammelt.', unit: 'm', values: [0, 7, 15, 28],
  costs: costs(3, i => ({ stahl: geo(120, 2, i), eis: geo(60, 1.8, i), glut: geo(40, 1.8, i), stern: i >= 1 ? 2 + 3 * i : 0 })) };
U.thermo = { station: 'labor', name: 'Thermoanzug', desc: 'Schützt vor der Kälte der Frosttundra.', unit: '', values: [0, 1],
  costs: [{ stein: 80, faser: 120, stahl: 30 }] };
U.kuehl = { station: 'labor', name: 'Kühlsystem', desc: 'Schützt vor der Hitze der Glutschlucht.', unit: '', values: [0, 1],
  costs: [{ stahl: 250, eis: 110, faser: 400 }] };
U.filter = { station: 'labor', name: 'Atemfilter', desc: 'Schützt vor dem Giftgas des Sporensumpfs.', unit: '', values: [0, 1],
  costs: [{ stahl: 550, glut: 220, eis: 220, legierung: 70 }] };
U.lampe = { station: 'labor', name: 'Scheinwerfer', desc: 'Leuchtet in den Schattenhöhlen. Schützt vor der Dunkelheit.', unit: '', values: [0, 1],
  costs: [{ stahl: 600, legierung: 180, eis: 250, spore: 150 }] };
U.resist = { station: 'labor', name: 'Anzug-Panzerung', desc: 'Gefahrenzonen verkraften: mehr Zeit bis zur Ohnmacht.', unit: 's', values: [6, 8.5, 11, 14],
  costs: costs(3, i => ({ stahl: geo(200, 1.9, i), eis: geo(100, 1.8, i), legierung: geo(30, 1.9, i) })) };
cfg.upg = U;

// Maschinen
const M = {};
M.bohrer = { name: 'Bohrer', desc: 'Fördert Stein und Eisenerz.', max: 14, maxCount: 2, rg: P.rg || 1.45, en: 1.0, rate: { stein: 0.5, erz: 0.7 },
  costs: costs(14, i => ({ stein: geo(25, 1.5, i), faser: geo(8, 1.5, i), stahl: i >= 3 ? geo(10, 1.6, i - 3) : 0, eis: i >= 7 ? geo(30, 1.55, i - 7) : 0 })) };
M.farm = { name: 'Pflanzenfarm', desc: 'Erntet Faserpflanzen.', max: 14, maxCount: 1, rg: P.rg || 1.45, en: 0.8, rate: { faser: 0.6 },
  costs: costs(14, i => ({ stein: geo(40, 1.55, i), faser: geo(25, 1.55, i), stahl: i >= 3 ? geo(10, 1.6, i - 3) : 0, eis: i >= 7 ? geo(30, 1.55, i - 7) : 0 })) };
M.raff = { name: 'Raffinerie', desc: 'Schmilzt Eisenerz zu Stahlplatten. Ab Stufe 3: Glutgestein + Stahl zu Legierung.', max: 14, maxCount: 1, rg: P.rg || 1.45, en: 1.5, rate: { stahl: 0.35 }, inQty: 2, alloyLevel: 3, alloyRate: 0.1,
  costs: costs(14, i => ({ stein: geo(70, 1.6, i), erz: geo(40, 1.6, i), faser: geo(20, 1.6, i), stahl: i >= 2 ? geo(20, 1.6, i - 2) : 0, glut: i >= 5 ? geo(30, 1.55, i - 5) : 0 })) };
M.hangar = { name: 'Sammeldrohnen-Hangar', desc: 'Drohnen holen die Rohstoffe freigeschalteter Zonen.', max: 14, maxCount: 1, rg: P.rg || 1.45, en: 1.2, rate: { eis: 0.6, glut: 0.5, spore: 0.4, leere: 0.3 }, unlock: { eis: 1, glut: 3, spore: 5, leere: 7 },
  costs: costs(14, i => ({ stahl: geo(70, 1.6, i), eis: geo(45, 1.6, i), faser: geo(80, 1.55, i), legierung: i >= 3 ? geo(10, 1.6, i - 3) : 0 })) };
M.solar = { name: 'Solarfeld', desc: 'Liefert Energie für alle Maschinen.', max: 14, maxCount: 2, supply: 3.5, power: true,
  costs: costs(14, i => ({ stein: geo(50, 1.5, i), faser: geo(30, 1.5, i), stahl: i >= 2 ? geo(12, 1.55, i - 2) : 0, eis: i >= 6 ? geo(25, 1.5, i - 6) : 0 })) };
M.reaktor = { name: 'Fusionsreaktor', desc: 'Starke Energiequelle.', max: 10, maxCount: 1, supply: 14, power: true,
  costs: costs(10, i => ({ stahl: geo(250, 1.6, i), legierung: geo(50, 1.6, i), glut: geo(120, 1.5, i), spore: i >= 3 ? geo(50, 1.5, i - 3) : 0 })) };
M.fanger = { name: 'Meteoritenfänger', desc: 'Schale + Magnetfänger: sammelt Sternmetall aus dem Meteoritenstaub. Baubar nach dem Triebwerk.', max: 10, maxCount: 1, rg: P.fg || 1.4, en: 1.4, reqParts: 3, rate: { stern: P.fr || 0.03 },
  costs: costs(10, i => ({ stahl: geo(120, 1.55, i), legierung: geo(20, 1.55, i), glut: geo(30, 1.5, i), eis: i >= 3 ? geo(60, 1.5, i - 3) : 0 })) };
cfg.mach = M;
cfg.energy = { base: 2.5 };
cfg.tower = { cost: { stein: 120, faser: 120, stahl: 50 }, richChance: 0.12, richMult: 1.5 };
cfg.drone = { rate: 0.35, range: 14 };

cfg.rocket = [
  { id: 'rumpf', name: 'Rumpfplatten', desc: 'Der Rumpf ist zerbeult. Neue Platten halten die Rakete zusammen.', cost: { stein: 150, faser: 80, stahl: 40 } },
  { id: 'navi', name: 'Navigationscomputer', desc: 'Ohne Navigation findest du den Heimweg nie.', cost: { eis: 150, stahl: 200, faser: 300, erz: 150 } },
  { id: 'triebwerk', name: 'Triebwerk', desc: 'Der Antrieb braucht glühend heiße Brennkammern.', cost: { glut: 250, legierung: 70, stahl: 450, stern: 5 } },
  { id: 'leben', name: 'Lebenserhaltung', desc: 'Atemluft für den langen Flug.', cost: { spore: 300, eis: 300, legierung: 160, stahl: 800, stern: 10 } },
  { id: 'kern', name: 'Leerenkern-Antrieb', desc: 'Der Sprung durch die Leere. Das Herzstück.', cost: { leere: 600, stern: 28, legierung: 400, spore: 300, glut: 350 } }
];
cfg.launch = { cost: { stahl: 1300, legierung: 450, glut: 500, eis: 500 } };
cfg.meteor = { min: 240, max: 360, first: 300, countMin: 1, countMax: 3, life: 75, warn: 14,
  tiers: P.tiers || [{ parts: 3, iv: 0.8, cnt: 0, yd: 1.2 }, { parts: 4, iv: 0.6, cnt: 1, yd: 1.5 }] };
cfg.kru = { maxNight: 5, steal: 0.04, speed: 3.6, spawnEvery: 14 };
cfg.sim = { stationTime: 6, itemTime: 3, perfect: 0.3, catch: 0.6, nodeRows: 1, payback: 600, horizon: 1, theftChance: 0.7, meteorDetour: 45, sprintFrac: 0.5, maxMin: 400 };
Object.assign(cfg.sim, P.sim || {});

function fmt(c) {
  let s = '{\n'; const ks = Object.keys(c);
  ks.forEach((k, ki) => {
    const v = c[k]; s += '  ' + JSON.stringify(k) + ': ';
    if (Array.isArray(v)) { s += '[\n' + v.map(x => '    ' + JSON.stringify(x)).join(',\n') + '\n  ]'; }
    else if (v && typeof v === 'object') { const kk = Object.keys(v); s += '{\n' + kk.map(x => '    ' + JSON.stringify(x) + ': ' + JSON.stringify(v[x])).join(',\n') + '\n  }'; }
    else s += JSON.stringify(v);
    s += (ki < ks.length - 1 ? ',' : '') + '\n';
  });
  return s + '}';
}
const block = '/*CONFIG_START*/\nconst CONFIG = ' + fmt(cfg) + ';\n/*CONFIG_END*/';
let html = fs.readFileSync(HTML, 'utf8');
html = html.replace(/\/\*CONFIG_START\*\/[\s\S]*?\/\*CONFIG_END\*\//, () => block);
fs.writeFileSync(HTML, html);
console.log('CONFIG geschrieben:', block.length, 'Zeichen');
