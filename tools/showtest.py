#!/usr/bin/env python3
"""Show her moves live, for judging them by eye. The rules for it: docs/conventions.md, "Live tests".

    python3 tools/showtest.py walk [--only right,left,short,poke] [--no-countdown]
    python3 tools/showtest.py hair [--only stand,walk,turn,jump]           today and new, one after the other

    python3 tools/showtest.py fix                                           before and after, on three models: hair, and her hands with a made-up cursor (a white dot)

A 10 s countdown (notifications) to switch to an empty workspace; then a copy of her with your own settings (your Alice should be
off) does every move three times: twice at normal speed, once in slow motion. A speech bubble says what comes. No mouse, no
keyboard, no windows. The bottom of the screen is recorded to spike/results/showtest/ (git-ignored)."""
import argparse, os, re, signal, subprocess, sys, time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import lifetest  # noqa: E402
from lifetest import events, run, wait_for  # noqa: E402

OUT = os.path.join(ROOT, 'spike', 'results', os.environ.get('SHOWTEST_OUT', 'showtest'))
LOG, SETTINGS = os.path.join(OUT, 'alice.jsonl'), os.path.join(OUT, 'settings.toml')
lifetest.OUT, lifetest.LOG, lifetest.SETTINGS = OUT, LOG, SETTINGS
SLOW = 0.35
GHOST = os.environ.get('ALICE_GHOST') == '1'         # a rehearsal: nothing to see, nothing recorded
# name: (what the bubble says, where she starts (share of the screen's width), [(seconds after the last one, command)], how long)
SHOWS = {'walk': {
    'right': ('To the right', 0.3, [(0, 'test:walk {w}')], 5.5),
    'left': ('To the left', 0.7, [(0, 'test:walk -{w}')], 5.5),
    'short': ('Just a little step', 0.5, [(0, 'test:walk 45')], 2.0),
    'poke': ('Poked while I turn', 0.5, [(0, 'stroll dir=right'), (0.8, 'test:click')], 2.5),
}, 'hair': {
    'stand': ('Standing', 0.5, [], 5),
    'walk': ('Walk and stop', 0.35, [(0, 'test:walk 260')], 5.6),
    'turn': ('Turn round', 0.5, [(0, 'test:walk 110'), (2.6, 'test:walk -110')], 4.4),
    'jump': ('Jump and land', 0.5, [(0, 'test:jump 60')], 3),
}}
# what is compared, one after the other: (what the bubble adds, command)
VERSIONS = {'hair': [('today', 'test:springs today'), ('new', 'test:springs new')]}
SLOW_TOO = {'stand': False}                          # (nothing to see in slow motion)


# 'fix': (model, what the bubble says, what to do, how long)
FIX_MODELS = ['raiden-formal-dress.vrm', 'green-hair-hat-girl.vrm', 'mate-engine/aldina.vrm']
FIX = [('Hair: walk and stop', 0.35, 'test:walk 260', 6.2), ('Hair: jump and land', 0.5, 'test:jump 60', 3.4),
       ('Hands: the cursor circles me', 0.5, 'test:arms show all', 6.2), ('Hands: take my hand and lead it across me', 0.5, 'test:arms show lead', 8.8)]


def note(text, ms=1500):
    run(['notify-send', '-a', 'Alice (test)', '-t', str(ms), '-h', 'string:x-canonical-private-synchronous:alice-show', 'Alice', text], timeout=2)


class Show:
    unit = f'alice-show-{os.getpid()}'

    def do(self, what):
        run(['gdbus', 'call', '--session', '--dest', 'dev.alice.' + re.sub(r'[^A-Za-z0-9_]', '_', self.unit), '--object-path',
             '/dev/alice/Control', '--method', 'dev.alice.Control.Do', what], timeout=3)

    def start(self, model=None):
        os.makedirs(OUT, exist_ok=True)
        if os.path.exists(LOG):
            os.remove(LOG)
        mine = os.path.expanduser('~/.config/alice/settings.toml')
        with open(mine if os.path.exists(mine) else os.path.join(ROOT, 'app', 'defaults', 'settings.toml')) as f:
            txt = f.read()
        for k, v in {'wander': 'false', 'hotkey': '""', 'intro': 'false', 'random_messages': 'false', 'hand_holding': 'false', 'glances': 'false', 'look_at_cursor': 'false',
                     'night_start': '0', 'night_end': '0', 'to_music': 'false'}.items():
            txt = re.sub(rf'(?m)^{k} = [^#\n]*', f'{k} = {v} ', txt)
        txt = re.sub(r'(?m)^walk = ""', 'walk = "Walk (Mate Engine)"', txt)              # (else one of several walks, by chance)
        if model:
            txt = re.sub(r'(?m)^model = [^#\n]*', f'model = "models/{model}" ', txt); txt = re.sub(r'(?m)^idle = "[^"]*"', 'idle = "Natural standing (Booth)"', txt)
        with open(SETTINGS, 'w') as f:
            f.write(txt)
        run(['systemd-run', '--user', '--collect', '--quiet', f'--unit={self.unit}', *lifetest.IGPU, f'--setenv=ALICE_LOG={LOG}', f'--setenv=ALICE_SETTINGS={SETTINGS}',
             f'--setenv=ALICE_UNIT={self.unit}',
             *(['--setenv=ALICE_GHOST=1'] if GHOST else []), 'python3', os.path.join(ROOT, 'app', 'run.py')])

    # one model after the other, each move with the old way and the new one
    def fix(self, a):
        path, rec, bad, t0 = os.path.join(OUT, time.strftime('fix-%H%M%S.mp4')), None, 0, time.time()
        try:
            for left in range(0 if a.no_countdown else 10, 0, -1):
                note(f'Live test in {left} s: switch to an empty workspace'); print(left, end=' ', flush=True); time.sleep(max(0, t0 + 11 - left - time.time()))
            print(flush=True)
            for m in [m for m in FIX_MODELS if not a.only or any(o in m for o in a.only.split(','))]:
                self.unit = f'alice-show-{os.getpid()}-{FIX_MODELS.index(m)}'; self.start(m)
                if not wait_for(lambda: events('clips'), 40):
                    raise RuntimeError(f'{m} did not load')
                w, h = events('webgl')[0]['css']
                if not rec and not GHOST:
                    rec = subprocess.Popen(['wf-recorder', '-y', '-g', f'0,{int(h * 0.04)} {w}x{h - int(h * 0.04)}', '-r', '72', '-c', 'libx264', '-p', 'preset=ultrafast', '-p', 'crf=20', '-x', 'yuv420p', '-f', path], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                time.sleep(1.5); print(m, flush=True)
                for says, x, cmd, secs in FIX:
                    for how in ('before', 'after'):
                        self.do(f'test:springs {how}'); self.do(f'test:place {w * x:.0f} {h - 1}'); self.do('test:hold 60'); time.sleep(0.6)
                        self.do(f'say text="{how.upper()}. {says}"'); print(f'  {how.upper()}. {says}', flush=True); time.sleep(2.2)
                        self.do(cmd); time.sleep(secs)
                errs = events(typ='error'); bad += len(errs); run(['systemctl', '--user', 'stop', self.unit], timeout=10)
                print(f'  errors: {len(errs)}, hand: {[e.get("state") for e in events("hand")]}', *[str(e.get('msg'))[:200] for e in errs[:3]], flush=True)
        finally:
            if rec:
                rec.send_signal(signal.SIGINT); rec.wait(10)
            run(['systemctl', '--user', 'stop', self.unit], timeout=10)
        print(f'errors: {bad}, {time.time() - t0:.0f} s')
        if not GHOST:
            note('Live test done', 3000); print(f'mpv --loop-file=inf {path}')

    def main(self, a):
        if a.show == 'fix':
            return self.fix(a)
        shows = SHOWS[a.show]
        names = a.only.split(',') if a.only else list(shows)
        t0, rec = time.time(), None
        path = os.path.join(OUT, time.strftime(f'{a.show}-%H%M%S.mp4'))
        try:
            if not a.no_countdown:
                for left in range(10, 0, -1):
                    note(f'Live test in {left} s: switch to an empty workspace'); print(left, end=' ', flush=True)
                    if left == 3:
                        self.start()                            # (she takes a few seconds to load)
                    time.sleep(max(0, t0 + 11 - left - time.time()))
                print(flush=True)
            else:
                self.start()
            if not wait_for(lambda: events('clips'), 40):
                raise RuntimeError('she did not load')
            w, h = events('webgl')[0]['css']
            top = int(h * (0.04 if a.show == 'hair' else 0.45))
            rec = None if GHOST else subprocess.Popen(['wf-recorder', '-y', '-g', f'0,{top} {w}x{h - top}', '-r', '72', '-c', 'libx264', '-p', 'preset=ultrafast', '-p', 'crf=20', '-x', 'yuv420p', '-f', path],
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            time.sleep(1)
            for name in names:
                says, x, steps, secs = shows[name]
                for n, (how, first) in [(n, v) for n in (1, 2, 3) for v in VERSIONS.get(a.show, [('', '')])]:
                    k = SLOW if n == 3 and SLOW_TOO.get(name, True) else 1
                    if first:
                        self.do(first)
                    what = f'{how.upper()}. {says}' if how else says
                    self.do(f'test:place {w * x:.0f} {h - 1}'); self.do('test:hold 60')
                    time.sleep(0.6)
                    self.do(f'say text="{what}: {n} of 3{", slow motion" if k != 1 else ""}"')
                    print(f'  {what}: {n} of 3{" (slow motion)" if k != 1 else ""}', flush=True)
                    time.sleep(2.2 if how else 3.2)
                    self.do(f'test:slow {k}')
                    for wait, cmd in steps:
                        time.sleep(wait / k)
                        if cmd.startswith('stroll'):
                            self.do('test:hold 0')
                        self.do(cmd.format(w=int(w * 0.36)))
                    time.sleep(secs / k)
                    self.do('test:slow 1')
            if a.show == 'hair' and not a.only and not GHOST:         # the model check, to look at (the panel takes the keyboard while it is open)
                print('  The Models tab: 9 s', flush=True)
                self.do('settings tab=models'); time.sleep(9); self.do('settings close')
            errs = events(typ='error')
            print(f'errors: {len(errs)}', *[str(e.get('msg'))[:200] for e in errs[:3]])
        finally:
            if rec:
                rec.send_signal(signal.SIGINT); rec.wait(10)
            run(['systemctl', '--user', 'stop', self.unit], timeout=10)
        if not GHOST:
            note('Live test done', 3000)
            print(f'mpv --loop-file=inf {path}')


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('show', choices=[*SHOWS, 'fix']); ap.add_argument('--only', default=''); ap.add_argument('--no-countdown', action='store_true')
    Show().main(ap.parse_args())
