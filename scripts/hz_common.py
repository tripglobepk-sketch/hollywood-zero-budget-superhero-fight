"""Shared constants and helpers for the HOLLYWOOD ZERO-BUDGET film pipeline."""
import math
import os
import random

import bpy
from mathutils import Euler, Matrix, Quaternion, Vector

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ASSETS = os.path.join(ROOT, "assets")
TOOLS = os.environ.get("HZ_TOOLS", "/tmp/hz_tools")
BLEND_PATH = os.environ.get("HZ_BLEND", os.path.join(ROOT, "SUPERHERO_FIGHT_V2.blend"))

FPS = 24
FRAME_START = 1
FRAME_END = 360
RES_X = 1280
RES_Y = 720
SEED = 20261227

# (shot, first scene frame, last scene frame, camera object name, title)
SHOTS = [
    (1, 1, 72, "CAM_01_Establishing", "Face-off - both fighters walk in and settle into guard"),
    (2, 73, 144, "CAM_02_FirstAttack", "Exchange - VOLT's cross is slipped, EMBER's counter lands"),
    (3, 145, 216, "CAM_03_Counterattack", "Kick and uppercut - push kick into the guard, uppercut to the chin"),
    (4, 217, 288, "CAM_04_Destruction", "Charge - fists collide, the shockwave blows the rooftop apart"),
    (5, 289, 360, "CAM_05_FinalImpact", "Final impact - EMBER's diving strike knocks VOLT down"),
]

# Impact frames (scene frames, 1-based) - keep in sync with scripts/hz_choreo.py
F_PUNCH = 100       # VOLT's left cross: EMBER slips it and parries with her left palm (miss)
F_COUNTER = 121     # EMBER's right cross lands on VOLT's jaw
F_KICK = 164        # EMBER's front push kick lands on VOLT's raised forearms
F_UPPER = 189       # EMBER's right uppercut lands on VOLT's chin
F_CLASH = 241       # both fists collide mid-air -> shockwave, debris, dust
F_FINAL = 323       # EMBER's dive lands on VOLT's raised guard
F_LAND = 329        # EMBER's landing crouch
F_KNOCKDOWN = 336   # VOLT hits the roof

# hero root-motion tables (frame, None, hips_x, hips_z, 0, 0); filled by build_scene.py
EMBER_KEYS = []
VOLT_KEYS = []


def rad(*a):
    return tuple(math.radians(x) for x in a)


def shot_for_frame(frame):
    for s in SHOTS:
        if s[1] <= frame <= s[2]:
            return s
    return SHOTS[-1]


def get_collection(name, parent=None):
    coll = bpy.data.collections.get(name)
    if coll is None:
        coll = bpy.data.collections.new(name)
        (parent or bpy.context.scene.collection).children.link(coll)
    return coll


def link(obj, coll):
    for c in list(obj.users_collection):
        c.objects.unlink(obj)
    coll.objects.link(obj)
    return obj


def new_mesh_object(name, verts, faces, coll=None, smooth=False, material=None):
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, [], faces)
    me.update()
    ob = bpy.data.objects.new(name, me)
    (coll or bpy.context.scene.collection).objects.link(ob)
    if smooth:
        for p in me.polygons:
            p.use_smooth = True
    if material is not None:
        me.materials.append(material)
    return ob


def set_key_interpolation(obj_or_id, interp="BEZIER", handle="AUTO_CLAMPED"):
    ad = obj_or_id.animation_data
    if not ad or not ad.action:
        return
    for fc in ad.action.fcurves:
        for kp in fc.keyframe_points:
            kp.interpolation = interp
            kp.handle_left_type = handle
            kp.handle_right_type = handle
        fc.update()


def look_at_euler(loc, target, roll=0.0):
    d = Vector(target) - Vector(loc)
    q = d.to_track_quat("-Z", "Y")
    e = q.to_euler()
    return e


def rng(seed=SEED):
    return random.Random(seed)
