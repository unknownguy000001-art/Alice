"""Everything the Models tab shows about each .vrm in models/: title, author, versions, triangles, licence, the model
check (modelcheck.py), and the thumbnail that the file carries itself (VRM metadata), made small.

Runs as its own process (python3 -m alice.models, JSON on stdout): files are up to 60 MB and pictures are decoded, and
her main loop must not wait for that. Thumbnails are kept in ~/.cache/alice/thumbs, by file, size and date; a model
without one gets a portrait that the page takes once she wears it (host.py save_portrait), kept in the same place."""
import base64, hashlib, json, os, sys

from . import modelcheck, settings as cfg

CACHE = os.path.join(os.environ.get('XDG_CACHE_HOME') or os.path.expanduser('~/.cache'), 'alice', 'thumbs')
SIZE = 192                      # px (shown at 88 logical px, WebKit draws at 2x)
MAX_IMAGE = 40_000_000          # bytes: more than that is no thumbnail
JUNK = ('', '0', '-', 'unknown', 'none', 'n/a')


def key(path):
    """names this exact file: its path, size and date"""
    st = os.stat(path)
    return hashlib.sha1(f'{os.path.abspath(path)}|{st.st_size}|{st.st_mtime_ns}'.encode()).hexdigest()


def portrait_path(path):
    return os.path.join(CACHE, key(path) + '-portrait.png')


def thumb(path, j, at, image):
    """the file's own thumbnail as a small PNG (its path in the cache), or None"""
    out = os.path.join(CACHE, key(path) + '.png')
    if os.path.isfile(out):
        return out
    try:
        view = j['bufferViews'][j['images'][image]['bufferView']]
        if view['byteLength'] > MAX_IMAGE:
            return None
        with open(path, 'rb') as f:
            f.seek(at + view.get('byteOffset', 0))
            data = f.read(view['byteLength'])
        import gi
        gi.require_version('GdkPixbuf', '2.0')
        from gi.repository import Gio, GLib, GdkPixbuf
        pic = GdkPixbuf.Pixbuf.new_from_stream(Gio.MemoryInputStream.new_from_bytes(GLib.Bytes.new(data)), None)
        w, h = pic.get_width(), pic.get_height()
        n = min(w, h)
        pic = pic.new_subpixbuf((w - n) // 2, (h - n) // 4, n, n).scale_simple(SIZE, SIZE, GdkPixbuf.InterpType.BILINEAR)
        os.makedirs(CACHE, exist_ok=True)
        pic.savev(out, 'png', [], [])
        return out
    except Exception as e:  # noqa: BLE001         # a damaged picture: the model still works
        print(f'{path}: thumbnail: {e}', file=sys.stderr)
        return None


def _clean(v):
    v = (v or '').strip() if isinstance(v, str) else ''
    return '' if v.lower() in JUNK else v


def _licence(meta, v1):
    """[(what, allowed?)] for the questions people ask, and the licence's name"""
    if v1:
        com = meta.get('commercialUsage', 'personalNonProfit')
        return [('commercial use', com != 'personalNonProfit'), ('passing it on', bool(meta.get('allowRedistribution'))),
                ('changing it', meta.get('modification', 'prohibited') != 'prohibited')], 'VRM Public License 1.0'
    name, terms = _clean(meta.get('licenseName')), meta.get('otherLicenseUrl') or meta.get('otherPermissionUrl') or ''
    rows = [('commercial use', meta.get('commercialUssageName') == 'Allow')]
    if 'redistribution=' in terms:                 # (VRoid Hub writes its conditions into the address)
        rows.append(('passing it on', 'redistribution=allow' in terms))
        rows.append(('changing it', 'modification=allow' in terms))
        name = 'VRoid Hub conditions'
    elif name:
        rows.append(('passing it on', name.startswith('CC')))
    return rows, name.replace('_', ' ')


def describe(path):
    full = os.path.join(cfg.ROOT, path)
    out = {'path': path, 'title': os.path.splitext(os.path.basename(path))[0], 'size': 0}
    try:
        out['size'] = os.path.getsize(full)
        j, at = cfg.vrm_json(full)
        ext = j.get('extensions', {})
        v1 = 'VRMC_vrm' in ext
        if not v1 and 'VRM' not in ext:
            raise ValueError('no VRM data in this file')
        meta = (ext['VRMC_vrm'] if v1 else ext['VRM']).get('meta') or {}
        if v1:
            image = meta.get('thumbnailImage')
        else:
            tex = meta.get('texture')
            image = j['textures'][tex].get('source') if isinstance(tex, int) and 0 <= tex < len(j.get('textures', [])) else None
        out['title'] = _clean(meta.get('name' if v1 else 'title')) or out['title']
        out['author'] = ', '.join(a for a in map(_clean, meta.get('authors') or []) if a) if v1 else _clean(meta.get('author'))
        out['version'] = _clean(meta.get('version'))
        out['vrm'] = '1.0' if v1 else '0.x'
        acc = j.get('accessors', [])
        out['tris'] = sum(acc[p['indices']]['count'] // 3 for m in j.get('meshes', []) for p in m['primitives'] if 'indices' in p)
        out['allows'], out['licence'] = _licence(meta, v1)
        out['check'] = modelcheck.check(j, out['tris'], modelcheck.own_names(full))
        pic = thumb(full, j, at, image) if image is not None else None
        if not pic and os.path.isfile(portrait_path(full)):
            pic = portrait_path(full)
        if pic:
            with open(pic, 'rb') as f:
                out['thumb'] = 'data:image/png;base64,' + base64.b64encode(f.read()).decode()
    except Exception as e:  # noqa: BLE001         # one bad file never hides the others
        out['error'] = str(e) or type(e).__name__
    return out


def main():
    paths = [p for p, _t, _a in cfg.models()]
    json.dump([describe(p) for p in paths], sys.stdout)


if __name__ == '__main__':
    main()
