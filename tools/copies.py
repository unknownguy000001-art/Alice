"""Before a test starts a copy of Alice: wait for free memory and a free place, and keep what she prints out of the system log.

Every test's run() passes its commands through ready(). A systemd-run of app/run.py then waits while less than NEED GB of memory is
available or MOST copies of her run already (yours counts too), and her output (three.js warns about every file it loads) goes into <her log>.out beside her log, in spike/results/."""
import os, re, subprocess, threading, time

NEED = 6.0                                                # GB, the "available" column of free -h
MOST = 2
_seen, _lock, _new = set(), threading.Lock(), []


def available():
    with open('/proc/meminfo') as f:
        return int(re.search(r'MemAvailable:\s+(\d+)', f.read())[1]) / 1048576


def wait_for_memory(need=NEED, pause=5.0, free=available, say=print):
    """returns at once with enough memory; else says so and waits, for as long as it takes"""
    told = 0.0
    while (now := free()) < need:
        if time.time() - told > 60:
            say(f'  waiting: {now:.1f} GB of memory available, {need:g} needed before another copy of her starts', flush=True); told = time.time()
        time.sleep(pause)


def running():
    """how many of her run now, yours and other tests' included; those this script started a moment ago count already"""
    n = len(subprocess.run(['pgrep', '-f', r'^\S*python3 \S*app/run\.py'], capture_output=True, text=True).stdout.split())
    _new[:] = [t for t in _new if time.time() - t < 2]
    return n + len(_new)


def wait_for_place(pause=1.0, say=print):
    told = 0.0
    while True:
        with _lock:
            if (n := running()) < MOST:
                _new.append(time.time()); return
        if time.time() - told > 60:
            say(f'  waiting: {n} copies of her are running, at most {MOST} at once', flush=True); told = time.time()
        time.sleep(pause)


def ready(cmd):
    # systemd starts things with its own environment, so without this they would open on the desktop you are using, not on the one the test
    # was started on (a hidden one: docs/setup.md)
    if cmd and cmd[0] == 'systemd-run':
        cmd = [cmd[0], *[f'--setenv={k}={os.environ[k]}' for k in ('WAYLAND_DISPLAY', 'HYPRLAND_INSTANCE_SIGNATURE', 'PULSE_SINK', 'ALICE_GHOST') if os.environ.get(k) and not any(str(c).startswith(f'--setenv={k}=') for c in cmd)], *cmd[1:]]
    if not (cmd and cmd[0] == 'systemd-run' and str(cmd[-1]).endswith('app/run.py')):
        return cmd
    wait_for_place(); wait_for_memory()
    log = next((x.split('=', 2)[2] for x in cmd if x.startswith('--setenv=ALICE_LOG=')), None)
    if not log or any('StandardOutput' in x for x in cmd):
        return cmd
    out = re.sub(r'\.jsonl$', '', log) + '.out'
    with _lock:
        if out not in _seen:                              # a new test run, a new file; a restart in the same run adds to it
            _seen.add(out); open(out, 'w').close()
    return [cmd[0], f'-pStandardOutput=append:{out}', f'-pStandardError=append:{out}', *cmd[1:]]
