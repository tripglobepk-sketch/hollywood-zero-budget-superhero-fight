"""Validate SUPERHERO_FIGHT_V2.blend integrity (run inside Blender).

Usage: blender -b SUPERHERO_FIGHT_V2.blend --python scripts/validate_blend.py
Exits with code 1 if a required element of the film is missing.
"""
import os
import sys

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from hz_common import FRAME_END, FRAME_START, SHOTS  # noqa: E402

errors = []
sc = bpy.context.scene

# 1. render setup
if sc.render.engine != "CYCLES":
    errors.append("render engine is not Cycles")
if (sc.render.resolution_x, sc.render.resolution_y, sc.render.resolution_percentage) != (1280, 720, 100):
    errors.append("resolution is not 1280x720 @100%%")
if sc.render.fps != 24:
    errors.append("fps is not 24")
if (sc.frame_start, sc.frame_end) != (FRAME_START, FRAME_END):
    errors.append("frame range is not 1..360")
if not sc.render.use_motion_blur:
    errors.append("motion blur disabled")
if sc.render.motion_blur_shutter > 0.30:
    errors.append("motion blur shutter too long for contact frames: %.2f" % sc.render.motion_blur_shutter)
if not sc.cycles.use_denoising:
    errors.append("denoising disabled")

# 2. cameras and markers
for (shot, f0, f1, cname, title) in SHOTS:
    if cname not in bpy.data.objects:
        errors.append("missing camera " + cname)
    elif not bpy.data.objects[cname].animation_data:
        errors.append("camera has no animation: " + cname)
marker_cams = {m.frame: m.camera.name for m in sc.timeline_markers if m.camera}
for (shot, f0, f1, cname, title) in SHOTS:
    if marker_cams.get(f0) != cname:
        errors.append("marker for shot %d does not bind %s" % (shot, cname))

# 3. heroes
for prefix in ("EMBER", "VOLT"):
    rig = bpy.data.objects.get(prefix + "_rig")
    if rig is None or rig.type != "ARMATURE":
        errors.append("missing rig " + prefix)
        continue
    if not rig.animation_data or not rig.animation_data.action:
        errors.append(prefix + " rig has no action")
    else:
        n = sum(len(fc.keyframe_points) for fc in rig.animation_data.action.fcurves)
        if n < 20000:
            errors.append(prefix + " action has too few keys: %d (V2 bakes every bone on every frame, ~76k)" % n)
        if not all(fc.keyframe_points and fc.keyframe_points[0].co.x <= FRAME_START and fc.keyframe_points[-1].co.x >= FRAME_END
                   for fc in rig.animation_data.action.fcurves if len(fc.keyframe_points) > 1):
            errors.append(prefix + " action does not span the whole film")
    if max(abs(v - 1.0) for v in rig.scale) > 1e-4:
        errors.append(prefix + " rig has non-unit scale")
    for part in ("body", "suit", "hair", "eyes"):
        o = bpy.data.objects.get(prefix + "_" + part)
        if o is None:
            errors.append("missing %s_%s" % (prefix, part))
        elif not any(m.type == "ARMATURE" and m.object == rig for m in o.modifiers):
            errors.append("%s_%s is not skinned to the rig" % (prefix, part))
        elif part in ("body", "suit") and not any(m.type == "CORRECTIVE_SMOOTH" for m in o.modifiers):
            errors.append("%s_%s has no corrective smooth modifier" % (prefix, part))
    for side in ("Left", "Right"):
        if bpy.data.objects.get("%s_FistGlow_%s" % (prefix, side)) is None:
            errors.append("missing fist glow %s %s" % (prefix, side))

# 4. environment / fx
for name in ("ENV_Floor", "ENV_WarehouseClad", "ENV_SignHelios", "ENV_FireBarrel", "ENV_ContainerA",
             "ENV_CityBlock_00"):
    if name not in bpy.data.objects:
        errors.append("missing set piece " + name)
fx_count = len([o for o in bpy.data.objects if o.name.startswith("FX_")])
if fx_count < 150:
    errors.append("effects layer looks incomplete: %d FX objects" % fx_count)

# 5. textures packed
unpacked = []
for img in bpy.data.images:
    if img.source == "FILE" and img.packed_file is None and img.filepath and not img.filepath.startswith("//"):
        if not os.path.exists(bpy.path.abspath(img.filepath)):
            unpacked.append(img.name)
if unpacked:
    errors.append("images with missing files: %s" % ", ".join(unpacked[:8]))

print("VALIDATION objects=%d meshes=%d fx=%d materials=%d images=%d" % (
    len(bpy.data.objects), len([o for o in bpy.data.objects if o.type == "MESH"]), fx_count,
    len(bpy.data.materials), len(bpy.data.images)))
if errors:
    print("VALIDATION_FAILED")
    for e in errors:
        print("  ERROR:", e)
        print("::error title=VALIDATION::" + e.replace("\n", " "))
    sys.exit(1)
print("VALIDATION_OK")
