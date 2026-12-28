"""Animation QA studio: render the required test poses of the fight on a plain set.

The full scene (lights, FX, rooftop, grading) is hidden and replaced by a neutral
grey studio with two soft suns and one fixed side-on camera, so the silhouettes,
joints, hands and feet can be inspected without cinematic lighting or effects.

Usage:
  blender -b SUPERHERO_FIGHT_V2.blend --python scripts/render_anim_qa.py -- \
      --out qa_frames [--res 960x540] [--samples 24] [--frames 70,92,...] [--jpeg]

Writes qa_<frame>_<name>.png (or .jpg) for each pose:
  neutral_standing, punch_prep, punch_extension, contact_counter, reaction,
  recovery, kick, kick_block, knockdown
"""
import math
import os
import sys
import time

import bpy
from mathutils import Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from hz_common import F_COUNTER, F_KNOCKDOWN, F_KICK, F_PUNCH  # noqa: E402

# (name, scene frame) - the nine poses the animation brief asks to inspect
QA_POSES = [
    ("neutral_standing", 70),
    ("punch_prep", F_PUNCH - 8),
    ("punch_extension", F_PUNCH),
    ("contact_counter", F_COUNTER),
    ("reaction", F_COUNTER + 4),
    ("recovery", F_COUNTER + 18),
    ("kick", F_KICK),
    ("kick_block", F_KICK + 3),
    ("knockdown", F_KNOCKDOWN + 2),
]

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []


def arg(name, default):
    return argv[argv.index(name) + 1] if name in argv else default


out_dir = arg("--out", "qa_frames")
res = arg("--res", "960x540")
samples = int(arg("--samples", "24"))
jpeg = "--jpeg" in argv
poses = QA_POSES
if arg("--frames", ""):
    want = {int(x) for x in arg("--frames", "").split(",")}
    poses = [p for p in QA_POSES if p[1] in want] or [("frame_%d" % f, f) for f in sorted(want)]

sc = bpy.context.scene

# ---- hide the film set, keep only the two heroes -----------------------------
hero_names = ("EMBER", "VOLT", "BODY", "mixamorig")
for o in bpy.data.objects:
    if o.type in ("LIGHT", "CAMERA"):
        o.hide_render = True
    elif o.type == "MESH" and not o.name.startswith(hero_names):
        o.hide_render = True
    elif o.type == "MESH" and o.name.startswith(("FX_", "ENV_")):
        o.hide_render = True
for o in bpy.data.objects:
    if o.type == "MESH" and not o.hide_render:
        # keep the heroes lit by the studio only, not by emissive props
        for m in o.data.materials:
            if m is not None and m.use_nodes:
                for n in m.node_tree.nodes:
                    if n.type == "EMISSION":
                        n.inputs["Strength"].default_value = 0.3
sc.timeline_markers.clear()

# ---- neutral studio ----------------------------------------------------------
studio = bpy.data.collections.new("QA_Studio")
sc.collection.children.link(studio)
for nm, rot, energy in (("QA_Fill", (55, 0, 25), 3.2), ("QA_Back", (60, 0, 200), 2.2), ("QA_Top", (10, 0, 0), 1.0)):
    ld = bpy.data.lights.new(nm, "SUN")
    ld.energy = energy
    ld.angle = math.radians(25)
    lo = bpy.data.objects.new(nm, ld)
    lo.rotation_euler = [math.radians(v) for v in rot]
    studio.objects.link(lo)

w = bpy.data.worlds.new("QA_World")
w.use_nodes = True
w.node_tree.nodes["Background"].inputs[0].default_value = (0.30, 0.32, 0.36, 1.0)
w.node_tree.nodes["Background"].inputs[1].default_value = 0.8
sc.world = w

bpy.ops.mesh.primitive_plane_add(size=40, location=(0, 0, 0))
floor = bpy.context.active_object
floor.name = "QA_Floor"
fm = bpy.data.materials.new("QA_FloorMat")
fm.use_nodes = True
fm.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.22, 0.22, 0.25, 1.0)
fm.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = 0.7
floor.data.materials.append(fm)

cd = bpy.data.cameras.new("QA_Cam")
cd.lens = 42.0
cd.sensor_width = 36.0
co = bpy.data.objects.new("QA_Cam", cd)
studio.objects.link(co)
sc.camera = co

# ---- render settings ---------------------------------------------------------
sc.render.use_motion_blur = False
sc.render.use_compositing = False
sc.render.use_sequencer = False
sc.cycles.samples = samples
sc.cycles.use_denoising = True
sc.cycles.max_bounces = 3
sc.cycles.device = "CPU"
tw, th = res.lower().split("x")
sc.render.resolution_x = int(tw)
sc.render.resolution_y = int(th)
sc.render.resolution_percentage = 100
sc.view_settings.view_transform = "Standard"
sc.view_settings.look = "None"
sc.view_settings.exposure = 0.0
sc.view_settings.gamma = 1.0
sc.render.image_settings.file_format = "JPEG" if jpeg else "PNG"
if jpeg:
    sc.render.image_settings.quality = 92
ext = "jpg" if jpeg else "png"

os.makedirs(out_dir, exist_ok=True)
dg = bpy.context.evaluated_depsgraph_get()
print("QA start: %d poses, %dx%d, %d samples" % (len(poses), sc.render.resolution_x, sc.render.resolution_y, samples), flush=True)
for name, f in poses:
    sc.frame_set(f)
    dg = bpy.context.evaluated_depsgraph_get()
    hips = []
    for rn in ("EMBER_rig", "VOLT_rig"):
        ob = bpy.data.objects[rn].evaluated_get(dg)
        hips.append(ob.matrix_world @ ob.pose.bones["mixamorig:Hips"].matrix.translation)
    cx = (hips[0].x + hips[1].x) * 0.5
    spread = abs(hips[0].x - hips[1].x)
    # fixed 42 mm side-on camera from -Y: whole body from feet (z 0) to raised fists (z ~2.0) in frame
    dist = max(4.2, spread * 1.45 + 3.3)
    co.location = (cx, -dist, 1.05)
    look = Vector((cx, 0.0, 1.0))
    co.rotation_euler = (look - Vector(co.location)).to_track_quat("-Z", "Y").to_euler()
    sc.render.filepath = os.path.join(out_dir, "qa_%03d_%s.%s" % (f, name, ext))
    t = time.time()
    bpy.ops.render.render(write_still=True)
    print("QA frame %d (%s) hips x %.2f / %.2f dist %.2f  %.1fs" % (f, name, hips[0].x, hips[1].x, dist, time.time() - t), flush=True)
print("QA_DONE")
