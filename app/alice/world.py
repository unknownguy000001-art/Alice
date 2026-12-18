"""Her world on one monitor: the reserved bar at the top and the platforms she can stand on.

A platform is the visible part of a window's top edge on the monitor's active workspace (plus its
special workspace and pinned windows), in monitor-local logical px. Parts of an edge covered by a
window stacked above it are cut out. The page adds the screen bottom as the floor.
Each platform also carries its window's sides and bottom (wx1, wx2, wy2: she climbs the sides) and
whether it is the focused window (active).

Hyprland 0.57 `fullscreen`: 0 = no, 1 = maximized, 2 = fullscreen. Only 2 hides her."""


def stacking(clients):
    """Approximate bottom-to-top order: tiled < floating < fullscreen; within a group, the most
    recently focused is on top (Hyprland raises floating windows on focus)."""
    return sorted(clients, key=lambda c: (2 if c.get('fullscreen') else 1 if c.get('floating') else 0,
                                          -c.get('focusHistoryID', 0)))


def _subtract(segs, a, b):
    out = []
    for x1, x2 in segs:
        if b <= x1 or a >= x2:
            out.append((x1, x2))
            continue
        if a > x1:
            out.append((x1, a))
        if b < x2:
            out.append((b, x2))
    return out


def build(clients, monitor, settings, height):
    mx, my = monitor['x'], monitor['y']
    scale = monitor.get('scale') or 1
    w = round(monitor['width'] / scale)
    h = round(monitor['height'] / scale)
    if monitor.get('transform', 0) % 2:
        w, h = h, w
    top = settings['physics']['top_reserved']
    if top < 0:
        top = (monitor.get('reserved') or [0, 0, 0, 0])[1]
    ws = {monitor['activeWorkspace']['id']}
    if monitor.get('specialWorkspace', {}).get('id'):
        ws.add(monitor['specialWorkspace']['id'])
    vis = [c for c in clients
           if c.get('mapped', True) and not c.get('hidden') and c['size'][0] >= 40 and c['size'][1] >= 20
           and (c['workspace']['id'] in ws or (c.get('pinned') and c.get('monitor') == monitor['id']))]
    order = stacking(vis)
    rects = [(c['at'][0] - mx, c['at'][1] - my, c['size'][0], c['size'][1]) for c in order]
    min_y = top + settings['physics']['min_headroom'] * height
    platforms = []
    for i, c in enumerate(order):
        x, y, cw, ch = rects[i]
        if y < min_y or y > h - 8:          # no room for her above it, or it is basically the floor
            continue
        segs = [(max(0, x), min(w, x + cw))]
        for ox, oy, ow, oh in rects[i + 1:]:
            if oy < y < oy + oh:            # a window above covers this stretch of the edge
                segs = _subtract(segs, ox, ox + ow)
        for n, (a, b) in enumerate(s for s in segs if s[1] - s[0] >= 30):
            platforms.append({'id': f"{c['address']}#{n}" if n else c['address'], 'x1': a, 'x2': b, 'y': y,
                              'wx1': max(0, x), 'wx2': min(w, x + cw), 'wy2': min(h, y + ch),
                              'floating': bool(c.get('floating')), 'cls': c.get('class', ''),
                              'active': c.get('focusHistoryID') == 0})
    fullscreen = any(c.get('fullscreen') == 2 for c in vis if c['workspace']['id'] in ws)
    return {'w': w, 'h': h, 'top': top, 'platforms': platforms, 'fullscreen': fullscreen}
