"""Physical effects, all keyed to the choreography (no random 'always on' VFX):

  * shockwave rings + core flash + impact lights at the clash and final blow
  * volumetric dust clouds that expand and fade
  * ballistic concrete debris (bounces, spins, comes to rest)
  * glowing sparks, hot fragments, embers
  * fire barrel flame + flicker light, vent steam
  * fist energy glow keyframed onto the hero hands
  * floor cracks / scorch decal and lifted slabs
  * neon sign flicker and blow-out at the clash
"""
import math
import random

import bmesh
import bpy
from mathutils import Euler, Vector

import hz_materials as M
from hz_common import (EMBER_KEYS, F_CLASH, F_COUNTER, F_FINAL, F_KNOCKDOWN, F_KICK, F_LAND, F_PUNCH, F_UPPER, FPS, VOLT_KEYS,
                       get_collection, link)

GRAVITY = -9.81


# ----------------------------------------------------------------------------
# mesh builders
# ----------------------------------------------------------------------------
def _icosphere(name, radius, mat, subdiv=1, coll=None, smooth=True):
    me = bpy.data.meshes.new(name)
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=subdiv, radius=radius)
    for f in bm.faces:
        f.smooth = smooth
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new(name, me)
    (coll or bpy.context.scene.collection).objects.link(ob)
    me.materials.append(mat)
    return ob


def _rock(name, size, mat, rnd, coll):
    me = bpy.data.meshes.new(name)
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=1, radius=1.0)
    for v in bm.verts:
        k = rnd.uniform(0.55, 1.35)
        v.co.x *= k * size[0]
        v.co.y *= k * size[1]
        v.co.z *= k * size[2]
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new(name, me)
    coll.objects.link(ob)
    me.materials.append(mat)
    return ob


def _ring(name, radius, minor, mat, coll, segs=72, minor_segs=8):
    verts, faces = [], []
    for i in range(segs):
        a = 2 * math.pi * i / segs
        for j in range(minor_segs):
            b = 2 * math.pi * j / minor_segs
            rr = radius + minor * math.cos(b)
            verts.append((rr * math.cos(a), rr * math.sin(a), minor * math.sin(b)))
    for i in range(segs):
        for j in range(minor_segs):
            a = i * minor_segs + j
            b = i * minor_segs + (j + 1) % minor_segs
            c = ((i + 1) % segs) * minor_segs + (j + 1) % minor_segs
            d = ((i + 1) % segs) * minor_segs + j
            faces.append((a, b, c, d))
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, [], faces)
    me.update()
    for p in me.polygons:
        p.use_smooth = True
    ob = bpy.data.objects.new(name, me)
    coll.objects.link(ob)
    me.materials.append(mat)
    return ob


def _disc(name, radius, mat, coll, segs=64, rings=12):
    """Flat disc (fan) in XY with uneven radial rings, for floor scorch/cracks."""
    verts = [(0, 0, 0)]
    faces = []
    for r_i in range(1, rings + 1):
        rr = radius * r_i / rings
        for i in range(segs):
            a = 2 * math.pi * i / segs
            verts.append((rr * math.cos(a), rr * math.sin(a), 0))
    for i in range(segs):
        faces.append((0, 1 + i, 1 + (i + 1) % segs))
    for r_i in range(1, rings):
        for i in range(segs):
            a = 1 + (r_i - 1) * segs + i
            b = 1 + (r_i - 1) * segs + (i + 1) % segs
            c = 1 + r_i * segs + (i + 1) % segs
            d = 1 + r_i * segs + i
            faces.append((a, d, c, b))
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, [], faces)
    me.update()
    ob = bpy.data.objects.new(name, me)
    coll.objects.link(ob)
    me.materials.append(mat)
    return ob


def _spark_mesh(name, mat, rnd, coll, length=0.11, radius=0.007):
    me = bpy.data.meshes.new(name)
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=5, radius1=radius, radius2=radius * 0.25,
                          depth=length)
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new(name, me)
    coll.objects.link(ob)
    me.materials.append(mat)
    return ob


def _key(obj, path, frame, value, index=-1):
    if index >= 0:
        v = getattr(obj, path)
        v[index] = value
        obj.keyframe_insert(path, frame=frame, index=index)
    else:
        setattr(obj, path, value)
        obj.keyframe_insert(path, frame=frame)


def _const_interp(idblock):
    ad = idblock.animation_data
    if not ad or not ad.action:
        return
    for fc in ad.action.fcurves:
        for kp in fc.keyframe_points:
            kp.interpolation = "CONSTANT"
        fc.update()


def _linear_interp(idblock):
    ad = idblock.animation_data
    if not ad or not ad.action:
        return
    for fc in ad.action.fcurves:
        for kp in fc.keyframe_points:
            kp.interpolation = "LINEAR"
        fc.update()


def _material_emission_key(mat, keys, color=None):
    """Keyframe the Emission strength of all Emission / Principled nodes in a material."""
    nt = mat.node_tree
    for n in nt.nodes:
        if n.type == "EMISSION":
            if color is not None:
                n.inputs["Color"].default_value = (*color, 1.0)
            for f, v in keys:
                n.inputs["Strength"].default_value = v
                n.inputs["Strength"].keyframe_insert("default_value", frame=f)
        elif n.type == "BSDF_PRINCIPLED":
            for f, v in keys:
                n.inputs["Emission Strength"].default_value = v
                n.inputs["Emission Strength"].keyframe_insert("default_value", frame=f)


def _pos_at(keys, frame):
    """Interpolated (x, z) root position of a key table at a frame."""
    for i in range(len(keys) - 1):
        a, b = keys[i], keys[i + 1]
        if a[0] <= frame <= b[0]:
            t = (frame - a[0]) / max(1, b[0] - a[0])
            return a[2] + (b[2] - a[2]) * t, a[3] + (b[3] - a[3]) * t
    return keys[-1][2], keys[-1][3]


# ----------------------------------------------------------------------------
# main effects builder
# ----------------------------------------------------------------------------
def build_effects(heroes, env):
    coll = get_collection("FX")
    fx = {}
    rnd = random.Random(1337)

    # every contact point comes from the solved V2 choreography (see hz_choreo.effect_points)
    fpx = heroes.get("fx_points") or {}
    clash = fpx.get("clash", Vector((0.30, -0.05, 1.28)))
    final = fpx.get("final", Vector((1.30, 0.0, 1.03)))
    final_g = Vector((final.x, final.y, 0.0))
    punch = fpx.get("punch", Vector((-0.42, -0.42, 1.23)))
    counter = fpx.get("counter", Vector((0.29, -0.04, 1.32)))
    kick = fpx.get("kick", Vector((0.38, 0.0, 1.14)))
    upper = fpx.get("upper", Vector((0.63, -0.04, 1.25)))
    vland = fpx.get("vland", Vector((1.87, 0.0, 0.0)))
    eland = fpx.get("eland", Vector((1.05, 0.0, 0.0)))

    # materials
    m_rubble = M.simple_material("M_FX_Rubble", (0.13, 0.125, 0.12), rough=0.88, noise_bump=0.7, noise_scale=26)
    m_rubble_hot = M.simple_material("M_FX_RubbleHot", (0.10, 0.06, 0.04), rough=0.8, emission=(1.0, 0.32, 0.06),
                                     emission_strength=9.0, noise_bump=0.6, noise_scale=22)
    m_spark_e = M.emission_material("M_FX_SparkEmber", (1.0, 0.42, 0.07), 40.0)
    m_spark_v = M.emission_material("M_FX_SparkVolt", (0.22, 0.78, 1.0), 40.0)
    m_spark_w = M.emission_material("M_FX_SparkWhite", (1.0, 0.86, 0.62), 50.0)
    fx["materials"] = dict(rubble=m_rubble, hot=m_rubble_hot, spark_e=m_spark_e, spark_v=m_spark_v, spark_w=m_spark_w)

    # ========================================================================
    # 1. fist energy glows (objects already exist on the rigs, hidden)
    # ========================================================================
    def glow_keys(hero, side, segments):
        g = hero["fist_glows"][side]
        for (f0, f1, s0, s1, e0, e1) in segments:
            _key(g, "hide_render", f0 - 1 if f0 > 1 else f0, True)
            _key(g, "hide_render", f0, False)
            _key(g, "scale", f0, (s0, s0, s0))
            _key(g, "scale", f1, (s1, s1, s1))
            _key(g, "hide_render", f1 + 1, True)
        _const_interp(g)
        _linear_interp(g)
        mat = g.data.materials[0]
        keys = []
        for (f0, f1, s0, s1, e0, e1) in segments:
            keys += [(f0 - 1, 0.0), (f0 + 2, e0), (f1 - 1, e1), (f1 + 2, 0.0)]
        _material_emission_key(mat, keys)

    glow_keys(heroes["EMBER"], "Right", [(226, 247, 0.55, 1.05, 45.0, 110.0), (294, 331, 0.55, 2.3, 50.0, 220.0)])
    glow_keys(heroes["VOLT"], "Left", [(226, 247, 0.55, 1.05, 45.0, 110.0)])
    fx["ember_charge"] = None

    # ========================================================================
    # 2. shockwave rings, core flashes and impact lights
    # ========================================================================
    def shockwave(tag, pos, frame, max_r, color, energy_peak, ring2=False):
        # thin ground shock ring that races outward along the floor and fades
        m_ring = M.emission_material("M_FX_Ring_%s" % tag, color, 6.0)
        ring = _ring("FX_Ring_%s" % tag, 1.0, 0.018, m_ring, coll)
        ring.location = (pos.x, pos.y, 0.03)
        for f, s in ((frame - 1, 0.001), (frame, 0.25), (frame + 3, max_r * 0.40), (frame + 8, max_r * 0.78),
                     (frame + 13, max_r), (frame + 15, 0.001)):
            ring.scale = (s, s, 1.0)
            ring.keyframe_insert("scale", frame=f)
        _linear_interp(ring)
        _material_emission_key(m_ring, [(frame - 1, 0.0), (frame, 7.0), (frame + 4, 4.0), (frame + 10, 1.2),
                                        (frame + 14, 0.0)])

        # core flash
        m_flash = M.energy_material("M_FX_Flash_%s" % tag, (min(1.0, color[0] + 0.3), min(1.0, color[1] + 0.3),
                                                             min(1.0, color[2] + 0.3)), 22.0)
        flash = _icosphere("FX_Flash_%s" % tag, 1.0, m_flash, subdiv=3, coll=coll)
        flash.location = pos
        for f, s in ((frame - 1, 0.001), (frame, 0.14), (frame + 1, 0.22), (frame + 3, 0.27), (frame + 5, 0.30),
                     (frame + 6, 0.001)):
            flash.scale = (s, s, s)
            flash.keyframe_insert("scale", frame=f)
        _material_emission_key(m_flash, [(frame - 1, 0.0), (frame, 10.0), (frame + 2, 6.0), (frame + 5, 0.0)])
        _linear_interp(flash)

        # impact light
        ldata = bpy.data.lights.new("FX_ImpactLight_%s" % tag, "POINT")
        ldata.color = color
        ldata.shadow_soft_size = 0.35
        lo = bpy.data.objects.new("FX_ImpactLight_%s" % tag, ldata)
        coll.objects.link(lo)
        lo.visible_camera = False
        lo.location = pos + Vector((0, -0.4, 0.2))
        for f, e in ((frame - 1, 0.0), (frame, energy_peak), (frame + 2, energy_peak * 0.55), (frame + 5, energy_peak * 0.22),
                     (frame + 14, energy_peak * 0.04), (frame + 22, 0.0)):
            ldata.energy = e
            ldata.keyframe_insert("energy", frame=f)

    shockwave("Clash", clash, F_CLASH, 4.6, (1.0, 0.56, 0.22), 3200.0)
    shockwave("Final", final_g, F_FINAL, 3.4, (1.0, 0.50, 0.16), 2600.0)
    # small impact lights for the punches and the kick (no meshes: sparks + light only)
    for tag, pos, frame, color, energy in (("Punch", punch, F_PUNCH, (0.55, 0.8, 1.0), 300.0),
                                           ("Counter", counter, F_COUNTER, (1.0, 0.55, 0.2), 560.0),
                                           ("Kick", kick, F_KICK, (1.0, 0.62, 0.3), 380.0),
                                           ("Upper", upper, F_UPPER, (1.0, 0.55, 0.2), 620.0)):
        ld = bpy.data.lights.new("FX_ImpactLight_%s" % tag, "POINT")
        ld.color = color
        ld.shadow_soft_size = 0.2
        lo = bpy.data.objects.new("FX_ImpactLight_%s" % tag, ld)
        coll.objects.link(lo)
        lo.visible_camera = False
        lo.location = pos + Vector((0, -0.35, 0.05))
        for f, e in ((frame - 1, 0.0), (frame, energy), (frame + 3, energy * 0.25), (frame + 8, 0.0)):
            ld.energy = e
            ld.keyframe_insert("energy", frame=f)

    # ========================================================================
    # 3. volumetric dust clouds
    # ========================================================================
    fx["dust_n"] = 0

    def dust_puff(name, start, keys, color=(0.52, 0.49, 0.45), seed=0):
        """keys: list of (frame, dx, dy, dz, scale, density)"""
        fx["dust_n"] += 1
        m = M.dust_material("M_FX_Dust_%02d" % fx["dust_n"], color=color, density=0.0)
        puff = _icosphere(name, 1.0, m, subdiv=2, coll=coll)
        vol = m.node_tree.nodes["Principled Volume"]
        d_in = vol.inputs["Density"]
        keys = [(f, dx, dy, dz, sc * 0.82, dens * 0.12) for (f, dx, dy, dz, sc, dens) in keys]
        for (f, dx, dy, dz, sc, dens) in keys:
            puff.location = (start.x + dx, start.y + dy, start.z + dz)
            puff.scale = (sc, sc, sc * 0.82)
            puff.keyframe_insert("location", frame=f)
            puff.keyframe_insert("scale", frame=f)
            d_in.default_value = dens
            d_in.keyframe_insert("default_value", frame=f)
        return puff

    # clash: five rolling dust billows pushed out along the floor (kept off the camera axis)
    for i, (cx, cy, cz, sc, dens) in enumerate(((2.4, 0.9, 0.45, 1.25, 0.9), (-2.5, 0.8, 0.45, 1.2, 0.85),
                                                (1.6, 2.2, 0.6, 1.35, 1.0), (-1.7, 2.3, 0.6, 1.3, 0.95),
                                                (0.2, 2.9, 0.7, 1.5, 0.9))):
        dust_puff("FX_DustClash_%d" % i, clash - Vector((0, 0, 1.0)),
                  [(F_CLASH - 1, 0, 0, 0.15, 0.05, 0.0),
                   (F_CLASH + 2, cx * 0.3, cy * 0.3, cz * 0.5, 0.7, dens * 0.9),
                   (F_CLASH + 10, cx * 0.85, cy * 0.85, cz, sc, dens * 0.75),
                   (F_CLASH + 24, cx * 1.25, cy * 1.25, cz + 0.35, sc * 1.35, dens * 0.45),
                   (F_CLASH + 36, cx * 1.4, cy * 1.4, cz + 0.6, sc * 1.5, 0.0)],
                  color=(0.5, 0.47, 0.44))
    # dark smoke column rising behind the clash
    for i, (dx, dz, sc) in enumerate(((0.1, 0.4, 0.9), (-0.5, 1.0, 1.1))):
        dust_puff("FX_SmokeClash_%d" % i, clash - Vector((0, 0, 1.0)) + Vector((dx, 0.8 + 0.2 * i, 0)),
                  [(F_CLASH + 1, 0, 0, dz * 0.3, 0.4, 0.0), (F_CLASH + 6, 0, 0.05, dz, sc, 0.55),
                   (F_CLASH + 24, dx * 0.5, 0.15, dz + 1.3, sc * 1.3, 0.2), (F_CLASH + 44, dx, 0.25, dz + 2.4, sc * 1.6, 0.0)],
                  color=(0.09, 0.085, 0.085))
    # final impact: four billows around the finishing blow
    for i, (cx, cy, cz, sc, dens) in enumerate(((1.7, 0.7, 0.4, 1.1, 0.9), (-1.8, 0.7, 0.4, 1.05, 0.85),
                                                (0.6, 1.9, 0.55, 1.25, 0.95), (-0.9, 2.1, 0.55, 1.2, 0.9))):
        dust_puff("FX_DustFinal_%d" % i, final - Vector((0, 0, 0.9)),
                  [(F_FINAL - 1, 0, 0, 0.1, 0.05, 0.0), (F_FINAL + 2, cx * 0.25, cy * 0.25, cz * 0.5, 0.65, dens * 0.9),
                   (F_FINAL + 10, cx * 0.8, cy * 0.8, cz, sc, dens * 0.75),
                   (F_FINAL + 22, cx * 1.15, cy * 1.15, cz + 0.3, sc * 1.3, dens * 0.4),
                   (F_FINAL + 34, cx * 1.3, cy * 1.3, cz + 0.55, sc * 1.45, 0.0)])

    # vent steam (continuous, slow loop)
    vp = Vector(env["vent_pos"])
    for i in range(3):
        ph = i * 40
        dust_puff("FX_Steam_%d" % i, vp,
                  [(1 + ph, 0.1 * i, 0.0, 0.05, 0.2, 0.0), (30 + ph, 0.25 * (i - 1), 0.15, 0.8, 0.75, 0.34),
                   (62 + ph, 0.5 * (i - 1), 0.3, 1.7, 1.25, 0.16), (92 + ph, 0.75 * (i - 1), 0.45, 2.5, 1.6, 0.0)],
                  color=(0.62, 0.64, 0.68))
        # loop it so the vent steams for the whole film
        puff = bpy.data.objects["FX_Steam_%d" % i]
        if puff.animation_data and puff.animation_data.action:
            for fc in puff.animation_data.action.fcurves:
                mod = fc.modifiers.new("CYCLES")
                mod.mode_before = "REPEAT"
                mod.mode_after = "REPEAT"
        m = puff.data.materials[0]
        for fc in m.node_tree.animation_data.action.fcurves:
            mod = fc.modifiers.new("CYCLES")
            mod.mode_before = "REPEAT"
            mod.mode_after = "REPEAT"

    # ========================================================================
    # 4. debris: ballistic concrete chunks from the clash and the final blow
    # ========================================================================
    fx["debris"] = []

    def launch_rocks(tag, center, frame, count, speed_lo, speed_hi, up_lo, up_hi, spread=0.75, life=70, hot_frac=0.2):
        for i in range(count):
            size = rnd.uniform(0.035, 0.12) if rnd.random() > 0.22 else rnd.uniform(0.10, 0.19)
            hot = rnd.random() < hot_frac
            rock = _rock("FX_Rock_%s_%02d" % (tag, i), (size, size * rnd.uniform(0.7, 1.2), size * rnd.uniform(0.55, 0.95)),
                         m_rubble_hot if hot else m_rubble, rnd, coll)
            a = rnd.uniform(0, 2 * math.pi)
            rad = rnd.uniform(0.05, spread)
            p = Vector((center.x + rad * math.cos(a), center.y + rad * math.sin(a) * 0.9, 0.06 + rnd.uniform(0.0, 0.1)))
            sp = rnd.uniform(speed_lo, speed_hi)
            v = Vector((sp * math.cos(a), sp * math.sin(a) * 0.85, rnd.uniform(up_lo, up_hi)))
            w = Vector((rnd.uniform(-14, 14), rnd.uniform(-14, 14), rnd.uniform(-14, 14)))
            rot = Vector((rnd.uniform(0, 6), rnd.uniform(0, 6), rnd.uniform(0, 6)))
            dt = 1.0 / FPS
            f0 = frame + rnd.choice((0, 0, 1, 1, 2, 3))
            rock.location = p
            rock.rotation_euler = Euler(rot)
            rock.keyframe_insert("location", frame=f0)
            rock.keyframe_insert("rotation_euler", frame=f0)
            bounces = 0
            for step in range(1, life):
                v.z += GRAVITY * dt
                p = p + v * dt
                rot = rot + w * dt
                if p.z < 0.05 + size * 0.4:
                    p.z = 0.05 + size * 0.4
                    if v.z < -0.4 and bounces < 2:
                        v.z = -v.z * rnd.uniform(0.25, 0.42)
                        v.x *= 0.55
                        v.y *= 0.55
                        w *= 0.5
                        bounces += 1
                    else:
                        v = Vector((0, 0, 0))
                        w = Vector((0, 0, 0))
                        # settle on a flat face
                        rot = Vector((round(rot.x / (math.pi / 2)) * (math.pi / 2), round(rot.y / (math.pi / 2)) * (math.pi / 2), rot.z))
                        rock.location = p
                        rock.rotation_euler = Euler(rot)
                        rock.keyframe_insert("location", frame=f0 + step)
                        rock.keyframe_insert("rotation_euler", frame=f0 + step)
                        break
                rock.location = p
                rock.rotation_euler = Euler(rot)
                rock.keyframe_insert("location", frame=f0 + step)
                rock.keyframe_insert("rotation_euler", frame=f0 + step)
            _linear_interp(rock)
            fx["debris"].append(rock)

    launch_rocks("Clash", clash, F_CLASH, 30, 1.6, 5.6, 2.6, 6.6, spread=0.85, hot_frac=0.3)
    launch_rocks("Final", final, F_FINAL, 16, 1.2, 4.0, 2.0, 5.0, spread=0.6, hot_frac=0.35)
    launch_rocks("Knockdown", vland, F_KNOCKDOWN, 8, 0.8, 2.2, 1.2, 2.6, spread=0.5, hot_frac=0.0)
    launch_rocks("HeroLand", eland, F_LAND, 8, 0.9, 2.4, 1.2, 2.8, spread=0.45, hot_frac=0.0)

    # ========================================================================
    # 5. sparks (fast emissive streaks)
    # ========================================================================
    fx["sparks"] = []

    def spark_burst(tag, pos, frame, count, mats, speed=(2.5, 7.5), up=(0.5, 4.5), life=(8, 18), bias=None):
        for i in range(count):
            mat = mats[i % len(mats)]
            sp = _spark_mesh("FX_Spark_%s_%02d" % (tag, i), mat, rnd, coll)
            a = rnd.uniform(0, 2 * math.pi)
            if bias is not None:
                a = bias + rnd.uniform(-0.9, 0.9)
            s = rnd.uniform(*speed)
            v = Vector((s * math.cos(a), s * math.sin(a) * 0.8 + (bias is not None and -0.6 or 0.0), rnd.uniform(*up)))
            p = pos + Vector((rnd.uniform(-0.06, 0.06), rnd.uniform(-0.06, 0.06), rnd.uniform(-0.06, 0.06)))
            lf = rnd.randint(*life)
            dt = 1.0 / FPS
            f0 = frame + rnd.choice((0, 0, 1))
            sp.location = p
            sp.rotation_euler = v.to_track_quat("Z", "Y").to_euler()
            # hidden before the burst (otherwise the f-curve holds scale 1 from frame 1)
            sp.scale = (0.001, 0.001, 0.001)
            sp.keyframe_insert("scale", frame=1)
            sp.keyframe_insert("scale", frame=f0 - 1)
            sp.keyframe_insert("location", frame=f0)
            sp.keyframe_insert("rotation_euler", frame=f0)
            sp.scale = (1, 1, 1)
            sp.keyframe_insert("scale", frame=f0)
            for step in range(1, lf):
                v.z += GRAVITY * dt
                p = p + v * dt
                if p.z < 0.03:
                    p.z = 0.03
                    v.z = -v.z * 0.3
                sp.location = p
                sp.rotation_euler = v.to_track_quat("Z", "Y").to_euler()
                k = 1.0 - step / lf
                sp.scale = (k, k, max(0.2, k))
                sp.keyframe_insert("location", frame=f0 + step)
                sp.keyframe_insert("rotation_euler", frame=f0 + step)
                sp.keyframe_insert("scale", frame=f0 + step)
            sp.scale = (0.001, 0.001, 0.001)
            sp.keyframe_insert("scale", frame=f0 + lf)
            _linear_interp(sp)
            fx["sparks"].append(sp)

    spark_burst("Punch", punch, F_PUNCH, 8, [m_spark_v, m_spark_w], speed=(1.5, 4.0), up=(-0.2, 2.4), bias=3.1)
    spark_burst("Counter", counter, F_COUNTER, 12, [m_spark_e, m_spark_w], speed=(2.0, 5.5), up=(0.0, 3.0))
    spark_burst("Kick", kick, F_KICK, 10, [m_spark_e, m_spark_w], speed=(1.8, 4.5), up=(0.2, 2.8), bias=3.1)
    spark_burst("Upper", upper, F_UPPER, 12, [m_spark_e, m_spark_w], speed=(2.0, 6.5), up=(1.0, 5.0))
    spark_burst("Clash", clash, F_CLASH, 34, [m_spark_e, m_spark_v, m_spark_w], speed=(3.5, 10.0), up=(0.8, 7.0), life=(10, 24))
    spark_burst("ClashLow", Vector((clash.x, 0, 0.15)), F_CLASH + 1, 14, [m_spark_e, m_spark_w], speed=(2.5, 6.0), up=(1.5, 5.0), life=(8, 16))
    spark_burst("Final", final, F_FINAL, 26, [m_spark_e, m_spark_w, m_spark_e], speed=(2.5, 8.0), up=(0.5, 6.0), life=(10, 22))
    spark_burst("HeroLand", eland, F_LAND, 10, [m_spark_e, m_spark_w], speed=(1.8, 4.5), up=(1.0, 3.5), life=(8, 16))

    # ========================================================================
    # 6. floor cracks + lifted slabs
    # ========================================================================
    def floor_damage(tag, pos, frame, radius, slab_count):
        m_crack = M.scorch_material("M_FX_Scorch_%s" % tag, color=(1.0, 0.36, 0.08), strength=6.0)
        disc = _disc("FX_Scorch_%s" % tag, radius, m_crack, coll)
        disc.location = (pos.x, pos.y, 0.012)
        disc.scale = (0.02, 0.02, 1)
        disc.keyframe_insert("scale", frame=frame - 1)
        for f, s in ((frame, 0.18), (frame + 3, 0.72), (frame + 8, 1.0), (frame + 20, 1.08)):
            disc.scale = (s, s, 1.0)
            disc.keyframe_insert("scale", frame=f)
        _material_emission_key(m_crack, [(frame - 1, 0.0), (frame, 34.0), (frame + 6, 12.0), (frame + 26, 4.0),
                                         (frame + 52, 0.8), (frame + 80, 0.25)])
        # dark broken ring of slabs that lift and tilt
        m_slab = M.pbr_material("M_FX_Slab", "concrete_floor_damaged_01", uv_scale=0.5, rough_mul=1.0,
                                normal_strength=1.0, tint=(0.6, 0.6, 0.62))
        for i in range(slab_count):
            a = 2 * math.pi * i / slab_count + rnd.uniform(-0.18, 0.18)
            ring_r = radius * rnd.uniform(0.22, 0.62)
            sx = rnd.uniform(0.32, 0.55)
            sy = rnd.uniform(0.28, 0.5)
            sz = rnd.uniform(0.05, 0.09)
            me = bpy.data.meshes.new("FX_Slab_%s_%02d" % (tag, i))
            bm = bmesh.new()
            bmesh.ops.create_cube(bm, size=1.0)
            for v in bm.verts:
                v.co.x = v.co.x * sx + rnd.uniform(-0.04, 0.04) * sx
                v.co.y = v.co.y * sy + rnd.uniform(-0.04, 0.04) * sy
                v.co.z = v.co.z * sz
            bm.to_mesh(me)
            bm.free()
            sl = bpy.data.objects.new("FX_Slab_%s_%02d" % (tag, i), me)
            coll.objects.link(sl)
            me.materials.append(m_slab)
            bx = pos.x + ring_r * math.cos(a)
            by = pos.y + ring_r * math.sin(a)
            sl.location = (bx, by, 0.004)
            sl.rotation_euler = Euler((0, 0, a))
            sl.keyframe_insert("location", frame=frame - 1)
            sl.keyframe_insert("rotation_euler", frame=frame - 1)
            lift = rnd.uniform(0.06, 0.30) * (1.0 - ring_r / radius * 0.55)
            tilt = rnd.uniform(-0.55, 0.55)
            lateral = rnd.uniform(0.08, 0.42)
            sl.location = (bx + lateral * math.cos(a), by + lateral * math.sin(a), 0.004 + lift)
            sl.rotation_euler = Euler((tilt * math.sin(a), -tilt * math.cos(a), a + rnd.uniform(-0.4, 0.4)))
            sl.keyframe_insert("location", frame=frame + 3)
            sl.keyframe_insert("rotation_euler", frame=frame + 3)
            sl.location = (bx + lateral * 1.15 * math.cos(a), by + lateral * 1.15 * math.sin(a), 0.02 + lift * 0.42)
            sl.rotation_euler = Euler((tilt * 0.7 * math.sin(a), -tilt * 0.7 * math.cos(a), a + rnd.uniform(-0.5, 0.5)))
            sl.keyframe_insert("location", frame=frame + 9)
            sl.keyframe_insert("rotation_euler", frame=frame + 9)

    floor_damage("Clash", Vector((clash.x, clash.y, 0)), F_CLASH, 2.3, 9)
    floor_damage("Final", final_g, F_FINAL, 1.5, 6)

    # ========================================================================
    # 7. embers and fire barrel
    # ========================================================================
    m_ember = M.emission_material("M_FX_Ember", (1.0, 0.36, 0.06), 18.0)
    m_ember_c = M.emission_material("M_FX_EmberCyan", (0.3, 0.8, 1.0), 26.0)
    fire = Vector(env["fire_pos"])

    def embers(tag, origin, frame0, frame1, count, rise, spread, mats, size=(0.008, 0.018)):
        for i in range(count):
            e = _icosphere("FX_Ember_%s_%02d" % (tag, i), rnd.uniform(*size), mats[i % len(mats)], subdiv=0, coll=coll)
            p = Vector((origin.x + rnd.uniform(-spread, spread), origin.y + rnd.uniform(-spread * 0.6, spread * 0.6),
                        origin.z + rnd.uniform(0, 0.2)))
            f0 = frame0 + rnd.randint(0, max(1, (frame1 - frame0) // 3))
            f1 = min(frame1, f0 + rnd.randint(40, 110))
            e.location = p
            e.keyframe_insert("location", frame=f0)
            e.scale = (0.01, 0.01, 0.01)
            e.keyframe_insert("scale", frame=f0)
            for f in range(f0 + 4, f1, 8):
                t = (f - f0) / max(1, f1 - f0)
                e.location = (p.x + rnd.uniform(-0.25, 0.25) + 0.3 * t, p.y + rnd.uniform(-0.2, 0.2), p.z + rise * t)
                e.scale = (0.6 + 0.6 * math.sin(t * 20) ** 2,) * 3
                e.keyframe_insert("location", frame=f)
                e.keyframe_insert("scale", frame=f)
            e.location = (p.x + 0.4, p.y, p.z + rise * 1.15)
            e.scale = (0.01, 0.01, 0.01)
            e.keyframe_insert("location", frame=f1 + 4)
            e.keyframe_insert("scale", frame=f1 + 4)

    # embers from the barrel during the whole film (cycling) + storm from the impacts
    embers("Barrel", fire + Vector((0, 0, 0.1)), 1, 366, 16, 3.2, 0.3, [m_ember])
    embers("Clash", Vector((clash.x, clash.y, 0.2)), F_CLASH, 366, 22, 4.2, 1.6, [m_ember, m_ember, m_ember_c])
    embers("Final", Vector((final.x, final.y, 0.2)), F_FINAL, 366, 14, 3.2, 1.0, [m_ember, m_ember_c])

    # ========================================================================
    # 8. barrel fire: flame lobes + flicker light
    # ========================================================================
    m_flame_o = M.emission_material("M_FX_FlameOuter", (1.0, 0.28, 0.03), 16.0)
    m_flame_i = M.emission_material("M_FX_FlameInner", (1.0, 0.62, 0.18), 30.0)
    flames = []
    for i, (dx, dy, sc, mat) in enumerate(((0.0, 0.0, 0.34, m_flame_o), (0.05, 0.03, 0.24, m_flame_i),
                                           (-0.07, -0.02, 0.22, m_flame_o), (0.02, -0.06, 0.2, m_flame_i))):
        me = bpy.data.meshes.new("FX_Flame_%d" % i)
        bm = bmesh.new()
        bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=10, radius1=0.14 * sc / 0.34, radius2=0.005,
                              depth=0.55 * sc / 0.34)
        for v in bm.verts:
            if v.co.z > 0:
                v.co.x += rnd.uniform(-0.05, 0.05)
                v.co.y += rnd.uniform(-0.05, 0.05)
        for f in bm.faces:
            f.smooth = True
        bm.to_mesh(me)
        bm.free()
        fl = bpy.data.objects.new("FX_Flame_%d" % i, me)
        coll.objects.link(fl)
        me.materials.append(mat)
        base = Vector((fire.x + dx, fire.y + dy, fire.z + 0.22 * sc / 0.34))
        for f in range(1, 366, 3):
            k = 0.82 + 0.3 * math.sin(f * 0.9 + i * 1.7) + 0.12 * math.sin(f * 2.3 + i)
            fl.location = (base.x + 0.03 * math.sin(f * 0.7 + i), base.y + 0.03 * math.cos(f * 0.7 + i), base.z)
            fl.scale = (k, k, 0.85 + 0.45 * math.sin(f * 1.1 + i * 2.1))
            fl.rotation_euler = (0.08 * math.sin(f * 0.5 + i), 0.08 * math.cos(f * 0.6 + i), f * 0.07 + i)
            fl.keyframe_insert("location", frame=f)
            fl.keyframe_insert("scale", frame=f)
            fl.keyframe_insert("rotation_euler", frame=f)
        flames.append(fl)
    ld = bpy.data.lights.new("FX_FireLight", "POINT")
    ld.color = (1.0, 0.42, 0.10)
    ld.shadow_soft_size = 0.3
    fo = bpy.data.objects.new("FX_FireLight", ld)
    coll.objects.link(fo)
    fo.location = (fire.x, fire.y - 0.15, fire.z + 0.45)
    for f in range(1, 366, 3):
        ld.energy = 520.0 * (0.82 + 0.22 * math.sin(f * 0.8) + 0.1 * math.sin(f * 2.1 + 1.0))
        ld.keyframe_insert("energy", frame=f)
    # flame light dies down briefly when the clash shockwave blows through
    for f, k in ((F_CLASH - 1, 1.0), (F_CLASH + 1, 0.35), (F_CLASH + 5, 1.25), (F_CLASH + 10, 0.9)):
        ld.energy = 520.0 * k
        ld.keyframe_insert("energy", frame=f)

    # ========================================================================
    # 9. neon sign short-circuit at the clash
    # ========================================================================
    _material_emission_key(env["m_amber"], [(1, 22.0), (F_CLASH - 1, 22.0), (F_CLASH + 1, 2.0), (F_CLASH + 2, 26.0),
                                            (F_CLASH + 4, 0.0), (F_CLASH + 6, 14.0), (F_CLASH + 8, 0.0),
                                            (F_CLASH + 13, 9.0), (F_CLASH + 15, 0.0), (F_CLASH + 21, 5.0),
                                            (F_CLASH + 24, 0.0), (F_CLASH + 30, 2.4), (F_CLASH + 40, 0.8), (360, 0.6)])
    _material_emission_key(env["m_cyan"], [(1, 16.0), (F_CLASH - 1, 16.0), (F_CLASH + 1, 0.5), (F_CLASH + 3, 12.0),
                                           (F_CLASH + 5, 0.0), (F_CLASH + 9, 6.0), (F_CLASH + 11, 0.0),
                                           (F_CLASH + 18, 3.5), (F_CLASH + 20, 0.0), (F_CLASH + 26, 1.2),
                                           (F_CLASH + 34, 0.4), (360, 0.35)])
    _const_interp(env["m_cyan"].node_tree)
    _const_interp(env["m_amber"].node_tree)

    # ========================================================================
    # 10. Volt's crackling hand arcs before the clash (short cyan flashes)
    # ========================================================================
    for i in range(4):
        arc = _spark_mesh("FX_Arc_%d" % i, m_spark_v, rnd, coll, length=rnd.uniform(0.18, 0.34), radius=0.010)
        arc.hide_render = True
        arc.keyframe_insert("hide_render", frame=1)
        arc.keyframe_insert("hide_render", frame=227)
        arc.hide_render = False
        arc.keyframe_insert("hide_render", frame=228)
        arc.keyframe_insert("hide_render", frame=F_CLASH + 1)
        arc.hide_render = True
        arc.keyframe_insert("hide_render", frame=F_CLASH + 2)
        for f in range(228, F_CLASH + 1):
            on = rnd.random() < 0.45
            vx, vz = _pos_at(VOLT_KEYS, f)          # VOLT hips: (x, z)
            arc.location = (vx - 0.40 + rnd.uniform(-0.1, 0.1), rnd.uniform(-0.12, 0.12), vz + 0.42 + rnd.uniform(-0.12, 0.12))
            arc.rotation_euler = Euler((rnd.uniform(0, 3.1), rnd.uniform(0, 3.1), rnd.uniform(0, 3.1)))
            arc.scale = (1, 1, 1) if on else (0.001, 0.001, 0.001)
            arc.keyframe_insert("location", frame=f)
            arc.keyframe_insert("rotation_euler", frame=f)
            arc.keyframe_insert("scale", frame=f)
        _const_interp(arc)

    # streak trail motes around Ember's dive (fire she runs through the air)
    for i in range(10):
        mote = _icosphere("FX_DiveTrail_%02d" % i, rnd.uniform(0.012, 0.03), m_spark_e, subdiv=0, coll=coll)
        f0 = 302 + i * 2
        ex, ez = _pos_at(EMBER_KEYS, f0)        # EMBER hips: (x, z) during the dive
        p = Vector((ex + 0.10, rnd.uniform(-0.15, 0.15), ez + 0.12 + rnd.uniform(-0.2, 0.25)))
        mote.location = (p.x + 1.2, p.y, p.z + 0.2)
        mote.scale = (0.001, 0.001, 0.001)
        mote.keyframe_insert("location", frame=f0 - 1)
        mote.keyframe_insert("scale", frame=f0 - 1)
        mote.location = p
        mote.scale = (1, 1, 1.6)
        mote.keyframe_insert("location", frame=f0)
        mote.keyframe_insert("scale", frame=f0)
        mote.location = (p.x + 0.25, p.y + rnd.uniform(-0.1, 0.1), p.z - 0.15)
        mote.scale = (1, 1, 1)
        mote.keyframe_insert("location", frame=f0 + 5)
        mote.keyframe_insert("scale", frame=f0 + 5)
        mote.scale = (0.001, 0.001, 0.001)
        mote.keyframe_insert("scale", frame=f0 + 11)

    return fx
