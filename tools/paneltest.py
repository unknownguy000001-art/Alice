#!/usr/bin/env python3
"""Settings panel test, with a real pointer and real keys on the real desktop:

    python3 tools/paneltest.py [--model models/x.vrm] [--shots]       --shots: pictures of every tab, in both themes
    python3 tools/paneltest.py --static                               only part 1, without her: no pointer, no keys (2 s)

1. what is on it: every option of settings.toml, on exactly one tab; presets; writing the file (nothing half-written)
2. open and close: the input area and the keyboard are hers only while it is open, and go back to the window under it
   (a window of this test under the panel logs the clicks and keys that reach it)
3. every kind of control: slider (she changes while you hold it, the file when you let go), typed value, switch, choice,
   clip list, colour, word list, preset, search, reset of one / a tab / everything with undo; a change in the file shows
4. where it opens: beside her, whole on the screen, at both sides, while she hangs from the bar; dragging it
5. models: cards, pictures, changing her model, a portrait for a file without a picture, a damaged file
6. hidden, reloaded or crashed while it is open: keyboard and clicks go back
7. it must not slow her down: frames per second with and without it

Moves the real cursor. Keys are only sent after checking who has the keyboard (the panel, or this test's own window)."""
import argparse, json, os, re, signal, sys, time, tomllib

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.join(ROOT, 'tools'), os.path.join(ROOT, 'app'), os.path.join(ROOT, 'spike', 'tools')]
import hosttest, lifetest  # noqa: E402
from lifetest import events, now_t, wait_for, run  # noqa: E402
from vpointer import VirtualPointer, VirtualKeyboard  # noqa: E402
from alice import models, panel, settings as cfg  # noqa: E402

OUT = os.path.join(ROOT, 'spike', 'results', 'paneltest')
hosttest.OUT = lifetest.OUT = OUT
lifetest.LOG, lifetest.SETTINGS = os.path.join(OUT, 'alice.jsonl'), os.path.join(OUT, 'settings.toml')
hosttest.WIN = (560, 250, 420, 260)               # under the panel when she stands at the left
PROBE = os.path.join(OUT, 'probe.jsonl')
SAMPLE = 'models/samples/VRM1_Constraint_Twist_Sample.vrm'


class PanelTest(hosttest.Host):
    # --- the test's eyes and hands ---
    def file(self):
        with open(lifetest.SETTINGS, 'rb') as f:
            return tomllib.load(f)

    def val(self, key):
        s, k = key.split('.')
        return self.file()[s][k]

    def becomes(self, key, v, timeout=3):
        return wait_for(lambda: self.val(key) == v, timeout)

    def ui(self, name):
        """where `name` is on the panel now (it is scrolled into view)"""
        n = len(events('ui'))
        self.do('test:ui ' + name)
        got = wait_for(lambda: events('ui')[n:], 3)
        return got[-1] if got else {'found': False}

    def rect_of(self, name):
        u = self.ui(name)
        if not u.get('found') or not u['w']:
            raise RuntimeError(f'{name} is not on the panel')
        return u

    def click(self, name, fx=0.5, fy=0.5):
        u = self.rect_of(name)
        self.vp.click(u['x'] + u['w'] * fx, u['y'] + u['h'] * fy)
        return u

    def key(self, *keys, to='panel'):
        for k in keys:
            if to == 'panel' and not wait_for(lambda: self.status().get('focus'), 1.5):
                raise RuntimeError('the panel does not have the keyboard: no key sent')
            if to == 'window' and (self.status().get('focus') or self.active() != self.under):
                raise RuntimeError('the test window does not have the keyboard: no key sent')
            self.kb.press(k)

    @staticmethod
    def active():
        return json.loads(run(['hyprctl', '-j', 'activewindow']).stdout or '{}').get('address')

    def probe(self, kind):
        out = []
        for line in open(PROBE) if os.path.exists(PROBE) else []:
            try:                                   # (GTK's own messages land in the same file)
                e = json.loads(line)
            except ValueError:
                continue
            if e.get('kind') == kind:
                out.append(e)
        return out

    def tab(self, name):
        self.do(f'settings tab={name}')
        return wait_for(lambda: self.ui(f'tab:{name}').get('on'), 3)

    def boxes(self):
        """(her box, the panel) as [x1, y1, x2, y2]"""
        f = lambda r: [r['x'], r['y'], r['x'] + r['width'], r['y'] + r['height']]  # noqa: E731
        p = self.ui('head').get('panel')
        return f(events(typ='rect')[-1]), f(p) if p else None

    def stat(self, k):
        s = events(typ='stats')
        return s[-1].get(k) if s else None

    def shot(self, name):
        _h, p = self.boxes()
        x, y = max(0, int(p[0]) - 250), max(0, int(p[1]) - 10)
        run(['grim', '-s', '1.5', '-g', f'{x},{y} {min(1280, int(p[2]) + 250) - x}x{min(720, int(p[3]) + 10) - y}', os.path.join(OUT, f'{name}.png')])

    # --- 1 ---
    def per_model(self):
        """hair weight and so on are kept for each model, next to the settings file, which keeps its own values"""
        import tempfile
        was = os.environ.get('ALICE_SETTINGS')
        with tempfile.TemporaryDirectory() as d:
            os.environ['ALICE_SETTINGS'] = os.path.join(d, 'settings.toml')
            try:
                a, b = SAMPLE, 'models/other.vrm'
                cfg.load(); cfg.set_value('life', 'hair_weight', 1.5); cfg.set_values([('life', 'breeze', 0), ('avatar', 'height', 200)], b)
                one = cfg.load()[0]; cfg.set_value('avatar', 'model', b); two = cfg.load()[0]; cfg.set_value('avatar', 'model', a); back, errors = cfg.load()
                got = [(s['life']['hair_weight'], s['life']['breeze'], s['avatar']['height']) for s in (one, two, back)]
                with open(cfg.model_choices_path(), 'w') as f:
                    f.write('[broken')
                hurt, errs = cfg.load()
                self.check('hair weight, clothes weight and breeze are kept for each model', got == [(1.5, 1.0, 200), (1.0, 0.0, 200), (1.5, 1.0, 200)] and not errors, str(got))
                self.check('... and a broken file for them is reported, not fatal', len(errs) == 1 and hurt['life']['hair_weight'] == 1.0, str(errs)[:120])
            finally:
                os.environ.pop('ALICE_SETTINGS') if was is None else os.environ.update(ALICE_SETTINGS=was)

    def static(self):
        self.per_model()
        base = cfg.defaults()
        every = {f'{s}.{k}' for s in base for k in base[s]}
        on = panel.described()
        homes = {k: [t for t in v if t != 'quick'] for k, v in on.items()}
        self.check('every option is described, on one tab', set(on) == every - panel.NOT_ROWS and all(len(set(v)) == 1 + (k in panel.TWICE) for k, v in homes.items()),
                   f'{len(every)} options; missing {sorted(every - set(on) - panel.NOT_ROWS)}, odd {[k for k, v in homes.items() if len(set(v)) != 1 + (k in panel.TWICE)]}')
        d = panel.build(lambda s: [('Some clip', True)])
        rows = [r for t in d['tabs'] for g in t['groups'] for r in g['rows'] if r.get('key')]
        out = [r['key'] for r in rows if r['kind'] in ('slider', 'hue') and not (r['default'] in r['steps'] if 'steps' in r else r['min'] <= r['default'] <= r['max'])]
        out += [r['key'] for r in rows if r['kind'] == 'choice' and r['default'] not in [c['value'] for c in r['choices']]]
        self.check('every default can be chosen on its control', not out, out or '')
        real = cfg.defaults
        try:                                       # a setting that nobody described
            cfg.defaults = lambda: {**base, 'look': {**base['look'], 'glow_test': 0.5}, 'newthing': {'on': True}}
            d = panel.build(lambda s: [])
            found = {r['key']: t['id'] for t in d['tabs'] for g in t['groups'] for r in g['rows'] if r.get('key') in ('look.glow_test', 'newthing.on')}
            self.check('a new, undescribed setting shows up by itself', found == {'look.glow_test': 'looks', 'newthing.on': 'system'}, found)
        finally:
            cfg.defaults = real
        bad = os.path.join(OUT, 'damaged.vrm')
        with open(bad, 'wb') as f:
            f.write(b'glTF' + bytes(40))
        self.check('a damaged model file is told apart', models.describe(bad).get('error'), models.describe(bad).get('error'))
        cut = os.path.join(OUT, 'cut-off.vrm')         # (its beginning is fine: only the length in its header gives it away)
        with open(os.path.join(ROOT, SAMPLE), 'rb') as f, open(cut, 'wb') as g:
            g.write(f.read()[:-200_000])
        self.check('... and one that was only half downloaded', 'cut off' in models.describe(cut).get('error', ''), models.describe(cut).get('error'))

    # --- 2 ---
    def opens(self):
        s = self.status()
        self.check('closed: no keyboard, only her body takes clicks', s.get('keyboard') == 'NONE' and s.get('region') == 1 and not s.get('panel'), s.get('keyboard'))
        x, y = hosttest.WIN[0] + 200, hosttest.WIN[1] + 130
        self.vp.click(x, y)
        self.check('closed: a click goes to the window there', wait_for(lambda: self.probe('press'), 2))
        wait_for(lambda: self.active() == self.under, 2)
        t0 = time.time()
        run(['gdbus', 'call', '--session', '--dest', f'org.kde.StatusNotifierItem-{self.pid}-1', '--object-path', '/MenuBar', '--method',
             'com.canonical.dbusmenu.Event', '16', 'clicked', '<"">', '0'], timeout=3)
        ok = wait_for(lambda: self.status().get('region') == 2, 3)
        s = self.status()
        self.check('Tray > Settings opens it: keyboard on demand, its rectangle takes clicks', ok and s['keyboard'] == 'ON_DEMAND', f"{s.get('keyboard')}, {time.time() - t0:.2f} s")
        her, p = self.boxes()
        self.check('it is beside her, whole on the screen', p and not self.overlap(her, p) and self.inside(p), f'her {her}, panel {p}')
        n, m = len(self.probe('press')), len(events('mousedown'))
        head = self.rect_of('head')
        self.vp.move(x + 5, y); self.vp.click(x, y)        # (Hyprland aims the pointer anew when it moves, as yours does)
        self.check('open: a click on it stays on it, and does not poke her', wait_for(lambda: len(events('mousedown')) > m, 2) and events('mousedown')[-1]['panel']
                   and len(self.probe('press')) == n and not events('poke'))
        self.check('a click gives it the keyboard', wait_for(lambda: self.status().get('focus'), 2))
        self.click('search')
        self.key(*'gravity')
        self.check('typing in the search field finds the setting', wait_for(lambda: self.ui('search').get('value') == 'gravity' and self.ui('slider:physics.gravity').get('found'), 2), self.ui('search').get('value'))
        self.check('... and nothing of it reached the window', not self.probe('key'))
        self.key('esc')
        self.closed('Esc closes it')
        # the keyboard goes back to the window you were in, without touching the mouse
        back = wait_for(lambda: not self.status().get('focus') and self.active() == self.under, 2)
        self.check('the window under it is the active one again', back, self.active())
        if back:
            self.key('k', to='window')
        self.check('... and gets the keys', wait_for(lambda: [e for e in self.probe('key') if e['key'] == 'k'], 2))
        self.vp.move(x + 5, y); self.vp.click(x, y)
        self.check('... and the clicks', wait_for(lambda: len(self.probe('press')) > n, 2))
        self.do('settings')
        wait_for(lambda: self.status().get('region') == 2, 3)
        self.click('close')
        self.closed('its button closes it')
        return head

    def closed(self, how):
        s = wait_for(lambda: (lambda s: s if s.get('keyboard') == 'NONE' and s.get('region') == 1 and not s.get('panel') else None)(self.status()), 3)
        self.check(f'{how}: keyboard and clicks given back', bool(s), '' if s else self.status())

    @staticmethod
    def overlap(a, b, some=12):                    # (an arm of hers may reach over its edge for a moment)
        return min(a[2], b[2]) - max(a[0], b[0]) > some and min(a[3], b[3]) - max(a[1], b[1]) > some

    def inside(self, p):
        top = 26 if self.status().get('bar') else 0
        return p[0] >= 0 and p[1] >= top and p[2] <= 1280 and p[3] <= 720

    # --- 3 ---
    def controls(self):
        self.tab('looks')
        h0, v0 = events(typ='rect')[-1]['height'], self.val('avatar.height')
        u = self.rect_of('slider:avatar.height')
        sx = lambda p: u['x'] + 8 + (u['w'] - 16) * p  # noqa: E731
        y = u['y'] + u['h'] / 2
        self.vp.move(sx(u['p']), y); self.vp.button('left', True)
        for k in range(1, 13):
            self.vp.move(sx(u['p'] + 0.02 * k), y); time.sleep(0.02)
        grew = wait_for(lambda: events(typ='rect')[-1]['height'] > h0 * 1.25, 2)
        self.check('slider: she grows while you hold it, the file waits', grew and self.val('avatar.height') == v0, f"{h0} -> {events(typ='rect')[-1]['height']} px, file {self.val('avatar.height')}")
        self.vp.move(sx(u['p'] + 0.24), y + 200)           # (the pointer may leave it while you hold it)
        self.vp.button('left', False)
        ok = wait_for(lambda: self.val('avatar.height') != v0, 2)
        v = self.val('avatar.height')
        self.check('... you let go: saved', ok and abs(v - (v0 + 0.24 * 520)) < 8, f'{v0} -> {v}')
        self.click('value:avatar.height')
        self.key('2', '3', '1', 'enter')
        self.check('a typed value', self.becomes('avatar.height', 231), self.val('avatar.height'))
        self.click('value:avatar.height')
        self.key('9', 'esc')
        self.check('Esc in a field only leaves the field', self.status().get('panel') and self.val('avatar.height') == 231)
        self.click('reset:avatar.height')
        ok = self.becomes('avatar.height', 220)
        self.click('undo')
        self.check('its reset button, and undo', ok and self.becomes('avatar.height', 231), self.val('avatar.height'))
        self.click('switch:avatar.particles')
        self.check('switch', self.becomes('avatar.particles', False))
        self.click('choice:panel.theme:light')
        self.check('choice (and the panel turns light)', self.becomes('panel.theme', 'light'))
        self.shot('light')
        self.click('choice:panel.theme:dark')
        c = self.rect_of('huebar:look.light_color')
        self.vp.drag(c['x'] + 8, c['y'] + c['h'] / 2, c['x'] + c['w'] * 0.6, c['y'] + c['h'] / 2, 200)
        ok = wait_for(lambda: self.val('look.light_color') != '#ffffff', 2)
        got = self.val('look.light_color')
        self.click('swatch:#ffe8d0')
        self.check('colour: the slider and a swatch', ok and re.fullmatch('#[0-9a-f]{6}', got) and self.becomes('look.light_color', '#ffe8d0'), got)

        self.tab('moves')
        label = next(c for c, ok in self.clips('idle') if ok)
        t0 = now_t()
        self.click('drop:clips.idle')
        wait_for(lambda: self.ui(f'item:{label}').get('found'), 2)
        item = self.ui(f'item:{label}')
        _h, p = self.boxes()
        self.check('a list opens inside the panel', item['y'] >= p[1] and item['y'] + item['h'] <= p[3] and item['x'] >= p[0] and item['x'] + item['w'] <= p[2])
        self.click(f'item:{label}')
        self.check('clip picked: saved, and she shows it', self.becomes('clips.idle', label) and wait_for(lambda: [e for e in events('do', since=t0) if e['what'] == 'stand'], 2), label)
        self.click('show:clips.emote')
        self.check('“show me” plays one', wait_for(lambda: [e for e in events('do', since=t0) if e['what'] == 'emote'], 2))

        self.tab('screen')
        self.click('add:hide.never_apps')
        self.key(*'zen', 'enter')
        ok = self.becomes('hide.never_apps', ['zen'])
        self.click('take:hide.never_apps:zen')
        self.check('word list: add and take away', ok and self.becomes('hide.never_apps', []), self.val('hide.never_apps'))
        hint = self.ui('hint:alice.test.panel')
        self.check('... suggests the windows that are open', hint.get('found'))
        t0 = now_t()
        self.page(f"hide.never_apps", ['('])
        self.check('a broken pattern is refused, the file stays as it was', wait_for(lambda: events('setting-refused', since=t0), 2) and self.val('hide.never_apps') == [],
                   (events('setting-refused', since=t0) or [{}])[-1].get('why'))

        self.tab('quick')
        self.click('preset:saver')
        ok = self.becomes('life.cursor_fps', 24) and self.val('render.fps_drag') == 72
        self.check('frame-rate preset: all rates at once', ok and wait_for(lambda: self.ui('preset:saver').get('on'), 2))
        self.click('undo')
        self.check('... undone', self.becomes('life.cursor_fps', 72) and self.val('render.fps_drag') == 144)
        # the file is the truth: edited by hand, the panel follows
        with open(lifetest.SETTINGS) as f:
            txt = f.read()
        with open(lifetest.SETTINGS, 'w') as f:
            f.write(re.sub(r'(?m)^liveliness = [\d.]+', 'liveliness = 0.4', txt))
        self.check('the file changed by hand: the panel shows it', wait_for(lambda: self.ui('value:life.liveliness').get('value') == '0.4', 3), self.ui('value:life.liveliness').get('value'))

        self.tab('looks')
        self.click('reset-tab')
        ok = self.becomes('avatar.height', 220) and self.val('avatar.particles') is True and self.val('look.light_color') == '#ffffff' and self.val('life.liveliness') == 0.4
        self.click('undo')
        self.check('reset this tab: only this tab, and undo', ok and self.becomes('avatar.height', 231) and self.val('look.light_color') == '#ffe8d0')
        self.tab('system')
        self.click('button:reset-all')
        time.sleep(0.4)
        asked = self.val('avatar.height') == 231 and 'Really' in self.ui('button:reset-all').get('text', '')
        self.click('button:reset-all')
        self.check('reset everything asks first; her model stays', asked and self.becomes('avatar.height', 220) and self.val('life.liveliness') == 1.0 and self.val('avatar.model') == self.model())
        self.click('undo')
        self.check('... undone', self.becomes('avatar.height', 231) and self.val('life.liveliness') == 0.4)
        self.page('life.liveliness', 1.0)
        self.becomes('life.liveliness', 1.0)

    def page(self, key, value):
        """a change as the panel sends it (for values no control would send)"""
        self.do(f'test:set {key} {json.dumps(value)}')

    def clips(self, state):
        defs = json.load(open(os.path.join(ROOT, 'app', 'defaults', 'animations.json')))['states'][state]
        return [(d['label'], os.path.isfile(os.path.join(ROOT, d['file']))) for d in defs if d.get('label')]

    def model(self):
        return os.path.abspath(self.a.model)

    # --- 4 ---
    def landed(self, x):
        """she stands at x: by what she says from now on (her last word may be from before she was moved)"""
        t0 = now_t()
        return wait_for(lambda: [s for s in events(typ='stats', since=t0) if s.get('state') == 'ground' and not s.get('shot') and s.get('hips') and abs(s['hips'][0] - x) < 60], 8)

    def places(self):
        for name, x in (('far right', 1180), ('far left', 90), ('in the middle', 640)):
            self.do('settings close')
            wait_for(lambda: not self.status().get('panel'), 2)
            self.do(f'test:place {x} 600')
            self.landed(x)
            self.do('settings')
            wait_for(lambda: self.status().get('region') == 2, 3)
            her, p = self.boxes()
            self.check(f'she is {name}: beside her, whole on the screen', not self.overlap(her, p) and self.inside(p), f'her {[int(v) for v in her]}, panel {[int(v) for v in p]}')
        # you drag it by its header; it stays where you put it
        h = self.rect_of('head')
        _b, p0 = self.boxes()
        self.vp.drag(h['x'] + 60, h['y'] + 8, h['x'] + 60 - 150, 3, 300)
        _b, p = self.boxes()
        self.check('dragged by its header, never off the screen', abs(p0[0] - p[0] - 150) < 12 and self.inside(p), f'{[int(v) for v in p0]} -> {[int(v) for v in p]}')
        # its new place takes the clicks, its old one doesn't
        n = len(events('mousedown'))
        self.vp.click(p[0] + 30, (p[1] + p[3]) / 2)
        self.check('... and its input area moved with it', wait_for(lambda: len(events('mousedown')) > n, 2) and events('mousedown')[-1]['panel'])
        self.do('settings close')
        self.do('hang to=bar')
        if wait_for(lambda: self.stat('state') == 'hang', 25):
            self.do('test:hold 12')
            self.do('settings')
            wait_for(lambda: self.status().get('region') == 2, 3)
            her, p = self.boxes()
            self.check('she hangs from the bar: beside her, below the bar', not self.overlap(her, p) and self.inside(p), f'her {[int(v) for v in her]}, panel {[int(v) for v in p]}')
            self.shot('hanging')
        else:
            self.check('she hangs from the bar', False, self.stat('state'))
        self.do('test:hold 0'); self.do('test:fall'); self.do('settings close')
        wait_for(lambda: self.stat('state') == 'ground', 8)
        # she is dragged onto it / away from it: it follows when you let go and are off it
        self.do('test:place 320 700'); wait_for(lambda: self.stat('state') == 'ground', 5)
        self.vp.move(1200, 60)
        self.do('settings'); wait_for(lambda: self.status().get('region') == 2, 3)
        self.do('test:place 760 600')
        ok = wait_for(lambda: self.stat('state') == 'ground' and (lambda b: not self.overlap(*b))(self.boxes()), 5)
        self.check('she comes down in front of it: it makes room', ok and self.inside(self.boxes()[1]), [[int(v) for v in b] for b in self.boxes()])

    # --- 5 ---
    def wearing(self):
        ms = events('model')
        return os.path.basename(ms[-1]['url']) if ms else None

    def cards(self):
        self.do('test:place 320 700'); wait_for(lambda: self.stat('state') == 'ground', 5)
        have = cfg.models()
        none = next((p for p, *_r in have if not self.own_picture(p)), None)
        mine = models.portrait_path(os.path.join(ROOT, none)) if none else ''
        if os.path.exists(mine):                       # (a portrait from before: away with it while the cards are read)
            os.replace(mine, mine + '.keep')
        try:
            self.cards_of(have, none, mine)
        finally:
            if os.path.exists(mine + '.keep'):
                os.replace(mine + '.keep', mine)

    def cards_of(self, have, none, mine):
        self.tab('models')
        e = wait_for(lambda: events('models'), 8)
        self.check('a card for every model in models/', e and e[-1]['count'] == len(have) and all(self.ui(f'model:{p}').get('found') for p, _t, _a in have), f'{len(have)}')
        self.check('... with the pictures from the files', e[-1]['pictures'] >= sum(1 for p, *_r in have if self.own_picture(p)), f"{e[-1]['pictures']} of {len(have)}")
        self.check('the one she wears is marked', self.ui(f'model:{self.a.model}').get('on'))
        self.shot('models')
        if none:
            t0 = now_t()
            self.click(f'model:{none}')
            ok = wait_for(lambda: self.wearing() == os.path.basename(none), 25)
            self.check('a click changes her model', ok and self.becomes('avatar.model', none), self.wearing())
            self.vp.move(1200, 60)
            ok = wait_for(lambda: events('portrait', since=t0), 40)
            self.check('its file has no picture: she gets a portrait', ok and os.path.getsize(mine) > 3000, none)
            time.sleep(0.5)
            self.shot('portrait')
        t0 = now_t()
        self.page('avatar.model', os.path.join(OUT, 'damaged.vrm'))
        ok = wait_for(lambda: [e for e in events(typ='error', since=t0) if e.get('where') == 'model'], 6)
        self.check('a damaged model: she keeps the one she has', ok and self.stat('state'), ok[0]['msg'][:80] if ok else 'no word about it')
        self.page('avatar.model', self.model())
        wait_for(lambda: self.wearing() == os.path.basename(self.a.model), 25)

    @staticmethod
    def own_picture(path):
        return os.path.isfile(os.path.join(models.CACHE, models.key(os.path.join(ROOT, path)) + '.png'))

    # --- 6 ---
    def gone(self):
        self.do('settings')
        wait_for(lambda: self.status().get('region') == 2, 3)
        self.do('hide')
        s = wait_for(lambda: (lambda s: s if not s.get('shown') else None)(self.status()), 3) or {}
        self.check('hidden while it is open: keyboard and clicks given back', s.get('keyboard') == 'NONE' and s.get('region') == 0 and not s.get('panel'), s.get('keyboard'))
        self.do('show')
        s = wait_for(lambda: (lambda s: s if s.get('shown') else None)(self.status()), 3) or {}
        self.check('... shown again: closed', s.get('keyboard') == 'NONE' and s.get('region') == 1 and not s.get('panel'))
        self.do('hide'); wait_for(lambda: not self.status().get('shown'), 3)
        self.do('settings tab=life')
        self.check('asked for while she is hidden: both come', wait_for(lambda: (lambda s: s.get('shown') and s.get('region') == 2)(self.status()), 4))

    def crash(self):
        """(last: her page is a new one after it)"""
        unit = run(['systemctl', '--user', 'show', '-p', 'ControlGroup', '--value', self.unit]).stdout.strip()
        kids = open(f'/sys/fs/cgroup{unit}/cgroup.procs').read().split() if unit else []
        mine = [int(p) for p in kids if os.path.basename(open(f'/proc/{p}/cmdline').read().split('\0')[0]) == 'WebKitWebProcess']      # (not its sandbox)
        if not mine:
            self.check('her page process is found', False); return
        self.do('settings'); wait_for(lambda: self.status().get('region') == 2, 3)
        os.kill(mine[0], signal.SIGKILL)
        s = wait_for(lambda: (lambda s: s if s.get('keyboard') == 'NONE' else None)(self.status()), 5)
        self.check('her page crashes while it is open: keyboard and clicks given back', bool(s) and not s['panel'] and s['region'] == 0, self.status().get('keyboard'))
        s = wait_for(lambda: (lambda s: s if s.get('page') and s.get('region') == 1 else None)(self.status()), 15)
        self.check('... she comes back by herself, the panel stays closed', bool(s) and not s['panel'] and s['keyboard'] == 'NONE')

    # --- 7 ---
    def speed(self):
        """the cursor moves near her head for a few seconds (her most expensive case), without and with the panel"""
        self.do('settings close')
        self.do('test:place 320 700'); wait_for(lambda: self.stat('state') == 'ground', 5)
        got = {}
        for name in ('closed', 'open', 'closed again', 'open again'):
            self.do('settings' if name.startswith('open') else 'settings close')
            wait_for(lambda: self.status().get('region') == (2 if name.startswith('open') else 1), 3)
            h = self.stat('head') or [320, 480]
            end = time.time() + 6.5
            t0, k = None, 0
            while time.time() < end:
                self.vp.move(max(5, h[0] - 170 + 60 * (k % 40) / 40), 300 + 2 * (k % 60)); k += 1
                time.sleep(0.016)
                if t0 is None and end - time.time() < 5.2:
                    t0 = now_t()
            s = [x for x in events(typ='stats', since=t0)]
            got[name] = (sum(x['fps'] for x in s) / len(s), sorted(x['p99'] for x in s)[len(s) // 2], sorted(x['jsMsP50'] for x in s)[len(s) // 2])
        off = (got['closed'][0] + got['closed again'][0]) / 2
        on = (got['open'][0] + got['open again'][0]) / 2
        self.check('the panel costs her no frames', on > off * 0.95, ', '.join(f'{n}: {f:.0f} fps, p99 {p:.0f} ms, js {j:.1f} ms' for n, (f, p, j) in got.items()))

    def shots(self):
        for theme in ('dark', 'light'):
            self.page('panel.theme', theme); self.becomes('panel.theme', theme)
            for t, *_r in panel.TABS:
                self.tab(t); time.sleep(0.3); self.shot(f'{theme}-{t}')
        self.page('panel.theme', 'dark')

    def main(self):
        os.makedirs(OUT, exist_ok=True)
        print('== Alice settings panel test', flush=True)
        self.static()
        if self.a.static:
            ok = all(self.results)
            print(f"== {'PASS' if ok else 'FAIL'} ({sum(self.results)}/{len(self.results)}, part 1 only)")
            return 0 if ok else 1
        before, cur = self.active(), json.loads(run(['hyprctl', '-j', 'cursorpos']).stdout or '{"x":640,"y":60}')
        if os.path.exists(PROBE):
            os.remove(PROBE)
        self.vp, self.kb = VirtualPointer(), VirtualKeyboard()
        try:
            self.start()
            s = wait_for(lambda: self.status(), 10)
            self.do('settings')                            # (asked for before her page is there)
            self.check('(her page is still loading)', s and not s['page'])
            early = wait_for(lambda: events('panel'), 30)
            self.check('asked for while she still loads: opens as soon as she is there', early and self.status().get('region') == 2)
            self.do('settings close')
            if not wait_for(lambda: events('clips'), 40):
                raise RuntimeError('her page never loaded')
            x, y, w, h = hosttest.WIN
            self.windowed(x, y, w, h)
            steps = {'opens': self.opens, 'controls': self.controls, 'places': self.places, 'cards': self.cards, 'gone': self.gone, 'shots': self.shots, 'speed': self.speed}
            only = self.a.only.split(',') if self.a.only else [s for s in steps if s != 'shots' or self.a.shots]
            for s in only:
                self.do('settings' if s != 'opens' else 'settings close')
                wait_for(lambda: self.status().get('region') == (2 if s != 'opens' else 1), 3)
                steps[s]()
            self.loop('all of that')
            errs = [e for e in events(typ='error') if e.get('where') != 'model']
            self.check('no errors in her log', not errs, [f"{e.get('where')}: {e.get('msg')}"[:200] for e in errs[:3]] if errs else '')
            self.crash()
        except (RuntimeError, IndexError, KeyError, TypeError, AttributeError, StopIteration) as e:
            self.check('test ran to the end', False, f'{type(e).__name__}: {e}')
        finally:
            for u in reversed(self.units):
                self.stop(u)
            self.vp.move(cur['x'], cur['y'])
            if before:
                run(['hyprctl', 'dispatch', f'hl.dsp.focus({{ window = "address:{before}" }})'])
        ok = all(self.results)
        print(f"== {'PASS' if ok else 'FAIL'} ({sum(self.results)}/{len(self.results)})")
        return ok

    def windowed(self, x, y, w, h):
        """this test's window under the panel, logging to PROBE"""
        cls = 'alice.test.panel'
        run(['hyprctl', 'eval', f'hl.window_rule({{ name = "alice-test-panel", match = {{ class = "^(alice\\\\.test\\\\.panel)$" }}, no_initial_focus = true, float = true, move = {{ {x}, {y} }}, size = {{ {w}, {h} }} }})'])
        unit = f'alice-hw1-{os.getpid()}'
        self.units.append(unit)
        run(['systemd-run', '--user', '--collect', '--quiet', f'--unit={unit}', f'-pStandardOutput=append:{PROBE}', 'python3', os.path.join(ROOT, 'spike', 'tools', 'probe.py'), '900', cls])
        c = wait_for(lambda: hosttest.clients(cls), 8)
        if not c:
            raise RuntimeError('the test window did not open')
        self.under = c[0]['address']
        c = hosttest.clients(cls)[0]
        if self.under not in self.health_windows() or c['at'] != [x, y]:      # (or the clicks would land in your windows)
            raise RuntimeError(f"the test window is not where it should be: {c['at']} on {c['workspace'].get('name')}")

    @staticmethod
    def health_windows():
        return hosttest.health.desktop_windows()


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--model', default='models/mate-engine/lazuli.vrm' if os.path.isfile(os.path.join(ROOT, 'models/mate-engine/lazuli.vrm')) else SAMPLE)
    ap.add_argument('--root', default=ROOT)
    ap.add_argument('--shots', action='store_true')
    ap.add_argument('--static', action='store_true', help='only what is on the panel (part 1): without her, no pointer, no keys')
    ap.add_argument('--only', help='steps, e.g. controls,places (opens, controls, places, cards, gone, shots, speed)')
    sys.exit(0 if PanelTest(ap.parse_args()).main() else 1)
