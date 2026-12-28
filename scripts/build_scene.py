"""Master build: assembles the complete film scene and saves SUPERHERO_FIGHT.blend.

Usage:
  blender -b --factory-startup --python scripts/build_scene.py -- [--out PATH] [--no-pack] [--fast]
"""
import os
import sys
import time

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import hz_animation as A  # noqa: E402
import hz_characters as HC  # noqa: E402
import hz_config  # noqa: E402
import hz_effects as FX  # noqa: E402
import hz_environment as ENV  # noqa: E402
import hz_scene as SC  # noqa: E402
from hz_common import BLEND_PATH, FRAME_END, get_collection  # noqa: E402

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
out_path = BLEND_PATH
if "--out" in argv:
    out_path = argv[argv.index("--out") + 1]
fast = "--fast" in argv

t0 = time.time()
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
sc.name = "SUPERHERO_FIGHT"
sc.unit_settings.system = "METRIC"

print("== building heroes (MPFB2 / MakeHuman CC0 assets)")
heroes_coll = get_collection("Heroes")
EM = HC.build_hero("EMBER", hz_config.EMBER, heroes_coll)
VO = HC.build_hero("VOLT", hz_config.VOLT, heroes_coll)
heroes = {"EMBER": EM, "VOLT": VO}
print("   heroes built in %.1fs" % (time.time() - t0))

# ---- fight animation ---------------------------------------------------------
print("== building the V2 fight animation (IK targets, contact-aware keys)")
import hz_choreo as CH  # noqa: E402
import hz_common as C  # noqa: E402

fight = CH.animate_fight(EM["rig"], VO["rig"])
for k, v in fight["contacts"].items():
    print("   contact %-42s %.3f m" % (k, v))
    if "PUNCH" not in k and v > 0.12:
        raise SystemExit("contact failed: %s gap %.3f m" % (k, v))
for tag, info in (("EMBER", fight["bakeE"]), ("VOLT", fight["bakeV"])):
    print("   %s IK clamps: %s  missing bones: %d" % (tag, info["clamps"] or "none", info["missing"]))
heroes["fx_points"] = CH.effect_points(fight["TE"], fight["TV"], fight["skE"], fight["skV"])
kt = CH.key_tables(fight["TE"], fight["TV"], fight["skE"], fight["skV"])
C.EMBER_KEYS[:] = kt["EMBER"]
C.VOLT_KEYS[:] = kt["VOLT"]

# ---- set ---------------------------------------------------------------------
print("== building rooftop environment")
env = ENV.build_environment()
print("== building effects")
fx = FX.build_effects(heroes, env)
print("== world, lights, cameras, compositor")
SC.build_world(hdri_rotation_deg=115.0, strength=0.32, fog_density=0.0030)
lights = SC.build_lights(env, heroes)
cams = SC.build_cameras()
SC.build_compositor()
SC.build_render_settings(samples=12 if fast else 32)
SC.keyframe_fades()
sc.camera = cams["CAM_01_Establishing"]["cam"]
sc.frame_set(1)

# ---- validation --------------------------------------------------------------
meshes = [o for o in bpy.data.objects if o.type == "MESH"]
print("== scene stats: %d objects (%d meshes), %d armatures, %d lights, %d cameras, %d materials" % (
    len(bpy.data.objects), len(meshes), len([o for o in bpy.data.objects if o.type == "ARMATURE"]),
    len([o for o in bpy.data.objects if o.type == "LIGHT"]), len([o for o in bpy.data.objects if o.type == "CAMERA"]),
    len(bpy.data.materials)))
for h in (EM, VO):
    rig = h["rig"]
    assert rig.animation_data and rig.animation_data.action, "missing action"
    n_keys = sum(len(fc.keyframe_points) for fc in rig.animation_data.action.fcurves)
    print("   %s rig: %d bones, %d f-curve keys" % (h["prefix"], len(rig.pose.bones), n_keys))
    assert n_keys > 20000, "animation was not baked: %d keys" % n_keys

# ---- pack and save -----------------------------------------------------------
if "--no-pack" not in argv:
    try:
        bpy.ops.file.pack_all()
    except Exception as e:  # noqa
        print("WARN pack_all:", e)
out_abs = os.path.abspath(out_path)
os.makedirs(os.path.dirname(out_abs), exist_ok=True)
bpy.ops.wm.save_as_mainfile(filepath=out_abs, compress=True)
print("== saved", out_path, "%.1f MB in %.1fs total" % (os.path.getsize(out_abs) / 1e6, time.time() - t0))
