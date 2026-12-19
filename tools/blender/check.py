"""Check that Blender and the VRM add-on work here: import every model under models/, and write and read back a .vrma.

    tools/blender/run check [--models]      (--models: also import every model; the first time ~20 s each)"""
import argparse, glob, os, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy  # noqa: E402
import numpy as np  # noqa: E402
import lib  # noqa: E402


def main():
    ap = argparse.ArgumentParser(prog='tools/blender/run check', description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--models', action='store_true')
    ap.add_argument('--clip', help='a .vrma to send through write and read back (default: a made-up one)')
    a = ap.parse_args(lib.argv())
    bad = 0
    if not hasattr(bpy.types, 'EXPORT_SCENE_OT_vrma'):
        raise SystemExit('the "VRM format" add-on is missing: blender --online-mode --command extension install --sync --enable vrm')
    lib.say(f'Blender {bpy.app.version_string}, VRM add-on present')
    if a.clip:
        c = lib.load(a.clip)
    else:
        n = 31; t = np.linspace(0, 1, n)
        rot = {b: np.stack([lib.qeuler(30 * np.sin(x * 6 + i), 20 * np.cos(x * 4 + i), 15 * x) for x in t]) for i, b in enumerate(lib.BONES)}
        c = lib.Clip(rot, np.stack([0.1 * t, 1 - 0.2 * t, 0.3 * t], -1), 30, 'made up')
    with tempfile.TemporaryDirectory() as d:
        p = os.path.join(d, 'x.vrma'); rig = lib.Rig(); lib.save(c, p, rig); b = lib.load(p, rig=rig)
    n = min(c.n, b.n)
    err = max(float(lib.qangle(c.rot[k][:n], b.rot[k][:n]).max()) for k in c.rot if k in b.rot)
    hip = float(np.abs(c.hips[:n] - b.hips[:n]).max())
    missing = sorted(set(c.rot) - set(b.rot))
    ok = err < 0.5 and hip < 0.005 and abs(c.n - b.n) <= 1
    lib.say(f'{"PASS" if ok else "FAIL"}  .vrma written and read back: worst bone {err:.2f} degrees, hips {hip * 100:.2f}% of their height, '
            f'{c.n} -> {b.n} frames{", not on this rig: " + ", ".join(missing) if missing else ""}')
    bad += not ok
    if a.models:
        for m in sorted(glob.glob(os.path.join(lib.ROOT, 'models', '**', '*.vrm'), recursive=True)):
            try:
                r = lib.Rig(m); miss = [x for x in ('hips', 'spine', 'head', 'leftHand', 'rightHand', 'leftFoot', 'rightFoot') if x not in r.human]
                lib.say(f'{"FAIL" if miss else "PASS"}  {os.path.relpath(m, lib.ROOT)}: {len(r.human)} humanoid bones' + (f', missing {miss}' if miss else ''))
                bad += bool(miss)
            except Exception as e:  # noqa: BLE001
                lib.say(f'FAIL  {os.path.relpath(m, lib.ROOT)}: {e}'); bad += 1
    sys.exit(1 if bad else 0)


main()
