"""How much memory she uses: her host process and everything it started (WebKit's processes, pactl).

PSS is ordinary memory, shared pages split between the processes that use them, so it can be added up. GPU buffers are
not in it: the Intel GPU has no memory of its own, its buffers are RAM as well (from the DRM driver's accounting; what two
processes share counts in both). `total` and `peak` are systemd's figures for her unit, which have both in them.

read() takes about 25 ms per large process: not on the main loop (host.py reads it in a thread)."""
import os, re

MB = 1024 * 1024


def _text(path):
    try:
        with open(path) as f:
            return f.read()
    except (OSError, UnicodeDecodeError):
        return ''


def family(pid):
    """pid and all its descendants"""
    out, todo = [], [pid]
    while todo:
        p = todo.pop()
        out.append(p)
        try:
            threads = os.listdir(f'/proc/{p}/task')
        except OSError:                                    # (it has just ended)
            continue
        for t in threads:
            todo += map(int, _text(f'/proc/{p}/task/{t}/children').split())
    return out


def gpu(pid):
    """MB of GPU buffers this process holds (each DRM client once)"""
    seen = {}
    try:
        fds = os.listdir(f'/proc/{pid}/fdinfo')
    except OSError:
        return 0
    for fd in fds:
        t = _text(f'/proc/{pid}/fdinfo/{fd}')
        c, m = re.search(r'drm-client-id:\s*(\d+)', t), re.search(r'drm-resident-system0?:\s*(\d+)\s*(KiB|MiB)?', t)
        if c and m:
            seen[c.group(1)] = int(m.group(1)) * {'KiB': 1024, 'MiB': MB, None: 1}[m.group(2)]
    return sum(seen.values()) / MB


def process(pid):
    """{rss, pss, gpu} in MB, or None when its memory can't be read"""
    f = {k: int(v) / 1024 for k, v in re.findall(r'^(\w+):\s+(\d+) kB', _text(f'/proc/{pid}/smaps_rollup'), re.M)}
    return {'rss': f.get('Rss', 0), 'pss': f.get('Pss', 0), 'gpu': gpu(pid)} if f else None


def unit(pid):
    """systemd's figures for her unit, in MB ({} when she doesn't run as a service of her own)"""
    cg = _text(f'/proc/{pid}/cgroup').strip().rpartition('::')[2]
    if not re.search(r'/alice[^/]*\.service$', cg):
        return {}
    got = {name: _text(f'/sys/fs/cgroup{cg}/memory.{f}').strip() for name, f in (('total', 'current'), ('peak', 'peak'))}
    return {k: round(int(v) / MB) for k, v in got.items() if v.isdigit()}


def read(pid):
    """{pss, gpu, total, peak} in MB, all her processes together"""
    ps = [m for m in map(process, family(pid)) if m]
    return {'pss': round(sum(m['pss'] for m in ps)), 'gpu': round(sum(m['gpu'] for m in ps)), **unit(pid)}
