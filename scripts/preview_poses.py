"""Developer tool: render a contact sheet of every named pose (not used for the film).

Usage: blender -b --factory-startup --python scripts/preview_poses.py -- <out_dir> [filter]
"""
import math
import os
import sys
import time

import bpy
from mathutils import Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import hz_animation as A  # noqa: E402
import hz_characters as HC  # noqa: E402
from hz_common import get_collection  # noqa: E402
import hz_config  # noqa: E402

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
out_dir = argv[0] if argv else "/tmp/pose_preview"
filt = argv[1] if len(argv) > 1 else ""
os.makedirs(out_dir, exist_ok=True)

bpy.ops.wm.read_factory_settings(use_empty=True)
coll = get_collection("Heroes")
EM = HC.build_hero("EMBER", hz_config.EMBER, coll)
VO = HC.build_hero("VOLT", hz_config.VOLT, coll)
VO["rig"].location = (5.0, 0, 0)
sc = bpy.context.scene

cam = bpy.data.cameras.new("Cam")
co = bpy.data.objects.new("Cam", cam)
sc.collection.objects.link(co)
sc.camera = co
cam.lens = 50

w = bpy.data.worlds.new("W")
sc.world = w
w.use_nodes = True
w.node_tree.nodes["Background"].inputs[0].default_value = (0.03, 0.04, 0.07, 1)


def light(name, loc, energy, color, size=2.0, tgt=(0, 0, 1.0)):
    l = bpy.data.lights.new(name, "AREA")
    l.energy = energy
    l.color = color
    l.size = size
    o = bpy.data.objects.new(name, l)
    sc.collection.objects.link(o)
    o.location = loc
    o.rotation_euler = (Vector(tgt) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()


light("key", (2.0, -3.0, 2.8), 500, (1.0, 0.85, 0.7))
light("rim", (-1.5, 2.5, 2.8), 900, (0.5, 0.68, 1.0))
light("fill", (-2.8, -2.2, 1.2), 150, (0.6, 0.72, 1.0))

sc.render.engine = "CYCLES"
sc.cycles.device = "CPU"
sc.cycles.samples = 10
sc.cycles.use_denoising = True
sc.render.resolution_x = 330
sc.render.resolution_y = 420
sc.render.threads_mode = "FIXED"
sc.render.threads = 2
sc.view_settings.view_transform = "AgX"
sc.render.image_settings.file_format = "PNG"

POSES = ["idle", "guard", "chamber_right", "punch_right", "block_catch", "shove", "stagger_back",
         "chamber_kick", "roundhouse", "duck", "spin_finish", "uppercut", "hit_launched", "crouch_land",
         "charge_right", "clash_right", "clash_left", "blown_back", "brace_slide", "hero_rise", "leap_cock",
         "dive_punch", "hero_land", "volt_guard_up", "volt_crush", "volt_down"]

idx = 0
for name in POSES:
    if filt and filt not in name:
        continue
    idx += 1
    fn = getattr(A, "p_" + name)
    pose = fn()
    rig = EM["rig"]
    rx = 0.0
    zoff = 0.0
    if name == "volt_down":
        rx = -82.0
        zoff = 0.16
        rig.location = (0.0, 0.0, zoff)
    else:
        rig.location = (0.0, 0.0, 0.0)
    rig.rotation_euler = (math.radians(rx), 0.0, math.radians(90.0))
    A.apply_pose(rig, pose)
    bpy.context.view_layer.update()
    co.location = (0.0, -4.4, 1.05)
    co.rotation_euler = (Vector((0.0, 0.0, 0.9)) - co.location).to_track_quat("-Z", "Y").to_euler()
    sc.render.filepath = os.path.join(out_dir, "%02d_%s.png" % (idx, name))
    bpy.ops.render.render(write_still=True)
    print("POSE", idx, name)
print("DONE", idx)
