"""Browser tests for DFA Ride, with a pretend trainer and strap and a clock that is moved by hand.
Run: python3 test/browser.py [index.html] [only these tests, by part of the name]
Needs: pip install playwright, and Chromium (python3 -m playwright install chromium, or set CHROME to its path)."""
import asyncio, csv, glob, io, json, math, os, sys
from urllib.parse import urljoin
from playwright.async_api import async_playwright
HERE = os.path.dirname(os.path.abspath(__file__)); ARGS = sys.argv[1:]
PAGE = next((a for a in ARGS if a.endswith('.html')), os.path.join(HERE, '..', 'index.html')); ONLY = [a for a in ARGS if not a.endswith('.html')]
HTML = open(PAGE, encoding='utf8').read().replace('function draw() {', 'window.__R = () => R; function draw() {', 1);   # __R: the ride's numbers, also those that are not on the screen
SEED = int(os.environ.get('SEED', 1))   # another number gives another pretend rider
FAKE = f'let seed = {12345 * SEED}; Math.random = () => (seed = seed * 48271 % 2147483647) / 2147483647;\n' + open(os.path.join(HERE, 'fake-bluetooth.js'), encoding='utf8').read()
SHOTS = os.environ.get('SHOTS'); TESTS = []; bad = 0
P = lambda a, b=None: {'start': a, 'end': b or a, 'units': '%ftp'}
STEP = lambda secs, a, b=None, text='', ramp=False: {'duration': secs, 'power': P(a, b), 'text': text, **({'ramp': True} if ramp else {})}
STEADY = [STEP(120, 45, 58, 'Warm up', True), STEP(5400, 60, None, 'Steady')]
def test(f): TESTS.append(f); return f

class Page:
    """One fresh browser page and what a rider can do on it"""
    async def open(self, browser, size=(390, 733)):
        c = await browser.new_context(viewport={'width': size[0], 'height': size[1]}, is_mobile=True, has_touch=True, device_scale_factor=2, accept_downloads=True)
        self.p = await c.new_page(); self.c = c; self.errors = []; self.p.on('pageerror', lambda e: self.errors.append(str(e))); self.rides = []; self.runs = []; self.status = 200; self.settings = []
        await self.p.clock.install(); await self.p.add_init_script(FAKE)
        await self.p.route('https://app.test/', lambda r: r.fulfill(body=HTML, content_type='text/html')); await self.p.route('https://intervals.icu/**', self.api)
        await self.p.goto('https://app.test/'); return self
    async def api(self, r):
        h = {'access-control-allow-origin': '*'}
        if self.status != 200: return await r.fulfill(status=self.status, headers=h, body='')
        if 'sport-settings' in r.request.url: return await r.fulfill(headers=h, json=self.settings)
        day = r.request.url.split('oldest=')[1][:10]
        await r.fulfill(headers=h, json=[{'name': n, 'type': 'Ride', 'start_date_local': day + 'T08:00:00', 'icu_ftp': 243, 'workout_doc': {'steps': s}} for n, s in self.rides] + [{'name': n, 'type': 'Run', 'start_date_local': day + 'T08:00:00', 'workout_doc': {'threshold_pace': 3.353, 'steps': s}} for n, s in self.runs])
    async def text(self, i): return (await self.p.inner_text('#' + i)).strip()
    async def seen(self, i): return await self.p.is_visible('#' + i)
    async def js(self, code, arg=None): return await self.p.evaluate(code, arg)
    async def wait(self, ms=300): await self.p.clock.run_for(ms)
    async def mode(self, m):
        await self.p.click('#spRun' if m == 'run' else '#spBike')
        if m != 'run': await self.p.select_option('#mode', m)
    async def option(self, i, on):
        if not await self.p.is_visible('#' + i): await self.p.click('#opts summary')
        await self.p.set_checked('#' + i, on)
    async def load(self, *rides):
        self.rides = rides
        if not await self.p.is_visible('#load'): await self.p.click('#icu summary')
        await self.p.fill('#key', 'pretend'); await self.p.click('#load'); await self.p.wait_for_function("!document.querySelector('#load').disabled")
    async def connect(self, trainer=True):
        await self.p.click('#hBtn')
        if trainer: await self.p.click('#tBtn')
        await self.wait()
    async def start(self, steps=None, mode='full', trainer=True, **fields):
        await self.option('oHold', False); await self.mode(mode)
        if await self.seen('chk'): await self.p.uncheck('#chk')
        for k, v in fields.items(): await self.p.fill('#' + k, str(v))
        if steps: await self.load(('Test', steps)); await self.p.click('#rides button')
        await self.connect(trainer); await self.p.click('#go'); await self.wait()
        if await self.seen('erase'): await self.p.click('#eraseGo'); await self.wait()
        assert await self.seen('ride'), await self.text('msg')
    async def ride(self, secs, **o):
        for _ in range(secs): await self.js('o => __sec(o)', o); await self.wait(1000)
    async def asked(self): return await self.js('__asked()')
    async def sent(self): return await self.js("__cmds.filter(x => x[0] === 5 || x[0] === 17).map(x => x[0] === 5 ? x[1] + 256 * x[2] : 'flat')")
    async def until(self, secs, cond, every=5, **o):
        for n in range(0, secs, every):
            await self.ride(every, **o)
            if await cond(): return n + every
        return None
    async def rows(self):
        async with self.p.expect_download() as d: await self.p.click('#csv')
        return list(csv.DictReader(io.StringIO(open(await (await d.value).path()).read())))
    async def end(self): await self.p.click('#stop'); await self.p.click('#yes'); await self.wait(7000)
    async def shot(self, name):
        if SHOTS: await self.js('scrollTo(0, 0)'); await self.p.screenshot(path=f'{SHOTS}/{name}.png')
def secs(t): a = [int(x) for x in t.replace('+', '').split(':')]; return a[-1] + 60 * a[-2] + (3600 * a[0] if len(a) == 3 else 0)

# ---- safety: each of these failed on Version 9.3 ----
@test
async def flat_road_too_heavy_pauses(b):
    """The trainer can't go under 100 W, the guard wants less, and in flat-road mode the bike keeps giving 160 W"""
    p = await Page().open(b); await p.js('window.__min = 100'); await p.start(wu=0, mainMin=90)
    assert await p.until(200, lambda: flat(p), hr=165) , 'never reached flat-road mode'
    n = await p.until(90, lambda: paused(p), 5, hr=165, power=160); assert n, f'160 W for 90 s in flat-road mode, no pause: {await p.text("why")}'
    assert await p.asked() == 'flat'; assert 'flat-road' in await p.text('why'); return p
async def flat(p): return await p.asked() == 'flat'
async def paused(p): return 'Paused' in await p.text('state')
@test
async def resume_works_after_a_too_heavy_pause(b):
    p = await Page().open(b); await p.start(wu=0, mainMin=90); await p.ride(30)
    assert await p.until(150, lambda: paused(p), 5, extra=50), 'a bike 50 W too heavy never paused'
    await p.p.click('#pause'); await p.wait(); await p.ride(12); assert not await paused(p), 'Resume paused again at once although the bike is fine: ' + await p.text('why'); return p
@test
async def soft_start_waits_for_heart_rate(b):
    p = await Page().open(b); await p.start(wu=0, mainMin=90); await p.ride(4); await p.js('window.__nohr = true'); await p.ride(3); a = await p.asked(); await p.ride(3); z = await p.asked()
    assert z == 'flat' or z <= a, f'watts sent went up from {a} to {z} with stale heart rate'
    await p.js('window.__nohr = false'); await p.ride(3); y = await p.asked(); assert y - z <= 15, f'jumped from {z} to {y} when heart rate came back'; await p.ride(30); assert await p.asked() >= 125; return p
@test
async def low_cadence_recovery_waits_for_heart_rate(b):
    p = await Page().open(b); await p.start(wu=0, mainMin=90); await p.ride(40); await p.ride(4, cad=35); a = await p.asked(); await p.js('window.__nohr = true'); await p.ride(3, cad=35); await p.ride(2, cad=88); z = await p.asked(); assert z == 'flat' or z <= a, f'{a} -> {z}'; return p
async def after_break(b):
    """Rides, stops for 90 s, rides on until the app offers to switch back to DFA"""
    p = await Page().open(b); await p.start(STEADY); await p.ride(700); await p.ride(90, cad=0); await p.ride(180)
    assert await p.until(420, lambda: p.seen('ask'), 5), 'never offered: ' + await p.text('why'); assert 'Switch to DFA' in await p.text('askYes'); return p
@test
async def switch_question_goes_when_heart_rate_is_lost(b):
    p = await after_break(b); await p.ride(620)   # past the ten minutes, where the state is never plain 'wait' again
    async def offered(): return await p.seen('ask') and 'Switch' in await p.text('askYes')
    if not await offered(): assert await p.until(900, offered, 5), 'test set-up: not offered again'
    await p.js('window.__nohr = true'); await p.ride(15); assert not (await p.seen('ask') and 'Switch' in await p.text('askYes')), 'still offers DFA without heart rate, ten minutes after the break'; return p
@test
async def switch_is_checked_again_when_tapped(b):
    p = await after_break(b); await p.js('window.__nohr = true'); await p.wait(2700)
    if await p.seen('ask'): await p.p.click('#askYes')
    await p.wait(100); assert await p.p.get_attribute('#mErg', 'aria-pressed') == 'true', 'switched to DFA on stale heart rate'
    await p.js('window.__nohr = false'); return p
@test
async def reloading_the_list_forgets_the_old_ride(b):
    p = await Page().open(b); await p.load(('Old ride', STEADY)); await p.p.click('#rides button'); assert await p.seen('planned')
    await p.load(); assert not await p.seen('planned'), 'an empty list keeps the old ride'
    await p.load(('Old ride', STEADY)); await p.p.click('#rides button'); await p.load(('Old ride', [STEP(600, 50)])); assert not await p.seen('planned'), 'an edited ride keeps the old version'
    await p.p.click('#rides button'); p.status = 401; await p.load(); assert not await p.seen('planned'), 'a failed load keeps the old ride'; assert await p.js("document.querySelectorAll('#rides button').length") == 0; return p
@test
async def limit_message_only_when_the_app_controls(b):
    p = await Page().open(b); hard = [STEP(600, 50), STEP(300, 120)]; await p.load(('Hard', hard)); await p.p.click('#rides button'); assert 'held there' not in await p.text('msg'), await p.text('msg')
    await p.mode('lower'); assert 'held there' in await p.text('msg'), 'no message after choosing a control mode'; return p

@test
async def numbers_from_intervals_icu(b):
    p = await Page().open(b); p.settings = [{'types': ['Run'], 'ftp': 300, 'lthr': 170}, {'types': ['Ride', 'VirtualRide'], 'ftp': 250, 'indoor_ftp': 236, 'lthr': 160, 'max_hr': 168}]
    limits = [await p.p.input_value('#' + i) for i in ('hrcap', 'hrhard')]; await p.load(('Easy', [STEP(1200, 50)])); await p.p.wait_for_function("document.querySelector('#profile').textContent")
    assert await p.p.input_value('#oFtp') == '236', await p.p.input_value('#oFtp'); t = await p.text('profile') + await p.text('hrTipText'); assert '236' in t and '160' in t and '168' in t, t
    assert limits == [await p.p.input_value('#' + i) for i in ('hrcap', 'hrhard')], 'a heart rate limit was changed'; assert 'never act' in await p.text('limitNote'); await p.p.fill('#hrhard', '160'); assert not await p.text('limitNote')
    await p.p.click('#rides button'); assert await p.p.input_value('#oFtp') == '236', 'the workout overwrote the indoor FTP'; await p.shot('setup'); return p
@test
async def numbers_missing_or_refused_change_nothing(b):
    p = await Page().open(b); p.settings = [{'types': ['Ride'], 'ftp': None, 'indoor_ftp': 9999}]; f = await p.p.input_value('#oFtp'); await p.load(); assert await p.p.input_value('#oFtp') == f; p.status = 403; await p.load(); assert await p.p.input_value('#oFtp') == f and 'did not accept' in await p.text('msg'); return p

# ---- auto-pause ----
@test
async def auto_pause_on_stops_the_clock(b):
    p = await Page().open(b); await p.start(STEADY); await p.ride(60); await p.ride(4, cad=0); e = await p.text('nE'); await p.ride(20, cad=0); assert await p.text('nE') == e and await p.asked() == 'flat' and 'Auto-paused' in await p.text('state'); await p.ride(5); assert await p.text('nE') != e; return p
@test
async def auto_pause_off_keeps_the_clock_running(b):
    steps = [STEP(100, 50, None, 'Warm up'), STEP(60, 60), STEP(3000, 62, None, 'Steady')]; p = await Page().open(b); await p.option('oAuto', False); await p.start(steps); await p.ride(80); e = secs(await p.text('nE')); await p.ride(5, cad=0); n = len(await p.sent())
    await p.ride(35, cad=0); assert 40 <= secs(await p.text('nE')) - e <= 42, 'the clock stopped'; assert '2 of 3' in await p.text('stepName'), 'the step did not change'; assert 'Not pedaling' in await p.text('state'); assert 'flat' == await p.asked() and all(x == 'flat' for x in (await p.sent())[n:]), 'watts were sent while standing still'
    await p.ride(1); await p.ride(1); a = await p.asked(); assert a == 'flat' or a <= 100, f'no soft start: {a}'; await p.ride(30); await p.end(); r = await p.rows(); still = [x for x in r if x['stopped'] == '1']; assert 36 <= len(still) <= 42 and not any(x['dfa_a1'] or x['asked_w'] for x in still), len(still); return p
@test
async def auto_pause_off_long_stop_still_holds_in_erg(b):
    p = await Page().open(b); await p.option('oAuto', False); await p.start(STEADY); await p.ride(300); w = int(await p.text('nT')); await p.ride(60, cad=0); await p.ride(30); assert await p.p.get_attribute('#mErg', 'aria-pressed') == 'true' and int(await p.text('nT')) <= w; assert 'Too early' in await p.text('why'), await p.text('why'); return p
@test
async def auto_pause_off_standing_still_never_earns_a_raise(b):
    """300 s of riding and 400 s of standing are not the ten minutes DFA needs before it may raise the power"""
    p = await Page().open(b); await p.option('oAuto', False); await p.option('oBreak', False); await p.js('window.__r = new Rider(320)'); await p.start(STEADY); await p.ride(300); w = await p.text('nT'); await p.ride(400, cad=0); await p.ride(270); assert await p.text('nT') == w, f'{w} -> {await p.text("nT")}'; await p.ride(300); assert int(await p.text('nT')) > int(w), 'never raised at all'; return p
@test
async def heart_rate_loss_counts_on_across_stops(b):
    """Found by the reviewer: 110 s without heart rate while pedaling and then 110 s standing did not pause, and pedaling again started the count afresh"""
    for auto in (False, True):
        p = await Page().open(b); await p.option('oAuto', auto); await p.start(STEADY); await p.ride(60); await p.js('window.__nohr = true'); await p.ride(100); assert not await paused(p), 'paused too early'
        low = await p.asked(); await p.ride(10, cad=0); assert not await paused(p); await p.ride(5)
        if not await paused(p): z = await p.asked(); assert z == 'flat' or z <= low, f'{low} -> {z}'
        await p.ride(20); assert await paused(p) and 'No heart rate' in await p.text('why'), f'auto-pause {auto}: no pause after 135 s without heart rate'
        await p.p.click('#pause'); await p.wait(); await p.ride(20); assert not await paused(p), 'Resume does not give the strap another two minutes'
        await p.js('window.__nohr = false'); await p.ride(5); await p.js('window.__nohr = true'); await p.ride(100); assert not await paused(p), 'the count did not restart when heart rate came back'
        if not auto: await p.c.close()
    p2 = p; p = await Page().open(b); await p2.c.close(); await p.option('oAuto', False); await p.start(STEADY); await p.ride(60); await p.js('window.__nohr = true'); await p.ride(100); await p.ride(25, cad=0); assert await paused(p), 'no pause while standing'; return p
@test
async def restart_without_fresh_heart_rate_stays_flat(b):
    """Found by the reviewer: stop, lose the strap, pedal again. The bike got half the watts although heart rate was old"""
    for auto in (True, False):
        for old in (3, 13):
            p = await Page().open(b); await p.option('oAuto', auto); await p.start(STEADY); await p.ride(60); await p.ride(10, cad=0); assert await p.asked() == 'flat'
            await p.js('window.__nohr = true'); await p.ride(old, cad=0)
            for n in range(12):
                await p.ride(1); assert await p.asked() == 'flat', f'auto-pause {auto}, heart rate {old} s old: {await p.asked()} W after {n + 1} s'
            assert 'flat-road' in await p.text('warn'), await p.text('warn')
            await p.p.click('#skip'); await p.wait(); await p.ride(2); assert await p.asked() == 'flat', 'a new step got around it'
            await p.js('window.__nohr = false'); await p.ride(2); y = await p.asked(); assert y != 'flat' and y <= 90, f'no soft start from flat: {y}'; await p.ride(30); z = await p.asked(); assert z >= 90 and z >= y, (y, z); await p.c.close()
    p = await Page().open(b); await p.start(STEADY); await p.ride(60); await p.js('window.__nohr = true'); await p.ride(2); await p.p.click('#pause'); await p.wait(); await p.ride(8, cad=0); await p.p.click('#pause'); await p.wait(); await p.ride(8); assert await p.asked() == 'flat', 'Resume alone gives watts without heart rate'; await p.c.close()
    p = await Page().open(b); await p.js('window.__nohr = true'); await p.start(STEADY); await p.ride(10); assert await p.asked() in ('flat', None), 'watts at the start without heart rate'; return p
@test
async def heart_rate_lost_during_a_stop_pauses(b):
    """Found by the reviewer: with auto-pause on, a strap lost during the stop never led to the two-minute pause"""
    for auto in (True, False):
        p = await Page().open(b); await p.option('oAuto', auto); await p.start(STEADY); await p.ride(60); await p.ride(10, cad=0); await p.js('window.__nohr = true'); await p.ride(105, cad=0); assert not await paused(p), 'too early'
        await p.js('window.__nohr = false'); await p.ride(3, cad=0); await p.js('window.__nohr = true'); await p.ride(105, cad=0); assert not await paused(p), 'the count did not restart when the strap came back'
        await p.ride(20, cad=0); assert await paused(p) and 'No heart rate' in await p.text('why'), f'auto-pause {auto}: no pause'
        await p.js('window.__nohr = false'); await p.ride(10); assert await paused(p) and await p.asked() == 'flat', 'went on without Resume'; await p.p.click('#pause'); await p.wait(); await p.ride(30); assert not await paused(p) and await p.asked() != 'flat'
        if auto: await p.c.close()
    return p
@test
async def no_watts_until_release_is_confirmed(b):
    """Found by the reviewer: a bike that refuses flat-road mode was never noticed with auto-pause on, and pedaling again sent watts"""
    ergs = "__cmds.filter(c => c[0] === 5).length"
    for auto in (True, False):
        for how in ('reject', 'silent'):
            who = f'auto-pause {auto}, {how}'
            p = await Page().open(b); await p.option('oAuto', auto); await p.start(STEADY); await p.ride(60); await p.js('h => { __flat = h }', how); await p.ride(4, cad=0); n = await p.js(ergs)
            await p.ride(8); assert await p.js(ergs) == n, f'{who}: watts sent before flat-road mode was confirmed'; assert not await paused(p); assert 'not confirmed' in await p.text('warn'), await p.text('warn')
            await p.ride(5, cad=0); await p.ride(13); assert await paused(p) and 'stopped confirming' in await p.text('why'), f'{who}: no pause after 20 s'; await p.ride(15); assert await paused(p) and await p.js(ergs) == n, f'{who}: went on by itself'
            await p.wait(9000); await p.p.click('#pause'); await p.wait(6000); await p.ride(6); assert await p.js(ergs) == n, f'{who}: Resume gave watts although release is not confirmed'
            await p.js("() => { __flat = '' }"); await p.wait(9000)
            if await paused(p): await p.p.click('#pause'); await p.wait(3000)
            await p.ride(25); assert not await paused(p) and await p.js(ergs) > n, f'{who}: does not recover once the bike confirms'; await p.c.close()
    p = await Page().open(b); await p.start(STEADY); await p.ride(60); await p.ride(6, cad=0); await p.js("() => { __flat = 'reject' }"); await p.ride(35, cad=0); assert not await paused(p), 'an already confirmed release counts as confirmed'; await p.c.close()
    p = await Page().open(b); await p.start(STEADY); await p.ride(60); await p.js("() => { __flat = 'reject' }"); await p.ride(35, cad=0); assert await paused(p), 'standing still hid it'; await p.c.close()
    p = await Page().open(b); await p.start(STEADY); await p.ride(60); acks = "__acks.filter(a => a[0] === 17).length"; await p.js("() => { __flat = 'late' }"); old = await p.js(acks); await p.ride(4, cad=0); n = await p.js(ergs); await p.ride(1); assert await p.js(ergs) == n or await p.js(acks) > old, 'watts before the late confirmation'; await p.ride(12); assert await p.js(ergs) > n and not await paused(p); return p
@test
async def auto_pause_off_safety_pauses_stay(b):
    p = await Page().open(b); await p.option('oAuto', False); await p.start(STEADY); await p.ride(60); await p.ride(10, cad=0)
    await p.js('window.__away = true; __dev.t.gatt.disconnect()'); await p.ride(3, cad=0); assert await paused(p); e = await p.text('nE'); await p.js('window.__away = false'); await p.wait(9000); await p.ride(10); assert await paused(p) and await p.text('nE') == e, 'went on by itself after losing the trainer'; assert 'The trainer is back' in await p.text('why'), await p.text('why')
    await p.p.click('#pause'); await p.wait(); await p.ride(5); assert not await paused(p); await p.ride(5, cad=0); await p.js('window.__nohr = true'); await p.ride(125, cad=0); assert await paused(p) and 'No heart rate' in await p.text('why')
    await p.js('window.__nohr = false'); await p.p.click('#pause'); await p.wait(); await p.ride(5); await p.ride(5, cad=0); await p.p.clock.fast_forward(20000); await p.wait(); assert await paused(p), 'a frozen page did not pause'; return p

# ---- the ride screen ----
@test
async def countdown_to_the_first_reading(b):
    p = await Page().open(b); await p.start(mode='monitor', trainer=False); await p.js('window.__nohr = true'); await p.ride(8, strapOnly=True); assert 'Waiting for heart rate' in (await p.text('why')).replace('No heart rate', 'Waiting for heart rate'), await p.text('why'); await p.js('window.__nohr = false')
    await p.ride(40, strapOnly=True); left = secs(await ring(p)); assert 76 <= left <= 84, left; await p.shot('ring')
    await p.js('window.__nohr = true'); await p.ride(8, strapOnly=True); await p.js('window.__nohr = false'); await p.ride(4, strapOnly=True); left = secs(await ring(p)); assert left >= 114, f'a signal gap did not restart the countdown: {left}'
    await p.ride(122, strapOnly=True); assert 'reading in' not in await p.text('why') and await p.js('__R().dfa?.alpha ?? 0') > .4; assert await p.js('__R().c.med') is None and 'Smoothing' in await p.text('why'), await p.text('why'); await p.ride(45, strapOnly=True); assert await p.js('__R().c.med') > .4; assert await p.js('__cmds.length') == 0; return p
@test
async def raw_number_stays_through_a_step_change(b):
    p = await Page().open(b); await p.start([STEP(240, 50), STEP(900, 60)], mode='monitor', trainer=False); await p.ride(245, strapOnly=True); assert await p.js('__R().dfa?.alpha ?? 0') > .4 and await p.js('__R().c.med') is None; assert 'two minutes' not in await p.text('why'), await p.text('why'); await p.ride(45, strapOnly=True); assert await p.js('__R().c.med') > .4; return p
@test
async def ridden_and_to_go(b):
    p = await Page().open(b); await p.start([STEP(120, 50), STEP(300, 60), STEP(60, 50)]); await p.ride(30); assert await p.text('eLab') == 'Ridden ⇄', await p.text('eLab'); r = secs(await p.text('nE')); await p.p.click('#eTile'); go = secs(await p.text('nE')); assert 'To go' in await p.text('eLab') and go in (480 - r, 479 - r), (go, r)   # a second can pass between the two
    await p.p.click('#skip'); assert secs(await p.text('nE')) in (360, 359); await p.p.click('#back'); await p.p.click('#skip') if '1 of' in await p.text('stepName') else None; await p.p.click('#skip'); assert secs(await p.text('nE')) in (60, 59); await p.ride(70); assert (await p.text('nE')).startswith('+'), await p.text('nE'); await p.p.click('#eTile'); assert 'Ridden' in await p.text('eLab'); await p.p.click('#eTile'); await p.p.goto('https://app.test/'); await p.p.click('#discardBtn'); await p.p.click('#discardBtn'); await p.start(STEADY, mode='monitor'); assert 'To go' in await p.text('eLab'), 'choice not remembered'; return p
@test
async def frozen_page_is_logged_in_watch_only(b):
    p = await Page().open(b); await p.start(mode='monitor', trainer=False); await p.ride(20, strapOnly=True); await p.p.clock.fast_forward(14000); await p.wait(); assert 'stood still' in await p.text('log'), await p.text('log'); assert not await paused(p); return p
@test
async def watch_only_sends_nothing_even_with_a_trainer(b):
    p = await Page().open(b); await p.start(STEADY, mode='monitor'); await p.ride(200); await p.end(); assert await p.js('__cmds.length') == 0; r = await p.rows(); assert len(r) >= 199 and len({len(x) for x in r}) == 1 and not any(x['written_w'] for x in r); return p
@test
async def layout(b):
    ride = [STEP(300, 50, None, 'Warm up'), STEP(900, 70, None, 'Steady'), STEP(300, 98), STEP(300, 50, 40, 'Cool down', True)]
    for mode in ('monitor', 'full'):
        p = await Page().open(b); await p.start(ride, mode=mode, trainer=mode == 'full'); await p.ride(420, strapOnly=mode == 'monitor')
        for name, w, h in (('portrait', 390, 733), ('small', 360, 640), ('landscape', 845, 390), ('landscape-browser', 845, 300)):
            await p.p.set_viewport_size({'width': w, 'height': h}); await p.wait(100); await p.shot(f'{mode}-{name}'); await p.js('scrollTo(0, 0)')
            m = await p.js("(() => { const q = s => document.querySelector(s).getBoundingClientRect(); return { over: document.documentElement.scrollWidth - innerWidth, chart: q('#chart').bottom, dock: q('#dock').top, line: q('#field').height }; })()")
            assert m['over'] == 0, (mode, name, m); assert m['line'] <= 60 or name == 'landscape-browser', (mode, name, m)
            if name in ('portrait', 'landscape'): assert m['chart'] <= m['dock'] + 1, (mode, name, m)
            if SHOTS: print('   ', mode, name, {k: round(v) for k, v in m.items()})
        await p.p.set_viewport_size({'width': 390, 'height': 733}); await p.p.click('#editBtn'); assert await p.seen('edit'); await p.p.click('#eCancel'); assert not p.errors, p.errors
        if mode == 'monitor': await p.c.close()
    return p
@test
async def ride_survives_a_reload(b):
    p = await Page().open(b); await p.option('oAuto', False); await p.start(STEADY); await p.ride(60); await p.ride(20, cad=0); await p.ride(20); n = secs(await p.text('nE')); await p.p.goto('https://app.test/'); assert await p.seen('resumeBtn'); await p.connect(); await p.p.click('#resumeBtn'); await p.wait(); assert await paused(p) and n - secs(await p.text('nE')) <= 10; await p.p.click('#pause'); await p.wait(); await p.ride(5); assert not await paused(p); return p

# ---- bike check and recorder ----
async def control(p, check=True, mode='lower'):
    await p.option('oHold', False); await p.mode(mode); assert await p.seen('chk'); await p.p.set_checked('#chk', check); await p.load(('Test', STEADY)); await p.p.click('#rides button'); await p.connect(); await p.p.click('#go'); await p.wait(); assert await p.seen('ride'), await p.text('msg')
@test
async def bike_check_then_workout(b):
    p = await Page().open(b); await control(p); await p.ride(3); assert 'Pedal easily' in await p.text('tell') and '1 of 6' in await p.text('tell'); await p.shot('check'); await p.ride(20); assert await p.asked() == 80, await p.asked(); await p.ride(45); assert await p.asked() == 110
    await p.ride(56); assert 'Stop pedaling' in await p.text('tell'), await p.text('tell'); await p.ride(10, cad=0); assert await p.asked() == 'flat'; await p.ride(48); assert 'Tap Pause' in await p.text('tell'), await p.text('tell'); await p.p.click('#pause'); await p.wait(); await p.ride(8); await p.shot('check-light'); await light(p); await p.p.click('#pause'); await p.wait(); await p.ride(47); assert 'Bluetooth off' in await p.text('tell'), await p.text('tell')
    await p.js("() => { __away = true; __dev.t.gatt.disconnect(); }"); await p.ride(8); assert await paused(p); await p.js("() => { __away = false }"); await p.wait(9000); n = await p.js("__cmds.filter(c => c[0] === 5).length"); await p.ride(5); assert n == await p.js("__cmds.filter(c => c[0] === 5).length"), 'watts before Resume'; await p.p.click('#pause'); await p.wait(); await p.ride(80); assert '6 of 6' in await p.text('tell'), await p.text('tell'); await p.ride(50)
    t = (await p.text('tell')).replace('\n', ' '); assert 'Bike check fine' in t and 'Not tried' not in t, t; assert 'Warm-up' in await p.text('stepName') and not await paused(p); await p.shot('check-fine'); await p.ride(20); await p.end(); await p.wait(3000); t = await p.text('report'); assert 'commands confirmed' in t and 'Connection lost: trainer 1 time' in t and 'follows the watts: fine' in t, t; await p.shot('report')
    r = await p.rows(); e = ' | '.join(x['events'] for x in r if x['events']); assert all(x in e for x in ('start lower', 'cmd 80W ok', 'cmd flat ok', 'stopped pedaling', 'pause: You paused', 'resume', 'trainer lost', 'trainer back', 'cmd stop ok', 'end state')), e[-900:]; assert 'Pretend' not in e, 'a device name in the file'; assert len({len(x) for x in r}) == 1
    await p.p.click('#again'); assert 'all fine' in await p.text('chkText') and not await p.p.is_checked('#chk'); await reopen(p); await p.mode('full'); assert not await p.p.is_checked('#chk'), 'comes back after it passed'; return p
@test
async def bike_check_stops_on_a_problem(b):
    p = await Page().open(b); await control(p); await p.ride(63, extra=30); await p.ride(60, extra=30)
    for _ in range(4): await p.p.click('#skip'); await p.wait()
    await p.wait(); assert await paused(p) and 'follows the watts' in await p.text('why'), await p.text('why'); n = await p.js("__cmds.filter(c => c[0] === 5).length"); await p.ride(5); assert n == await p.js("__cmds.filter(c => c[0] === 5).length"); await p.shot('check-bad'); await p.p.click('#pause'); await p.wait(); await p.ride(10); assert not await paused(p) and 'Warm-up' in await p.text('stepName'); await reopen(p); await p.mode('lower'); assert await p.p.is_checked('#chk') and 'problem found' in await p.text('chkText'), 'off although the bike failed'; return p
async def light(p, yes=True):
    """The question that comes up while paused in the bike check"""
    assert await p.seen('ask') and 'light' in await p.text('askText'), 'no question about how the bike feels'; await p.p.click('#askYes' if yes else '#askNo'); await p.wait(100)
async def whole_check(p, answer=True, **paused_):
    """Every step of the bike check, done as told. paused_: what the bike reports while paused"""
    await p.ride(135); await p.ride(10, cad=0); await p.ride(37); assert 'Tap Pause' in await p.text('tell'), await p.text('tell'); await p.p.click('#pause'); await p.wait(); await p.ride(8, **paused_)
    if answer is not None and await p.seen('ask'): await light(p, answer)
    await p.p.click('#pause'); await p.wait(); await p.ride(50); assert 'Bluetooth off' in await p.text('tell'), await p.text('tell')
    await p.js("() => { __away = true; __dev.t.gatt.disconnect(); }"); await p.ride(8); await p.js("() => { __away = false }"); await p.wait(9000); await p.ride(5); await p.p.click('#pause'); await p.wait(); await p.ride(110)
@test
async def bike_check_doubts_a_false_release(b):
    """The bike confirms flat-road mode but goes on giving 225 W, and even the rider says it is light"""
    p = await Page().open(b); await control(p); await whole_check(p, power=225); c = await p.js("JSON.parse(localStorage.getItem('dfaride.bikecheck'))"); assert c['bad'] >= 1 and await paused(p) and '225 W' in await p.text('why'), (c, await p.text('why')); return p
@test
async def bike_check_doubts_a_quick_resume(b):
    """The trainer comes back and confirms flat-road mode but gives 225 W. Resume comes before that can be judged"""
    p = await Page().open(b); await control(p); await p.ride(135); await p.ride(10, cad=0); await p.ride(37); await p.p.click('#pause'); await p.wait(); await p.ride(8); await light(p); await p.p.click('#pause'); await p.wait(); await p.ride(50)
    await p.js("() => { __away = true; __dev.t.gatt.disconnect(); }"); await p.ride(8); await p.js("() => { __away = false }")
    for _ in range(90):
        await p.wait(100)
        if 'acknowledged flat' in await p.text('why'): break
    await p.ride(2, power=225); await p.p.click('#pause'); await p.wait(); await p.ride(115); c = await p.js("JSON.parse(localStorage.getItem('dfaride.bikecheck'))")
    assert [x['state'] for x in c['res'] if x['name'] == 'Lost signal waits for Resume'] == ['open'] and 'not complete' in await p.text('tell') and await p.p.is_checked('#chk'), (c, await p.text('tell')); return p
@test
async def bike_check_asks_again_after_control_was_lost(b):
    p = await Page().open(b); await control(p); await p.ride(135); await p.ride(10, cad=0); await p.ride(37); await p.p.click('#pause'); await p.wait(); await p.ride(8); await light(p)
    await p.js("(async () => { const c = await (await (await __dev.t.gatt.connect()).getPrimaryService('')).getCharacteristic('00002ada-0000-1000-8000-00805f9b34fb'); c.oncharacteristicvaluechanged({ target: { value: new DataView(new Uint8Array([255]).buffer) } }); })()")
    await p.ride(9); await light(p); await p.p.click('#pause'); await p.wait(); await p.ride(50); r = [x.split(' ', 1)[1] for d in await p.js("Object.keys(localStorage).filter(k => k.includes('rows.')).sort((a, b) => a.split('.').pop() - b.split('.').pop()).flatMap(k => JSON.parse(localStorage[k])).map(d => d[27])") for x in (d or '').split(' | ') if x]
    i = r.index('trainer took back control'); assert 'you: the bike got light' in r[:i] and 'you: the bike got light' in r[i:], r[-40:]; return p
@test
async def bike_check_needs_the_riders_word(b):
    for answer, state in ((None, 'open'), (False, 'bad')):
        p = await Page().open(b); await control(p); await whole_check(p, answer); c = await p.js("JSON.parse(localStorage.getItem('dfaride.bikecheck'))"); assert [x['state'] for x in c['res'] if x['name'] == 'Lets go on Pause'] == [state], c
        assert await paused(p) == (state == 'bad') and (state == 'bad' or 'not complete' in await p.text('tell') and 'lets go on pause' in await p.text('tell')) and not (await p.seen('ask')), (await p.text('tell'), await p.text('why')); await p.shot(f'check-{state}'); assert await p.p.is_checked('#chk'); 
        if answer is None: await p.c.close()
    return p
@test
async def bike_check_never_over_110_watts(b):
    top = lambda p: p.js("Math.max(0, ...__cmds.filter(c => c[0] === 5).map(c => c[1] + 256 * c[2]))")
    p = await Page().open(b); await p.js('window.__min = 160'); await p.option('oHold', False); await p.mode('lower'); await p.connect(); await p.p.click('#go'); await p.wait(); assert await p.js('__cmds.length') == 0 and not await p.seen('ride') and '160' in await p.text('msg'), (await p.js('__cmds'), await p.text('msg')); await p.shot('check-impossible')
    await p.p.uncheck('#chk'); await p.p.click('#go'); await p.wait(); assert await p.seen('ride'); await p.c.close()
    p = await Page().open(b); await p.js('window.__min = 100'); await control(p); await p.ride(110, hr=120); assert await top(p) == 100, await top(p); await p.c.close()
    p = await Page().open(b); await control(p, mode='full'); await p.ride(20, hr=120)
    for _ in range(12): await p.p.click('#dUp')
    await p.ride(5, hr=120); assert await top(p) == 80, await top(p)
    assert not await p.p.is_enabled('#mDfa'), 'DFA can take over the check'
    for _ in range(3): await p.p.click('#dUp')
    await p.ride(60, hr=120); assert await top(p) == 110, await top(p); await p.p.click('#dDown'); await p.ride(5, hr=120); assert await p.asked() < 110, 'the rider can always go lower'; return p
@test
async def recorder_has_the_opening_exchange(b):
    p = await Page().open(b); await p.start(STEADY); await p.ride(15); await p.end(); n = await p.js('__cmds.length'); e = [x.split(' ', 1)[1] for r in await p.rows() for x in (r['events'] or '').split(' | ') if x]
    i = [e.index(next((x for x in e if x.startswith(t)), None)) if any(x.startswith(t) for x in e) else -1 for t in ('start full', 'send control', 'cmd control ok', 'send start', 'cmd start ok', 'send 5', 'cmd stop ok')]
    assert -1 not in i and i == sorted(i), (i, e); assert len([x for x in e if x.startswith('send ')]) == n, (n, e); return p
@test
async def lost_last_words_are_told(b):
    """Only the last rewrite, the one with the end state, finds the storage full"""
    p = await Page().open(b); await p.start(STEADY); await p.ride(83)
    await p.js("() => { const set = Storage.prototype.setItem; window.__full = true; Storage.prototype.setItem = function (k, v) { if (__full && k.includes('rows.') && v.includes('end state')) throw Error('full'); return set.call(this, k, v); }; }")
    await p.end(); assert 'could not keep' in await p.text('keptNote'), await p.text('keptNote'); await p.p.click('#again'); await p.wait(); assert await p.seen('done') and 'Delete' in await p.text('again'), 'the last events were dropped on one tap'
    await p.js('window.__full = false'); r = await p.rows(); assert 'end state' in r[-1]['events']; await p.p.click('#again'); await p.wait(); assert await p.seen('setup') and await kept(p) == len(r)
    async with p.p.expect_download() as d: await p.p.click('#keptCsv')
    assert 'end state' in open(await (await d.value).path()).read(), 'the retry left them out'; return p
@test
async def bike_check_only_where_it_belongs(b):
    p = await Page().open(b); assert not await p.seen('chk'); await p.mode('run'); assert not await p.seen('chk'); await p.mode('lower'); assert await p.p.is_checked('#chk'), 'not on by default'; await control(p, check=False); await p.ride(3); assert not await p.seen('tell') and '1 of 2' in await p.text('stepName'); return p
@test
async def pause_that_ends_the_ride_is_recorded(b):
    p = await Page().open(b); await p.start(STEADY); await p.ride(40); await p.p.click('#pause'); await p.wait(); await reopen(p)
    async with p.p.expect_download() as d: await p.p.click('#keptCsv')
    t = open(await (await d.value).path()).read(); assert 'pause: You paused' in t and 'page left' in t, t[-400:]; return p

# ---- sensitivity ----
@test
async def sensitivity_changes_during_a_ride(b):
    p = await Page().open(b); await p.js('window.__r = new Rider(240)'); await p.start(STEADY); await p.ride(140); name = lambda: p.text('dName'); assert 'DFA power' in await name(); await p.p.click('#dMid'); assert 'DFA goal' in await name(); await p.p.click('#dMid'); assert 'sensitivity' in await name() and await p.text('dVal') == 'Normal', await p.text('dVal'); w = await p.asked()
    for x in ('Quick', 'Very quick', 'Very quick'): await p.p.click('#dUp'); assert await p.text('dVal') == x
    await p.shot('sens'); assert await p.asked() == w, 'the setting itself changed the watts'; assert 'sensitivity very quick' in await p.text('log'); await p.ride(900); fast = int(await p.asked()) - int(w)
    for _ in range(5): await p.p.click('#dDown')
    assert await p.text('dVal') == 'Very calm'; w2 = await p.asked(); await p.ride(900); slow = int(await p.asked()) - int(w2); assert fast > 2 * slow >= 0 and fast > 8, (fast, slow); await p.p.click('#dMid'); assert 'DFA power' in await name()
    await p.end(); r = await p.rows(); assert r[100]['sensitivity'] == '3' and r[-1]['sensitivity'] == '1' and len({len(x) for x in r}) == 1; await reopen(p); await p.p.click('#opts summary'); assert await p.p.input_value('#oSens') == '0', 'not remembered'; return p
@test
async def sensitivity_only_where_it_matters(b):
    p = await Page().open(b); await p.start(mode='monitor', trainer=False); await p.ride(10, strapOnly=True); await p.p.click('#dMid'); assert 'DFA goal' in await p.text('dName') and '⇄' not in await p.text('dName'); await p.c.close()
    p = await Page().open(b); await start_run(p, pod=False); await run(p, 5, w=0); assert not await p.seen('dial') and await p.seen('pause'), 'a goal button in a run'; await p.p.click('#editBtn'); await p.p.click('#opts summary') if not await p.seen('oSens') else None; await p.p.select_option('#oSens', '1'); await run(p, 3, w=0); await p.end(); assert (await p.rows())[-1]['sensitivity'] == '2'; return p

@test
async def heart_rate_limits_are_suggested(b):
    p = await Page().open(b); p.settings = [{'types': ['Ride'], 'ftp': 250, 'lthr': 160, 'max_hr': 185}, {'types': ['Run'], 'lthr': 166, 'max_hr': 190, 'hr_zones': [134, 149, 158, 166, 169, 174, 190]}]; get = lambda *i: asyncio.gather(*[p.p.input_value('#' + x) for x in i])
    assert not await p.seen('hrTip'); await p.load(('Easy', [STEP(1200, 50)])); await p.p.wait_for_function("!document.querySelector('#hrTip').hidden"); t = await p.text('hrTipText'); assert 'cycling' in t and '134' in t and '138' in t and '168' in t, t; assert await get('hrcap', 'hrhard') == ['140', '170'], 'changed without asking'
    await p.p.click('#hrUse'); assert await get('hrcap', 'hrhard') == ['134', '168'] and not await p.seen('hrUse') and 'your limits now' in await p.text('hrTipText'); await p.mode('run'); t = await p.text('hrTipText'); assert 'running' in t and '146' in t and '151' in t and '174' in t, t; assert await get('runHr', 'runHard') == ['150', '175']; await p.shot('limits')
    await p.p.click('#hrUse'); assert await get('runHr', 'runCeil', 'runHard', 'hrcap', 'hrceil', 'hrhard') == ['146', '151', '174', '134', '138', '168']; await p.p.fill('#pCap', '85'); await p.p.press('#pCap', 'Tab'); assert await p.seen('hrUse') and '141' in await p.text('hrUse') and await get('runHr') == ['146'], await p.text('hrUse'); await p.p.fill('#runHr', '145'); assert await p.seen('hrUse'); await start_run(p, pod=False, runHr=None); assert await p.js("JSON.parse(localStorage.getItem('dfaride.settings4')).runHard") == 174; return p

@test
async def limits_that_contradict_are_not_suggested(b):
    p = await Page().open(b); p.settings = [{'types': ['Ride'], 'ftp': 250, 'lthr': 160, 'max_hr': 155}, {'types': ['Run'], 'lthr': 170, 'max_hr': 170}]; await p.load(('Easy', [STEP(1200, 50)])); await p.wait(500)
    for mode in ('lower', 'run'): await p.mode(mode); assert not await p.seen('hrUse'), (mode, await p.text('hrTipText'))
    return p

@test
async def bike_or_treadmill_at_the_top(b):
    p = await Page().open(b); on = lambda i: p.p.get_attribute('#' + i, 'aria-pressed'); assert await on('spBike') == 'true' and await on('spRun') == 'false'; assert await p.js("document.querySelector('#sport').getBoundingClientRect().bottom < document.querySelector('.dev').getBoundingClientRect().top"), 'not at the top'
    await p.shot('sport-bike'); await p.p.select_option('#mode', 'full'); assert await p.seen('tBtn') and await p.seen('chk'); await p.p.click('#spRun'); assert await on('spRun') == 'true' and await on('spBike') == 'false' and await p.seen('sBtn') and not await p.seen('tBtn') and not await p.seen('mode') and not await p.seen('chk') and await p.text('go') == 'Start run'; await p.js('scrollTo(0, 0)'); await p.shot('sport-run')
    await p.p.click('#spRun'); await p.p.click('#spBike'); assert await p.p.input_value('#mode') == 'monitor' and await p.seen('tBtn') and not await p.seen('sBtn') and not await p.seen('chk'), 'a control mode came back by itself'
    for w, h in ((360, 640), (320, 560), (845, 390)): await p.p.set_viewport_size({'width': w, 'height': h}); assert await p.js('document.documentElement.scrollWidth - innerWidth') == 0 and await p.js("[...document.querySelectorAll('#sport button')].every(x => x.scrollWidth <= x.clientWidth)"), (w, h)
    await p.mode('full'); await p.p.click('#spRun'); await start_run(p, trainer=True); await run(p, 5); assert await p.js('__cmds.length') == 0, 'a run sent something'; return p

@test
async def options_fit_the_sport(b):
    """Options that do nothing in a run are not shown there"""
    bike = ('oFtp', 'oWatts', 'oPct', 'oAuto', 'oExtend', 'oBreak'); both = ('oSmooth', 'oSens', 'oUnit', 'oBeep', 'oBuzz', 'oVoice', 'oHold')
    async def shown(p, run):
        for i in bike: assert await p.seen(i) != run, (i, run)
        for i in both: assert await p.seen(i), (i, run)
        assert await p.text('optTitle') == ('Run options' if run else 'Ride options') and ('speed advice' if run else 'bike check') in await p.text('voiceText')
    p = await Page().open(b); await p.p.click('#optTitle'); await shown(p, False); assert 'whole ride' in await p.text('keepOpen'); await p.p.click('#spRun'); await shown(p, True); assert 'whole run' in await p.text('keepOpen') and 'ride' not in await p.text('keepOpen')
    await p.js("document.querySelector('#optTitle').scrollIntoView()"); 
    if SHOTS: await p.p.screenshot(path=f'{SHOTS}/run-options.png')
    await p.p.click('#spBike'); await shown(p, False); return p

@test
async def options_fit_what_is_continued(b):
    """A run continued while the setup page says Bike mode, and a ride continued while it says Treadmill mode"""
    async def options(p, run):   # a run has no button to open them, so there only the words and the switch can be checked
        if await p.seen('editBtn'): await p.p.click('#editBtn')
        await p.js("document.querySelector('#opts').open = true"); assert (await p.js("document.querySelector('#optTitle').textContent"), await p.js("document.body.classList.contains('running')")) == ('Run options' if run else 'Ride options', run)
        if not (run and await p.seen('ride')): assert await p.seen('oSmooth') and [await p.seen(i) for i in ('oFtp', 'oWatts', 'oPct', 'oAuto', 'oExtend', 'oBreak')] == [not run] * 6, (run, await p.text('opts'))
    async def back(p): await p.p.click('#pause'); await p.wait(); await p.end(); await p.p.click('#again'); await p.wait()
    p = await Page().open(b); await start_run(p, pod=False); await p.ride(70, strapOnly=True, hr=130); await reopen(p); await p.p.click('#hBtn'); await p.wait(); await p.p.click('#resumeBtn'); await p.wait(); await options(p, True)
    await back(p); assert await p.text('go') == 'Start ride'; await options(p, False); await p.c.close()
    p = await Page().open(b); await p.start(STEADY, mode='monitor', trainer=False); await p.ride(70, strapOnly=True, hr=130); await reopen(p); await p.p.click('#hBtn'); await p.p.click('#spRun'); await p.wait(); await p.p.click('#resumeBtn'); await p.wait(); await options(p, False)
    await back(p); assert await p.text('go') == 'Start run'; await options(p, True); return p
@test
async def a_run_never_talks_about_a_bike(b):
    """Every screen of a run: only words that fit running, also when an interrupted run is continued and when it is about to be erased"""
    import re
    async def clean(p, where, ok=()):
        t = await p.js("(() => { const r = [...document.querySelectorAll('section')].find(x => !x.hidden); return r.innerText + ' ' + [...r.querySelectorAll('[aria-label]')].filter(x => x.offsetParent).map(x => x.getAttribute('aria-label')).join(' '); })()")
        for x in ('DFA Ride', 'Bike or treadmill', 'Bike mode') + ok: t = t.replace(x, '')
        bad = re.findall(r'(?i)[^.\n]*\b(?:ride|rides|riding|ridden|rider|bike|trainer|pedal\w*|erg|ftp|crank)\b[^.\n]*', t); assert not bad, (where, bad)
    p = await Page().open(b); await p.p.click('#spRun'); await p.p.click('#optTitle'); await p.p.click('#icu summary'); await clean(p, 'setup')
    await start_run(p); await clean(p, 'start'); await run(p, 200); await clean(p, 'running'); await p.p.click('#pause'); await p.wait(); await clean(p, 'paused'); await p.p.click('#pause'); await clean(p, 'resumed'); await run(p, 5)
    await p.js('history.back()'); await p.wait(); assert 'during a run' in await p.text('card'); await clean(p, 'phone back')
    await reopen(p); assert await p.text('resumeBtn') == 'Continue the last run' and 'Last run' in await p.text('keptText'); await p.connect(False); await p.p.click('#resumeBtn'); await p.wait(); await run(p, 5, w=0); await clean(p, 'continued'); await p.p.click('#stop'); await clean(p, 'end?'); await p.p.click('#yes'); await p.wait(2000)
    assert await p.text('again') == 'New run' and 'This run stays' in await p.text('keptNote'); await clean(p, 'finished'); await p.shot('run-finished'); await p.p.click('#again'); await p.wait()
    await p.p.click('#spRun'); await p.p.click('#go'); await p.wait(); assert await p.text('eraseText') and 'Starting a new run erases your last run' in await p.text('eraseText'); await clean(p, 'erase?'); await p.p.click('#eraseNo')
    await p.p.click('#spBike'); await p.p.click('#go'); await p.wait(); assert 'Starting a new ride erases your last run' in await p.text('eraseText'); return p

# ---- never lose a ride by accident ----
async def reopen(p): await p.p.goto('https://app.test/')
async def kept(p): return await p.js("(() => { const k = JSON.parse(localStorage.getItem('dfaride.ride8') || 'null'); let n = 0; if (k) for (let i = 0; i < k.chunk; i++) n += JSON.parse(localStorage.getItem('dfaride.rows.' + i) || '[]').length; return n; })()")
@test
async def leaving_saves_the_last_seconds(b):
    p = await Page().open(b); await p.start(mode='monitor', trainer=False); await p.ride(67, strapOnly=True); n = secs(await p.text('nE')); assert n % 10, n; await reopen(p); assert await kept(p) >= n, (await kept(p), n)
    await p.connect(False); await p.p.click('#resumeBtn'); await p.wait(); assert await paused(p); await p.p.click('#pause'); await p.wait(); await p.ride(20, strapOnly=True); await p.end(); r = await p.rows(); t = [int(x['second']) for x in r]; assert t == list(range(len(t))) and len(t) >= n + 19, (t[:3], t[-3:], len(t)); return p
@test
async def finished_ride_survives_closing(b):
    p = await Page().open(b); await p.start(STEADY); await p.ride(93); n = secs(await p.text('nE')); await p.end(); m = await kept(p); assert m >= n > 85, (m, n); n = m; assert 'stays on this phone' in await p.text('keptNote'); await p.shot('end'); await reopen(p)
    assert await kept(p) == n; assert await p.seen('keptCsv') and not await p.seen('resumeBtn'), 'a finished ride can be continued'; await p.shot('kept')
    async with p.p.expect_download() as d: await p.p.click('#keptCsv')
    r = list(csv.DictReader(open(await (await d.value).path()))); assert len(r) == n and r[50]['heart_rate'], len(r); return p
@test
async def start_asks_before_erasing(b):
    p = await Page().open(b); await p.start(STEADY); await p.ride(80); await p.end(); n = await kept(p); await p.p.click('#again'); assert await p.seen('keptCsv')
    await p.p.click('#go'); await p.wait(); assert await p.seen('erase') and not await p.seen('ride') and await kept(p) == n; await p.shot('erase'); await p.p.click('#eraseNo'); assert not await p.seen('erase') and await kept(p) == n
    await p.p.click('#go')
    async with p.p.expect_download() as d: await p.p.click('#eraseSave')
    assert len(open(await (await d.value).path()).read().splitlines()) == n + 1; await p.wait(); assert not await p.seen('ride') and await kept(p) == n and 'in your downloads' in await p.text('eraseText'), 'erased on the word of a download'; await p.shot('erase2')
    await p.p.click('#eraseGo'); await p.wait(); assert await p.seen('ride'); await p.ride(20); await p.end(); await p.rows(); await p.p.click('#again'); await p.p.click('#go'); await p.wait(); assert await p.seen('erase') and not await p.seen('ride'), 'a short ride was erased without asking'; await p.p.click('#eraseGo'); await p.wait(); assert await p.seen('ride'); return p
@test
async def demo_and_one_tap_never_erase(b):
    p = await Page().open(b); await p.start(STEADY); await p.ride(80); await p.end(); n = await kept(p); await p.p.click('#again'); await p.p.click('#demo'); await p.wait(15000); assert await p.seen('ride'); await p.end(); assert await kept(p) == n, 'the demo touched the kept ride'; await p.p.click('#again')
    await p.p.click('#discardBtn'); assert await kept(p) == n; await p.wait(5000); await p.p.click('#discardBtn'); assert await kept(p) == n; await p.p.click('#discardBtn'); assert await kept(p) == 0 and not await p.seen('resume'); return p
FULL = """k => { const set = Storage.prototype.setItem; window.__full = k; Storage.prototype.setItem = function (n, v) { if (window.__full && n.startsWith('dfaride.' + window.__full)) throw new DOMException('full', 'QuotaExceededError'); return set.call(this, n, v); }; }"""
SAVED = "(() => { const k = JSON.parse(localStorage.getItem('dfaride.ride8')); return k.el; })()"
@test
async def full_storage_is_never_hidden(b):
    """Found by the reviewer: when the rows could not be written, the saved ride still claimed the full time"""
    for part in ('rows', 'ride8'):
        p = await Page().open(b); await p.start(STEADY); await p.ride(62); assert not await p.seen('disk'); await p.js(FULL, part); n = await p.asked(); await p.ride(35); el, rows = await p.js(SAVED), await kept(p); assert abs(el - rows) <= 1 and 58 <= el <= 62, f'{part}: says {el} s but holds {rows} rows'
        assert 'Not saving' in await p.text('disk') and not await paused(p) and await p.text('warn') == '', await p.text('disk'); assert await p.asked() != 'flat'; await p.shot('disk')
        await p.js("() => { window.__full = '' }"); await p.ride(12); assert not await p.seen('disk') and await kept(p) >= 100, 'did not catch up'; await p.js(FULL, part); await p.ride(23); await reopen(p); el, rows = await p.js(SAVED), await kept(p); await p.connect(); await p.p.click('#resumeBtn'); await p.wait(); await p.p.click('#pause'); await p.wait(); await p.ride(20); await p.end()
        r = await p.rows(); t = [int(x['second']) for x in r]; assert t == list(range(len(t))) and len(t) >= rows + 19, (part, len(t), rows, t[:2], t[-2:]); await p.c.close()
    p = await Page().open(b); await p.start(STEADY); await p.ride(60); await p.js(FULL, 'rows'); await p.ride(20); await p.end(); assert 'could not keep' in await p.text('keptNote'), await p.text('keptNote'); return p
@test
async def new_ride_never_drops_an_unsaved_end(b):
    """Found by the reviewer: storage fails for the last part, End ride, New ride: the rows were still in memory and were thrown away"""
    for part, good in (('rows', 60), ('ride8', 60), ('rows', 0)):
        who = f'{part} after {good} s'; p = await Page().open(b); await p.start(STEADY)
        if not good: await p.js(FULL, part)
        await p.ride(good or 5)
        if good: await p.js(FULL, part)
        await p.ride(23); await p.end(); n = len(await p.rows()); assert n >= good + 23 - 1 or not good and n >= 27, (who, n)
        await p.p.click('#again'); await p.wait(); assert await p.seen('done') and not await p.seen('setup'), f'{who}: thrown away on one tap'; assert 'in your downloads' in await p.text('keptNote'), await p.text('keptNote'); assert len(await p.rows()) == n, 'the full ride can no longer be saved'; await p.shot('unsaved-end')
        await p.js("() => { window.__full = '' }"); await p.p.click('#again'); await p.wait(); assert await p.seen('setup') and await kept(p) == n and 'was not finished' not in await p.text('keptText'), f'{who}: not saved once there was room: {await kept(p)}, {await p.text("keptText")}'; await p.c.close()
    p = await Page().open(b); await p.start(STEADY); await p.ride(60); await p.js(FULL, 'rows'); await p.ride(23); await p.end(); await p.p.click('#again'); await p.wait(); assert await p.seen('done') and 'has not been saved' in await p.text('keptNote') and 'Delete' in await p.text('again'), await p.text('keptNote')
    await p.p.click('#again'); await p.wait(); assert await p.seen('setup') and not await p.seen('resume'), 'a part of the ride passes for the whole'; await p.p.click('#go'); await p.wait(); assert await p.seen('ride'); await p.ride(5); await p.end(); assert await p.text('again') == 'New ride'; return p
@test
async def damaged_save_says_so(b):
    p = await Page().open(b); await p.start(STEADY); await p.ride(85); await reopen(p); await p.js("localStorage.setItem('dfaride.rows.3', '[[1,')"); await reopen(p); assert 'could be read' in await p.text('keptText') and not await p.seen('resumeBtn'), await p.text('keptText')
    async with p.p.expect_download() as d: await p.p.click('#keptCsv')
    assert 25 <= len(open(await (await d.value).path()).read().splitlines()) <= 32; return p
@test
async def back_does_nothing_during_a_ride(b):
    p = await Page().open(b); await p.start(STEADY); await p.ride(30); n = secs(await p.text('nE'))
    for _ in range(2): await p.js('history.back()'); await p.p.wait_for_function("!document.querySelector('#card').hidden"); await p.shot('back'); await p.ride(5); assert await p.seen('ride') and not await paused(p); await p.js("document.querySelector('#card').click()")
    assert secs(await p.text('nE')) >= n + 9; return p

# ---- the file for Garmin ----
async def fit(p, button):
    """The file for Garmin: its name and the numbers in its session message (18)"""
    async with p.p.expect_download() as d: await p.p.click(button)
    d = await d.value; b = open(await d.path(), 'rb').read(); assert b[8:12] == b'.FIT' and int.from_bytes(b[4:8], 'little') == len(b) - 16, b[:14]; i, defs, last = 14, {}, None
    while i < len(b) - 2:
        h = b[i]; i += 1
        if h & 64:
            n, k = int.from_bytes(b[i + 2:i + 4], 'little'), b[i + 4]; f = [(b[i + 5 + 3 * j], b[i + 6 + 3 * j]) for j in range(k)]; i += 5 + 3 * k
            if h & 32: k = b[i]; f += [(-1, b[i + 2 + 3 * j]) for j in range(k)]; i += 1 + 3 * k
            defs[h & 15] = n, f
        else:
            m = {}; n, f = defs[h]
            for num, size in f: m[num] = int.from_bytes(b[i:i + size], 'little'); i += size
            if n == 18: last = m
    return d.suggested_filename, last
@test
async def run_can_be_saved_for_garmin(b):
    """At the end and from the setup page. It never passes for the saved copy: that is the CSV"""
    p = await Page().open(b); await start_run(p); await run(p, 60); await p.p.click('#pause'); await p.wait(); await run(p, 20); await p.p.click('#pause'); await p.wait(); await run(p, 40); await p.end(); await p.shot('done-run')
    name, s = await fit(p, '#fit'); assert name.startswith('dfa-run-20') and name.endswith('.fit'), name; assert s[5] == 1 and s[6] == 1 and s[20] == 213, s; assert 96 <= s[8] / 1000 <= 106 and s[7] - s[8] >= 14000, (s[7], s[8]); assert abs(s[9] / 100 - s[8] / 1000 * 5.4 / 2.236936) < 5, s[9]
    assert 'connect.garmin.com' in await p.text('fitNote') and 'watch recorded the same run' in await p.text('fitNote'); await p.shot('done-run-saved'); await p.p.click('#again'); await p.shot('kept-run'); assert (await fit(p, '#keptFit'))[1] == s
    await p.p.click('#go'); assert 'CSV has not been saved yet' in await p.text('eraseText'), await p.text('eraseText'); return p
@test
async def garmin_note_tells_what_the_distance_lacks(b):
    p = await Page().open(b); await start_run(p, pod=False); await run(p, 40, w=0); await p.p.click('#stop'); await p.p.click('#yes'); await p.wait(7000); _, s = await fit(p, '#fit'); assert 9 not in s and 'There is no distance' in await p.text('fitNote'), await p.text('fitNote'); await p.c.close()
    p = await Page().open(b); await start_run(p); await run(p, 3, w=0); await run(p, 40); await p.p.click('#stop'); await p.p.click('#yes'); await p.wait(7000); _, s = await fit(p, '#fit'); t = await p.text('fitNote'); assert 124 not in s and 'The distance is not complete' in t and 'short lap' in t, (s, t); await p.c.close()
    p = await Page().open(b); await start_run(p); await run(p, 30); await run(p, 40, w=0); await p.end(); _, s = await fit(p, '#fit'); t = await p.text('fitNote'); assert 9 in s and 124 not in s and 'The distance is not complete' in t, (s, t); await p.shot('fit-incomplete'); return p
@test
async def ride_can_be_saved_for_garmin(b):
    p = await Page().open(b); await p.start(STEADY); await p.ride(60); await p.end(); name, s = await fit(p, '#fit'); assert name.startswith('dfa-ride-20') and s[5] == 2 and s[6] == 6 and 9 not in s and s[16] > 60 and s[20] > 30, (name, s); assert 'asleep' not in await p.text('fitNote')
    p2 = await Page().open(b); await p2.start(STEADY, mode='monitor', trainer=False); await p2.ride(40, strapOnly=True); await p2.p.clock.fast_forward(120000); await p2.ride(40, strapOnly=True); n = secs(await p2.text('nE')); await p2.end(); _, s = await fit(p2, '#fit'); assert abs(s[8] / 1000 - n) <= 2 and s[7] - s[8] > 100000, (n, s[7], s[8]); assert 'That time is not counted' in await p2.text('fitNote'), await p2.text('fitNote'); await p2.c.close()
    await p.p.click('#again'); await p.p.click('#demo'); await p.wait(9000); await p.end(); assert await p.seen('csv') and not await p.seen('fit'), 'a pretend ride can be sent to Garmin'; return p

# ---- treadmill run ----
async def start_run(p, pod=True, trainer=False, at1=165, **f):
    await p.js("n => { window.__r = new Rider(n); window.__said = []; Object.defineProperty(window, 'speechSynthesis', { value: { cancel() {}, speak: u => __said.push(u.text) } }); }", at1)
    await p.mode('run'); assert await p.seen('sBtn') and not await p.seen('tBtn') and not await p.seen('start') and await p.text('go') == 'Start run'
    if f.get('runHr', 150) is not None: f.setdefault('runCeil', max(f.get('runHr', 150), min(154, f.get('runHard', 175))))
    for k, v in {'runMin': 45, 'runHr': 150, **f}.items():
        if v is not None: await p.p.fill('#' + k, str(v))
    if trainer: await p.js("document.querySelector('#tBtn').click()")
    if pod: await p.p.click('#sBtn')
    await p.p.click('#hBtn'); await p.wait(); await p.p.click('#go'); await p.wait(); assert await p.seen('ride'), await p.text('msg')
async def run(p, secs, w=213, mph=5.4, cad=84):
    for _ in range(secs):
        if w: await p.js('([w, m, c]) => __pod(w, m, c)', [w, mph, cad])
        await p.ride(1, strapOnly=True)
WATTS = lambda secs, a, z, **k: {'duration': secs, '_power': {'start': a, 'end': z}, **k}
async def watt_run(b, w=None, at1=400, goal=(230, 250), pod=True, **f):
    """A run with one endurance step in watts, heart rate and DFA fine. w: Stryd's watts, for almost ten minutes, until just before the first advice can come"""
    p = await Page().open(b); await pick_run(p, [WATTS(2400, *goal)]); await p.p.click('#rides button'); await start_run(p, pod=pod, at1=at1, runMin=None, **{'floor': .5, **f})
    if w: await run_at(p, 590, w)
    return p
async def run_at(p, secs, w, **o):
    for _ in range(secs): await p.js('([w, o]) => { __sec({ strapOnly: true, hr: 130, ...o }); if (w) __pod(w, 5.4, 84); }', [w, o]); await p.wait(1000)
async def told(p, n, w, **o):
    """Runs on until it says to change the speed"""
    for i in range(n):
        await run_at(p, 1, w, **o)
        t = await p.text('tell') if await p.seen('tell') else ''
        if 'Speed up' in t or 'Slow down' in t: return i + 1
@test
async def run_uses_stryd_and_never_commands(b):
    """Also with a trainer connected by mistake that sends its own power"""
    p = await Page().open(b); await start_run(p, trainer=True)
    for _ in range(5): await p.js('__pod(213, 5.4, 84)'); await p.ride(1, power=99)
    await run(p, 60); assert not any([await p.seen(i) for i in ('tS', 'tC', 'tH', 'tP')]) and await p.seen('nL') and await p.seen('nE') and 'Stryd watts' in await p.p.text_content('#chart') and 'Heart rate' in await p.p.text_content('#chart') and 'mph' not in await p.p.inner_text('.nums') and 'peed' not in await p.p.text_content('#chart'), 'speed or cadence is on the run screen'; await run(p, 160); assert await p.js('__R().dfa?.alpha ?? 0'), 'no DFA'
    await p.p.click('#pause'); await p.wait(); n = await p.text('nE'); await run(p, 5); assert await paused(p) and n == await p.text('nE'); await p.p.click('#pause'); await p.wait(); await run(p, 5); assert not await paused(p)
    assert await p.js('__cmds.length') == 0, 'the trainer got commands during a run'; await p.end(); assert '5.4 mph on average' in await p.text('sum') and 'Run finished' in await p.text('doneTitle')
    r = await p.rows(); x = r[50]; assert x['power_w'] == '213' and x['cadence'] == '168' and x['pod_cadence_raw'] == '84' and abs(float(x['pod_speed_mph']) - 5.4) < .02 and x['written_w'] == '', x; assert r[3]['power_w'] == '213', 'took the power of the trainer'
    await p.p.click('#again'); await p.mode('full'); assert await p.seen('start') and not await p.seen('sBtn') and await p.text('go') == 'Start ride'; await p.start(STEADY); await p.ride(20); assert await p.seen('tS') and await p.seen('tC') and 'Cadence' in await p.p.inner_text('#tC') and 'Your W' in await p.p.inner_text('#tP') and 'Target W' in await p.text('tLab') and await p.seen('skip') and await p.asked() != 'flat', 'the bike screen is not back after a run'; return p
@test
async def run_low_power_says_speed_up(b):
    p = await watt_run(b, 205); assert not await p.seen('tell') and not any('Speed' in x for x in await p.js('__said')), 'advice in the first ten minutes'
    n = await told(p, 60, 205); assert n, await p.text('why'); await p.wait(1200); t = (await p.text('tell')).replace('\n', ' '); assert 'Speed up 0.2 mph' in t and 'Power averaged 205 W' in t and '230–250 W' in t, t; assert (await p.js('__said'))[-1] == 'Speed up by 0.2'; await p.shot('tell-power-low')
    await run_at(p, 40, 240); log = await p.text('log'); assert not await p.seen('tell') and ('power is no longer low' in log or 'DFA is not clearly' in log), log; assert await p.js('__cmds.length') == 0; await p.end(); r = await p.rows(); assert [x['speed_advice_mph'] for x in r if x['speed_advice_mph']] == ['0.2']; return p
@test
async def run_high_dfa_alone_never_says_speed_up(b):
    """A simple run without planned watts, a workout without Stryd, power on target, and a runner who walks"""
    p = await Page().open(b); await start_run(p, at1=400, floor=.5); await run_at(p, 700, 205); assert not await p.seen('tell') and await p.js('__said.length') == 0 and 'No planned watts' in await p.text('why'), await p.text('why'); await p.c.close()
    for what, w, pod in (('No power readings', 0, False), ('Power 240 W, target 230–250 W', 240, True), ('Power 95 W', 95, True)):
        p = await watt_run(b, pod=pod, floor=.5); await run_at(p, 700, w); assert what in await p.text('why') and 'Speed up' not in await p.text('log'), (what, await p.text('why')); await p.c.close()
    return p
@test
async def run_high_power_says_slow_down(b):
    p = await watt_run(b, goal=(230, 250)); await run_at(p, 175, 240); assert await told(p, 5, 240) is None; n = await told(p, 260, 275); t = (await p.text('tell')).replace('\n', ' '); assert n and n >= 100 and 'Slow down 0.2 mph' in t and 'your target is 230–250 W' in t, (n, t); await p.shot('tell-power-high')
    await run_at(p, 32, 240); assert not await p.seen('tell') and 'Slow down taken back' in await p.text('log'), await p.text('log'); await run_at(p, 100, 275); assert not await p.seen('tell'), 'twice within ten minutes'; assert await p.js('__cmds.length') == 0; return p
@test
async def endurance_power_over_target_warns(b):
    """Watch only: says so, and takes it back. In control: the way back is the target, so there is no question that lowers it"""
    p = await guide(b, 'monitor'); await p.p.click('#skip'); await p.ride(320, power=146, hr=125); assert not await p.seen('tell'); assert await p.until(180, lambda: p.seen('tell'), 5, power=165, hr=125), await p.text('why')
    assert 'to about 146 W' in (await p.text('tell')).replace('\n', ' ') and 'Power averaged' in await p.text('tell'), await p.text('tell'); await p.shot('endurance-power-high'); await p.ride(35, power=146, hr=125); assert not await p.seen('tell') and 'reason is gone' in await p.text('log'), await p.text('log'); assert await p.js('__cmds.length') == 0; await p.c.close()
    p = await guide(b, 'monitor'); await p.p.click('#skip'); await p.ride(320, power=146, hr=125); await p.ride(105, power=165, hr=125); await p.p.clock.set_system_time(await p.js('new Date(Date.now() + 40000).toISOString()')); await p.wait(1000)
    await p.ride(150, power=165, hr=125); assert not await p.seen('tell') and 'Ease off' not in await p.text('log'), 'power from before a sleep counted: ' + await p.text('log'); assert await p.until(60, lambda: p.seen('tell'), 5, power=165, hr=125), await p.text('why'); await p.c.close()
    p = await guide(b, 'full'); await p.p.click('#skip'); await p.ride(320, hr=125); w = await p.asked(); assert await p.until(260, lambda: p.seen('tell'), 5, hr=125, extra=12), await p.text('why'); assert not await p.seen('ask') and 'Ease off' in await p.text('tell') and await p.asked() == w, (await p.text('tell'), w, await p.asked()); return p
@test
async def run_never_says_speed_up_on_a_bad_heart_rate(b):
    """Heart rate jumps over the limit in the second of the decision, is lost while the voice is about to speak, or is lost or too high while the advice is on the screen"""
    async def ready(): return await watt_run(b, 205)
    p = await ready(); await run_at(p, 12, 205, hr=160); assert not any('Speed up' in x for x in await p.js('__said')) and 'Speed up' not in await p.text('log'), 'speed up at 160 with a limit of 150'; assert 'over your ceiling' in await p.text('log'), await p.text('log'); await p.c.close()   # after ten seconds over the ceiling it says slow down
    for what in ('voice', 'screen', 'limit', 'margin', 'dfa', 'power'):
        p = await ready(); assert await told(p, 60, 205), await p.text('why'); said = await p.js('__said.length')
        if what == 'voice': await p.js("window.__nohr = true; __skinOff()"); await p.wait(1500); assert await p.js('__said.length') == said, 'spoken after the strap lost the skin'; await run_at(p, 1, 205)
        if what == 'screen': await p.wait(1500); await p.js('window.__nohr = true'); await run_at(p, 6, 205)
        if what == 'limit': await p.wait(1500); await run_at(p, 2, 205, hr=152)
        if what == 'margin': await run_at(p, 1, 205, hr=147); await p.wait(1500); assert not any('Speed up' in x for x in await p.js('__said')), 'spoken although heart rate came close to the limit'
        if what == 'power': await p.wait(1500); await run_at(p, 6, 0)
        if what == 'dfa':   # without its worst stretch DFA is under the floor
            await p.js("() => { const f = dfaAlpha1; dfaAlpha1 = b => ({ ...f(b), without: .45 }); }"); await run_at(p, 3, 205); assert 'DFA is not clearly' in await p.text('log'), await p.text('log')
        assert not await p.seen('tell'), what; assert 'taken back' in await p.text('log'), await p.text('log'); assert await p.js('__cmds.length') == 0
        if what != 'power': await p.c.close()
    return p
@test
async def run_says_slow_down(b):
    p = await Page().open(b); await start_run(p, at1=60, runHr=200, runHard=210); n = await p.until(400, lambda: p.seen('tell'), 1, strapOnly=True); t = (await p.text('tell')).replace('\n', ' '); assert n and ('Slow down 0.3 mph DFA' in t and 'under your floor' in t), (n, await p.text('tell')); await run(p, 1); await p.shot('tell-full')
    await p.p.click('#tell'); assert not await p.seen('tell'); await p.c.close()
    p = await Page().open(b); await start_run(p, runHr=105); n = await p.until(300, lambda: p.seen('tell'), 1, strapOnly=True); assert n and 'over your limit of 105' in await p.text('tell'), await p.text('tell'); await p.p.click('#pause'); assert not await p.seen('tell'), 'advice stays up during a pause'; return p
@test
async def run_goes_on_and_survives_closing(b):
    p = await Page().open(b); await p.option('oExtend', False); await start_run(p, pod=False, runMin=5); await run(p, 290, w=0); assert not await p.seen('tP') and not await p.seen('tC'); await run(p, 20, w=0); assert await p.seen('ride') and (await p.text('nL')).startswith('+'), 'the run ended by itself'
    await reopen(p); assert await p.text('resumeBtn') == 'Continue the last run'; await p.p.click('#hBtn'); await p.wait(); await p.p.click('#resumeBtn'); await p.wait(); assert not await p.seen('skip'); await p.p.click('#pause'); await p.wait(); await run(p, 5, w=0); assert not await paused(p) and 'Next check' in await p.text('why'), await p.text('why'); return p
@test
async def stryd_lost_never_stops_the_run(b):
    p = await Page().open(b); await start_run(p); await run(p, 30); await p.js("(() => { __dev.s.gatt.connect = async () => { throw Error('away'); }; __dev.s.gatt.disconnect(); })()"); n = secs(await p.text('nE')); await run(p, 15, w=0)
    assert 'Stryd lost' in await p.text('warn') and not await paused(p) and secs(await p.text('nE')) >= n + 14; await p.end(); assert (await p.rows())[-1]['power_w'] == ''; return p
PACE = lambda secs, a, b, **k: {'duration': secs, '_pace': {'start': a, 'end': b}, **k}
RUN = [PACE(120, 0, 2.4, warmup=True), {'reps': 2, 'steps': [PACE(60, 3.3, 3.5, text='Threshold'), PACE(40, 2.2, 2.5, intensity='recovery')]}, PACE(3000, 2.5, 2.9)]
async def pick_run(p, steps=RUN):
    p.runs = [('Intervals', steps)]; p.rides = [('Bike day', STEADY)]; await p.mode('run'); await p.p.click('#icu summary'); await p.p.fill('#key', 'pretend'); await p.p.click('#load'); await p.p.wait_for_function("!document.querySelector('#load').disabled")
@test
async def run_workout_from_intervals(b):
    p = await Page().open(b); await pick_run(p); t = await p.text('rides'); assert 'Intervals' in t and 'Bike day' not in t and 'up to 7.8 mph' in t and '50 min of endurance' in t, t; await p.p.click('#rides button'); assert '5.6–6.5 mph' in await p.text('pSteps') and not await p.seen('runMin'), await p.text('pSteps'); await p.shot('run-plan')
    await start_run(p, runMin=None); await run(p, 3); t = (await p.text('tell')).replace('\n', ' '); assert '5.4 mph for 2:00' in t and 'Warm-up, step 1 of 6' in t, t; await p.wait(1500); assert 'Set the belt to 5.4' in (await p.js('__said'))[0], await p.js('__said')
    assert 'Next' in await p.text('nextUp') and '7.6 mph' in await p.text('nextUp'), await p.text('nextUp'); assert '1 of 6' in await p.text('stepName') and await p.seen('skip') and not await p.seen('mErg') and await p.seen('editBtn')
    await run(p, 122); t = (await p.text('tell')).replace('\n', ' '); assert '7.6 mph for 1:00' in t and 'Threshold' in t, t; await p.shot('tell-step'); assert 'Following the plan: 7.4–7.8 mph' in await p.text('why'), await p.text('why')
    assert 'Planned speed' in await p.p.text_content('#chart') and await p.js("[...document.querySelectorAll('#chart path[fill=\"#2c5fa8\"]')].map(x => x.getAttribute('opacity')).sort().join()") == '0.72,1', 'planned speeds are not on the graph, before and after now'; await run(p, 205); assert '6 of 6' in await p.text('stepName') and 'warns you to slow down' in await p.text('tell'), await p.text('tell'); await run(p, 60); await p.shot('run-steps')
    for name, w, h in (('portrait', 390, 733), ('landscape', 845, 390)):
        await p.p.set_viewport_size({'width': w, 'height': h}); await p.wait(1000); await p.js('scrollTo(0, 0)'); m = await p.js("(() => { const r = s => document.querySelector(s).getBoundingClientRect(); return { over: document.documentElement.scrollWidth - innerWidth, chart: r('#chart').bottom, above: r('#above').bottom, dock: r('#dock').top }; })()"); assert m['over'] == 0 and max(m['chart'], m['above']) <= m['dock'] + 1, (name, m)
    assert await p.js('__cmds.length') == 0; await reopen(p); assert await p.text('resumeBtn') == 'Continue the last run'; await p.p.click('#hBtn'); await p.wait(); await p.p.click('#resumeBtn'); await p.wait(); assert '6 of 6' in await p.text('stepName'); return p
@test
async def run_in_watts_or_heart_rate_is_on_the_graph(b):
    """Steps without a speed were left blank. The band has to sit where the line of the same number is drawn"""
    W = lambda secs, a, z, **k: {'duration': secs, '_power': {'start': a, 'end': z}, **k}; H = lambda secs, a, z, **k: {'duration': secs, '_hr': {'start': a, 'end': z}, **k}
    bands = lambda which='': f"[...document.querySelectorAll('#chart .goal{which}')].map(g => [...g.children].map(r => ['x', 'y', 'width', 'height'].map(k => +r.getAttribute(k))))"; TODO, DONE = ':not(.done)', '.done'
    for name, steps, pod in (('watts', [W(120, 150, 210, warmup=True), W(1200, 230, 260), W(300, 150, 210, cooldown=True)], True), ('watts-no-pod', [W(120, 150, 210, warmup=True), W(1200, 230, 260), W(300, 150, 210, cooldown=True)], False), ('heart', [H(120, 110, 125, warmup=True), H(1200, 130, 140), H(300, 110, 125, cooldown=True)], True)):
        p = await Page().open(b); await pick_run(p, steps); await p.p.click('#rides button'); await start_run(p, pod=pod, runMin=None); await run(p, 5, w=200 if pod else 0); g = await p.js(bands(TODO))
        assert len(g) == 3, (name, 'steps to come on the graph', g); assert g[1][0][1] < g[0][0][1] and abs(g[2][0][1] - g[0][0][1]) < .2, (name, 'the harder step is not higher', g); assert g[1][0][2] > 3 * g[2][0][2] > 0, (name, 'width is not the length', g)
        await run(p, 300, w=240 if pod else 0); g = await p.js(bands(TODO)); done = await p.js(bands(DONE)); assert len(done) == 2 and len(g) == 2, (name, 'what was planned is gone from the part that was run', g); await p.shot('run-' + name)
        if name == 'watts':   # 240 W is inside 230 to 260 W, so the line has to be inside the band
            y = await p.js("(() => { const l = [...document.querySelectorAll('#chart path')].find(q => q.getAttribute('stroke') === '#ffd27a'); return +l.getAttribute('d').split(' ').pop(); })()"); t = done[1][0]; assert t[1] <= y <= t[1] + t[3], (y, t)
            for size, w, h in (('landscape', 845, 390), ('small', 360, 640), ('tall', 412, 830)):
                await p.js("addEventListener('resize', () => { window.__resized = innerHeight; })"); await p.p.set_viewport_size({'width': w, 'height': h}); await p.p.wait_for_function('h => window.__resized === h', arg=h, polling=50); await p.shot('run-watts-' + size); m = await p.js("(() => { const r = s => document.querySelector(s).getBoundingClientRect(); return { over: document.documentElement.scrollWidth - innerWidth, high: r('#chart').height, end: r('#chart').bottom, dock: r('#dock').top }; })()")
                assert m['over'] == 0 and (size == 'small' or m['end'] <= m['dock'] + 1) and (size != 'tall' or m['high'] >= 370), (size, m)
        assert await p.js('__cmds.length') == 0; await reopen(p); await p.p.click('#hBtn'); await p.wait(); await p.p.click('#resumeBtn'); await p.wait(); assert len(await p.js(bands())) >= 3, (name, 'gone after continuing the run')
        if name != 'heart': await p.c.close()
    return p
@test
async def run_says_when_heart_rate_is_gone(b):
    """There is no heart rate tile in a run, so a strap that is connected but reads nothing has to be told, also in a step that follows the plan"""
    p = await Page().open(b); await pick_run(p); await p.p.click('#rides button'); await start_run(p, runMin=None); await run(p, 20); assert 'heart rate' not in (await p.text('warn')).lower(), await p.text('warn')
    await p.js('window.__nohr = true'); await run(p, 14); assert 'No heart rate. Check the strap.' in await p.text('warn') and await p.seen('warn'), await p.text('warn'); await p.shot('run-no-hr'); await p.js('window.__nohr = false'); await run(p, 4); assert 'heart rate' not in (await p.text('warn')).lower(), 'stays up'
    await p.c.close(); p = await Page().open(b); await start_run(p, runHr=105); n = await p.until(300, lambda: p.seen('tell'), 1, strapOnly=True); assert n and 'over your limit of 105' in await p.text('tell'); assert await p.js('__cmds.length') == 0; return p
@test
async def options_during_a_run(b):
    """The button is there with and without a workout, offers only what a run has, and what is applied counts"""
    W = lambda secs, a, z, **k: {'duration': secs, '_power': {'start': a, 'end': z}, **k}
    async def fill(**f):
        for k, v in f.items(): await p.p.fill('#' + k, str(v))
        await p.p.click('#eApply')
    p = await Page().open(b); await pick_run(p, [W(120, 150, 210, warmup=True), W(1200, 230, 260), W(300, 150, 210, cooldown=True)]); await p.p.click('#rides button'); await start_run(p, runMin=None); await run(p, 30)
    await p.p.click('#editBtn'); t = await p.p.inner_text('#edit'); assert not any(w in t.lower() for w in ('ride', 'power now', 'dfa power', '(w)', 'erg', 'trainer', 'pedal')), t; assert 'Change this run' in t and 'Run options' in t, t
    assert await p.js("[...document.querySelectorAll('#eFields input')].map(x => x.id + '=' + x.value).join()") == 'e_floor=0.75,e_runHr=150,e_runCeil=154,e_runHard=175,e_drift=5'; await p.js("document.querySelector('#edit').scrollIntoView()"); 
    if SHOTS: await p.p.screenshot(path=f'{SHOTS}/run-options.png')
    await fill(e_runHr=180); assert 'at least the easy one' in await p.text('eErr'); await fill(e_runHr=150, e_floor=.8, eM0=.3); assert 'already run' in await p.text('eErr'), await p.text('eErr')
    await fill(eM0=1); assert not await p.seen('edit') and await p.js('__R().c.floor') == .8 and not await p.p.locator('#e_target').count(); await run(p, 40); assert '2 of 3' in await p.text('stepName'), await p.text('stepName'); assert 'Following' not in await p.text('why')
    await p.p.click('#editBtn'); await p.p.uncheck('#eD1'); await fill(); await run(p, 3); assert 'Following the plan: 230–260 W' in await p.text('why') and 'follows the plan' in await p.text('log'), await p.text('why'); await p.js("document.querySelector('#tell').hidden || document.querySelector('#tell').click()")
    await p.p.click('#editBtn'); await fill(e_runHr=95, e_runCeil=95); n = await p.until(120, lambda: p.seen('tell'), 1, strapOnly=True); assert n and 'over your limit of 95' in await p.text('tell'), await p.text('tell'); assert await p.js('__cmds.length') == 0
    await reopen(p); await p.p.click('#hBtn'); await p.wait(); await p.p.click('#resumeBtn'); await p.wait(); await p.p.click('#editBtn'); assert [await p.p.input_value('#e_' + k) for k in ('runHr', 'floor')] == ['95', '0.8'], 'forgotten after closing the app'; await p.c.close()
    p = await Page().open(b); await start_run(p); await run(p, 5)
    for name, w, h in (('landscape', 845, 390), ('portrait', 390, 733)): await p.p.set_viewport_size({'width': w, 'height': h}); await p.wait(1000); await p.shot('run-gear-' + name); await p.p.click('#editBtn'); assert await p.seen('edit'), name; await p.p.click('#eCancel'); await p.js('scrollTo(0, 0)')
    await p.p.click('#editBtn'); await fill(eM0=20); await run(p, 1); assert secs(await p.text('nL')) < 1200, await p.text('nL'); assert await p.js('__cmds.length') == 0; return p
@test
async def plan_instead_of_dfa_takes_back_dfa_advice(b):
    """Review of #11: DFA advice stayed on the screen, and could still be spoken, after the runner chose the plan for this step. A warning about heart rate and a planned step stay"""
    async def apply(p, **f):
        await p.js("([f, off]) => { document.querySelector('#editBtn').click(); for (const k in f) document.querySelector('#' + k).value = f[k]; if (off) document.querySelector('#eD0').checked = false; document.querySelector('#eApply').click(); }", [f, not f]); assert not await p.seen('edit'), await p.text('eErr')
    for what, at1, spoken, f in (('▲ Speed up', 200, False, {}), ('▲ Speed up', 200, True, {}), ('▼ Slow down', 60, False, {}), ('▲ Speed up', 200, False, {'e_floor': .6})):
        if 'up' in what: p = await watt_run(b, 205, runHr=200, runHard=210); n = await told(p, 60, 205)
        else: p = await Page().open(b); await start_run(p, pod=False, at1=at1, runHr=200, runHard=210); n = await p.until(720, lambda: p.seen('tell'), 1, strapOnly=True)
        assert n and what in await p.text('tell') and ('Power averaged' if 'up' in what else 'DFA') in await p.text('tell'), (what, await p.text('tell'))
        if spoken: await p.wait(1500)
        said = await p.js('__said.length'); await apply(p, **f); assert not await p.seen('tell'), (what, f, 'old advice is still on the screen'); await p.wait(1500); assert await p.js('__said.length') == said, (what, f, 'old advice was spoken after it was taken back'); await p.c.close()
    p = await Page().open(b); await start_run(p, pod=False, runHr=105); assert await p.until(300, lambda: p.seen('tell'), 1, strapOnly=True); await apply(p); assert await p.seen('tell') and 'over your limit of 105' in await p.text('tell'), 'the heart rate warning went with it'; await p.c.close()
    p = await Page().open(b); await pick_run(p, [PACE(1200, 2.5, 2.9), PACE(300, 2.2, 2.5)]); await p.p.click('#rides button'); await start_run(p, runMin=None); await run(p, 2); assert await p.seen('tell'); await apply(p); assert await p.seen('tell') and 'step 1 of 2' in await p.text('tell'), 'the planned step went with it'; return p
@test
async def options_during_a_ride_still_apply(b):
    p = await Page().open(b); await p.start(STEADY); await p.ride(20); await p.p.click('#editBtn'); t = await p.p.inner_text('#edit'); assert 'Change this ride' in t and 'Ride options' in t and 'this run' not in t, t; assert await p.js("document.querySelectorAll('#eFields input').length") == 8
    await p.p.fill('#e_hrcap', '135'); await p.p.fill('#e_max', '150'); await p.p.click('#eApply'); assert not await p.seen('edit') and 'Easy heart rate limit 135' in await p.text('log') and 'Highest DFA power 150' in await p.text('log'), await p.text('log'); return p
@test
async def planned_speed_waits_for_heart_rate(b):
    """A faster planned step begins while heart rate is over its limit, gets there right after, or is missing. After a "slow down", the recovery comes as a ceiling, because the runner may be slower already"""
    faster = lambda said: [x for x in said if 'belt to 7.6' in x]
    for what in ('over', 'later', 'missing'):
        p = await Page().open(b); await pick_run(p); await p.p.click('#rides button'); await start_run(p, runMin=None, runHard=160); await p.ride(110, strapOnly=True, hr=130)
        async def go(n, hr): await p.ride(n, strapOnly=True, hr=hr)
        if what == 'missing': await p.js('window.__nohr = true')
        for _ in range(25):   # into step 2
            if '2 of 6' in await p.text('stepName'): break
            await go(1, 130 if what == 'later' else 170)
        t = await p.text('tell')
        if what == 'later':
            assert '7.6 mph' in t, t; await go(2, 130); assert faster(await p.js('__said')); await go(2, 170); assert not await p.seen('tell') and 'taken back' in await p.text('log'), await p.text('tell')
        else:
            await p.wait(1500); assert '7.6 mph' not in t.split('\n')[0] and 'Hold your speed' in t and not faster(await p.js('__said')), (what, t, await p.js('__said')); await p.shot(f'tell-hold-{what}')
            await p.js('window.__nohr = false'); await go(3, 130); await p.wait(1500); assert '7.6 mph' in await p.text('tell') and len(faster(await p.js('__said'))) == 1, (what, await p.text('tell'), await p.js('__said'))
            for _ in range(70):
                if '3 of 6' in await p.text('stepName'): break
                await go(1, 170)
            await p.wait(1500); assert (await p.text('tell')).startswith('No faster than\n5.3 mph') and any('no faster than 5.3' in x for x in await p.js('__said')), (await p.text('tell'), await p.js('__said'))
        assert await p.js('__cmds.length') == 0
        if what != 'missing': await p.c.close()
    return p
@test
async def a_taken_back_step_allows_nothing_faster(b):
    """4 mph, then 8 mph that is taken back, then 6 mph while heart rate is still too high: the runner may still be at 4"""
    p = await Page().open(b); await pick_run(p, [PACE(30, 1.75, 1.83), PACE(40, 3.53, 3.62), PACE(60, 2.64, 2.72), PACE(60, 1.32, 1.36), PACE(600, 2.64, 2.72)]); await p.p.click('#rides button'); await start_run(p, runMin=None, runHr=150, runHard=160)
    async def into(n, hr):
        for _ in range(70):
            if f'{n} of 5' in await p.text('stepName'): return
            await p.ride(1, strapOnly=True, hr=hr)
    await into(2, 130); assert '8.0 mph' in await p.text('tell'), await p.text('tell'); await p.ride(3, strapOnly=True, hr=170); assert 'taken back' in await p.text('log')
    await into(3, 170); await p.wait(1500); t, said = await p.text('tell'), await p.js('__said'); assert t.startswith('No faster than') and '6.0 mph' in t and not any('belt to 6.0' in x for x in said) and any('no faster than 6.0' in x for x in said), (t, said); await p.shot('tell-no-faster')
    await into(4, 170); await p.wait(1500); assert any('belt to 3.0' in x for x in await p.js('__said')), 'slower than every speed told is told at any heart rate'
    await into(5, 170); assert (await p.text('tell')).startswith('Hold your speed'), await p.text('tell'); await p.ride(3, strapOnly=True, hr=130); assert '6.0 mph' in await p.text('tell') and 'Hold' not in await p.text('tell'), await p.text('tell'); assert await p.js('__cmds.length') == 0; return p
@test
async def a_skipped_step_allows_nothing_faster(b):
    """8 mph is still on the screen when the runner skips to 6 mph, and heart rate has just reached the limit"""
    p = await Page().open(b); await p.option('oHold', False); await pick_run(p, [PACE(30, 1.75, 1.83), PACE(40, 3.53, 3.62), PACE(600, 2.64, 2.72)]); await p.p.click('#rides button'); await start_run(p, runMin=None, runHr=150, runHard=160); await p.ride(4, strapOnly=True, hr=130)
    await p.p.click('#skip'); assert '8.0 mph' in await p.text('tell'); await p.js('__sec({ strapOnly: true, hr: 170 })'); await p.p.click('#skip'); await p.wait(1500); t, said = await p.text('tell'), await p.js('__said')
    assert t.startswith('No faster than') and '6.0 mph' in t and not any('belt to 6.0' in x for x in said), (t, said); return p
@test
async def one_step_run_says_its_speed(b):
    p = await Page().open(b); await pick_run(p, [PACE(300, 3.3, 3.5, text='Steady')]); await p.p.click('#rides button'); await start_run(p, runMin=None); await p.wait(1200); await p.ride(3, strapOnly=True, hr=120); await p.wait(1500)
    assert 'not announced yet' not in await p.text('log'), 'the first step waits for the first heartbeat'
    assert '7.6 mph' in await p.text('tell') and 'belt to 7.6' in (await p.js('__said'))[0], (await p.text('tell'), await p.js('__said')); return p
@test
async def nothing_is_spoken_after_pause_or_end(b):
    for stop in ('#pause', 'end'):
        p = await Page().open(b); await p.option('oHold', False); await pick_run(p); await p.p.click('#rides button'); await start_run(p, runMin=None); await p.ride(4, strapOnly=True, hr=120)
        await p.p.click('#skip'); assert '7.6 mph' in await p.text('tell'); await p.js('__said.length = 0')
        if stop == 'end': await p.p.click('#stop'); await p.p.click('#yes')
        else: await p.p.click(stop)
        await p.wait(2500); assert await p.js('__said.length') == 0, (stop, await p.js('__said'))
        if stop != 'end': await p.c.close()
    return p
@test
async def run_and_bike_plans_never_mix(b):
    p = await Page().open(b); await pick_run(p); await p.p.click('#rides button'); await p.mode('full'); assert await p.text('rides') == '' and not await p.seen('planned') and await p.seen('simple'); await p.p.click('#load'); await p.p.wait_for_function("!document.querySelector('#load').disabled")
    t = await p.text('rides'); assert 'Bike day' in t and 'Intervals' not in t, t; await p.p.click('#rides button'); await p.mode('monitor'); assert await p.seen('planned'), 'a bike plan was lost between bike modes'; await p.mode('run'); assert not await p.seen('planned') and await p.seen('runMin')
    return p
@test
async def run_layout(b):
    for pod in (True, False):
        p = await Page().open(b); await start_run(p, pod=pod); await p.js("document.querySelector('#cBtn').click()"); await p.wait(); await run(p, 200, w=213 if pod else 0); await run(p, 200, w=220 if pod else 0, mph=5.6)
        for name, w, h in (('portrait', 390, 733), ('landscape', 845, 390), ('small', 360, 640)):
            await p.p.set_viewport_size({'width': w, 'height': h}); await p.js('b => __core(b)', WARM)
            if pod: await p.js('__pod(220, 5.6, 84)')
            await p.wait(1000); await p.shot(f'run-{"pod" if pod else "lite"}-{name}'); await p.js('scrollTo(0, 0)')
            m = await p.js("(() => { const r = s => document.querySelector(s).getBoundingClientRect(); return { over: document.documentElement.scrollWidth - innerWidth, chart: r('#chart').bottom, nums: r('.nums').bottom, dock: r('#dock').top }; })()"); assert m['over'] == 0 and (name == 'small' or max(m['chart'], m['nums']) <= m['dock'] + 1), (pod, name, m)
        if pod: await p.c.close()
    return p

@test
async def run_line_says_what_the_graph_cannot(b):
    """No DFA box in a run. Every message that was in it is in the line now, and none contradicts the card"""
    p = await watt_run(b, floor=.5); line = lambda: p.js("document.querySelector('#field').innerText.replace(/\\s+/g, ' ').trim()"); red = lambda: p.js("getComputedStyle(document.querySelector('#field')).backgroundColor")
    assert not any([await p.seen(i) for i in ('tC', 'tH', 'dial')]) and not await p.p.locator('#a1, #gauge, #trio').count(), 'the DFA box is there'; await p.shot('run-line-start'); await run_at(p, 45, 240)
    for _ in range(12):   # a slow computer lets real seconds slip in, and then the beats look late for a moment
        await run_at(p, 1, 240); t = await line()
        if 'First DFA reading' in t: break
    assert 'First DFA reading in 1:' in t, t; calm = await red()
    await run_at(p, 100, 240); t = await line(); assert 'reading in' not in t and 'Hold this speed' in t, t; await p.p.click('#pause'); await p.wait(); t = await line(); assert t == 'Paused. Tap Resume to go on.', t; await p.shot('run-line-paused'); await p.p.click('#pause'); await run_at(p, 130, 240)
    await p.js("() => { window.__f = dfaAlpha1; dfaAlpha1 = b => ({ ...__f(b), artifacts: .08 }); }"); await run_at(p, 2, 240); t = await line(); assert 'Too many bad beats (8.0%), so no DFA.' in t, t
    await p.js("() => { dfaAlpha1 = b => ({ ...__f(b), alpha: .4, without: .4, artifacts: 0 }); }"); await run_at(p, 60, 240); t = await line(); assert t.lower().count('under your floor') == 1 and await red() != calm, t; await p.shot('run-line-floor'); assert await p.js('__cmds.length') == 0; await p.c.close()
    p = await watt_run(b, 205); assert await told(p, 60, 205); t = await p.text('why'); assert 'Hold' not in t and 'Power under your target.' in t, t
    for name, w, h in (('portrait', 390, 733), ('landscape', 845, 390)):
        await p.p.set_viewport_size({'width': w, 'height': h}); await run_at(p, 1, 205); assert await p.seen('tell'), name; await p.shot('run-line-card-' + name)
        assert await p.js("(() => { const r = s => document.querySelector(s).getBoundingClientRect(), a = r('#tell'), b = r('.nums'); return a.top >= b.bottom || a.left >= b.right; })()"), (name, 'the card covers the times')
    await p.p.click('#tell'); await run_at(p, 1, 205); assert 'Hold this speed' in await p.text('why'), await p.text('why'); return p
@test
async def bike_line_says_what_the_graph_cannot(b):
    """The bike has the same line instead of the DFA box, and a card leaves the numbers in sight"""
    p = await Page().open(b); await p.start(STEADY); line = lambda: p.js("document.querySelector('#field').innerText.replace(/\\s+/g, ' ').trim()"); red = lambda: p.js("getComputedStyle(document.querySelector('#field')).backgroundColor")
    assert not await p.p.locator('#a1, #gauge, #trio').count(); t = await line(); assert 'Pedal to start. The ride starts when' in t, t; await p.ride(60); t = await line(); assert 'First DFA reading in' in t and 'does not steer' in t, t; calm = await red()
    await p.ride(5, cad=0); t = await line(); assert t.startswith('Auto-paused. Start pedaling'), t; await p.ride(135); await p.p.click('#pause'); await p.wait(); t = await line(); assert t.startswith('Paused. Tap Resume to go on.') and 'flat-road' in t.lower(), t; await p.p.click('#pause'); await p.ride(620); t = await line(); assert 'DFA' in t and await red() == calm, t; await p.shot('bike-line')
    await p.js("() => { window.__f = dfaAlpha1; dfaAlpha1 = b => ({ ...__f(b), artifacts: .08 }); }"); await p.ride(4); t = await line(); assert t.count('Too many bad beats (8.0%)') == 1, t
    await p.js("() => { dfaAlpha1 = b => ({ ...__f(b), alpha: .4, without: .4, artifacts: 0 }); }"); await p.ride(60); t = await line(); assert t.lower().count('under your floor') <= 1 and await red() != calm, t; await p.shot('bike-line-floor'); await p.c.close()
    p = await guide(b, 'monitor'); await p.p.click('#skip'); await p.ride(320, power=146, hr=125); assert await p.until(180, lambda: p.seen('tell'), 5, power=165, hr=125)
    for name, w, h in (('portrait', 390, 733), ('landscape', 845, 390)):
        await p.p.set_viewport_size({'width': w, 'height': h}); await p.ride(1, power=165, hr=125); await p.shot('bike-card-' + name); assert await p.js("(() => { const r = s => document.querySelector(s).getBoundingClientRect(), a = r('#tell'), b = r('.nums'); return a.top >= b.bottom || a.left >= b.right; })()"), name
    return p
@test
async def run_pace_and_distance(b):
    """From the foot pod's speed, and the same distance as in the file for Garmin, also after a gap and a pause"""
    p = await Page().open(b); await start_run(p); await run(p, 100, mph=6); assert await p.text('nPace') in ('9:59', '10:00', '10:01'), await p.text('nPace'); await run(p, 20, mph=8); assert await p.text('nPace') in ('7:29', '7:30', '7:31'), await p.text('nPace')
    await run(p, 20, w=0); assert await p.text('nPace') == '--' and 'missing' in await p.text('distLab'), (await p.text('nPace'), await p.text('distLab')); await run(p, 40, mph=6); assert 'estimated' in await p.text('distLab'), await p.text('distLab')
    await p.p.click('#pause'); await p.wait(); d = await p.text('nDist'); assert await p.text('nPace') == '--'; await run(p, 30, mph=6); assert await p.text('nDist') == d, 'distance during a pause'; await p.p.click('#pause'); await p.wait(); await run(p, 20, mph=6); d = float(await p.text('nDist'))
    await p.end(); _, s = await fit(p, '#fit'); assert 0 <= s[9] / 100 / 1609.344 - d < .015, (s[9], d); await p.c.close()
    p = await Page().open(b); await start_run(p, pod=False); await run(p, 5, w=0); assert not await p.seen('tPace') and not await p.seen('tDist') and await p.seen('nE'), 'tiles for what no pod measures'; await p.c.close()
    p = await Page().open(b); await p.start(STEADY); await p.ride(5); assert not await p.seen('tPace') and not await p.seen('tDist') and await p.seen('tC') and await p.seen('dial'), 'the bike has other tiles'; return p

# ---- CORE body temperature ----
WARM = [0x37, *(3865).to_bytes(2, 'little'), *(3420).to_bytes(2, 'little'), 0, 0, 0x23, 120, 39]
async def ride_with_core(p, secs, data=WARM, **o):
    for _ in range(secs): await p.js('b => __core(b)', data); await p.ride(1, **o)
@test
async def core_is_shown_and_recorded(b):
    p = await Page().open(b); await p.p.click('#cBtn'); await p.wait(); assert 'battery 81%' in await p.text('cState'), await p.text('cState'); await p.p.click('#opts summary'); await p.p.select_option('#oUnit', 'C'); await p.start(STEADY); assert 'waiting' in await p.text('heat'); await ride_with_core(p, 40)
    t = await p.text('heat'); assert '38.6' in t or '38.7' in t, t; assert '34.2' in t and '3.9' in t and 'Zone 3' in t, t; await p.shot('core-full')
    await ride_with_core(p, 2, [0x37, 0xff, 0x7f, 0, 0, 0, 0, 0x10, 0, 0xff]); t = await p.text('heat'); assert '327' not in t and '--' in t and 'invalid' in t, t
    await ride_with_core(p, 3); await p.ride(12); assert 'waiting' in await p.text('heat'), 'an old reading stays on the screen'
    await p.end(); assert 'peaked at 38.' in await p.text('sum') and '3.9' in await p.text('sum'), await p.text('sum'); r = await p.rows(); assert r[20]['core_c'] == '38.65' and r[20]['heat_strain'] == '3.9' and r[20]['core_quality'] == 'good' and r[20]['core_gets_hr'] == '1' and r[-1]['core_c'] == '', r[20]; assert len({len(x) for x in r}) == 1; return p
@test
async def core_invalid_numbers_are_not_trusted(b):
    """Found by the reviewer: 42 degrees marked invalid counted in the summary and gave a heat zone"""
    p = await Page().open(b); await p.p.click('#cBtn'); await p.wait(); await p.p.click('#opts summary'); await p.p.select_option('#oUnit', 'C'); await p.start(STEADY); good = [0x37, *(3700).to_bytes(2, 'little'), *(3400).to_bytes(2, 'little'), 0, 0, 0x23, 120, 20]; await ride_with_core(p, 35, good)
    await ride_with_core(p, 25, list(bytes.fromhex('3768103c0f0000207896'))); t = await p.text('heat'); assert '42' not in t and '15' not in t and 'Zone' not in t and 'invalid' in t, t; await p.end(); t = await p.text('sum'); assert 'averaged 37.0' in t and 'peaked at 37.0' in t and 'Heat strain peaked at 2.0' in t and any(f'{n}% of the ride' in t for n in range(55, 62)), t
    r = await p.rows(); assert any(x['core_c'] == '42' and x['core_quality'] == 'invalid' for x in r), 'the raw numbers are gone from the CSV'; return p
@test
async def core_never_changes_the_power(b):
    """The same pretend ride without CORE, with a very hot reading, and with CORE lost halfway"""
    out = []; HOT = [0x37, *(4100).to_bytes(2, 'little'), *(3900).to_bytes(2, 'little'), 0, 0, 0x24, 120, 120]
    for kind in ('none', 'none', 'hot', 'lost'):
        p = await Page().open(b)
        if kind != 'none': await p.p.click('#cBtn'); await p.wait()
        await p.option('oHold', False); await p.mode('full'); await p.load(('Test', STEADY)); await p.p.click('#rides button'); await p.connect(); await p.wait()
        await p.p.clock.pause_at((await p.js('Date.now()') // 1000 + 30) * 1000)   # otherwise real time leaks in, and no two rides are the same
        await p.js("seed = 777, document.querySelector('#go').click()"); await p.wait(); assert await p.seen('ride')
        for n in range(900):
            if kind == 'hot' or kind == 'lost' and n < 300: await p.js('b => __core(b)', HOT)
            if kind == 'lost' and n == 300: await p.js("(() => { const c = __dev.c.gatt.connect; __dev.c.gatt.connect = async () => { throw Error('away'); }; __dev.c.gatt.disconnect(); })()")
            await p.ride(1)
        if kind == 'lost': assert 'CORE lost' in await p.text('heat') and not await paused(p), await p.text('heat')
        out.append(await p.sent())
        if kind != 'lost': await p.c.close()
    assert out[0] == out[1], 'the test itself does not repeat'; assert out[0] == out[2] == out[3], 'the watts differ'; assert len(set(out[0])) > 5; return p
async def reads(p):
    """In a run the line at the top says when DFA can't be read"""
    t = await p.text('why'); return await p.seen('why') and await p.js('!!__R().dfa') and not any(x in t for x in ('First DFA reading', 'DFA is back in', 'Waiting for heart rate', 'no DFA'))
async def ring(p): t = await p.text('why'); return t.split(' in ')[1][:4] if 'reading in' in t or 'back in' in t else '0:00'
async def other_app(p, secs, lose=(0, 0), then=3, w=213):
    """The rider opens another app for a while: no timers run, the clock and the strap go on"""
    await p.js('n => __sleep(n, { strapOnly: true })', secs); await p.p.clock.fast_forward(secs * 1000); await p.js('l => __wakeUp(l)', list(lose)); await run(p, then, w=w)
@test
async def run_dfa_is_there_after_another_app(b):
    p = await Page().open(b); await start_run(p); await run(p, 150); assert await reads(p)
    for secs in (30, 90, 200):
        await other_app(p, secs); assert await reads(p), f'{secs} s in another app: all beats arrived, but no DFA. {await ring(p)} {await p.text("why")}'
        assert 'No heart rate' not in await p.text('warn'), await p.text('warn'); await run(p, 10)
    assert not await paused(p) and await p.js('__cmds.length') == 0; await p.end(); r = await p.rows(); assert max(len(x['rr_ms'].split()) for x in r) > 200, 'the late beats are not in the CSV'; assert 'page stood still' in ' '.join(x['events'] for x in r); return p
@test
async def garmin_file_after_another_app(b):
    """The file, the app's clock and the distance agree after the page slept, once within the hour that the clock catches up"""
    p = await Page().open(b); await start_run(p); await run(p, 60); await other_app(p, 90); await run(p, 40); n = secs(await p.text('nE')); await p.end(); await p.shot('fit-after-sleep'); _, s = await fit(p, '#fit'); t = await p.text('fitNote')
    assert abs(s[8] / 1000 - n) <= 2 and s[7] == s[8], (n, s[7], s[8]); assert abs(s[9] / 100 - s[8] / 1000 * 5.4 / 2.236936) < 5 and 'asleep for 1:' in t and 'estimate' in t and 'probably longer' not in t, (s[9], t); return p   # a real second may slip in before the pod's first reading: then the page rightly says that one is missing
@test
async def run_beats_lost_in_another_app_count_down_honestly(b):
    p = await Page().open(b); await start_run(p); await run(p, 150); await other_app(p, 60, (20, 30)); left = secs(await ring(p)); assert 110 <= left <= 120 and not await reads(p), left
    assert 'DFA is back in 1:5' in await p.text('why'), await p.text('why'); await p.shot('run-after-another-app')
    await run(p, 60); left = secs(await ring(p)); assert 48 <= left <= 62, left
    await run(p, 45); assert not await reads(p), 'DFA over a gap'; await run(p, 20); assert await reads(p), await ring(p); return p
@test
async def another_app_still_pauses_a_controlled_ride(b):
    p = await Page().open(b); await p.start(STEADY); await p.ride(200); await other_app(p, 60, then=0); assert await paused(p), 'a controlled ride went on'; await p.wait(1000); assert await p.asked() == 'flat'
    await p.p.click('#pause'); await p.wait(); await p.ride(20); assert not await reads(p), 'beats from before the pause count'; return p
@test
async def run_clock_catches_up_after_another_app(b):
    """The clock, the steps and the CSV go on by the time the page slept. Only the step the runner is in now is told"""
    p = await Page().open(b); await pick_run(p, [PACE(200, 2.2, 2.2), PACE(60, 2.7, 2.7), PACE(60, 3.1, 3.1), PACE(1200, 2.46, 2.46)]); await p.p.click('#rides button'); await p.js("n => { window.__r = new Rider(n); window.__said = []; Object.defineProperty(window, 'speechSynthesis', { value: { cancel() {}, speak: u => __said.push(u.text) } }); }", 165)
    await p.p.click('#hBtn'); await p.wait(); await p.p.click('#go'); await p.wait(); await run(p, 180, w=0); e = secs(await p.text('nE')); await p.js('window.__said.length = 0')
    await other_app(p, 180, w=0); d = secs(await p.text('nE')) - e; assert 181 <= d <= 185, f'the clock went on by {d} s in 183 s'; assert '4 of 4' in await p.text('stepName'), await p.text('stepName')
    await run(p, 6, w=0); said = await p.js('__said'); assert len(said) == 1 and '5.5' in said[0], said; assert '4 of 4' in (await p.text('tell')).replace('step ', '') or 'step 4 of 4' in await p.text('tell'), await p.text('tell'); assert 'put this app to sleep for 3:00' in await p.text('card'), await p.text('card'); assert not await paused(p) and await p.js('__cmds.length') == 0
    await p.end(); r = await p.rows(); assert [int(x['second']) for x in r] == list(range(len(r))), 'seconds are missing in the CSV'; nap = [x for x in r if x['status'] == 'The page was asleep.']; assert 177 <= len(nap) <= 181 and not any(x['heart_rate'] or x['dfa_a1'] or x['speed_advice_mph'] for x in nap), len(nap); assert {'2', '3'} <= {x['step'] for x in nap}; shown = int((await p.text('sum')).split('read for ')[1].split('%')[0]); real = 100 * sum(bool(x['dfa_a1']) for x in r) / len(r); assert abs(shown - real) <= 1, f'says DFA could be read for {shown}% of the run, it was {real:.0f}%'
    t = [int(x['unix_ms']) for x in r]; assert all(0 <= b - a <= 3000 for a, b in zip(t, t[1:])), 'the times in the CSV jump'; return p
@test
async def run_late_beats_before_the_first_timer_stay_in_the_csv(b):
    """The phone may hand over the heartbeats before the page's timer runs again"""
    p = await Page().open(b); await start_run(p); await run(p, 150)
    await p.js('n => __sleep(n, { strapOnly: true })', 60); await p.p.clock.set_system_time(await p.js('new Date(Date.now() + 59000).toISOString()')); sent = await p.js('__late.reduce((n, h) => n + (h.byteLength - 2) / 2, 0)'); await p.js('__wakeUp()'); await p.wait(3000); assert await reads(p), await p.text('why')
    await p.end(); r = await p.rows(); i = next(n for n, x in enumerate(r) if x['status'] == 'The page was asleep.'); kept = sum(len(x['rr_ms'].split()) for x in r[i:]); assert kept == sent, f'{kept} of {sent} late beats in the CSV'; return p
@test
async def run_no_old_speed_advice_after_another_app(b):
    """Readings from before the sleep are minutes old. Without the late beats there is no advice until there are enough new ones"""
    p = await Page().open(b); await start_run(p, pod=False, at1=200); await run(p, 580, w=0); await other_app(p, 200, (0, 200), w=0); await p.js('window.__said.length = 0')
    for _ in range(280): await run(p, 1, w=0); assert not await p.seen('tell'), await p.text('tell')
    assert await p.js('__said.length') == 0; return p
@test
async def stay_awake_hum_only_in_a_run_and_watch_only(b):
    on = "!!__hum && __hum.context.state === 'running'"; p = await Page().open(b); await start_run(p); await run(p, 5); assert await p.js(on), 'no hum in a run'
    await p.js('__hide(true)'); await run(p, 90); await p.js('__hide(false)'); await p.wait(2000); assert 'kept running' in await p.text('card') and '1:3' in await p.text('card'), await p.text('card')
    await p.js('__hum.context.suspend()'); await run(p, 3); await p.js('new Promise(r => setTimeout(r, 0))'); assert await p.js(on), 'the hum did not come back after something stopped it'
    await p.end(); assert not await p.js('!!__hum'), 'the hum goes on after the run'; await p.c.close()
    p = await Page().open(b); await p.start(mode='monitor', trainer=False); await p.ride(5, strapOnly=True); assert await p.js(on), 'no hum in Watch only'; await p.js("document.querySelector('#oStay').click()"); await p.ride(2, strapOnly=True); assert not await p.js('!!__hum'), 'switching it off does nothing'; await p.c.close()
    p = await Page().open(b); await p.start(STEADY); await p.ride(10); assert not await p.js('!!__hum'), 'a hum in a ride that controls the trainer'; await p.js('__hide(true)'); await p.wait(500); assert await paused(p); return p
async def nap(p, secs, first=''):
    """The page sleeps and all late heartbeats come in before any timer runs. first: a timer that runs even before that"""
    await p.js('n => __sleep(n, { strapOnly: true })', secs); await p.p.clock.set_system_time(await p.js('n => new Date(Date.now() + n).toISOString()', secs * 1000 - 1000)); await p.js(first + ';__wakeUp()')
@test
async def run_speed_advice_from_before_a_sleep_is_gone(b):
    """Also in the same step and with heart rate back at once. Shown, still to be spoken, up and down"""
    for word, o in (('Speed up', {}), ('Slow down', {'hr': 200})):   # slow down: heart rate over the limit
        if o: p = await Page().open(b); await start_run(p, pod=False, at1=200, runHr=190, runHard=195)
        else: p = await watt_run(b, 205, runHr=190, runHard=195)
        assert await told(p, 60, 0 if o else 205, **o) and word in await p.text('tell'), f'test set-up: no {word}'; await p.js('window.__said.length = 0; speechSynthesis.cancel = () => { __said.length = 0; }'); step = await p.text('stepName')
        await nap(p, 8); assert not await p.seen('tell'), f'still says {word} after a sleep'; await run(p, 5, w=0); assert not await p.seen('tell') and await p.js('__said') == [] and await p.text('stepName') == step, await p.js('__said'); await p.c.close()
    p = await Page().open(b); await start_run(p, pod=False, at1=200, runHr=190, runHard=195); await p.js("() => { const w = setTimeout; window.setTimeout = (f, ms, ...a) => ms === 1100 ? (window.__speak = f, 0) : w(f, ms, ...a); }")
    assert await p.until(900, lambda: p.seen('tell'), 1, strapOnly=True, hr=200); await p.js('window.__said.length = 0'); await p.p.clock.set_system_time(await p.js('new Date(Date.now() + 8000).toISOString()')); await p.js('__speak()'); assert await p.js('__said') == [], 'an overdue timer spoke old advice'; return p
@test
async def run_step_told_just_before_a_sleep_is_told_again(b):
    """Whichever timer runs first after the sleep. Not if it was tapped away or told long before, and a faster one still waits for heart rate"""
    async def ready(wait=0):
        p = await Page().open(b); await pick_run(p, [PACE(100, 2.2, 2.2), PACE(1200, 2.7, 2.7)]); await p.p.click('#rides button'); await start_run(p, pod=False, runMin=None, runHr=190, runHard=195)
        await p.js("() => { const w = setTimeout; window.setTimeout = (f, ms, ...a) => { if (ms === 15000) window.__expire = f; return w(f, ms, ...a); }; }")
        await run(p, 101, w=0); assert await p.seen('tell') and 'step 2 of 2' in await p.text('tell'), await p.text('tell'); await run(p, wait, w=0); await p.js('window.__said.length = 0'); return p
    for first in ('', '__expire()'):
        p = await ready(); await nap(p, 20, first); assert not await p.seen('tell'); await run(p, 6, w=0); said = await p.js('__said'); assert await p.seen('tell') and 'step 2 of 2' in await p.text('tell') and len(said) == 1 and '6.0' in said[0], (first, said); await p.c.close()
        p = await ready(); await nap(p, 20, first); await p.ride(6, strapOnly=True, hr=200); said = await p.js('__said'); assert 'Hold your speed' in await p.text('tell') and not any('Set the belt' in x for x in said), (first, await p.text('tell'), said); await p.c.close()
    p = await ready(); await p.p.click('#tell'); await nap(p, 20); await run(p, 6, w=0); assert not await p.seen('tell') and not await p.js('__said'), 'tapped away, but told again'; await p.c.close()
    p = await ready(25); await nap(p, 20); await run(p, 6, w=0); assert not await p.seen('tell') and not await p.js('__said'), 'told long before the sleep, but told again'; return p
@test
async def another_app_during_a_pause_adds_nothing(b):
    p = await Page().open(b); await start_run(p); await run(p, 30); await p.p.click('#pause'); await p.wait(); e = await p.text('nE'); await other_app(p, 120); assert await paused(p) and await p.text('nE') == e; return p
@test
async def core_layout(b):
    for mode in ('monitor', 'full'):
        p = await Page().open(b); await p.p.click('#cBtn'); await p.wait(); await p.start(STEADY, mode=mode, trainer=mode == 'full'); await p.ride(395, strapOnly=mode == 'monitor'); await ride_with_core(p, 5, strapOnly=mode == 'monitor')
        for name, w, h in (('portrait', 390, 733), ('landscape', 845, 390), ('small', 360, 640)):
            await p.p.set_viewport_size({'width': w, 'height': h}); await p.js('b => __core(b)', WARM); await p.wait(1000); await p.shot(f'core-{mode}-{name}'); await p.js('scrollTo(0, 0)')
            m = await p.js("(() => { const q = s => document.querySelector(s), r = s => q(s).getBoundingClientRect(); return { over: document.documentElement.scrollWidth - innerWidth, chart: r('#chart').bottom, above: r('#above').bottom, dock: r('#dock').top, cut: q('#heat').scrollWidth - q('#heat').clientWidth }; })()")
            assert m['over'] == 0 and m['cut'] <= 0, (mode, name, m); assert name == 'small' or max(m['chart'], m['above']) <= m['dock'] + 1, (mode, name, m)
        if mode == 'monitor': assert await p.js('__cmds.length') == 0; await p.c.close()
    return p

@test
async def a_short_dip_in_heart_rate_never_asks_for_more(b):
    # one dip of 20 s in a steady, hard effort: DFA stays high for two minutes, but neither the voice nor the bike goes up because of it
    async def dip(p, secs, **o):
        for i in range(secs): await p.ride(1, hr=125, hard=30 * math.sin(math.pi * (i + .5) / 20) if 0 <= i < 20 else 0, **o)
    p = await Page().open(b); await start_run(p, pod=False, floor=.5, runHr=170); await p.ride(560, strapOnly=True, hr=125, hard=0); assert 'lifted' not in await p.text('why'), await p.text('why')
    await dip(p, 100, strapOnly=True); assert await p.js('__R().dfa?.alpha ?? 0') > 1.1; assert 'lifted by a short change' in await p.text('why') and await p.seen('why'), await p.text('why'); await p.shot('run-lifted')
    await p.ride(60, strapOnly=True, hr=125, hard=0); assert await p.js('__said.length') == 0, await p.js('__said'); assert 'lifted' not in await p.text('why'), await p.text('why')
    await p.end(); r = [x for x in await p.rows() if x['dfa_a1']]; high = [x for x in r if float(x['dfa_a1']) > 1.1]; assert len(high) > 80 and all(float(x['dfa_without']) < .95 for x in high), (len(high), max(x['dfa_without'] for x in high)); assert await p.js('__cmds.length') == 0; await p.c.close()
    p = await Page().open(b); await p.start(STEADY, target=.8, floor=.5); await p.ride(700, hr=125, hard=0); w = await p.asked(); await dip(p, 130); again = await p.asked(); await p.end(); r = await p.rows(); assert again <= w and any('not clearly above' in x['status'] for x in r), (w, again, [x['status'] for x in r[-130::10]]); return p

@test
async def can_be_put_on_the_home_screen(b):
    """Chrome itself reads the manifest and the icons, at the same address path as the live page. Only a real phone can show the installing"""
    c = await b.new_context(viewport={'width': 390, 'height': 733}); p = Page(); p.c = c; p.p = await c.new_page(); p.errors = []; asked = []; root = os.path.dirname(os.path.abspath(PAGE)); kinds = {'': 'text/html', '.webmanifest': 'application/manifest+json', '.png': 'image/png'}
    async def file(r):
        path = r.request.url.split('app.test/dfa-ride/')[1]; asked.append(path); name = os.path.join(root, path)
        if path and not os.path.isfile(name): return await r.fulfill(status=404, body='')
        await r.fulfill(body=HTML if not path else open(name, 'rb').read(), content_type=kinds[os.path.splitext(path)[1]])
    await c.route('https://app.test/dfa-ride/**', file); await p.p.goto('https://app.test/dfa-ride/'); cdp = await c.new_cdp_session(p.p)
    got = await cdp.send('Page.getAppManifest'); assert not got['errors'] and got.get('data'), got; m = json.loads(got['data']); home = 'https://app.test/dfa-ride/'
    assert m['name'] == 'DFA Ride' and m['display'] == 'standalone' and m['launch_handler']['client_mode'] == 'focus-existing' and urljoin(got['url'], m['start_url']) == urljoin(got['url'], m['scope']) == urljoin(home, m['id']) == home, m
    wrong = [e['errorId'] for e in (await cdp.send('Page.getInstallabilityErrors'))['installabilityErrors'] if e['errorId'] not in ('in-incognito', 'not-from-secure-origin')]; assert not wrong, wrong   # both come from the test itself: a private window and answers without a certificate
    for i in m['icons']:
        size = await p.js("async u => { const i = new Image(); i.src = u; await i.decode(); return i.naturalWidth + 'x' + i.naturalHeight; }", urljoin(got['url'], i['src'])); assert size == i['sizes'], (i, size)
    assert {(i['sizes'], i['purpose']) for i in m['icons']} == {(s, k) for s in ('192x192', '512x512') for k in ('any', 'maskable')}; return p

# ---- endurance steps: power target, heart rate cap, warnings ----
GUIDE = [STEP(590, 45, None, 'Easy'), STEP(5400, 60, None, 'Endurance'), STEP(500, 50, None, 'Last')]   # 109, 146 and 122 W; only the long one is ticked
async def guide(b, mode, size=(390, 733), steps=GUIDE, **o):
    p = await Page().open(b, size); await p.p.select_option('#ticked', 'guide'); await p.start(steps, mode, **o); return p
@test
async def endurance_step_warns_and_one_tap_eases_off(b):
    """DFA under the floor: the app keeps the target, asks, and lowers the power only after the tap"""
    p = await guide(b, 'full', floor=.9); await p.ride(640, hr=125); assert await p.asked() == 146, await p.asked(); assert 'Drift in' in await p.text('why'), await p.text('why')
    n = await p.until(400, lambda: p.seen('ask'), 5, hr=125, hard=0); assert n, 'no warning'; assert 'under your floor' in await p.text('askText') and '136 W' in await p.text('askYes'), await p.text('askText'); assert await p.asked() == 146; await p.shot('endurance-warning')
    await p.p.click('#askYes'); await p.ride(5, hr=125, hard=0); assert await p.asked() == 136, await p.asked(); assert 'under your floor' in await p.text('why')
    assert await p.js("document.querySelector('#mDfa').disabled"); await p.ride(200, hr=125, hard=0); assert await p.asked() == 136 and not await p.seen('ask')
    await p.p.click('#skip'); await p.ride(5, hr=125, hard=0); assert await p.asked() == 122, await p.asked(); await p.ride(400, hr=125, hard=0); assert not await p.seen('ask'), 'a warning on a step that is not ticked'
    await p.end(); r = await p.rows(); assert {x['endurance_step'] for x in r if x['step'] == '2'} == {'1'} and {x['endurance_step'] for x in r if x['step'] != '2'} == {'0'}; return p
@test
async def endurance_drift_warns_in_watch_only(b):
    p = await guide(b, 'monitor'); await p.js("window.__said = []; Object.defineProperty(window, 'speechSynthesis', { value: { cancel() {}, speak: u => __said.push(u.text) } })"); await p.ride(600, power=110, hr=115); await p.ride(650, power=146, hr=125); assert await p.js('__R().drift.now') == 0 and '+0.0%' in await p.text('why'), await p.text('why'); await p.ride(150, power=146, hr=134); assert not await p.seen('tell'); 
    n = await p.until(200, lambda: p.seen('tell'), 5, power=146, hr=134); assert n and 'drifted' in await p.text('tell') and 'Ease off' in await p.text('tell'), (n, await p.text('tell')); await p.shot('endurance-drift-watch-only'); assert any('Ease off' in x for x in await p.js('__said'))
    await p.ride(10, power=120, hr=134); await p.ride(30, power=120, hr=134); assert not await p.seen('tell') and await p.js('__R().drift.now') is None, 'still warns after the power went down'
    assert await p.js('__cmds.length') == 0; await p.end(); assert 'drifted by up to' in await p.text('sum'), await p.text('sum'); r = await p.rows(); assert max(float(x['hr_drift_pct'] or 0) for x in r) >= 5; return p
@test
async def endurance_heart_rate_cap(b):
    """Watch only: a warning. In control: the guard lowers the power by itself, as before"""
    p = await guide(b, 'monitor'); await p.p.click('#skip'); await p.ride(100, power=146, hr=143); assert not await p.seen('tell') and 'back off in' in await p.text('why'), await p.text('why'); await p.ride(70, power=146, hr=143); assert 'over your limit of 140' in await p.text('tell'), await p.text('tell'); assert await p.js('__cmds.length') == 0; await p.c.close()
    p = await guide(b, 'lower'); await p.p.click('#skip'); await p.ride(60, hr=125); w = await p.asked(); await p.ride(100, hr=143); assert await p.asked() == w; await p.ride(80, hr=143); assert await p.asked() < w and not await p.seen('ask'), (w, await p.asked()); await p.c.close()
    p = await guide(b, 'lower'); await p.p.click('#skip'); await p.ride(60, hr=125); await p.ride(20, hr=150); assert await p.asked() < w, 'the ceiling does not act at once'; return p
@test
async def endurance_late_drift_up_to_the_ceiling(b):
    """The last third: over the cap is fine while DFA is clearly over the floor, and not without that"""
    p = await guide(b, 'full', steps=[STEP(1200, 60, None, 'Endurance')], floor=.6, target=.9); await p.js('window.__r = new Rider(250)'); await p.ride(780, hr=125); w = await p.asked(); await p.ride(30, hr=125); await p.ride(200, hr=143); assert await p.asked() == w and 'fine this late' in await p.text('why'), (w, await p.asked(), await p.text('why')); await p.shot('endurance-late-drift')
    await p.ride(20, hr=150); assert await p.asked() < w, 'over the ceiling'; await p.c.close()
    p = await guide(b, 'full', steps=[STEP(1200, 60, None, 'Endurance')], floor=.95); await p.ride(810, hr=125, hard=0); await p.ride(200, hr=143, hard=0); assert await p.asked() < w, 'allowed with DFA under the floor'; return p
@test
async def run_cap_and_ceiling(b):
    p = await Page().open(b); await start_run(p, pod=False, runCeil=156); await p.ride(60, strapOnly=True, hr=140); await p.ride(120, strapOnly=True, hr=153); assert not await p.seen('tell') and 'back off in' in await p.text('why'), await p.text('why'); await p.ride(60, strapOnly=True, hr=153); assert 'over your limit of 150' in await p.text('tell'), await p.text('tell'); await p.c.close()
    p = await Page().open(b); await start_run(p, pod=False, runCeil=156); await p.ride(60, strapOnly=True, hr=140); await p.ride(12, strapOnly=True, hr=160); assert 'over your ceiling of 156' in await p.text('tell'), await p.text('tell'); await p.js('window.__nohr = true'); await p.ride(8, strapOnly=True); assert not await p.seen('tell'), 'stays without heart rate'; assert await p.js('__cmds.length') == 0; return p
@test
async def run_heart_rate_from_before_a_sleep_does_not_count(b):
    """Three high readings are too few for the ceiling, and may not be averaged with those after the sleep"""
    p = await Page().open(b); await start_run(p, pod=False, at1=200); await p.ride(3, strapOnly=True, hr=200); await nap(p, 20); await p.ride(4, strapOnly=True, hr=130)
    assert 'asleep for' in await p.text('log') and 'ceiling' not in await p.text('log') and 'ceiling' not in await p.text('why'), await p.text('log'); return p
@test
async def run_drift_says_slow_down(b):
    """Stryd's watts stay the same and heart rate climbs"""
    p = await Page().open(b); await start_run(p, at1=400, floor=.5)
    async def go(n, hr):
        for _ in range(n): await p.js("hr => { __sec({ strapOnly: true, hr }); __pod(213, 5.4, 84); }", hr); await p.wait(1000)
    await go(905, 125); assert 'Drift +0.0%' in await p.text('why'), await p.text('why')
    async def told(): return await p.seen('tell') and 'drifted' in await p.text('tell')
    for _ in range(330):
        await go(1, 135)
        if await told(): break
    assert await told(), await p.text('why'); await p.p.click('#editBtn'); await p.p.fill('#e_drift', '15'); await p.p.click('#eApply'); assert not await p.seen('tell'), 'still says slow down with a higher drift limit'; n = await p.js('__said.length'); await p.wait(1500); assert await p.js('__said.length') == n, 'spoken after it was taken back'; await p.end(); r = await p.rows()
    assert 'Heart rate has drifted up' in await p.text('log2') and max(float(x['hr_drift_pct'] or 0) for x in r) >= 5 and r[-1]['endurance_step'] == '1', await p.text('log2'); return p
@test
async def endurance_warning_goes_with_its_reason(b):
    p = await guide(b, 'full', floor=.9); await p.p.click('#skip'); await p.ride(460, hr=125, hard=0); assert await p.seen('ask'), await p.text('why')
    await p.js('window.__nohr = true'); await p.ride(10); assert not await p.seen('ask'), 'still asks without heart rate'; await p.js('window.__nohr = false')
    assert await p.until(500, lambda: p.seen('ask'), 5, hr=125, hard=0); w = await p.asked(); await p.p.click('#pause'); await p.wait(); assert not await p.seen('ask'), 'still asks on Pause'; await p.p.click('#pause'); await p.ride(60, hr=125, hard=0); assert await p.asked() <= w and not await p.seen('ask'); return p
@test
async def endurance_drift_goes_on_after_a_reload(b):
    p = await guide(b, 'full'); await p.p.click('#skip'); await p.ride(910, hr=125); assert await p.js('__R().drift.now') == 0 and '+0.0%' in await p.text('why'), await p.text('why'); await p.p.reload(); await p.wait(); await p.connect(); await p.p.click('#resumeBtn'); await p.wait(); await p.p.click('#pause'); await p.wait()
    await p.ride(5, hr=135); assert await p.js('__R().drift.now') is None and 'Drift' in await p.text('why'), await p.text('why'); await p.ride(640, hr=135); assert await p.js('__R().drift.now') == 8, await p.js('__R().drift.now'); assert await p.seen('ask'); return p
@test
async def endurance_eased_ramp_never_goes_over_its_plan(b):
    p = await guide(b, 'full', steps=[STEP(1800, 70, 40, 'Down', True)], floor=.9); await p.p.click('#editBtn'); await p.p.check('#eD0'); await p.p.click('#eApply'); await p.ride(460, hr=125, hard=0); assert await p.seen('ask'), await p.text('why'); await p.p.click('#askYes'); await p.ride(5, hr=125); w = await p.asked()
    await p.ride(500, hr=125); assert await p.asked() < w - 10, (w, await p.asked()); return p
@test
async def endurance_setup_and_settings(b):
    p = await Page().open(b); assert not await p.seen('drift') and await p.p.input_value('#ticked') == 'dfa'; await p.p.select_option('#ticked', 'guide'); assert await p.seen('drift') and 'Power target' in await p.text('startLab'); await p.shot('endurance-setup')
    await p.mode('run'); assert not await p.seen('ticked') and await p.seen('runCeil') and not await p.seen('hrceil'); await p.mode('full'); await p.start(None, 'full', wu=0, start=160, max=155); await p.ride(60, hr=120); assert await p.asked() == 160, await p.asked()   # the highest DFA power says nothing about a power target
    await p.p.click('#editBtn'); assert await p.seen('e_drift') and not await p.seen('e_watts') and 'warnings' in await p.text('eTicked'); await p.p.fill('#e_drift', '7'); await p.p.uncheck('#eD0'); await p.p.click('#eApply'); await p.ride(3, hr=120); assert 'Drift' not in await p.text('why') and await p.asked() == 160
    await p.p.reload(); await p.wait(); assert await p.p.input_value('#ticked') == 'guide' and await p.p.input_value('#mode') == 'monitor'; return p

async def main():
    global bad
    async with async_playwright() as pw:
        chrome = os.environ.get('CHROME') or next(iter(sorted(glob.glob('/opt/pw-browsers/chromium*/chrome-linux*/chrome')) + [x for x in ('/usr/bin/google-chrome',) if os.path.exists(x)]), None)
        b = await pw.chromium.launch(executable_path=chrome, args=['--no-sandbox'])
        async def run(f):
            global bad
            try: p = await f(b); err = '; '.join(p.errors); await p.c.close()
            except Exception as e: err = f'{type(e).__name__}: {str(e)[:260]}'
            bad += bool(err); print(f"{'FAIL' if err else 'ok  '} {f.__name__.replace('_', ' ')}{': ' + err if err else ''}", flush=True)
        todo = [f for f in TESTS if not ONLY or any(o in f.__name__ for o in ONLY)]; gate = asyncio.Semaphore(3)
        async def one(f):
            async with gate: await run(f)
        await asyncio.gather(*map(one, todo)); await b.close()
    print(f'{bad} of {len(todo)} FAILED' if bad else f'All {len(todo)} passed'); sys.exit(1 if bad else 0)
asyncio.run(main())
