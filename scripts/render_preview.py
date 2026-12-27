"""Developer QA tool: quick low-res preview renders of chosen frames.

Usage: blender -b SUPERHERO_FIGHT.blend --python scripts/render_preview.py -- \
          --frames 1,40,107,241 --out /tmp/preview [--res 640x360] [--samples 16] [--jpeg]
"""
import os
import sys
import time

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from hz_common import SHOTS, shot_for_frame  # noqa: E402

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []


def arg(name, default=None):
    return argv[argv.index(name) + 1] if name in argv else default


frames = [int(x) for x in arg("--frames", "1").split(",")]
out_dir = arg("--out", "/tmp/preview")
res = arg("--res", "640x360")
samples = int(arg("--samples", "16"))
sc = bpy.context.scene
sc.cycles.samples = samples
w, h = res.lower().split("x")
sc.render.resolution_x = int(w)
sc.render.resolution_y = int(h)
sc.render.image_settings.file_format = "JPEG" if "--jpeg" in argv else "PNG"
if "--jpeg" in argv:
    sc.render.image_settings.quality = 90
ext = "jpg" if "--jpeg" in argv else "png"
if "--nofx" in argv:
    for o in bpy.data.objects:
        if o.name.startswith("FX_"):
            o.hide_render = True
cam_objs = {s[0]: bpy.data.objects[s[3]] for s in SHOTS}
os.makedirs(out_dir, exist_ok=True)
for f in frames:
    shot = shot_for_frame(f)[0]
    sc.camera = cam_objs[shot]
    sc.frame_set(f)
    sc.render.filepath = os.path.join(out_dir, "prev_%04d.%s" % (f, ext))
    t = time.time()
    bpy.ops.render.render(write_still=True)
    print("PREVIEW frame %d shot %d %.1fs" % (f, shot, time.time() - t), flush=True)
