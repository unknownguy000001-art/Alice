#!/usr/bin/env python3
"""Host test: is everything around her body alive? The tray icon, the windows, the settings file, the main loop.

    python3 tools/hosttest.py [--model models/x.vrm] [--root DIR]     DIR: another checkout of this repo (to compare)

1. She starts while a window waits on a special workspace (Hyprland 0.57 gives those no id: on 2026-12-20 that ended
   her start half-way: no tray, no windows, no settings watcher). The bar must list her icon, she must see every window
   Hyprland shows, notice a new one, stand on it, hang from it and ride it, see the special workspace while it is shown.
2. She starts while Noctalia doesn't answer (a socket that accepts nothing): her main loop must not wait for it.
   A music player that starts is heard meanwhile.
3. Her process is frozen for a second: the stall has to be noticed (or this test would prove nothing).

Opens two small windows of its own; your windows and your Alice are left alone."""
import argparse, json, os, re, signal, socket, subprocess, sys, time, wave

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.join(ROOT, 'tools'), os.path.join(ROOT, 'app')]
import lifetest  # noqa: E402
import check as health  # noqa: E402
from lifetest import events, now_t, wait_for, run, IGPU  # noqa: E402
from gi.repository import Gio, GLib  # noqa: E402

OUT = os.path.join(ROOT, 'spike', 'results', 'hosttest')
lifetest.OUT, lifetest.LOG, lifetest.SETTINGS = OUT, os.path.join(OUT, 'alice.jsonl'), os.path.join(OUT, 'settings.toml')
WIN = (420, 400, 420, 220)
SPECIAL = 'alicetest'
LATE = 0.25                      # s: more than this and dragging her, the tray or a window under her feels stuck


def clients(cls):
    return [c for c in json.loads(run(['hyprctl', '-j', 'clients']).stdout or '[]') if c.get('class') == cls]


class Host:
    def __init__(self, a):
        self.a, self.results, self.units = a, [], []
        self.bus = Gio.bus_get_sync(Gio.BusType.SESSION)

    def check(self, name, ok, detail=''):
        self.results.append(bool(ok))
        print(f"  {'PASS' if ok else 'FAIL'}  {name}" + (f'   ({detail})' if detail != '' else ''), flush=True)

    def start(self, **env):
        """her process; returns as soon as it runs (her page still loads)"""
        for f in ('alice.jsonl', 'alice.out'):
            if os.path.exists(os.path.join(OUT, f)):
                os.remove(os.path.join(OUT, f))
        with open(os.path.join(ROOT, 'app', 'defaults', 'settings.toml')) as f:
            txt = f.read().replace('wander = true', 'wander = false').replace('hotkey = "SUPER + ALT + A"', 'hotkey = ""')
        txt = txt.replace('night_start = 23', 'night_start = 0').replace('night_end = 7', 'night_end = 0').replace('intro = true', 'intro = false')
        if self.a.model:
            txt = txt.replace('model = "models/samples/VRM1_Constraint_Twist_Sample.vrm"', f'model = "{os.path.abspath(self.a.model)}"')
        with open(lifetest.SETTINGS, 'w') as f:
            f.write(txt)
        self.unit = f'alice-ht{len(self.units)}-{os.getpid()}'
        self.units.append(self.unit)
        run(['systemd-run', '--user', '--collect', '--quiet', f'--unit={self.unit}', *IGPU, f'-pStandardOutput=append:{OUT}/alice.out',
             f'-pStandardError=append:{OUT}/alice.out', f'--setenv=ALICE_LOG={lifetest.LOG}', f'--setenv=ALICE_SETTINGS={lifetest.SETTINGS}',
             f'--setenv=ALICE_UNIT={self.unit}', *[f'--setenv={k}={v}' for k, v in env.items()],
             'python3', os.path.join(self.a.root, 'app', 'run.py')])
        st = wait_for(lambda: events(typ='start'), 10)
        if not st:
            raise RuntimeError('she did not start')
        self.pid = st[0]['pid']

    def stop(self, unit):
        run(['systemctl', '--user', 'stop', unit], timeout=10)

    def status(self):
        try:
            s, took = health.status(self.bus, self.unit)
            return {**s, 'took': took}
        except GLib.Error:
            return {}

    def do(self, what):
        run(['gdbus', 'call', '--session', '--dest', 'dev.alice.' + re.sub(r'[^A-Za-z0-9_]', '_', self.unit), '--object-path',
             '/dev/alice/Control', '--method', 'dev.alice.Control.Do', what], timeout=3)

    def window(self, n, rule):
        """a window of this test (the click probe) under its own runtime-only rule: its address"""
        cls = f'alice.test.host{n}'
        run(['hyprctl', 'eval', 'hl.window_rule({ name = "alice-test-host%d", match = { class = "^(alice\\\\.test\\\\.host%d)$" }, '
             'no_initial_focus = true, %s })' % (n, n, rule)])
        unit = f'alice-hw{n}-{os.getpid()}'
        self.units.append(unit)
        run(['systemd-run', '--user', '--collect', '--quiet', f'--unit={unit}', 'python3', os.path.join(ROOT, 'spike', 'tools', 'probe.py'), '180', cls])
        c = wait_for(lambda: clients(cls), 8)
        if not c:
            raise RuntimeError(f'test window {n} did not open')
        return unit, c[0]

    def sees(self, addr, yes=True, timeout=2.0):
        """seconds until she knows (or no longer knows) this window; None: never"""
        t = time.time()
        return round(time.time() - t, 2) if wait_for(lambda: (addr in self.status().get('windows', [])) == yes and self.status(), timeout) else None

    def loop(self, what):
        s = self.status()
        self.check(f'{what}: her main loop never waits', s and s['late'] < LATE and not s['stalls'],
                   f"at most {s['late'] * 1000:.0f} ms late (at {s['late_at']} s), {s['stalls']} stalls, answers in {s['took'] * 1000:.0f} ms" if s else 'no answer')

    def special(self):
        _u, hidden = self.window(1, f'workspace = "special:{SPECIAL} silent"')
        self.check('a window waits on a special workspace without an id', 'id' not in hidden['workspace'], hidden['workspace'])
        self.start()
        self.check('the bar lists her tray icon', wait_for(lambda: health.tray_shown(self.bus, self.pid), 6))
        s = self.status()
        real = health.desktop_windows()
        self.check('she sees every window on the screen, not the hidden one', s and set(s['windows']) == real and hidden['address'] not in real,
                   f"{len(s.get('windows', []))} of {len(real)}")
        x, y, w, h = WIN
        unit, c = self.window(2, f'float = true, move = {{ {x}, {y} }}, size = {{ {w}, {h} }}')
        t = self.sees(c['address'])
        self.check('a new floating window: noticed', t is not None, f'{t} s')
        if not wait_for(lambda: events('clips'), 40):
            raise RuntimeError('her page never loaded')
        self.do(f"go_to {c['address']}")
        self.check('she gets onto it', wait_for(lambda: self.status().get('on') == c['address'] and abs(self.rect()[1] - y) < 30 and self.state() == 'ground', 20), self.rect())
        time.sleep(1)                                      # (she has landed: her box is still)
        a = self.rect()
        run(['hyprctl', 'dispatch', f"hl.dsp.window.move({{ x = -90, y = 40, relative = true, window = \"address:{c['address']}\" }})"])
        ok = wait_for(lambda: abs(self.rect()[0] - a[0] + 90) < 14 and abs(self.rect()[1] - a[1] - 40) < 14, 3)
        self.check('the window moves: she rides it', ok, f'{a} -> {self.rect()}')
        self.do(f"hang to={c['address']}")
        self.check('she hangs from its edge', wait_for(lambda: self.state() == 'hang' and self.status().get('on') == c['address'], 20), self.state())
        toggle = ['hyprctl', 'dispatch', f'hl.dsp.workspace.toggle_special("{SPECIAL}")']
        r = run(toggle)
        t = self.sees(hidden['address'])
        self.check('the special workspace is shown: she sees its window', t is not None, f'{t} s' if t is not None else r.stdout.strip())
        run(toggle)
        self.check('... and hidden again: gone', self.sees(hidden['address'], False) is not None)
        self.stop(unit)
        self.check('the window closes: gone, she lets go', self.sees(c['address'], False) is not None and wait_for(lambda: self.status().get('on') == 'floor', 8),
                   self.status().get('on'))
        t0 = now_t()
        with open(lifetest.SETTINGS, 'a') as f:
            f.write('\n')
        self.check('settings file saved: read again', wait_for(lambda: events('settings-reloaded', since=t0), 3))
        self.loop('normal')
        out = open(os.path.join(OUT, 'alice.out'), errors='replace').read()
        errs = events(typ='error')
        self.check('no errors, in her log or printed', not errs and 'Traceback' not in out, errs[0].get('msg') if errs else out.count('Traceback') or '')

    def silent(self):
        path = os.path.join(OUT, 'noctalia.sock')
        if os.path.exists(path):
            os.remove(path)
        srv = socket.socket(socket.AF_UNIX)
        srv.bind(path); srv.listen(2)                      # nobody accepts: the first wait, then the queue is full
        try:
            self.start(ALICE_NOCTALIA_SOCK=path)
            wait_for(lambda: self.status().get('page'), 20)
            slow = 0.0
            t0 = time.time()
            while time.time() - t0 < 4:                    # (her bar poll asks 16 times meanwhile)
                slow = max(slow, self.status().get('took', 9))
                time.sleep(0.05)
            self.check('Noctalia never answers: she still does', slow < LATE, f'slowest {slow * 1000:.0f} ms')
            self.check('... and sees the windows', set(self.status().get('windows', ['?'])) == health.desktop_windows())
            self.music()
            self.loop('Noctalia never answers')
        finally:
            srv.close()
            os.remove(path)

    def music(self):
        """a music player starts and stops (silence, under the name of one): heard through pactl"""
        path = os.path.join(OUT, 'silence.wav')
        with wave.open(path, 'wb') as f:
            f.setnchannels(1); f.setsampwidth(2); f.setframerate(44100); f.writeframes(bytes(2 * 44100 * 20))
        p = subprocess.Popen(['paplay', '--client-name=cmus', path])
        on = wait_for(lambda: [e for e in events('music-state') if e['playing']], 5)
        p.terminate(); p.wait()
        off = wait_for(lambda: [e for e in events('music-state') if not e['playing']], 5)
        self.check('a music player starts and stops: she knows', on and off, f"{[(e['playing'], e['app']) for e in events('music-state')]}")

    def frozen(self):
        os.kill(self.pid, signal.SIGSTOP)                  # (this test's own Alice, still running from before)
        time.sleep(1.0)
        os.kill(self.pid, signal.SIGCONT)
        s = wait_for(lambda: (lambda s: s if s.get('stalls') else None)(self.status()), 3) or {}
        self.check('frozen for 1 s on purpose: the stall is noticed', s.get('stalls') and s['late'] > 0.7, f"{s.get('late')} s late")

    def rect(self):
        r = events(typ='rect')[-1]
        return r['x'] + r['width'] / 2, r['y'] + r['height']

    def state(self):
        s = events(typ='stats')
        return s[-1]['state'] if s else None

    def main(self):
        os.makedirs(OUT, exist_ok=True)
        print('== Alice host test', flush=True)
        try:
            self.special()
            self.stop(self.unit)
            self.silent()
            self.frozen()
        except (RuntimeError, IndexError) as e:
            self.check('test ran to the end', False, e)
        finally:
            for u in reversed(self.units):
                self.stop(u)
        ok = all(self.results)
        print(f"== {'PASS' if ok else 'FAIL'} ({sum(self.results)}/{len(self.results)})")
        return ok


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--model')
    ap.add_argument('--root', default=ROOT)
    sys.exit(0 if Host(ap.parse_args()).main() else 1)
