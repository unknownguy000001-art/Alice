"""Her world on one monitor: the reserved bar at the top and the platforms she can stand on.

A platform is the visible part of a window's top edge on the monitor's active workspace (plus its
special workspace and pinned windows), in monitor-local logical px. Parts of an edge covered by a
window stacked above it are cut out. The page adds the screen bottom as the floor.
Each platform also carries its window's sides and bottom (wx1, wx2, wy2: she climbs the sides) and
whether it is the focused window (active). Every visible top edge is sent, however little room there is
above it (maximized and tiled windows start right under the bar): the page decides what fits there (stand,
sit, lie, or only hang from it).
Sides: the visible parts of the windows' vertical edges ({x, y1, y2, side, id}; side -1 = a window's left
edge, the window lies to its right), for leaning on and peeking out from behind.

Hiding: she hides only for a fullscreen *video or game*, not for any fullscreen window (a browser kept in
F11 fullscreen all day must not hide her). See hide_reason(). Hyprland 0.57 `fullscreen`: 0 = no,
1 = maximized, 2 = fullscreen; only 2 counts."""
import re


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


def _match(patterns, cls):
    return any(re.fullmatch(p, cls or '', re.I) for p in patterns)


def hide_reason(c, settings, media=None):
    """Why she should hide for fullscreen window c, or None. media: {pid: [urls]} of MPRIS players
    that are playing (only filled when something is fullscreen). Signals, in order:
    never_apps / always_apps (your lists); a game (game_apps, content type "game", tearing requested);
    a video: content type "video", or the window blocks screen sleep (mpv, VLC, Chromium playing video),
    or it plays a page from video_sites (Firefox/Zen tell only MPRIS, not Hyprland, that they play
    video); optionally (any_media) anything playing in it, even music."""
    h = settings['hide']
    if c.get('fullscreen') != 2:
        return None
    cls = c.get('class') or c.get('initialClass') or ''
    if _match(h['never_apps'], cls):
        return None
    if _match(h['always_apps'], cls):
        return 'app'
    ct = c.get('contentType') or 'none'
    if h['games'] and (_match(h['game_apps'], cls) or ct == 'game' or c.get('tearingHint')):
        return 'game'
    urls = (media or {}).get(c.get('pid'))
    if h['videos'] and (ct == 'video' or c.get('inhibitingIdle') or
                        any(re.search(p, u or '', re.I) for u in urls or () for p in h['video_sites'])):
        return 'video'
    if h['any_media'] and urls is not None:
        return 'media'
    return None


def build(clients, monitor, settings, height, media=None):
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
    platforms, sides = [], []
    for i, c in enumerate(order):
        x, y, cw, ch = rects[i]
        for sx, sd in ((x, -1), (x + cw, 1)):
            if 4 <= sx <= w - 4:
                ys = [(max(0, y), min(h, y + ch))]
                for ox, oy, ow, oh in rects[i + 1:]:
                    if ox < sx < ox + ow:      # a window above covers this stretch of the side
                        ys = _subtract(ys, oy, oy + oh)
                for n, (a, b) in enumerate(s for s in ys if s[1] - s[0] >= 40):
                    sides.append({'id': f"{c['address']}{'L' if sd < 0 else 'R'}{n}", 'x': sx, 'y1': a, 'y2': b, 'side': sd})
        if y > h - 8 or y < 0:               # basically the floor, or above the screen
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
    fs = [c for c in vis if c.get('fullscreen') == 2]
    hide = next(({'reason': f"{r}:{c.get('class', '')}", 'window': c['address']}
                 for c in fs if (r := hide_reason(c, settings, media))), None)
    return {'w': w, 'h': h, 'top': top, 'platforms': platforms, 'sides': sides, 'fullscreen': [c['address'] for c in fs], 'hide': hide}
