"""Hero character builder (MPFB2 / MakeHuman, CC0 assets).

build_hero() creates a realistic human with skin (subsurface scattering), eyes,
brows, lashes, hair, a fitted suit, tactical boots, armour plates bound to the
skeleton, and returns handles used by the animation and effects code.
"""
import math
import os

import bmesh
import bpy
import addon_utils
from mathutils import Euler, Matrix, Vector

import hz_materials as M
from hz_common import get_collection, link

MPFB_ENABLED = False


def enable_mpfb():
    global MPFB_ENABLED
    if not MPFB_ENABLED:
        addon_utils.enable("bl_ext.user_default.mpfb", default_set=True)
        MPFB_ENABLED = True


# ----------------------------------------------------------------------------
# mesh helpers
# ----------------------------------------------------------------------------
def _uv_sphere(name, location, scale, material, segs=32, rings=16, rot=(0, 0, 0), coll=None):
    me = bpy.data.meshes.new(name)
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=segs, v_segments=rings, radius=1.0)
    for f in bm.faces:
        f.smooth = True
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new(name, me)
    (coll or bpy.context.scene.collection).objects.link(ob)
    ob.location = location
    ob.scale = scale
    ob.rotation_euler = Euler([math.radians(a) for a in rot], "XYZ")
    me.materials.append(material)
    return ob


def _cylinder_between(name, p1, p2, r1, r2, material, segs=24, coll=None, cap=True):
    p1 = Vector(p1)
    p2 = Vector(p2)
    axis = p2 - p1
    length = axis.length
    me = bpy.data.meshes.new(name)
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=cap, cap_tris=False, segments=segs, radius1=r1, radius2=r2, depth=length)
    for f in bm.faces:
        f.smooth = True
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new(name, me)
    (coll or bpy.context.scene.collection).objects.link(ob)
    ob.location = (p1 + p2) * 0.5
    ob.rotation_euler = axis.to_track_quat("Z", "Y").to_euler()
    me.materials.append(material)
    return ob


def bind_to_bone(ob, rig, bone_name, coll):
    """Rigidly attach an object to one bone (vertex group weight 1 + armature modifier)."""
    link(ob, coll)
    vg = ob.vertex_groups.new(name=bone_name)
    vg.add(list(range(len(ob.data.vertices))), 1.0, "REPLACE")
    mod = ob.modifiers.new("Armature", "ARMATURE")
    mod.object = rig
    mw = ob.matrix_world.copy()
    ob.parent = rig
    ob.matrix_parent_inverse = rig.matrix_world.inverted()
    ob.matrix_world = mw
    return ob


def apply_transform(ob):
    """Bake object transform into mesh data (needed before binding to a bone)."""
    me = ob.data
    me.transform(ob.matrix_basis)
    ob.matrix_basis = Matrix.Identity(4)
    me.update()


def bone_world(rig, short):
    b = rig.data.bones.get("mixamorig:" + short) or rig.data.bones.get(short)
    return rig.matrix_world @ b.head_local, rig.matrix_world @ b.tail_local


# ----------------------------------------------------------------------------
# hero builder
# ----------------------------------------------------------------------------
def build_hero(prefix, cfg, coll):
    enable_mpfb()
    from bl_ext.user_default.mpfb.services.humanservice import HumanService
    from bl_ext.user_default.mpfb.services.locationservice import LocationService
    from bl_ext.user_default.mpfb.services.targetservice import TargetService

    user = LocationService.get_user_data("")
    builtin = LocationService.get_mpfb_data("")

    macro = TargetService.get_default_macro_info_dict()
    for k, v in cfg["macro"].items():
        if k == "race":
            macro["race"] = v
        else:
            macro[k] = v

    base = HumanService.create_human(mask_helpers=True, detailed_helpers=False, extra_vertex_groups=False,
                                     macro_detail_dict=macro)
    rig = HumanService.add_builtin_rig(base, "mixamo")

    def add(rel, atype, subdiv=0, **kw):
        p = os.path.join(user, rel)
        if not os.path.exists(p):
            p = os.path.join(builtin, rel)
        if not os.path.exists(p):
            print("WARN missing asset", rel)
            return None
        try:
            return HumanService.add_mhclo_asset(p, base, asset_type=atype, subdiv_levels=subdiv, **kw)
        except Exception as e:  # noqa
            print("WARN asset failed", rel, repr(e))
            return None

    parts = {}
    parts["eyes"] = add(cfg.get("eyes", "eyes/high-poly/high-poly.mhclo"), "Eyes")
    parts["brows"] = add(cfg.get("brows", "eyebrows/eyebrow001/eyebrow001.mhclo"), "Eyebrows")
    parts["lashes"] = add(cfg.get("lashes", "eyelashes/eyelashes01/eyelashes01.mhclo"), "Eyelashes")
    parts["teeth"] = add("teeth/teeth_shape02/teeth_shape02.mhclo", "Teeth")
    parts["hair"] = add(cfg["hair"], "Hair")
    parts["suit"] = add(cfg["suit"], "Clothes")
    skin = os.path.join(user, "skins", cfg["skin"], cfg["skin"] + ".mhmat")
    if not os.path.exists(skin):
        skin = os.path.join(builtin, "skins", cfg["skin"], cfg["skin"] + ".mhmat")
    HumanService.set_character_skin(skin, base, skin_type="ENHANCED_SSS")

    # --- materials -----------------------------------------------------------
    suit_mat = M.suit_material("M_" + prefix + "_Suit", cfg["suit_base"], cfg["suit_accent"],
                               cfg["glow"], metallic=cfg.get("suit_metallic", 0.35),
                               rough=cfg.get("suit_rough", 0.34))
    armor_mat = M.armor_material("M_" + prefix + "_Armor", cfg["armor"], rough=0.32)
    trim_mat = M.armor_material("M_" + prefix + "_Trim", cfg["trim"], rough=0.34)
    boot_mat = M.simple_material("M_" + prefix + "_Boot", cfg["boot"], rough=0.42, coat=0.2, noise_bump=0.25,
                                 noise_scale=60)
    glow_mat = M.emission_material("M_" + prefix + "_Emblem", cfg["glow"], strength=1.6)
    mask_mat = M.simple_material("M_" + prefix + "_Mask", (0.015, 0.015, 0.018), rough=0.16, coat=0.6)

    if parts["suit"] is not None:
        parts["suit"].data.materials.clear()
        parts["suit"].data.materials.append(suit_mat)
    if parts["hair"] is not None:
        _tint_hair(parts["hair"], cfg.get("hair_color", (0.05, 0.035, 0.03)))

    # --- rebuild all skin weights geometrically ------------------------------
    if os.environ.get("HZ_AUTOSKIN", "1") == "1":
        nkept = _clean_body(base)
        print("  body verts kept after helper/skin-under-suit removal:", nkept)
        for o in [base] + [p for p in parts.values() if p is not None]:
            auto_skin(o, rig)
        print("  auto-skinned", prefix, len(parts) + 1, "meshes")

    # --- skin polish: wet-look oiled sheen + SSS tuned for Cycles -------------
    _tune_skin(base, cfg.get("skin_rough", 0.42))

    # keep only the body parts visible
    for o in bpy.data.objects:
        o.select_set(False)

    # --- body measurements for props -----------------------------------------
    b = {n: bone_world(rig, n) for n in ("Hips", "Spine", "Spine1", "Spine2", "Neck", "Head",
                                         "LeftArm", "RightArm", "LeftForeArm", "RightForeArm",
                                         "LeftHand", "RightHand", "LeftUpLeg", "RightUpLeg",
                                         "LeftLeg", "RightLeg", "LeftFoot", "RightFoot")}
    props = []

    # pauldrons (shoulder armour)
    for side in ("Left", "Right"):
        s = 1 if side == "Left" else -1
        h, t = b[side + "Arm"]
        c = h + (t - h).normalized() * 0.045 + Vector((s * 0.004, 0.0, 0.040))
        p = _uv_sphere(prefix + "_Pauldron_" + side, c, (0.064, 0.074, 0.042), armor_mat, rot=(0, s * 20, 0))
        apply_transform(p)
        props.append(bind_to_bone(p, rig, "mixamorig:" + side + "Arm", coll))
        p2 = _uv_sphere(prefix + "_PauldronPlate_" + side, c + Vector((s * 0.034, -0.004, 0.008)),
                        (0.038, 0.060, 0.028), trim_mat, rot=(0, s * 40, 0))
        apply_transform(p2)
        props.append(bind_to_bone(p2, rig, "mixamorig:" + side + "Arm", coll))

    # forearm gauntlets
    for side in ("Left", "Right"):
        h, t = b[side + "ForeArm"]
        p = _cylinder_between(prefix + "_Gauntlet_" + side, h + (t - h) * 0.42,
                              h + (t - h) * 0.92, 0.044, 0.036, armor_mat, segs=20)
        apply_transform(p)
        props.append(bind_to_bone(p, rig, "mixamorig:" + side + "ForeArm", coll))
        p2 = _cylinder_between(prefix + "_GauntletBand_" + side, h + (t - h) * 0.45,
                               h + (t - h) * 0.51, 0.048, 0.047, trim_mat, segs=20)
        apply_transform(p2)
        props.append(bind_to_bone(p2, rig, "mixamorig:" + side + "ForeArm", coll))

    # boots: shin cuff + foot shell (hides bare feet, gives a tactical silhouette)
    for side in ("Left", "Right"):
        sh, st = b[side + "Leg"]
        fh, ft = b[side + "Foot"]
        p = _cylinder_between(prefix + "_BootCuff_" + side, st + (sh - st) * 0.55, fh + Vector((0, 0, 0.035)),
                              0.064, 0.050, boot_mat, segs=20)
        apply_transform(p)
        props.append(bind_to_bone(p, rig, "mixamorig:" + side + "Leg", coll))
        toe = fh + Vector((0.0, -0.105, -0.03))
        p2 = _uv_sphere(prefix + "_BootFoot_" + side, toe, (0.052, 0.135, 0.05), boot_mat, rot=(8, 0, 0))
        apply_transform(p2)
        props.append(bind_to_bone(p2, rig, "mixamorig:" + side + "Foot", coll))
        p3 = _cylinder_between(prefix + "_BootBand_" + side, fh + Vector((0, 0, 0.075)), fh + Vector((0, 0, 0.12)),
                               0.062, 0.06, trim_mat, segs=20)
        apply_transform(p3)
        props.append(bind_to_bone(p3, rig, "mixamorig:" + side + "Leg", coll))

    # belt (measured on the suit: the torso skin is deleted under it)
    torso_ref = parts["suit"] if parts["suit"] is not None else base
    hips_h, _ = b["Hips"]
    waist_z = hips_h.z + 0.10
    belt = _belt_mesh(prefix + "_Belt", torso_ref, waist_z, armor_mat)
    apply_transform(belt)
    props.append(bind_to_bone(belt, rig, "mixamorig:Hips", coll))
    buckle = _uv_sphere(prefix + "_Buckle", (0.0, _front_y(torso_ref, waist_z) - 0.012, waist_z), (0.045, 0.022, 0.045),
                        trim_mat)
    apply_transform(buckle)
    props.append(bind_to_bone(buckle, rig, "mixamorig:Hips", coll))

    # chest emblem on the sternum
    s2h, s2t = b["Spine2"]
    chest_z = s2h.z + 0.075
    ey = _front_y(torso_ref, chest_z) - 0.008
    emblem = _cylinder_between(prefix + "_Emblem", (0, ey, chest_z), (0, ey + 0.012, chest_z), 0.052, 0.052, trim_mat, segs=32)
    apply_transform(emblem)
    props.append(bind_to_bone(emblem, rig, "mixamorig:Spine2", coll))
    emblem2 = _cylinder_between(prefix + "_EmblemCore", (0, ey - 0.004, chest_z), (0, ey + 0.006, chest_z), 0.034, 0.034, glow_mat, segs=32)
    apply_transform(emblem2)
    props.append(bind_to_bone(emblem2, rig, "mixamorig:Spine2", coll))

    # (a domino mask was prototyped here; it read as a helmet in test renders and was dropped)
    eye_c, eye_w, eye_h = _eye_metrics(parts["eyes"], rig)

    # energy glow spheres on both fists (for the charged strike effects)
    fist_glows = {}
    for side in ("Left", "Right"):
        hh, _ht = b[side + "Hand"]
        fh, ft = b[side + "ForeArm"]
        c = hh + (ft - fh).normalized() * 0.065
        g = _uv_sphere(prefix + "_FistGlow_" + side, c, (0.085, 0.085, 0.085),
                       M.energy_material("M_" + prefix + "_FistEnergy", cfg["glow"], strength=40.0), segs=20, rings=10)
        apply_transform(g)
        g.hide_render = True
        g.hide_viewport = True
        bind_to_bone(g, rig, "mixamorig:" + side + "Hand", coll)
        fist_glows[side] = g

    # --- rename for a clean scene graph --------------------------------------
    base.name = prefix + "_body"
    rig.name = prefix + "_rig"
    rig.data.name = prefix + "_rig"
    for key, o in parts.items():
        if o is not None:
            o.name = prefix + "_" + key
    # viewport-only helpers are hidden from renders already by the MASK modifier

    return {
        "prefix": prefix, "cfg": cfg, "rig": rig, "body": base, "parts": parts, "props": props,
        "fist_glows": fist_glows, "bones": b, "suit_mat": suit_mat, "glow_mat": glow_mat,
        "glow": cfg["glow"],
    }


# ----------------------------------------------------------------------------
# helpers
# ----------------------------------------------------------------------------
def _torso_verts(base, z, dz=0.025, max_x=0.30):
    """Body vertices at height z that belong to the torso/legs (exclude T-posed arms)."""
    return [v.co for v in base.data.vertices if abs(v.co.z - z) < dz and abs(v.co.x) < max_x]


def _clean_body(base):
    """Delete MakeHuman helper geometry and skin hidden under the suit, drop MASK mods."""
    me = base.data
    gi_body = base.vertex_groups["body"].index
    del_groups = {g.index for g in base.vertex_groups if g.name.startswith("Delete.")}
    keep = set()
    for v in me.vertices:
        wb = 0.0
        wd = 0.0
        for g in v.groups:
            if g.group == gi_body:
                wb = g.weight
            elif g.group in del_groups:
                wd = max(wd, g.weight)
        if wb > 0.5 and wd < 0.5:
            keep.add(v.index)
    bm = bmesh.new()
    bm.from_mesh(me)
    bm.verts.ensure_lookup_table()
    dele = [v for v in bm.verts if v.index not in keep]
    bmesh.ops.delete(bm, geom=dele, context="VERTS")
    bm.to_mesh(me)
    bm.free()
    me.update()
    for m in list(base.modifiers):
        if m.type == "MASK":
            base.modifiers.remove(m)
    return len(keep)


def auto_skin(obj, rig, power=8.0, max_inf=3, min_w=0.04):
    """Compute smooth skin weights geometrically from the bone segments.

    The bundled mixamo weight file is not aligned with every region of this base
    mesh (fingers, head), so weights are rebuilt from scratch: every vertex is
    bound to the nearest bone segments with a sharp inverse-distance falloff.
    Works for the body and every fitted asset (suit, hair, eyes...) in rest pose.
    """
    bones = [(b.name, b.head_local.copy(), b.tail_local.copy()) for b in rig.data.bones]
    me = obj.data
    obj.vertex_groups.clear()
    vgs = {name: obj.vertex_groups.new(name=name) for name, _, _ in bones}
    buckets = {name: {} for name, _, _ in bones}
    for v in me.vertices:
        co = v.co
        ds = []
        for name, a, b in bones:
            ab = b - a
            t = (co - a).dot(ab) / max(ab.length_squared, 1e-9)
            t = 0.0 if t < 0.0 else (1.0 if t > 1.0 else t)
            dx = co.x - (a.x + ab.x * t)
            dy = co.y - (a.y + ab.y * t)
            dz = co.z - (a.z + ab.z * t)
            ds.append((dx * dx + dy * dy + dz * dz, name))
        ds.sort(key=lambda x: x[0])
        near = ds[:max_inf]
        ws = [(1.0 / max(d, 1e-6)) ** (power / 2.0) for d, _ in near]
        s = sum(ws)
        ws = [w / s for w in ws]
        keep = [(name, w) for (d, name), w in zip(near, ws) if w >= min_w]
        s = sum(w for _, w in keep)
        for name, w in keep:
            buckets[name][v.index] = w / s
    for name, d in buckets.items():
        if d:
            vg = vgs[name]
            for idx, w in d.items():
                vg.add([idx], w, "REPLACE")
    return len(me.vertices)


def _front_y(base, z, dz=0.025):
    """Front-most (minimum Y) surface of the torso at height z, in rest coords."""
    ys = [c.y for c in _torso_verts(base, z, dz, max_x=0.22)]
    return (min(ys) if ys else -0.10)


def _belt_mesh(name, base, z, material, dz=0.022, thickness=0.016):
    tv = _torso_verts(base, z, dz, max_x=0.30)
    xs = [c.x for c in tv]
    ys = [c.y for c in tv]
    rx = (max(xs) - min(xs)) * 0.5 + 0.012
    cy = (max(ys) + min(ys)) * 0.5
    ry = (max(ys) - min(ys)) * 0.5 + 0.012
    segs = 40
    verts, faces = [], []
    for i in range(segs):
        a = 2 * math.pi * i / segs
        x, y = rx * math.cos(a), cy + ry * math.sin(a)
        nx, ny = math.cos(a), math.sin(a)
        for (zz, off) in ((-0.038, 0.0), (-0.030, thickness), (0.030, thickness), (0.038, 0.0)):
            verts.append((x + nx * off, y + ny * off, z + zz))
    for i in range(segs):
        a = i * 4
        b = ((i + 1) % segs) * 4
        for k in range(1, 3):
            faces.append((a + k, a + k + 1, b + k + 1, b + k))
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, [], faces)
    me.update()
    for p in me.polygons:
        p.use_smooth = True
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    me.materials.append(material)
    mod = ob.modifiers.new("Solidify", "SOLIDIFY")
    mod.thickness = 0.006
    return ob


def _eye_metrics(eyes, rig):
    if eyes is None:
        return Vector((0, -0.09, 1.62)), 0.065, 0.016
    mw = eyes.matrix_world
    co = [mw @ v.co for v in eyes.data.vertices]
    xs = [c.x for c in co]
    ys = [c.y for c in co]
    zs = [c.z for c in co]
    c = Vector(((max(xs) + min(xs)) / 2, (max(ys) + min(ys)) / 2, (max(zs) + min(zs)) / 2))
    return c, (max(xs) - min(xs)) / 2, (max(zs) - min(zs)) / 2


def _tint_hair(hair, color):
    """Replace the hair card material with a clean dark anisotropic-looking shader.

    (The bundled hair textures rendered pale lavender/washed out under the night
    lighting; a solid dyed shader reads far better at film distance.)"""
    m = M.simple_material("M_Hair_" + hair.name, color, rough=0.60, coat=0.0, noise_bump=0.8, noise_scale=70.0, spec=0.22)
    hair.data.materials.clear()
    hair.data.materials.append(m)


def _tune_skin(base, rough=0.42):
    for mat in base.data.materials:
        if mat is None or not mat.use_nodes:
            continue
        nt = mat.node_tree
        bsdf = next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None)
        if bsdf is None:
            continue
        _set = lambda k, v: bsdf.inputs.__setitem__(k, v) if k in bsdf.inputs else None  # noqa
        _set("Subsurface Weight", 0.85)
        if "Subsurface Scale" in bsdf.inputs:
            bsdf.inputs["Subsurface Scale"].default_value = 0.012
        if "Subsurface Radius" in bsdf.inputs:
            bsdf.inputs["Subsurface Radius"].default_value = (1.0, 0.32, 0.16)
        # add a roughness floor and a subtle wet sheen without removing the texture links
        for l in list(nt.links):
            if l.to_node == bsdf and l.to_socket.name == "Roughness":
                nt.links.remove(l)
        bsdf.inputs["Roughness"].default_value = rough
        _set("Specular IOR Level", 0.38)
        _set("Coat Weight", 0.0)
        _set("Coat Roughness", 0.3)
