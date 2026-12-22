"""Before a test starts a copy of Alice: wait for free memory, and keep what she prints out of the system log.

Every test's run() passes its commands through ready(). A systemd-run of app/run.py then waits while less than NEED GB of memory is
available, and her output (three.js warns about every file it loads) goes into <her log>.out beside her log, in spike/results/."""
import re, threading, time

NEED = 6.0                                                # GB, the "available" column of free -h
_seen, _lock = set(), threading.Lock()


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


def ready(cmd):
    if not (cmd and cmd[0] == 'systemd-run' and str(cmd[-1]).endswith('app/run.py')):
        return cmd
    wait_for_memory()
    log = next((x.split('=', 2)[2] for x in cmd if x.startswith('--setenv=ALICE_LOG=')), None)
    if not log or any('StandardOutput' in x for x in cmd):
        return cmd
    out = re.sub(r'\.jsonl$', '', log) + '.out'
    with _lock:
        if out not in _seen:                              # a new test run, a new file; a restart in the same run adds to it
            _seen.add(out); open(out, 'w').close()
    return [cmd[0], f'-pStandardOutput=append:{out}', f'-pStandardError=append:{out}', *cmd[1:]]
