"""Convert FBX/GLB animation clips to .vrma (VRM Animation), retargeted onto a VRM rig.

    tools/blender/run convert FILE --list                              # what is in it
    tools/blender/run convert FILE --clip NAME --out OUT.vrma          # one clip
    tools/blender/run convert FILE --all --out-dir DIR [--skip A,B]    # every clip, DIR/<name>.vrma (lower case)

Skeletons it knows: Mixamo, Unreal-style (Quaternius Universal Animation Library), and VRM (.vrma). Rest pose:
T-pose. The clip keeps its own root motion (pelvis + root bone)."""
import argparse, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy  # noqa: E402
import lib  # noqa: E402


def main():
    ap = argparse.ArgumentParser(prog='tools/blender/run convert', description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('file')
    ap.add_argument('--list', action='store_true')
    ap.add_argument('--clip')
    ap.add_argument('--all', action='store_true')
    ap.add_argument('--only', default='', help='with --all: only these clips (comma separated)')
    ap.add_argument('--skip', default='', help='with --all: not these')
    ap.add_argument('--out')
    ap.add_argument('--out-dir')
    ap.add_argument('--rig', default=lib.SAMPLE, help='the VRM whose rig the .vrma is written on')
    a = ap.parse_args(lib.argv())
    src = os.path.abspath(a.file)
    if a.list:
        arm, acts = lib.actions(src)
        fps = bpy.context.scene.render.fps
        for n, x in sorted(acts.items()):
            lib.say(f'{n:36s} {(x.frame_range[1] - x.frame_range[0]) / fps:6.2f} s')
        return
    if not a.all:
        if not a.out:
            ap.error('--out is needed')
        c = lib.load(src, a.clip)
        lib.save(c, a.out, lib.Rig(a.rig))
        lib.say(f'{c.name} -> {a.out} ({c.duration:.2f} s)')
        return
    if not a.out_dir:
        ap.error('--out-dir is needed')
    arm, acts = lib.actions(src)
    human, fps = lib._map(arm), bpy.context.scene.render.fps
    only, skip = [set(x.strip().lower() for x in s.split(',') if x.strip()) for s in (a.only, a.skip)]
    clips = []
    for n, x in sorted(acts.items()):                      # read them all first: writing opens the VRM rig's scene
        if (only and n.lower() not in only) or n.lower() in skip:
            continue
        lib.use_action(arm, x)
        clips.append(lib.read(arm, human, *x.frame_range, fps, n))
    rig = lib.Rig(a.rig)
    for c in clips:
        out = os.path.join(a.out_dir, c.name.lower() + '.vrma')
        lib.save(c, out, rig)
        lib.say(f'{c.name:36s} {c.duration:5.2f} s  {os.path.relpath(out, lib.ROOT)}')
    lib.say(f'{len(clips)} clips')


main()
