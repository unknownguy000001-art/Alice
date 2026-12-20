"""Draw clips on one of your models into a contact sheet (PNG), to check them by eye.

    tools/blender/run sheet CLIP [CLIP ...] --out SHEET.png [--model models/x.vrm] [-n 8] [--view front|side|back|q]
                            [--times 0,0.5,1] [--cell 200x260] [--edge Y] [--glb-clips A,B]

A row per clip, n evenly spaced frames. --view may list several (front,side): a row for each. --edge Y draws a wall
whose top is Y (fractions of her height) above the ground just in front of her, for climbing and hanging clips.
A .glb with several clips: --glb-clips names the ones to draw."""
import argparse, math, os, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy  # noqa: E402
import numpy as np  # noqa: E402
import lib  # noqa: E402

VIEW = {'front': 0, 'q': 35, 'side': 90, 'back': 180, 'left': -90}


def main():
    ap = argparse.ArgumentParser(prog='tools/blender/run sheet', description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('clips', nargs='+'); ap.add_argument('--out', required=True)
    ap.add_argument('--model', default=lib.SAMPLE); ap.add_argument('-n', type=int, default=8)
    ap.add_argument('--view', default='front'); ap.add_argument('--times'); ap.add_argument('--cell', default='200x260')
    ap.add_argument('--edge', type=float); ap.add_argument('--glb-clips', default='')
    a = ap.parse_args(lib.argv())
    cw, ch = (int(x) for x in a.cell.lower().split('x'))
    clips = []
    for p in a.clips:
        if a.glb_clips and not p.lower().endswith('.vrma'):
            clips += [lib.load(p, n.strip()) for n in a.glb_clips.split(',')]
        else:
            c = lib.load(p); c.name = os.path.splitext(os.path.basename(p))[0]; clips.append(c)
    views = [v.strip() for v in a.view.split(',')]
    rig = lib.Rig(a.model, meshes=True)
    sc = bpy.context.scene
    meshes = [o for o in bpy.data.objects if o.type == 'MESH']
    H = max((o.matrix_world @ v.co).z for o in meshes for v in o.data.vertices)
    # workbench: flat textured shading, no outlines to wait for, the same on every GPU
    sc.render.engine = 'BLENDER_WORKBENCH'
    sh = sc.display.shading
    sh.light, sh.color_type, sh.show_cavity = 'STUDIO', 'TEXTURE', True
    sc.display.render_aa = '8'
    sc.view_settings.view_transform = 'Standard'
    sc.render.film_transparent = False
    sc.render.resolution_x, sc.render.resolution_y, sc.render.resolution_percentage = cw, ch, 100
    sc.render.image_settings.file_format = 'PNG'
    sc.render.use_stamp = sc.render.use_stamp_note = True
    for k in ('date', 'time', 'frame', 'camera', 'scene', 'filename', 'render_time', 'memory', 'hostname', 'lens', 'marker', 'frame_range', 'sequencer_strip'):
        if hasattr(sc.render, 'use_stamp_' + k):
            setattr(sc.render, 'use_stamp_' + k, False)
    sc.render.stamp_font_size = 13
    world = bpy.data.worlds.new('sheet'); world.color = (0.16, 0.18, 0.21); sc.world = world
    sh.background_type = 'WORLD'
    cam = bpy.data.cameras.new('sheet'); cam.type = 'ORTHO'; cam.ortho_scale = H * 1.45 * max(1, cw / ch)
    co = bpy.data.objects.new('sheet', cam); sc.collection.objects.link(co); sc.camera = co
    # the ground, as a thin dark line
    bpy.ops.mesh.primitive_cube_add(size=1, location=(0, 0, -0.01)); g = bpy.context.object; g.scale = (4, 4, 0.015)
    wall = None
    if a.edge is not None:
        bpy.ops.mesh.primitive_cube_add(size=1); wall = bpy.context.object
    tmp = tempfile.mkdtemp(prefix='alice-sheet-')
    rows = []
    for c in clips:
        rig.apply(c)
        ts = [float(x) for x in a.times.split(',')] if a.times else [c.duration * i / max(1, a.n - 1) for i in range(a.n)]
        for v in views:
            yaw = math.radians(VIEW[v]); row = []
            for i, t in enumerate(ts):
                f = min(c.n - 1, t * c.fps)
                sc.frame_set(int(f), subframe=f - int(f))
                hips = rig.arm.matrix_world @ rig.arm.pose.bones[rig.human['hips']].head
                cx, cy, cz = hips.x, hips.y, max(H * 0.5, hips.z - H * 0.05)
                co.location = (cx + math.sin(yaw) * 6, cy - math.cos(yaw) * 6, cz)
                co.rotation_euler = (math.pi / 2, 0, yaw)
                if wall:                                      # in front of her first frame (she faces -Y)
                    top = a.edge * H
                    wall.scale = (3, 1, top); wall.location = (0, -0.5 - H * 0.12, top / 2)
                sc.render.stamp_note_text = (f'{c.name} {v}\n' if i == 0 else '') + f'{t:.2f}s'
                fp = os.path.join(tmp, f'{len(rows)}-{i}.png'); sc.render.filepath = fp
                bpy.ops.render.render(write_still=True)
                im = bpy.data.images.load(fp); px = np.empty(cw * ch * 4, np.float32); im.pixels.foreach_get(px)
                row.append(px.reshape(ch, cw, 4)); bpy.data.images.remove(im); os.unlink(fp)
            rows.append(np.concatenate(row, 1))
    os.rmdir(tmp)
    w = max(r.shape[1] for r in rows)
    rows = [np.concatenate([r, np.zeros((ch, w - r.shape[1], 4), np.float32)], 1) if r.shape[1] < w else r for r in rows]
    full = np.concatenate(rows[::-1], 0)                       # Blender's images start at the bottom
    out = bpy.data.images.new('out', w, full.shape[0], alpha=True)
    out.pixels.foreach_set(full.ravel()); out.filepath_raw = os.path.abspath(a.out); out.file_format = 'PNG'
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    out.save()
    lib.say(f'{a.out}: {len(clips)} clip(s), {w}x{full.shape[0]}')


main()
