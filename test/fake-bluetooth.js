// A pretend trainer and heart rate strap, loaded before the page. Nothing here talks to real hardware.
window.__cmds = []; window.__min = 0; window.__nohr = false; window.__away = false; window.__refuse = false;
window.__flat = ''; window.__acks = [];   // how flat-road commands are answered: '' at once, 'reject', 'silent' or 'late'
class Ch {
  constructor(id) { this.id = id; }
  async startNotifications() { return this; }
  async readValue() { if (this.id.includes('2a19')) return new DataView(new Uint8Array([81]).buffer); if (window.__min && this.id.includes('2ad8')) { const d = new DataView(new ArrayBuffer(6)); d.setInt16(0, __min, true); d.setInt16(2, 2000, true); return d; } throw Error('none'); }
  async writeValueWithResponse(v) { const b = [...new Uint8Array(v.buffer)]; __cmds.push(b); if (__refuse) return; const answer = code => { __acks.push([b[0], code]); this.oncharacteristicvaluechanged?.({ target: { value: new DataView(new Uint8Array([0x80, b[0], code]).buffer) } }); };
    if (b[0] === 17 && __flat === 'silent') return; if (b[0] === 17 && __flat === 'late') return void setTimeout(() => answer(1), 2500); answer(b[0] === 17 && __flat === 'reject' ? 4 : 1); }
}
const chs = {}, ch = u => chs[u] ??= new Ch(u), one = id => chs[Object.keys(chs).find(k => k.includes(id))];
const mk = name => { const d = new EventTarget(); d.name = name; d.gatt = { connect: async () => { if (__away) throw Error('away'); return { getPrimaryService: async () => ({ getCharacteristic: async u => ch(u) }) }; }, disconnect() { d.dispatchEvent(new Event('gattserverdisconnected')); } }; return d; };
window.__dev = { t: mk('Pretend trainer'), h: mk('Pretend strap'), c: mk('Pretend CORE'), s: mk('Stryd') };
/* The foot pod: watts, steps so far and time for the crank fields, and speed (mph) and one-foot cadence */
let podTurns = 65500, podTime = 65000;
window.__pod = (w, mph, cad) => { podTurns = (podTurns + 2) % 65536; podTime = (podTime + Math.round(2 * 61440 / cad)) % 65536; const p = new DataView(new ArrayBuffer(8)); p.setUint16(0, 32, true); p.setInt16(2, w, true); p.setUint16(4, podTurns, true); p.setUint16(6, podTime, true); one('2a63').oncharacteristicvaluechanged({ target: { value: p } });
  if (mph != null) { const r = new DataView(new ArrayBuffer(4)); r.setUint16(1, Math.round(mph / 2.236936 * 256), true); r.setUint8(3, cad); one('2a53').oncharacteristicvaluechanged({ target: { value: r } }); } };
/* A CORE reading: the bytes as numbers */
window.__core = bytes => one('00002101-5b1e').oncharacteristicvaluechanged({ target: { value: new DataView(new Uint8Array(bytes).buffer) } });
/* The strap itself says it has lost the skin */
window.__skinOff = () => one('2a37').oncharacteristicvaluechanged({ target: { value: new DataView(new Uint8Array([4, 0]).buffer) } });
Object.defineProperty(navigator, 'bluetooth', { value: { requestDevice: async o => o.filters[0].namePrefix === 'Stryd' ? __dev.s : ({ '00001826': __dev.t, '00002100': __dev.c })[o.filters[0].services[0].slice(0, 8)] ?? __dev.h } });
Object.defineProperty(navigator, 'wakeLock', { value: { request: async () => new EventTarget() } });
const erg = b => b[1] + 256 * b[2];
window.__asked = () => { const l = __cmds.filter(x => x[0] === 5 || x[0] === 17).slice(-1)[0]; return !l ? null : l[0] === 5 ? erg(l) : 'flat'; };
/* Beats of a hard, steady effort, which vary by a millisecond or two. later: ms by which this second's beats are longer, for a dip in heart rate */
let hardLeft = 0, hardWas = 0, hardSeed = 12345;   // numbers of its own, so DFA is the same with every SEED
window.__hard = later => { const out = [], rnd = () => (hardSeed = hardSeed * 48271 % 2147483647) / 2147483647, g = () => Math.sqrt(-2 * Math.log(rnd())) * Math.cos(6.2832 * rnd()); for (hardLeft += 1000; hardLeft > 0;) { hardWas = .3 * hardWas + g(); const x = Math.round(425 + hardWas + later); out.push(x); hardLeft -= x; } return out; };
/* One second of riding. o: cad, power (fixed), extra (added to what was asked), hr (fixed), strapOnly, hard (see above) */
window.__sec = (o = {}) => {
  window.__r ??= new Rider(165); const cad = o.cad ?? 88, a = __asked(), r = __r.step(cad ? (a === 'flat' || a == null ? (o.strapOnly ? 130 : 60) : a) : 0, cad);
  const power = o.power ?? (cad ? r.power + (o.extra || 0) : 0);
  if (!o.strapOnly) try { const b = new DataView(new ArrayBuffer(8)); b.setUint16(0, 0x44, true); b.setUint16(4, cad * 2, true); b.setInt16(6, power, true); if (!__away) one('2ad2').oncharacteristicvaluechanged({ target: { value: b } }); } catch {}
  if (o.hard != null) r.rr = __hard(o.hard);
  if (__nohr) return; const h = new DataView(new ArrayBuffer(2 + r.rr.length * 2)); h.setUint8(0, 16); h.setUint8(1, o.hr ?? r.hr); r.rr.forEach((x, i) => h.setUint16(2 + i * 2, Math.round(x * 1.024), true));
  if (window.__late) return void __late.push(h); one('2a37').oncharacteristicvaluechanged({ target: { value: h } });
};
/* Another app is open: the page sleeps and the strap goes on. On the way back the page gets its messages all at once. lose: these seconds never arrive */
window.__hide = on => { Object.defineProperty(document, 'hidden', { configurable: true, get: () => on }); document.dispatchEvent(new Event('visibilitychange')); };
window.__sleep = (secs, o) => { __hide(true); window.__late = []; for (let i = 0; i < secs; i++) __sec(o); };
window.__wakeUp = (lose = [0, 0]) => { __hide(false); const l = __late; window.__late = null; l.forEach((h, i) => { if (i < lose[0] || i >= lose[1]) one('2a37').oncharacteristicvaluechanged({ target: { value: h } }); }); };
/* The hum that keeps the page awake, if it is on */
window.__hum = null; { const p = AudioScheduledSourceNode.prototype, { start, stop } = p; p.start = function (...a) { if (this.frequency?.value === 40) __hum = this; return start.apply(this, a); }; p.stop = function (...a) { if (__hum === this) __hum = null; return stop.apply(this, a); }; }
