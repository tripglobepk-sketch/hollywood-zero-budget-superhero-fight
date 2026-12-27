"""Render frames of SUPERHERO_FIGHT.blend headlessly with Cycles (CPU).

Usage:
  blender -b SUPERHERO_FIGHT.blend --python scripts/render_frames.py -- \
      --start 1 --end 45 --out /tmp/frames [--frames 107,241] [--samples 40] \
      [--res 1280x720] [--threads N] [--skip-existing] [--jpeg]
Each frame is rendered by the camera of its shot (the same mapping as the
timeline camera markers), so frame chunks can be rendered independently.
"""
import os
import sys
import time

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from hz_common import SHOTS, shot_for_frame  # noqa: E402

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []


def arg(name, default=None):
    if name in argv:
        return argv[argv.index(name) + 1]
    return default


start = int(arg("--start", "1"))
end = int(arg("--end", "360"))
out_dir = arg("--out", "/tmp/frames")
samples = arg("--samples")
res = arg("--res")
threads = arg("--threads")
frames_arg = arg("--frames")
step = int(arg("--step", "1"))
skip_existing = "--skip-existing" in argv
jpeg = "--jpeg" in argv

sc = bpy.context.scene
if samples:
    sc.cycles.samples = int(samples)
if res:
    w, h = res.lower().split("x")
    sc.render.resolution_x = int(w)
    sc.render.resolution_y = int(h)
if threads:
    sc.render.threads_mode = "FIXED"
    sc.render.threads = int(threads)
if jpeg:
    sc.render.image_settings.file_format = "JPEG"
    sc.render.image_settings.quality = 92
    ext = "jpg"
else:
    sc.render.image_settings.file_format = "PNG"
    ext = "png"

cam_objs = {}
for (shot, f0, f1, cname, title) in SHOTS:
    cam_objs[shot] = bpy.data.objects[cname]

if frames_arg:
    frames = [int(x) for x in frames_arg.split(",")]
else:
    frames = list(range(start, end + 1, step))

os.makedirs(out_dir, exist_ok=True)
print("RENDER start=%d end=%d frames=%d samples=%d res=%dx%d" % (
    frames[0], frames[-1], len(frames), sc.cycles.samples, sc.render.resolution_x, sc.render.resolution_y))
t_all = time.time()
done = 0
for f in frames:
    path = os.path.join(out_dir, "frame_%04d.%s" % (f, ext))
    if skip_existing and os.path.exists(path) and os.path.getsize(path) > 10000:
        continue
    shot = shot_for_frame(f)[0]
    sc.camera = cam_objs[shot]
    sc.frame_set(f)
    sc.render.filepath = path
    t = time.time()
    bpy.ops.render.render(write_still=True)
    done += 1
    print("FRAME %d shot %d done in %.1fs (elapsed %.0fs)" % (f, shot, time.time() - t, time.time() - t_all), flush=True)
print("RENDER_DONE frames=%d total=%.1fs" % (done, time.time() - t_all), flush=True)
