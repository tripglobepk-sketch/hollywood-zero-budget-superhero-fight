"""Scene dressing: HDRI world, cinematic lighting, five animated cameras with
depth of field, compositor (bloom, lens distortion, vignette, mist haze),
AgX colour grading and final Cycles render settings."""
import math
import os
import random

import bpy
from mathutils import Euler, Vector

from hz_animation import EMBER_KEYS, VOLT_KEYS
from hz_common import (ASSETS, F_CLASH, F_FINAL, F_LAND, FPS, FRAME_END, FRAME_START, RES_X, RES_Y, SHOTS,
                       get_collection, look_at_euler)

# ----------------------------------------------------------------------------
# world + atmosphere
# ----------------------------------------------------------------------------
def build_world(hdri_rotation_deg=115.0, strength=0.32, fog_density=0.0030):
    sc = bpy.context.scene
    w = bpy.data.worlds.new("WORLD_NightCity")
    sc.world = w
    w.use_nodes = True
    nt = w.node_tree
    for n in list(nt.nodes):
        nt.nodes.remove(n)
    out = nt.nodes.new("ShaderNodeOutputWorld")
    out.location = (600, 0)
    bg = nt.nodes.new("ShaderNodeBackground")
    bg.location = (0, 120)
    env = nt.nodes.new("ShaderNodeTexEnvironment")
    env.location = (-500, 120)
    hdr = os.path.join(ASSETS, "hdri", "shanghai_bund_4k.hdr")
    env.image = bpy.data.images.load(hdr, check_existing=True)
    mapping = nt.nodes.new("ShaderNodeMapping")
    mapping.location = (-800, 120)
    mapping.inputs["Rotation"].default_value = (0.0, 0.0, math.radians(hdri_rotation_deg))
    tc = nt.nodes.new("ShaderNodeTexCoord")
    tc.location = (-1050, 120)
    nt.links.new(tc.outputs["Generated"], mapping.inputs["Vector"])
    nt.links.new(mapping.outputs["Vector"], env.inputs["Vector"])
    nt.links.new(env.outputs["Color"], bg.inputs["Color"])
    bg.inputs["Strength"].default_value = strength
    nt.links.new(bg.outputs["Background"], out.inputs["Surface"])

    # Atmospheric depth is produced with the Mist pass in the compositor (aerial
    # perspective) plus the dust/smoke volumes in the FX layer. A world volume was
    # benchmarked at +13 s per preview frame and made the film unrenderable, so it
    # is deliberately not used.
    w.mist_settings.start = 5.0
    w.mist_settings.depth = 60.0
    w.mist_settings.falloff = "QUADRATIC"
    return w


# ----------------------------------------------------------------------------
# lights
# ----------------------------------------------------------------------------
def _area(name, loc, target, energy, color, size, coll, size_y=None, shape="RECTANGLE", spread=None):
    ld = bpy.data.lights.new(name, "AREA")
    ld.energy = energy
    ld.color = color
    ld.shape = shape
    ld.size = size
    if size_y is not None:
        ld.size_y = size_y
    if spread is not None:
        ld.spread = spread
    ob = bpy.data.objects.new(name, ld)
    coll.objects.link(ob)
    ob.location = loc
    ob.rotation_euler = look_at_euler(loc, target)
    ob.visible_camera = False
    return ob


def _spot(name, loc, target, energy, color, angle_deg, blend, radius, coll):
    ld = bpy.data.lights.new(name, "SPOT")
    ld.energy = energy
    ld.color = color
    ld.spot_size = math.radians(angle_deg)
    ld.spot_blend = blend
    ld.shadow_soft_size = radius
    ob = bpy.data.objects.new(name, ld)
    coll.objects.link(ob)
    ob.location = loc
    ob.rotation_euler = look_at_euler(loc, target)
    ob.visible_camera = False
    return ob


def build_lights(env, heroes):
    coll = get_collection("Lights")
    L = {}

    # big soft moon/sky top light (cool) and a warm city bounce from camera-left
    L["top"] = _area("LGT_SkyTop", (0.0, 4.0, 12.0), (0.3, 0.0, 1.0), 420.0, (0.55, 0.68, 1.0), 9.0, coll)
    L["warm_side"] = _area("LGT_WarmSide", (-8.5, -5.0, 5.5), (0.5, 0.0, 1.2), 720.0, (1.0, 0.62, 0.34), 5.0, coll)
    L["cool_side"] = _area("LGT_CoolSide", (9.5, -4.0, 4.5), (0.5, 0.0, 1.2), 650.0, (0.40, 0.62, 1.0), 5.0, coll)
    # warehouse sign glow (amber backlight from the -Y wall)
    L["sign"] = _area("LGT_SignGlow", (0.0, -7.4, 7.4), (0.0, 0.0, 1.5), 450.0, (1.0, 0.42, 0.14), 9.0, coll, size_y=2.2)
    # floodlight poles -> visible spot beams in the haze
    for i, (px, py, pz) in enumerate(env["pole_targets"]):
        tx = -2.6 if i == 0 else 2.6
        L["spot%d" % i] = _spot("LGT_PoleSpot_%d" % i, (px, py, pz + 0.05), (tx, 0.2, 0.9), 3200.0, (1.0, 0.88, 0.72),
                                46.0, 0.45, 0.12, coll)
    # cool rim from behind the skyline side to separate the silhouettes
    L["rim_back"] = _area("LGT_RimBack", (0.0, 8.6, 3.4), (0.3, 0.0, 1.3), 700.0, (0.45, 0.62, 1.0), 7.0, coll, size_y=0.8)

    # hero key lights that travel with each fighter (keyed from the root motion tables)
    def follow(name, keys, dx, dy, dz, tx, ty, tz, energy, color, size=2.2, rz_from_z=True):
        ob = _area(name, (keys[0][2] + dx, dy, dz), (keys[0][2] + tx, ty, keys[0][3] + tz), energy, color, size, coll)
        for (f, fn, x, z, rzex, rx) in keys:
            ob.location = (x + dx, dy, dz)
            ob.rotation_euler = look_at_euler(ob.location, (x + tx, ty, z + tz))
            ob.keyframe_insert("location", frame=f)
            ob.keyframe_insert("rotation_euler", frame=f)
        return ob

    L["ember_key"] = follow("LGT_EmberKey", EMBER_KEYS, 0.9, -3.1, 2.9, 0.0, 0.0, 1.25, 105.0, (1.0, 0.80, 0.62))
    L["volt_key"] = follow("LGT_VoltKey", VOLT_KEYS, -0.9, -3.1, 2.9, 0.0, 0.0, 1.25, 90.0, (0.62, 0.78, 1.0))
    # low warm kickers right above the rooftop to rake the wet floor
    L["floor_kick"] = _area("LGT_FloorKick", (0.0, -3.2, 0.35), (0.0, 2.0, 0.2), 150.0, (1.0, 0.55, 0.30), 6.0, coll, size_y=0.6)
    return L


# ----------------------------------------------------------------------------
# cameras
# ----------------------------------------------------------------------------
def _interp_keys(keys, f):
    def V(k):
        return Vector(k[1])

    if f <= keys[0][0]:
        return V(keys[0])
    for i in range(len(keys) - 1):
        a, b = keys[i], keys[i + 1]
        if a[0] <= f <= b[0]:
            t = (f - a[0]) / max(1, b[0] - a[0])
            t = t * t * (3 - 2 * t)
            return V(a) * (1 - t) + V(b) * t
    return V(keys[-1])


def _interp_vals(keys, f):
    if f <= keys[0][0]:
        return keys[0][1]
    for i in range(len(keys) - 1):
        a, b = keys[i], keys[i + 1]
        if a[0] <= f <= b[0]:
            t = (f - a[0]) / max(1, b[0] - a[0])
            t = t * t * (3 - 2 * t)
            return a[1] * (1 - t) + b[1] * t
    return keys[-1][1]


def _shake(f, impacts, seed=0):
    """Decaying high-frequency camera shake triggered by impact frames."""
    out = Vector((0, 0, 0))
    for k, (fi, amp) in enumerate(impacts):
        if f >= fi:
            t = (f - fi) / FPS
            decay = math.exp(-t * 5.0)
            a = amp * decay
            out += Vector((math.sin(f * 2.31 + k * 1.3 + seed), 0.0, math.sin(f * 3.17 + k * 0.7 + seed))) * a
            out += Vector((math.sin(f * 1.07 + k * 0.4) * 0.4, 0.0, math.cos(f * 1.77 + k) * 0.4)) * a
    return out


# shot definitions: camera location keys, target keys, lens keys, fstop, impacts [(frame, amplitude)]
CAM_DEFS = {
    "CAM_01_Establishing": dict(
        loc=[(1, (6.4, -6.6, 5.6)), (24, (4.0, -6.2, 4.0)), (48, (1.7, -5.6, 2.3)), (72, (0.3, -5.5, 1.55))],
        tgt=[(1, (0.2, 0.0, 1.3)), (36, (0.2, 0.0, 1.15)), (72, (0.05, 0.0, 1.05))],
        lens=[(1, 26.0), (36, 29.0), (72, 36.0)], fstop=4.0, impacts=[], drift=0.02),
    "CAM_02_FirstAttack": dict(
        loc=[(73, (1.6, -5.6, 1.05)), (92, (0.9, -4.8, 0.95)), (107, (0.35, -4.1, 0.88)),
             (122, (-0.4, -4.0, 0.9)), (144, (-0.9, -4.2, 0.95))],
        tgt=[(73, (0.3, 0.0, 1.05)), (92, (-0.1, 0.0, 1.05)), (107, (-0.55, 0.0, 1.12)),
             (122, (-0.3, 0.0, 1.0)), (144, (-0.2, 0.0, 1.05))],
        lens=[(73, 40.0), (92, 46.0), (107, 52.0), (122, 50.0), (144, 50.0)], fstop=2.8,
        impacts=[(107, 0.018)], drift=0.012),
    "CAM_03_Counterattack": dict(
        loc=[(145, (1.9, -3.9, 1.15)), (164, (1.3, -3.5, 0.9)), (176, (0.4, -3.6, 1.0)),
             (189, (-0.5, -3.7, 1.0)), (204, (-0.9, -4.6, 1.05)), (216, (-0.8, -4.9, 1.0))],
        tgt=[(145, (0.45, 0.0, 1.05)), (164, (0.65, 0.0, 1.1)), (176, (0.55, 0.0, 1.08)),
             (189, (0.98, 0.0, 1.12)), (204, (1.95, 0.0, 0.98)), (216, (2.0, 0.0, 0.95))],
        lens=[(145, 46.0), (164, 50.0), (176, 50.0), (189, 52.0), (204, 44.0), (216, 42.0)], fstop=2.8,
        impacts=[(164, 0.012), (189, 0.03), (204, 0.02)], drift=0.012),
    "CAM_04_Destruction": dict(
        loc=[(217, (0.5, -6.3, 1.35)), (232, (0.35, -5.8, 1.0)), (241, (0.25, -5.9, 0.78)),
             (250, (0.3, -6.6, 0.7)), (270, (0.35, -6.8, 0.8)), (288, (0.4, -6.5, 0.9))],
        tgt=[(217, (1.4, 0.0, 1.2)), (232, (0.6, 0.0, 1.2)), (241, (0.3, 0.0, 1.25)),
             (250, (0.25, 0.0, 1.35)), (270, (0.2, 0.0, 1.3)), (288, (0.2, 0.0, 1.25))],
        lens=[(217, 30.0), (232, 28.0), (241, 26.0), (250, 26.0), (288, 28.0)], fstop=4.0,
        impacts=[(241, 0.085), (247, 0.03)], drift=0.015),
    "CAM_05_FinalImpact": dict(
        loc=[(289, (-0.4, -5.8, 0.9)), (301, (0.4, -4.8, 0.7)), (312, (1.3, -3.9, 0.45)),
             (323, (1.65, -3.6, 0.5)), (332, (1.5, -3.45, 0.52)), (345, (1.3, -3.2, 0.58)), (360, (1.12, -2.95, 0.64))],
        tgt=[(289, (0.2, 0.0, 1.1)), (301, (0.85, 0.0, 1.25)), (312, (1.9, 0.0, 2.05)),
             (323, (2.9, 0.0, 1.05)), (332, (2.85, 0.0, 0.85)), (345, (2.8, 0.0, 0.95)), (360, (2.72, 0.0, 1.0))],
        lens=[(289, 28.0), (301, 30.0), (312, 32.0), (323, 34.0), (332, 36.0), (360, 42.0)], fstop=2.8,
        impacts=[(323, 0.07), (F_LAND, 0.03)], drift=0.014),
}


def build_cameras():
    coll = get_collection("Cameras")
    cams = {}
    for (shot, f0, f1, cname, title) in SHOTS:
        d = CAM_DEFS[cname]
        cd = bpy.data.cameras.new(cname)
        cd.sensor_width = 36.0
        cd.clip_start = 0.05
        cd.clip_end = 400.0
        cam = bpy.data.objects.new(cname, cd)
        coll.objects.link(cam)
        tgt = bpy.data.objects.new(cname + "_Target", None)
        tgt.empty_display_size = 0.3
        coll.objects.link(tgt)
        con = cam.constraints.new("TRACK_TO")
        con.target = tgt
        con.track_axis = "TRACK_NEGATIVE_Z"
        con.up_axis = "UP_Y"
        cd.dof.use_dof = True
        cd.dof.focus_object = tgt
        cd.dof.aperture_fstop = d["fstop"]
        cd.dof.aperture_blades = 7
        # bake keys every 2 frames: smooth interpolation + handheld drift + impact shake
        r = random.Random(hash(cname) & 0xFFFF)
        ph1, ph2 = r.uniform(0, 6.28), r.uniform(0, 6.28)
        frames = list(range(f0, f1 + 1, 2))
        if frames[-1] != f1:
            frames.append(f1)
        for f in frames:
            loc = _interp_keys(d["loc"], f)
            tg = _interp_keys(d["tgt"], f)
            t = (f - f0) / FPS
            drift = Vector((math.sin(t * 1.15 + ph1) * d["drift"], 0.0, math.sin(t * 1.6 + ph2) * d["drift"] * 0.7))
            sh = _shake(f, d["impacts"])
            cam.location = loc + drift + Vector((sh.x, 0.0, sh.z))
            tg_t = tg + Vector((sh.x * 0.4, 0.0, sh.z * 0.4)) + Vector((math.sin(t * 0.8 + ph2) * 0.02, 0.0,
                                                                        math.sin(t * 1.05 + ph1) * 0.015))
            tgt.location = tg_t
            cam.keyframe_insert("location", frame=f)
            tgt.keyframe_insert("location", frame=f)
        # lens keys (eased) -> keyed at base frames and midpoints
        for f, v in d["lens"]:
            cd.lens = v
            cd.keyframe_insert("lens", frame=f)
        # timeline marker: camera cut
        mk = bpy.context.scene.timeline_markers.new("SHOT_%d" % shot, frame=f0)
        mk.camera = cam
        cams[cname] = {"cam": cam, "target": tgt, "data": cd, "shot": shot, "title": title, "range": (f0, f1)}
    bpy.context.scene.timeline_markers.new("END", frame=FRAME_END)
    return cams


# ----------------------------------------------------------------------------
# compositor + colour management + render settings
# ----------------------------------------------------------------------------
def build_compositor():
    sc = bpy.context.scene
    sc.use_nodes = True
    nt = sc.node_tree
    for n in list(nt.nodes):
        nt.nodes.remove(n)
    try:
        bpy.context.view_layer.use_pass_mist = True
    except Exception:
        pass
    rl = nt.nodes.new("CompositorNodeRLayers")
    rl.location = (-700, 0)
    comp = nt.nodes.new("CompositorNodeComposite")
    comp.location = (700, 0)

    glare = nt.nodes.new("CompositorNodeGlare")
    glare.location = (-400, 100)
    # Blender 4.2 fog-glow glare (soft halos around hot highlights)
    for attr, val in (("glare_type", "FOG_GLOW"), ("quality", "MEDIUM")):
        try:
            setattr(glare, attr, val)
        except Exception:
            pass
    for name, val in (("Threshold", 2.2), ("Smoothness", 0.5), ("Strength", 0.4), ("Saturation", 1.0),
                      ("Size", 0.75)):
        if name in glare.inputs:
            try:
                glare.inputs[name].default_value = val
            except Exception:
                pass
    try:
        glare.size = 8
        glare.threshold = 2.2
        glare.mix = -0.6
    except Exception:
        pass
    nt.links.new(rl.outputs["Image"], glare.inputs["Image"])

    # subtle chromatic dispersion + barrel distortion (lens character)
    lens = nt.nodes.new("CompositorNodeLensdist")
    lens.location = (-150, 100)
    try:
        lens.inputs["Distort"].default_value = 0.012
        lens.inputs["Dispersion"].default_value = 0.012
    except Exception:
        pass
    nt.links.new(glare.outputs["Image"], lens.inputs["Image"])

    # vignette
    ell = nt.nodes.new("CompositorNodeEllipseMask")
    ell.location = (-400, -250)
    ell.width = 0.92
    ell.height = 0.92
    blur = nt.nodes.new("CompositorNodeBlur")
    blur.location = (-150, -250)
    blur.filter_type = "FAST_GAUSS"
    blur.use_relative = True
    blur.factor_x = 12.0
    blur.factor_y = 12.0
    nt.links.new(ell.outputs["Mask"], blur.inputs["Image"])
    vig = nt.nodes.new("CompositorNodeMixRGB")
    vig.blend_type = "MULTIPLY"
    vig.location = (120, 50)
    vig.inputs["Fac"].default_value = 0.55
    nt.links.new(lens.outputs["Image"], vig.inputs[1])
    nt.links.new(blur.outputs["Image"], vig.inputs[2])

    # aerial perspective: blend a cold haze colour by the Mist pass (0..~0.8)
    mist_fac = nt.nodes.new("CompositorNodeMath")
    mist_fac.operation = "MULTIPLY"
    mist_fac.location = (-400, -450)
    mist_fac.inputs[1].default_value = 0.38
    mist_fac.use_clamp = True
    nt.links.new(rl.outputs["Mist"], mist_fac.inputs[0])
    haze = nt.nodes.new("CompositorNodeMixRGB")
    haze.blend_type = "MIX"
    haze.location = (350, 50)
    haze.inputs[2].default_value = (0.055, 0.085, 0.16, 1.0)
    nt.links.new(mist_fac.outputs[0], haze.inputs[0])
    nt.links.new(vig.outputs["Image"], haze.inputs[1])
    nt.links.new(haze.outputs["Image"], comp.inputs["Image"])
    return nt


def build_render_settings(samples=40, preview=False):
    sc = bpy.context.scene
    r = sc.render
    r.engine = "CYCLES"
    sc.cycles.device = "CPU"
    sc.cycles.samples = samples
    sc.cycles.use_adaptive_sampling = True
    sc.cycles.adaptive_threshold = 0.05
    sc.cycles.adaptive_min_samples = max(8, samples // 4)
    sc.cycles.use_denoising = True
    try:
        sc.cycles.denoiser = "OPENIMAGEDENOISE"
        sc.cycles.denoising_input_passes = "RGB_ALBEDO_NORMAL"
        sc.cycles.denoising_prefilter = "ACCURATE"
    except Exception:
        pass
    sc.cycles.max_bounces = 6
    sc.cycles.diffuse_bounces = 3
    sc.cycles.glossy_bounces = 3
    sc.cycles.transmission_bounces = 2
    sc.cycles.volume_bounces = 0
    sc.cycles.transparent_max_bounces = 4
    sc.cycles.volume_step_rate = 6.0
    sc.cycles.volume_max_steps = 16
    sc.cycles.sample_clamp_indirect = 8.0
    sc.cycles.sample_clamp_direct = 0.0
    sc.cycles.caustics_reflective = False
    sc.cycles.caustics_refractive = False
    sc.cycles.blur_glossy = 1.0
    sc.cycles.use_fast_gi = False
    r.use_persistent_data = True
    # motion blur (camera + deformation)
    r.use_motion_blur = True
    r.motion_blur_shutter = 0.42
    sc.cycles.motion_blur_position = "CENTER"
    r.resolution_x = RES_X
    r.resolution_y = RES_Y
    r.resolution_percentage = 100
    r.fps = FPS
    r.fps_base = 1.0
    sc.frame_start = FRAME_START
    sc.frame_end = FRAME_END
    r.image_settings.file_format = "PNG"
    r.image_settings.color_mode = "RGB"
    r.image_settings.color_depth = "8"
    r.image_settings.compression = 35
    r.film_transparent = False
    r.use_file_extension = True
    # colour management: AgX filmic with a punchy contrast look
    sc.view_settings.view_transform = "AgX"
    try:
        sc.view_settings.look = "AgX - Medium High Contrast"
    except Exception:
        pass
    sc.view_settings.exposure = 0.08
    sc.view_settings.gamma = 1.0
    sc.display_settings.display_device = "sRGB"
    return sc


def keyframe_fades():
    """Fades in/out are applied at encode time (ffmpeg) so still-frame renders
    always use the final exposure. Kept as a hook for the build script."""
    bpy.context.scene.view_settings.exposure = 0.08
