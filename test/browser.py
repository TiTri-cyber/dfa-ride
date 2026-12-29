"""Browser tests for DFA Ride, with a pretend trainer and strap and a clock that is moved by hand.
Run: python3 test/browser.py [index.html] [only these tests, by part of the name]
Needs: pip install playwright, and Chromium (python3 -m playwright install chromium, or set CHROME to its path)."""
import asyncio, csv, glob, io, os, sys
from playwright.async_api import async_playwright
HERE = os.path.dirname(os.path.abspath(__file__)); ARGS = sys.argv[1:]
PAGE = next((a for a in ARGS if a.endswith('.html')), os.path.join(HERE, '..', 'index.html')); ONLY = [a for a in ARGS if not a.endswith('.html')]
HTML = open(PAGE, encoding='utf8').read(); SEED = int(os.environ.get('SEED', 1))   # another number gives another pretend rider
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
        self.p = await c.new_page(); self.c = c; self.errors = []; self.p.on('pageerror', lambda e: self.errors.append(str(e))); self.rides = []; self.status = 200; self.settings = []
        await self.p.clock.install(); await self.p.add_init_script(FAKE)
        await self.p.route('https://app.test/', lambda r: r.fulfill(body=HTML, content_type='text/html')); await self.p.route('https://intervals.icu/**', self.api)
        await self.p.goto('https://app.test/'); return self
    async def api(self, r):
        h = {'access-control-allow-origin': '*'}
        if self.status != 200: return await r.fulfill(status=self.status, headers=h, body='')
        if 'sport-settings' in r.request.url: return await r.fulfill(headers=h, json=self.settings)
        day = r.request.url.split('oldest=')[1][:10]
        await r.fulfill(headers=h, json=[{'name': n, 'type': 'Ride', 'start_date_local': day + 'T08:00:00', 'icu_ftp': 243, 'workout_doc': {'steps': s}} for n, s in self.rides])
    async def text(self, i): return (await self.p.inner_text('#' + i)).strip()
    async def seen(self, i): return await self.p.is_visible('#' + i)
    async def js(self, code, arg=None): return await self.p.evaluate(code, arg)
    async def wait(self, ms=300): await self.p.clock.run_for(ms)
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
        await self.option('oHold', False); await self.p.select_option('#mode', mode)
        for k, v in fields.items(): await self.p.fill('#' + k, str(v))
        if steps: await self.load(('Test', steps)); await self.p.click('#rides button')
        await self.connect(trainer); await self.p.click('#go'); await self.wait(); assert await self.seen('ride'), await self.text('msg')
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
    await p.p.select_option('#mode', 'lower'); assert 'held there' in await p.text('msg'), 'no message after choosing a control mode'; return p

@test
async def numbers_from_intervals_icu(b):
    p = await Page().open(b); p.settings = [{'types': ['Run'], 'ftp': 300, 'lthr': 170}, {'types': ['Ride', 'VirtualRide'], 'ftp': 250, 'indoor_ftp': 236, 'lthr': 160, 'max_hr': 168}]
    limits = [await p.p.input_value('#' + i) for i in ('hrcap', 'hrhard')]; await p.load(('Easy', [STEP(1200, 50)])); await p.p.wait_for_function("document.querySelector('#profile').textContent")
    assert await p.p.input_value('#oFtp') == '236', await p.p.input_value('#oFtp'); t = await p.text('profile'); assert '236' in t and '160' in t and '168' in t, t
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
    p = await Page().open(b); await p.start(mode='monitor', trainer=False); await p.js('window.__nohr = true'); await p.ride(8, strapOnly=True); assert 'Waiting for heart rate' in await p.text('rawLab'), await p.text('rawLab'); await p.js('window.__nohr = false')
    await p.ride(40, strapOnly=True); left = secs(await p.js("document.querySelector('#ringText').textContent")); assert 76 <= left <= 84, left; await p.shot('ring')
    await p.js('window.__nohr = true'); await p.ride(8, strapOnly=True); await p.js('window.__nohr = false'); await p.ride(4, strapOnly=True); left = secs(await p.js("document.querySelector('#ringText').textContent")); assert left >= 114, f'a signal gap did not restart the countdown: {left}'
    await p.ride(122, strapOnly=True); assert not await p.seen('ring') and float(await p.text('a1')) > .4; assert await p.text('ctl') == '--' and 'Smoothing' in await p.text('why'), await p.text('why'); await p.ride(45, strapOnly=True); assert float(await p.text('ctl')) > .4; assert await p.js('__cmds.length') == 0; return p
@test
async def raw_number_stays_through_a_step_change(b):
    p = await Page().open(b); await p.start([STEP(240, 50), STEP(900, 60)], mode='monitor', trainer=False); await p.ride(245, strapOnly=True); assert float(await p.text('a1')) > .4 and await p.text('ctl') == '--'; assert 'two minutes' not in await p.text('why'), await p.text('why'); await p.ride(45, strapOnly=True); assert float(await p.text('ctl')) > .4; return p
@test
async def ridden_and_to_go(b):
    p = await Page().open(b); await p.start([STEP(120, 50), STEP(300, 60), STEP(60, 50)]); await p.ride(30); assert await p.text('eLab') == 'Ridden ⇄', await p.text('eLab'); r = secs(await p.text('nE')); await p.p.click('#eTile'); go = secs(await p.text('nE')); assert 'To go' in await p.text('eLab') and go in (480 - r, 479 - r), (go, r)   # a second can pass between the two
    await p.p.click('#skip'); assert secs(await p.text('nE')) == 360; await p.p.click('#back'); await p.p.click('#skip') if '1 of' in await p.text('stepName') else None; await p.p.click('#skip'); assert secs(await p.text('nE')) == 60; await p.ride(70); assert (await p.text('nE')).startswith('+'), await p.text('nE'); await p.p.click('#eTile'); assert 'Ridden' in await p.text('eLab'); await p.p.click('#eTile'); await p.p.goto('https://app.test/'); await p.p.click('#discardBtn'); await p.p.click('#discardBtn'); await p.start(STEADY, mode='monitor'); assert 'To go' in await p.text('eLab'), 'choice not remembered'; return p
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
            m = await p.js("(() => { const q = s => document.querySelector(s).getBoundingClientRect(); return { over: document.documentElement.scrollWidth - innerWidth, chart: q('#chart').bottom, dock: q('#dock').top, trio: q('#trio').bottom, field: q('#field').bottom }; })()")
            assert m['over'] == 0, (mode, name, m); assert m['trio'] <= m['field'], (mode, name, m)
            if name in ('portrait', 'landscape'): assert m['chart'] <= m['dock'] + 1, (mode, name, m)
            if SHOTS: print('   ', mode, name, {k: round(v) for k, v in m.items()})
        await p.p.set_viewport_size({'width': 390, 'height': 733}); await p.p.click('#editBtn'); assert await p.seen('edit'); await p.p.click('#eCancel'); assert not p.errors, p.errors
        if mode == 'monitor': await p.c.close()
    return p
@test
async def ride_survives_a_reload(b):
    p = await Page().open(b); await p.option('oAuto', False); await p.start(STEADY); await p.ride(60); await p.ride(20, cad=0); await p.ride(20); n = secs(await p.text('nE')); await p.p.goto('https://app.test/'); assert await p.seen('resumeBtn'); await p.connect(); await p.p.click('#resumeBtn'); await p.wait(); assert await paused(p) and n - secs(await p.text('nE')) <= 10; await p.p.click('#pause'); await p.wait(); await p.ride(5); assert not await paused(p); return p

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
        await p.option('oHold', False); await p.p.select_option('#mode', 'full'); await p.load(('Test', STEADY)); await p.p.click('#rides button'); await p.connect(); await p.wait()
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
