// Run with: node regression.cjs [path to index.html]. No packages needed. Covers the parts without a screen or Bluetooth.
// A fixed sequence of random numbers, so every run gives the same result
let seed = 12345; Math.random = () => { seed = (seed * 48271) % 2147483647; return seed / 2147483647; };
const fs = require('fs'), path = require('path'), file = process.argv[2] || [path.join(__dirname, 'index.html'), path.join(__dirname, '../index.html')].find(fs.existsSync);
const src = fs.readFileSync(file, 'utf8').match(/CORE-START[^\n]*\n([\s\S]*?)\/\*CORE-END/)[1];
const M = new Function(src + ';return{drive,deliver,Controller,Guard,recentBeats,repair,stepsFrom,settling,fadedLimit,tooHeavy,parseHeart,dfaAlpha1,Rider,erg,mean}')();
let bad = 0; const check = (name, ok, got) => { if (!ok) bad++; console.log(`${ok ? 'ok  ' : 'FAIL'} ${name}${got === undefined ? '' : ` (${got})`}`); };
const S = { target: 1, floor: .75, start: 145, min: 90, max: 190, hrcap: 140, hrhard: 170, abs: 250, mode: 'full' };
// controller: never up without every signal
const rises = (from, over, early) => { const c = new M.Controller({ ...S }); for (let t = 0; t < 900; t++) { const x = { t, dfa: { alpha: 1.3, artifacts: early && t < 575 && t > 560 ? .025 : 0 }, hr: 120, cadence: 88, power: c.watts, ok: true }; if (t >= from) Object.assign(x, over); const h = c.tick(x); if (h && h.to > h.from) return t; } return null; };
check('raises with all signals good', rises(0, {}) === 600, rises(0, {}));
for (const [n, o] of [['DFA', { dfa: null }], ['heart rate', { hr: null }], ['power and cadence', { power: null, cadence: null }], ['cadence 30', { cadence: 30 }], ['artifacts 2%', { dfa: { alpha: 1.3, artifacts: .02 } }], ['no confirmation', { ok: false }], ['heavy bike', { heavy: true }]]) check(`no rise: ${n}`, rises(595, o) === null);
check('no rise while older readings in the median had 2.5% artifacts', rises(0, {}, true) > 600, rises(0, {}, true));
{ const c = new M.Controller({ ...S }); c.lowered(60, 0); c.manual(-5, 1, 60); check('minus under the lowest DFA power goes down', c.watts === 55, c.watts); c.manual(5, 2, 55); check('plus goes up by one tap only', c.watts === 60, c.watts); c.watts = 120; c.manual(-5, 3, 60); check('minus starts from the watts in force', c.watts === 55, c.watts); }
// guard
const base = { limit: 140, want: 200, abs: 250, min: 90, dfa: false, cad: 88, hr: 120 };
const G = (n, f) => { const g = new M.Guard(), o = []; for (let t = 0; t < n; t++) { const r = g.tick({ ...base, t, ...f(t) }); if (r.pause) { o.pause = t; break; } o.push(r.watts); } o.g = g; return o; };
let q = G(500, () => ({ hr: 155 })); check('over the limit: cuts, never up, ends at 50 W', q.every((w, i) => !i || w <= q[i - 1]) && q[499] === 50, q[499]);
q = G(300, t => ({ hr: t < 20 ? 120 : null })); check('strap lost: holds, eases by 15 s, pauses at 2 min', q[27] === 200 && q[32] < 200 && q[90] === 90 && q.pause === 133, `${q[27]} ${q[32]} ${q[90]} ${q.pause}`);
q = G(60, t => ({ hr: t < 20 ? 120 : null, want: t < 21 ? 100 : 240 })); check('strap lost just before a hard interval: no jump', Math.max(...q) === 100, Math.max(...q));
q = G(120, t => ({ hr: t < 20 ? 120 : t < 50 ? null : 155, want: 200 })); check('strap back with heart rate over the limit: no rise', q.slice(49).every((w, i, a) => !i || w <= a[i - 1]), `${q[49]} -> ${q[119]}`);
q = G(300, t => ({ hr: t < 20 ? 120 : t < 50 ? null : 120 })); check('strap back and fine: waits 15 s, then rises slowly', q[60] === q[50] && q[299] === 200 && q.every((w, i) => i < 51 || w - q[i - 1] <= 1), `${q[50]} ${q[60]} ${q[299]}`);
q = G(200, t => ({ hr: t < 100 ? 155 : 139, want: t < 100 ? 200 : 240 })); check('a new step cannot undo a cut while heart rate is close to the limit', Math.max(...q.slice(100)) <= q[99], `${q[99]} -> ${Math.max(...q.slice(100))}`);
q = G(60, t => ({ hr: t < 2 ? null : 110, asks: true, want: 122 })); check('strap data one or two seconds late at the start: no ceiling', q[0] === 90 && q[2] === 122 && q[59] === 122 && q.g.cap === Infinity, `${q[0]} ${q[2]}`);
q = G(120, t => ({ cad: t < 10 ? 88 : null })); check('cadence lost: eases', q[13] === 200 && q[119] === 90, q[119]);
q = G(20, t => ({ stale: t > 5, want: t > 5 ? 240 : 100 })); check('heart rate over 2.5 s old: no rise', Math.max(...q) === 100);
q = G(5, () => ({ want: 310 })); check('310 W step held at the limit for every step', q[4] === 250, q[4]);
q = G(5, () => ({ want: 195, top: 146 })); check('cool-down ceiling holds', q[4] === 146, q[4]);
check('limit after a hard step: 170, 155, 140', [0, 90, 180, 900].map(t => M.fadedLimit(140, 170, t)).join() === '170,155,140,140');
// heartbeats
const rr = (n, f) => { const o = []; for (let s = 0; s < n; s++) o.push(...f(s)); return o; };
check('every tenth packet lost: rejected', !M.recentBeats(rr(200, s => s % 10 ? [[s, 500], [s, 500]] : [])));
check('complete but jittery: accepted', !!M.recentBeats(rr(200, s => [[s + (s % 3) * .3, 500], [s + (s % 3) * .3, 500]])));
check('120 s of beats in 84 s: rejected', !M.recentBeats(rr(240, s => [[s * .7, 1000]])));
check('one 4 s Bluetooth bunch: accepted', !!M.recentBeats(rr(200, s => { const a = s >= 80 && s < 84 ? 84 : s; return [[a, 500], [a, 500]]; })));
{ const r = Array.from({ length: 120 }, (_, i) => 500 + i % 3); r[60] = 375; r[61] = 627; check('early and late pair counts as two', Math.round(M.repair(r).artifacts * 120) === 2); }
{ const p = a => M.parseHeart(new DataView(new Uint8Array(a).buffer)); check('strap reports no skin contact: ignored', p([0x14, 120, 0, 2]).hr === 0 && p([0x16, 120, 0, 2]).hr === 120 && p([0x10, 120, 0, 2]).rr.length === 1); }
// workouts
{ const P = v => ({ start: v, end: v, units: '%ftp' }), e = M.stepsFrom({ icu_ftp: 243, workout_doc: { steps: [{ duration: 600, power: P(60) }, { duration: 300 }, { distance: 5000, power: P(70) }, { duration: Infinity, power: P(70) }, { duration: 60, power: P(NaN) }, { duration: 300, power: P(100) }] } }); check('steps without time or power are reported', e.problems.length === 4 && e.length === 2 && e[1].hard, e.problems.length); }
// the guard has the last word (guard and controller together)
const D = (over, n = 900, s = {}) => { const g = new M.Guard(), c = new M.Controller({ ...S, start: 130, ...s }), o = []; for (let t = 0; t < n; t++) { const r = M.drive(g, c, { t, hr: 120, stale: false, cad: 88, limit: 140, want: c.watts, abs: 250, min: 90, dfa: true, dfaNow: { alpha: 1.3, artifacts: 0 }, power: c.watts, ok: true, heavy: false, ...(t >= 595 ? over : {}) }); o.push(r.watts); } o.c = c; return o; };
q = D({}); check('together: DFA raises when all is well', q[599] === 130 && q[601] === 133, `${q[599]} ${q[601]}`);
q = D({ stale: true }); check('together: stale heart rate during a DFA rise', Math.max(...q) === 130 && q.c.watts === 130, Math.max(...q));
q = D({ top: 120 }); check('together: DFA rise under a 120 W step ceiling', Math.max(...q.slice(595)) === 120, Math.max(...q.slice(595)));
q = D({ hr: 141 }); check('together: heart rate just over the limit', Math.max(...q.slice(595)) <= 130, Math.max(...q.slice(595)));
q = D({ hr: null }, 700); check('together: strap lost during a DFA rise', Math.max(...q.slice(595)) <= 130, Math.max(...q.slice(595)));
{ let worst = 0; for (let k = 0; k < 300; k++) { const g = new M.Guard(), c = new M.Controller({ ...S }); for (let t = 0; t < 700; t++) { const rnd = Math.random(), x = { t, hr: rnd < .1 ? null : 100 + 60 * Math.random(), stale: Math.random() < .2, cad: Math.random() < .1 ? null : 88, limit: 140, want: 0, abs: 200, top: Math.random() < .3 ? 120 : undefined, min: 90, dfa: Math.random() < .7, dfaNow: { alpha: .6 + Math.random(), artifacts: .02 * Math.random() }, power: 130, ok: true }; x.want = x.dfa ? c.watts : 60 + 240 * Math.random(); const before = g.last, r = M.drive(g, c, x); if (r.pause) break; worst = Math.max(worst, r.watts - Math.min(200, x.top ?? 999, g.cap), before != null && (x.hr == null || x.stale || x.hr > 140) ? r.watts - before : 0); } } check('up to 210,000 random seconds: never over the ceiling, never up on a bad signal', worst <= .5, worst); }
{ const b = { min: 100, max: 2000 }, d = (w, c, t) => JSON.stringify(M.deliver(w, c, t, b)); check('trainer minimum never raises a target', d(50, 88, 100) === '{"flat":true}' && d(99, 88, 100) === '{"flat":true}' && d(150, 30, 100) === '{"flat":true}', d(50, 88, 100)); check('trainer minimum: normal targets and the soft start', d(150, 88, 100) === '{"watts":150}' && d(130, 88, 0) === '{"watts":100}'); }
{ const g = new M.Guard(), o = []; let better = 0; for (let t = 0; t < 400; t++) { const r = g.tick({ ...base, t, hr: t < 60 ? 150 : 110, asks: true }); better += r.better ? 1 : 0; o.push(r.watts); } check('lower only: stays down after a cut and offers to go back', o[399] === o[60] && better > 100, `${o[60]} ${o[399]}`); }
// after a break
const st = (n, hr, dfa, before = 130, cad = () => 88, w = () => 130) => M.settling(Array.from({ length: n }, (_, t) => [hr(t), dfa(t), cad(t), w(t)]), before, .75, 140);
const is = (name, r, want) => check(`break: ${name}`, r.state === want && !/NaN|undefined/.test(r.text), r.text);
is('too early', st(120, () => 130, () => 1), 'wait'); is('settled', st(200, () => 128, () => 1.05), 'ready'); is('no heart rate at all', st(300, () => null, () => 1.05), 'wait'); is('heart rate gone for the last 10 s', st(300, t => t < 290 ? 130 : null, () => 1.05), 'wait');
is('steady 160 after 130', st(500, () => 160, () => 1.05), 'wait'); is('steady 139 with a limit of 140', st(500, () => 139, () => 1.05), 'wait'); is('heart rate rising', st(200, t => 90 + t * .2, () => 1), 'wait'); is('well under before', st(200, () => 110, () => 1.05), 'wait'); is('steady for 8 min at a lower heart rate', st(490, () => 110, () => 1.05), 'ready');
is('DFA under the floor', st(200, () => 130, () => .6), 'low'); is('DFA under the floor but no heart rate', st(200, () => null, () => .6), 'wait'); is('no clean DFA', st(300, () => 130, () => null), 'wait'); is('cadence changing', st(300, () => 130, () => 1, 130, t => t < 270 ? 70 : 95), 'wait'); is('power changing', st(300, () => 130, () => 1, 130, () => 88, t => t < 270 ? 100 : 140), 'wait'); is('ten minutes unsettled', st(610, t => 80 + t * .09, () => 1), 'late');
check('heavy bike', !!M.tooHeavy(Array(15).fill([60, 100, 85])) && !M.tooHeavy(Array(15).fill([150, 158, 85])));
// whole simulated rides, through the same path as the app
const ride = (at, s = {}) => { const p = { ...S, ...s }, c = new M.Controller(p), g = new M.Guard(), rider = new M.Rider(at), beats = [], A = [], H = []; let d = null, hr = 100, pw = 100;
  for (let t = 0; t < 5400; t++) { const o = M.drive(g, c, { t, hr, stale: false, cad: 88, limit: p.hrcap, want: c.watts, abs: p.abs, min: p.min, dfa: true, dfaNow: d, power: pw, ok: true, heavy: false }); const x = rider.step(M.deliver(o.watts, 88, t, { min: 0, max: 2000 }).watts); hr = x.hr; pw = x.power; x.rr.forEach(v => beats.push([t, v])); if (beats.length > 800) beats.splice(0, 200); if (t % 2 === 0) { const b = M.recentBeats(beats); d = b && M.dfaAlpha1(b); } if (t > 2700) { if (d) A.push(d.alpha); H.push(hr); } }
  return { dfa: M.mean(A), watts: c.watts, hr: Math.max(...H) }; };
for (const at of [120, 135, 150]) { const o = ride(at); check(`tracking, DFA 1.0 at ${at} W in truth`, Math.abs(o.dfa - 1) <= .06, `DFA ${o.dfa.toFixed(2)}, ${o.watts} W`); }
{ const o = ride(150, { max: 140 }); check('constraint: stops at the highest DFA power', o.watts === 140 && o.dfa > 1.06, `DFA ${o.dfa.toFixed(2)}, ${o.watts} W`); }
{ const o = ride(170, { hrcap: 130 }); check('constraint: heart rate limit holds it down', o.hr <= 131 && o.dfa > 1.1, `DFA ${o.dfa.toFixed(2)}, ${o.watts} W, ${o.hr} bpm`); }
console.log(bad ? `${bad} FAILED` : 'All passed'); process.exitCode = bad ? 1 : 0;
