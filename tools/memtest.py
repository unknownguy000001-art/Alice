#!/usr/bin/env python3
"""Her memory: at the start, while she idles, and after switching models again and again.

    python3 tools/memtest.py [--idle 240] [--switches 5] [--more 5] [--settle 60] [--a MODEL] [--b MODEL] [--app DIR]
    python3 tools/memtest.py --resize [--a MODEL]         the mouse wheel and the Size slider instead

A test instance with its own unit, settings and log: your Alice and your settings.toml are not touched, and the mouse
is never moved. Models are switched the way the tray does it: a click on Tray > Model > ... sent over D-Bus, so the host
writes `[avatar] model` into the (test) settings file and her page gets the new settings.

It switches a -> b -> a -> b ..., so the same model is compared with itself: what it needs the 1st, 2nd and 3rd time.
`--more` goes on after that: memory that stops growing is garbage not collected yet, memory that keeps growing is a leak.

--resize: what does she need at 600 px, and how much more while her size changes: the slider dragged up and down, the wheel
turned fast and notch by notch (made inside her page). At most 150 MB more than at 600 px.

Per sample: RSS and PSS of every process (PSS shares out memory that several processes use, so it can be added up), the
GPU memory each one holds (the Intel GPU has none of its own: it is RAM, and it is not in RSS or PSS), and what systemd
counts for the whole unit (its "memory peak": that, plus files kept in the cache)."""
import argparse, collections, json, os, re, subprocess, sys, threading, time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import copies  # noqa: E402
OUT = os.path.join(ROOT, 'spike', 'results', 'memtest')
LOG = os.path.join(OUT, 'alice.jsonl')
SETTINGS = os.path.join(OUT, 'settings.toml')
MODEL_BASE = 300                                  # tray.py: Model > n has the id MODEL_BASE + n
MB = 1024 * 1024
sys.path.insert(0, os.path.join(ROOT, 'app'))
from alice import memory  # noqa: E402


def run(cmd):
    return subprocess.run(copies.ready(cmd), capture_output=True, text=True)


def read(p, default=''):
    try:
        with open(p) as f:
            return f.read()
    except OSError:
        return default


def events(kind=None, typ=None):
    out = []
    for line in read(LOG).splitlines():
        try:
            e = json.loads(line)
        except ValueError:
            continue
        if (not typ or e.get('type') == typ) and (not kind or e.get('kind') == kind):
            out.append(e)
    return out


def wait_for(what, n, secs=60):
    """Until her log has n events of this kind (no fixed sleeps)."""
    end = time.time() + secs
    while time.time() < end:
        if len(events(what)) >= n:
            return True
        time.sleep(0.2)
    raise SystemExit(f'no "{what}" event no. {n} within {secs} s; her errors: {events(typ="error")[-3:]}')


class Meter:
    def __init__(self, unit):
        self.cg = '/sys/fs/cgroup' + run(['systemctl', '--user', 'show', '-P', 'ControlGroup', unit]).stdout.strip()
        self.t0, self.rows, self.label, self.every = time.time(), [], 'start', 5
        self.lock, self.stopped = threading.Lock(), False

    def pids(self):
        return [int(p) for p in read(self.cg + '/cgroup.procs').split()]

    def sample(self, label=None):
        procs = {}
        for pid in self.pids():
            name = os.path.basename(read(f'/proc/{pid}/cmdline').split('\0')[0]) or '?'
            if name.startswith('python'):
                name = 'host'
            procs.setdefault(name, collections.Counter()).update(memory.process(pid) or {'rss': 0, 'pss': 0, 'gpu': 0, 'unreadable': 1})
        st = dict(l.split() for l in read(self.cg + '/memory.stat').splitlines())
        row = {'t': round(time.time() - self.t0, 1), 'label': label or self.label,
               'procs': {n: {k: round(v) for k, v in p.items()} for n, p in procs.items()},
               'unit': round(int(read(self.cg + '/memory.current', '0')) / MB), 'unit_peak': round(int(read(self.cg + '/memory.peak', '0')) / MB),
               **{k: round(int(st.get(k, 0)) / MB) for k in ('anon', 'file', 'shmem')}}
        row['file'] -= row['shmem']                    # (the kernel counts shared memory, so GPU buffers too, as files)
        for k in ('rss', 'pss', 'gpu'):
            row[k] = sum(p[k] for p in row['procs'].values())
        with self.lock:
            self.rows.append(row)
        return row

    def maps(self, name='WebKitWebProcess', top=12):
        """What the memory of this process is made of: PSS per kind of mapping."""
        c = collections.Counter()
        for pid in self.pids():
            if name not in read(f'/proc/{pid}/cmdline').split('\0')[0]:
                continue
            what = ''
            for line in read(f'/proc/{pid}/smaps').splitlines():
                m = re.match(r'^[0-9a-f]+-[0-9a-f]+ \S+ \S+ \S+ \d+\s*(.*)$', line)
                if m:
                    what = m.group(1) or 'anonymous (no name)'
                    what = 'libraries' if '.so' in what else re.sub(r'[0-9a-f]{6,}|\d{3,}', '#', what)
                elif line.startswith('Pss:'):
                    c[what] += int(line.split()[1]) / 1024
        return {k: round(v) for k, v in c.most_common(top) if v >= 1}

    def loop(self):
        while not self.stopped:
            self.sample()
            time.sleep(self.every)


def show(tag, r):
    web = {n: p for n, p in r['procs'].items()}
    parts = '  '.join(f"{n.replace('WebKit', '').replace('Process', '')} {p['rss']}/{p['pss']}/{p['gpu']}" for n, p in sorted(web.items(), key=lambda q: -q[1]['pss']) if p['pss'] > 5)
    print(f"{r['t']:6.0f} s  {tag:34s} RSS {r['rss']:5d}  PSS {r['pss']:5d}  GPU {r['gpu']:5d}  | unit {r['unit']:5d} "
          f"(anon {r['anon']}, shmem {r['shmem']}, file {r['file']}; peak {r['unit_peak']})  | rss/pss/gpu: {parts}", flush=True)


def resize(meter, unit, mark):
    """Her size changes: True when no step needs more than 150 MB on top of what 600 px needs."""
    do = lambda w: run(['gdbus', 'call', '--session', '--dest', 'dev.alice.' + unit.replace('-', '_'), '--object-path', '/dev/alice/Control', '--method', 'dev.alice.Control.Do', w])
    with open(meter.cg + '/memory.peak', 'r+') as pk:
        def since(reset=False):                    # systemd's peak, from the last reset on (the kernel keeps it per open file)
            if reset:
                pk.seek(0); pk.write('0'); pk.flush()
            pk.seek(0)
            return round(int(pk.read()) / MB)

        def settled(tag, most=40):                 # until the figure stands still
            end, last, same = time.time() + most, None, 0
            while time.time() < end and same < 5:
                v = meter.sample()['unit']
                same = same + 1 if last is not None and abs(v - last) <= 4 else 0
                last = v
                time.sleep(1)
            return mark(tag)
        settled('220 px')
        do('test:set avatar.height 600')
        need = settled('600 px')['unit']
        do('test:set avatar.height 220')
        settled('220 px again')
        good = True
        for n, (what, cmd) in enumerate((('slider, 5 s', 'slide 80 600 5 220'), ('slider again', 'slide 80 600 5 220'), ('wheel, fast', 'wheel 70 -10 22 -12'),
                                         ('wheel, fast again', 'wheel 70 -10 22 -12'), ('wheel, notch by notch', 'wheel 400 -6 17 -11')), 1):
            b0 = (events(typ='stats') or [{}])[-1].get('buffers', 0)
            since(reset=True)
            do('test:' + cmd)
            wait_for('sized', n, 60)
            top, made = since(), events('sized')[-1]['buffers'] - b0
            fine = top <= need + 150
            good = good and fine
            print(f"          {'PASS' if fine else 'FAIL'}  {what}: at most {top} MB, 600 px needs {need} ({top - need:+d}); {made} new drawing buffers", flush=True)
            do('test:set avatar.height 220')
            settled(f'after: {what}')
    return good


def main():
    from alice import settings as cfg
    ap = argparse.ArgumentParser()
    ap.add_argument('--idle', type=int, default=240)
    ap.add_argument('--switches', type=int, default=5)
    ap.add_argument('--more', type=int, default=5)
    ap.add_argument('--settle', type=int, default=60, help='seconds to watch it after the last switch of each series')
    ap.add_argument('--a', default='models/white-hair-top-hat-girl.vrm')
    ap.add_argument('--b', default='models/mate-engine/lazuli.vrm')
    ap.add_argument('--resize', action='store_true', help='change her size instead of idling and switching models')
    ap.add_argument('--app', default=ROOT, help='the checkout to run (an instrumented copy, for example)')
    ap.add_argument('--env', action='append', default=[], help='NAME=VALUE for her processes')
    a = ap.parse_args()
    os.makedirs(OUT, exist_ok=True)
    ids = {p: MODEL_BASE + n for n, (p, _t, _a) in enumerate(cfg.models())}
    for m in (a.a, a.b):
        if m not in ids:
            raise SystemExit(f'{m} is not in models/: {list(ids)}')
    txt = read(os.path.join(ROOT, 'app', 'defaults', 'settings.toml'))
    for old, new in (('hotkey = "SUPER + ALT + A"', 'hotkey = ""'),              # never touch the user's hotkey
                     ('night_start = 23', 'night_start = 0'), ('night_end = 7', 'night_end = 0'),
                     ('model = "models/samples/VRM1_Constraint_Twist_Sample.vrm"', f'model = "{a.a}"')):
        if old not in txt:
            raise SystemExit(f'the default settings changed: {old}')
        txt = txt.replace(old, new)
    with open(SETTINGS, 'w') as f:
        f.write(txt)
    if os.path.exists(LOG):
        os.remove(LOG)
    unit = f'alice-mem-{os.getpid()}'
    r = run(['systemd-run', '--user', '--collect', '--quiet', f'--unit={unit}', f'--setenv=ALICE_LOG={LOG}', f'--setenv=ALICE_SETTINGS={SETTINGS}',
             f'--setenv=ALICE_UNIT={unit}', *[f'--setenv={e}' for e in a.env], 'python3', os.path.join(a.app, 'app', 'run.py')])
    if r.returncode:
        raise SystemExit(r.stderr)
    meter, marks, maps, ok = Meter(unit), [], {}, True

    def mark(tag):
        row = meter.sample(tag); marks.append(row); show(tag, row); return row
    try:
        wait_for('clips', 1)
        meter.label = 'idle'
        pid = events(typ='start')[0]['pid']
        if a.resize:
            ok = resize(meter, unit, mark)
            a.idle = a.switches = a.more = 0
        threading.Thread(target=meter.loop, daemon=True).start()
        t0 = time.time()
        name = lambda p: os.path.basename(p)[:-4]
        if not a.resize:
            mark(f'start ({name(a.a)}, clips in)')
        for n in range(30, a.idle + 1, 30):
            time.sleep(max(0, t0 + n - time.time()))
            mark(f'idle {n} s')
        maps['after idle'] = meter.maps()
        done = 0
        for series, count in (('switches', a.switches), ('more', a.more)):
            if not count:
                continue
            meter.label, meter.every = series, 1
            for _ in range(count):
                done += 1
                to = a.b if done % 2 else a.a
                run(['gdbus', 'call', '--session', '--dest', f'org.kde.StatusNotifierItem-{pid}-1', '--object-path', '/MenuBar',
                     '--method', 'com.canonical.dbusmenu.Event', str(ids[to]), 'clicked', '<"">', '0'])
                wait_for('model-picked', done, 10); wait_for('model', done + 1); wait_for('clips', done + 1)
                worn = events('model')[-1]['url']
                if not worn.endswith(to):
                    raise SystemExit(f'she wears {worn}, not {to}')
                time.sleep(8)                     # her entrance, and what is freed at once is freed
                mark(f'switch {done} -> {name(to)}')
            meter.every = 5
            for n in range(20, a.settle + 1, 20):
                time.sleep(20)
                mark(f'  {n} s after switch {done}')
            maps[f'after switch {done}'] = meter.maps()
        print('\nWhat the web process is made of (PSS, MB):')
        for k, v in maps.items():
            print(f'  {k}: {v}')
        mem = events('mem')
        if mem:
            print('\nThe instrumented page:')
            for e in mem:
                print('  ', {k: v for k, v in e.items() if k not in ('type', 'kind')})
        own = events(typ='memory')
        if own:
            now = meter.sample('compare')
            print(f"\nher own log says: {({k: v for k, v in own[-1].items() if k not in ('t', 'type')})}; measured now: PSS {now['pss']}, GPU {now['gpu']}, unit {now['unit']}")
        print('\nerrors in her log:', [e.get('msg') for e in events(typ='error')] or 'none')
        blind = {n for r in meter.rows for n, p in r['procs'].items() if p.get('unreadable')}
        if blind:
            print('could not read the memory of:', blind)
    finally:
        meter.stopped = True
        run(['systemctl', '--user', 'stop', unit])
        with open(os.path.join(OUT, f'memtest-{time.strftime("%H%M%S")}.json'), 'w') as f:
            json.dump({'marks': marks, 'maps': maps, 'rows': meter.rows}, f)
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
