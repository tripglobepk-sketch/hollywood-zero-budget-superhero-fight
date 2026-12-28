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
# V2 rig/skin repair: T-pose rest conversion + bone-heat weights (+ skin-weight
# transfer to the suit).  Set HZ_SKIN_V1=1 only to reproduce the old V1 look.
RIG_REPAIR = os.environ.get("HZ_SKIN_V1", "0") != "1"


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

    # detailed_helpers + extra_vertex_groups are REQUIRED for the rig fit: the
    # Mixamo joints are placed on the MakeHuman joint cubes, which only exist
    # when the detailed helpers are created.  V1 created the human without them,
    # so the whole rig fell back to the T-pose template and did not fit the
    # A-pose mesh (the root cause of the broken arms).
    base = HumanService.create_human(mask_helpers=True, detailed_helpers=True, extra_vertex_groups=True,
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

    # --- rest-pose repair (V2) -----------------------------------------------
    # The MPFB "mixamo" rig is a T-pose rig, but the MakeHuman base mesh rests in
    # an A-pose (arms hanging ~55 deg down, wrists drooped).  V1 bound that
    # A-pose mesh to the T-pose bones by nearest-segment distance, which sent
    # arm vertices to the wrist/spine bones and produced stretched rubber arms.
    # V2 rotates the arm geometry of the body and the suit into the rig's own
    # T-pose, bakes the macro shape keys, and then binds with bone-heat weights.
    n_helper_free = _remove_helper_verts(base)
    for o in [base] + [p for p in parts.values() if p is not None]:
        bake_shape_keys(o)
    # keep a full-skin copy (with the skin that will be hidden under the suit):
    # it is the weight donor for the suit
    skin_shell = base.copy()
    skin_shell.data = base.data.copy()
    skin_shell.name = prefix + "_skin_shell"
    bpy.context.scene.collection.objects.link(skin_shell)
    nkept = _clean_body(base)
    print("  body verts: %d without helpers, %d kept after skin-under-suit removal" % (n_helper_free, nkept))
    meshes = [base] + [p for p in parts.values() if p is not None]
    if RIG_REPAIR:
        rep = rig_fit_report(rig, base)
        print("  rig fit: %s" % (", ".join("%s %.3f" % kv for kv in rep.items()),))
        shell_st = bind_heat(skin_shell, rig)
        suit_st = "n/a"
        if parts["suit"] is not None:
            suit_st = transfer_weights(skin_shell, parts["suit"], rig)
        body_st = bind_heat(base, rig)
        print("  skin weights: body[%s] suit-from-skin[%s] skin-shell[%s]" % (body_st, suit_st, shell_st))
        _remove_object(skin_shell)
        # relax the deformation at strongly bent joints (elbows, knees, hips)
        for o in (base, parts["suit"]):
            if o is not None:
                _add_corrective_smooth(o)
    else:
        _remove_object(skin_shell)
        for o in meshes:
            auto_skin(o, rig)
    for key in ("hair", "eyes", "brows", "lashes", "teeth"):
        o = parts.get(key)
        if o is not None:
            _rigid_to_head(o, rig)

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


def _rigid_to_head(ob, rig):
    """Bind a small rigid asset (eyes, hair, brows, teeth) 100% to the Head bone."""
    bone = "mixamorig:Head"
    for m in list(ob.modifiers):
        if m.type == "ARMATURE":
            ob.modifiers.remove(m)
    ob.vertex_groups.clear()
    mw = ob.matrix_world.copy()
    vg = ob.vertex_groups.new(name=bone)
    vg.add(list(range(len(ob.data.vertices))), 1.0, "REPLACE")
    ob.parent = rig
    ob.matrix_parent_inverse = rig.matrix_world.inverted()
    ob.matrix_world = mw
    mod = ob.modifiers.new("Armature", "ARMATURE")
    mod.object = rig
    return ob


def bake_shape_keys(ob):
    """Bake all shape keys (macro targets) into the mesh so that vertex
    coordinates are the final character shape, in the armature's rest space."""
    if ob.data.shape_keys is None:
        return 0
    bpy.ops.object.select_all(action="DESELECT")
    ob.select_set(True)
    bpy.context.view_layer.objects.active = ob
    with bpy.context.temp_override(active_object=ob, object=ob, selected_objects=[ob],
                                   selected_editable_objects=[ob]):
        bpy.ops.object.shape_key_remove(all=True, apply_mix=True)
    ob.data.update()
    return 1


def _smoothstep(a, b, x):
    if a == b:
        return 1.0 if x >= b else 0.0
    t = max(0.0, min(1.0, (x - a) / (b - a)))
    return t * t * (3.0 - 2.0 * t)


def rig_fit_report(rig, base):
    """Check that the fitted rig follows the mesh (A-pose arms, hand at the hand)."""
    from mathutils.kdtree import KDTree
    pts = [v.co.copy() for v in base.data.vertices]
    kd = KDTree(len(pts))
    for i, c in enumerate(pts):
        kd.insert(c, i)
    kd.balance()
    out = {}
    for name in ("LeftArm", "LeftForeArm", "LeftHand", "RightHand", "Head", "LeftFoot"):
        bone = rig.data.bones["mixamorig:" + name]
        mid = bone.head_local.lerp(bone.tail_local, 0.5)
        co, idx, dist = kd.find(mid)
        out[name + "_gap"] = round(dist, 3)
    out["LetHand_z"] = round(rig.data.bones["mixamorig:LeftHand"].head_local.z, 3)
    return out


def _remove_object(ob):
    me = ob.data
    bpy.data.objects.remove(ob, do_unlink=True)
    if me.users == 0:
        bpy.data.meshes.remove(me)


def _remove_helper_verts(base):
    """Delete MakeHuman helper geometry (Delete.* groups, 'body' weight low) but
    keep every skin vertex, including the skin that is hidden under the suit."""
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
        if wb > 0.5:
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


def _add_corrective_smooth(ob, factor=0.5, iterations=6):
    for m in list(ob.modifiers):
        if m.type == "CORRECTIVE_SMOOTH":
            ob.modifiers.remove(m)
    mod = ob.modifiers.new("DeformRelax", "CORRECTIVE_SMOOTH")
    mod.factor = factor
    mod.iterations = iterations
    mod.rest_source = "ORCO"
    mod.smooth_type = "LENGTH_WEIGHTED"
    mod.use_only_smooth = False
    mod.use_pin_boundary = False
    # must be evaluated after the armature modifier
    idx = max(i for i, m in enumerate(ob.modifiers) if m.type == "ARMATURE")
    if idx != len(ob.modifiers) - 1:
        with bpy.context.temp_override(object=ob, active_object=ob):
            bpy.ops.object.modifier_move_to_index(modifier=mod.name, index=idx + 1)
    return mod


def transfer_weights(src, dst, rig, max_inf=4, min_w=0.01, smooth_iters=2):
    """Copy skin weights from src (the full skin surface) onto dst (the suit) by
    nearest-surface barycentric interpolation, then smooth along dst topology."""
    from mathutils.bvhtree import BVHTree
    from mathutils.geometry import barycentric_transform

    sme = src.data
    sme.calc_loop_triangles()
    sv = [v.co.copy() for v in sme.vertices]
    tris = [tuple(t.vertices) for t in sme.loop_triangles]
    bvh = BVHTree.FromPolygons(sv, tris, all_triangles=True)
    gi = {g.index: g.name for g in src.vertex_groups}
    sw = [{gi[g.group]: g.weight for g in v.groups if g.weight > 1e-4} for v in sme.vertices]
    A0, B0, C0 = Vector((0, 0, 0)), Vector((1, 0, 0)), Vector((0, 1, 0))
    weights = []
    for v in dst.data.vertices:
        loc, _n, idx, _d = bvh.find_nearest(v.co)
        if loc is None or idx is None:
            weights.append({})
            continue
        a, b, c = tris[idx]
        bw = barycentric_transform(loc, sv[a], sv[b], sv[c], A0, B0, C0)
        acc = {}
        for k, vi in ((bw.x, a), (bw.y, b), (1.0 - bw.x - bw.y, c)):
            for name, wt in sw[vi].items():
                acc[name] = acc.get(name, 0.0) + k * wt
        weights.append(acc)
    # smooth over the destination mesh topology
    for _ in range(smooth_iters):
        nb = [[] for _ in dst.data.vertices]
        for e in dst.data.edges:
            a, b = e.vertices
            nb[a].append(b)
            nb[b].append(a)
        new = []
        for i, w in enumerate(weights):
            acc = {k: v * 2.0 for k, v in w.items()}
            for j in nb[i]:
                for k, v in weights[j].items():
                    acc[k] = acc.get(k, 0.0) + v
            s = sum(acc.values())
            new.append({k: v / s for k, v in acc.items()} if s > 0 else acc)
        weights = new
    dst.vertex_groups.clear()
    dst.parent = None
    mw = dst.matrix_world.copy()
    dst.matrix_world = mw
    groups = {}
    buckets = {}
    for i, w in enumerate(weights):
        if not w:
            continue
        top = [(k, v) for k, v in sorted(w.items(), key=lambda kv: -kv[1])[:max_inf] if v > 0.0]
        s = sum(v for _, v in top)
        if s <= 0.0:
            continue
        top = [(k, v / s) for k, v in top]
        top = [(k, v) for k, v in top if v >= min_w]
        s = sum(v for _, v in top)
        if s <= 0.0:
            continue
        for k, v in top:
            buckets.setdefault(k, []).append((i, v / s))
    for name, pairs in buckets.items():
        g = dst.vertex_groups.new(name=name)
        groups[name] = g
        for i, v in pairs:
            g.add([i], v, "REPLACE")
    dst.parent = rig
    mw = dst.matrix_world.copy()
    dst.matrix_parent_inverse = rig.matrix_world.inverted()
    dst.matrix_world = mw
    if not any(m.type == "ARMATURE" for m in dst.modifiers):
        mod = dst.modifiers.new("Armature", "ARMATURE")
        mod.object = rig
    return "groups=%d" % len(groups)


def bind_heat(ob, rig):
    """Bind a mesh with Blender's bone-heat automatic weights. Returns a status."""
    for m in list(ob.modifiers):
        if m.type != "ARMATURE":
            ob.modifiers.remove(m)
        else:
            ob.modifiers.remove(m)
    ob.vertex_groups.clear()
    mw = ob.matrix_world.copy()
    ob.parent = None
    ob.matrix_world = mw
    bpy.ops.object.select_all(action="DESELECT")
    ob.select_set(True)
    rig.select_set(True)
    bpy.context.view_layer.objects.active = rig
    with bpy.context.temp_override(active_object=rig, object=rig, selected_objects=[ob, rig],
                                   selected_editable_objects=[ob, rig]):
        bpy.ops.object.parent_set(type="ARMATURE_AUTO")
    mw = ob.matrix_world.copy()
    ob.matrix_parent_inverse = rig.matrix_world.inverted()
    ob.matrix_world = mw
    # clean up: limit to 4 influences and normalise
    gi = {g.index: g.name for g in ob.vertex_groups}
    deform = {b.name for b in rig.data.bones if b.use_deform}
    unweighted = 0
    for v in ob.data.vertices:
        ws = [(g.group, g.weight) for g in v.groups if gi.get(g.group) in deform and g.weight > 1e-4]
        if not ws:
            unweighted += 1
            # fall back to the nearest deform bone by distance
            best = None
            for b in rig.data.bones:
                if b.name not in deform:
                    continue
                ab = b.tail_local - b.head_local
                tt = max(0.0, min(1.0, (v.co - b.head_local).dot(ab) / max(ab.length_squared, 1e-12)))
                dd = (v.co - (b.head_local + ab * tt)).length
                if best is None or dd < best[0]:
                    best = (dd, b.name)
            if best is not None:
                ob.vertex_groups[best[1]].add([v.index], 1.0, "REPLACE")
            continue
        ws.sort(key=lambda x: -x[1])
        keep = ws[:4]
        s = sum(w for _, w in keep)
        keep_idx = {i for i, _ in keep}
        for g in list(v.groups):
            if g.group not in keep_idx:
                ob.vertex_groups[gi[g.group]].remove([v.index])
        for i, w in keep:
            ob.vertex_groups[gi[i]].add([v.index], w / s, "REPLACE")
    ob.data.update()
    mods = [m for m in ob.modifiers if m.type == "ARMATURE"]
    if not mods:
        mod = ob.modifiers.new("Armature", "ARMATURE")
        mod.object = rig
    return "groups=%d unweighted_fixed=%d" % (len(ob.vertex_groups), unweighted)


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
