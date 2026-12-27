"""Rooftop arena environment: wet concrete roof, warehouse with neon sign,
shipping containers, rooftop props, distant city, fire barrel and practical lights.

All geometry is generated procedurally; surface detail comes from Poly Haven CC0
PBR textures (diffuse / roughness / normal / AO) plus wet-puddle shading.
"""
import math
import random

import bmesh
import bpy
from mathutils import Euler, Matrix, Vector

import hz_materials as M
from hz_common import ASSETS, get_collection, link, rng


# ----------------------------------------------------------------------------
# low level geometry
# ----------------------------------------------------------------------------
def _cube_uv(me, offset=(0, 0, 0)):
    uv = me.uv_layers.new(name="UVMap")
    for poly in me.polygons:
        n = poly.normal
        for li in poly.loop_indices:
            co = me.vertices[me.loops[li].vertex_index].co
            co = Vector((co.x + offset[0], co.y + offset[1], co.z + offset[2]))
            if abs(n.z) >= abs(n.x) and abs(n.z) >= abs(n.y):
                u, v = co.x, co.y
            elif abs(n.x) >= abs(n.y):
                u, v = co.y, co.z
            else:
                u, v = co.x, co.z
            uv.data[li].uv = (u, v)


def add_box(name, size, loc, mat, rot=(0, 0, 0), coll=None, bevel=0.0, subdiv=0, smooth=False):
    me = bpy.data.meshes.new(name)
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    for v in bm.verts:
        v.co.x *= size[0]
        v.co.y *= size[1]
        v.co.z *= size[2]
    if subdiv:
        bmesh.ops.subdivide_edges(bm, edges=bm.edges[:], cuts=subdiv, use_grid_fill=True)
    if bevel > 0:
        bmesh.ops.bevel(bm, geom=list(bm.edges) + list(bm.verts), offset=bevel, segments=2, affect="EDGES")
    for f in bm.faces:
        f.smooth = smooth
    bm.to_mesh(me)
    bm.free()
    _cube_uv(me)
    ob = bpy.data.objects.new(name, me)
    (coll or bpy.context.scene.collection).objects.link(ob)
    ob.location = loc
    ob.rotation_euler = Euler([math.radians(a) for a in rot], "XYZ")
    me.materials.append(mat)
    return ob


def add_plane(name, size_x, size_y, loc, mat, nx=1, ny=1, coll=None, z=0.0, rot=(0, 0, 0)):
    verts, faces, uvs = [], [], []
    for j in range(ny + 1):
        for i in range(nx + 1):
            x = -size_x / 2 + size_x * i / nx
            y = -size_y / 2 + size_y * j / ny
            verts.append((x, y, 0.0))
    for j in range(ny):
        for i in range(nx):
            a = j * (nx + 1) + i
            faces.append((a, a + 1, a + nx + 2, a + nx + 1))
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, [], faces)
    me.update()
    uv = me.uv_layers.new(name="UVMap")
    for poly in me.polygons:
        for li in poly.loop_indices:
            co = me.vertices[me.loops[li].vertex_index].co
            uv.data[li].uv = (co.x, co.y)
    for p in me.polygons:
        p.use_smooth = True
    ob = bpy.data.objects.new(name, me)
    (coll or bpy.context.scene.collection).objects.link(ob)
    ob.location = (loc[0], loc[1], loc[2] + z)
    ob.rotation_euler = Euler([math.radians(a) for a in rot], "XYZ")
    me.materials.append(mat)
    return ob


def add_cylinder(name, radius, depth, loc, mat, rot=(0, 0, 0), segs=24, coll=None, radius2=None, smooth=True):
    me = bpy.data.meshes.new(name)
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=segs, radius1=radius,
                          radius2=radius if radius2 is None else radius2, depth=depth)
    for f in bm.faces:
        f.smooth = smooth
    bm.to_mesh(me)
    bm.free()
    _cube_uv(me)
    ob = bpy.data.objects.new(name, me)
    (coll or bpy.context.scene.collection).objects.link(ob)
    ob.location = loc
    ob.rotation_euler = Euler([math.radians(a) for a in rot], "XYZ")
    me.materials.append(mat)
    return ob


def add_text(name, body, size, loc, rot, mat, extrude=0.03, coll=None, align="CENTER", spacing=1.0):
    cu = bpy.data.curves.new(name, "FONT")
    cu.body = body
    cu.size = size
    cu.extrude = extrude
    cu.align_x = align
    cu.align_y = "CENTER"
    cu.space_character = spacing
    ob = bpy.data.objects.new(name, cu)
    (coll or bpy.context.scene.collection).objects.link(ob)
    ob.location = loc
    ob.rotation_euler = Euler([math.radians(a) for a in rot], "XYZ")
    cu.materials.append(mat)
    return ob


def add_rock(name, loc, size, mat, seed=0, coll=None):
    r = random.Random(seed)
    me = bpy.data.meshes.new(name)
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=1, radius=1.0)
    for v in bm.verts:
        k = r.uniform(0.62, 1.28)
        v.co.x *= k * size[0]
        v.co.y *= k * size[1]
        v.co.z *= k * size[2]
    bm.to_mesh(me)
    bm.free()
    _cube_uv(me)
    ob = bpy.data.objects.new(name, me)
    (coll or bpy.context.scene.collection).objects.link(ob)
    ob.location = loc
    me.materials.append(mat)
    return ob


# ----------------------------------------------------------------------------
# materials specific to the set
# ----------------------------------------------------------------------------
def city_material():
    if bpy.data.materials.get("M_CityFacade"):
        return bpy.data.materials["M_CityFacade"]
    m = bpy.data.materials.new("M_CityFacade")
    m.use_nodes = True
    nt = m.node_tree
    for n in list(nt.nodes):
        nt.nodes.remove(n)
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    coord = nt.nodes.new("ShaderNodeTexCoord")
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (2.6, 2.6, 3.4)
    nt.links.new(coord.outputs["Object"], mp.inputs["Vector"])
    # tiny scattered lit windows: stretched noise thresholded to dots
    dots = nt.nodes.new("ShaderNodeTexNoise")
    dots.inputs["Scale"].default_value = 1.0
    dots.inputs["Detail"].default_value = 0.0
    dots.inputs["Distortion"].default_value = 0.0
    nt.links.new(mp.outputs["Vector"], dots.inputs["Vector"])
    dramp = nt.nodes.new("ShaderNodeValToRGB")
    dramp.color_ramp.elements[0].position = 0.695
    dramp.color_ramp.elements[0].color = (0, 0, 0, 1)
    dramp.color_ramp.elements[1].position = 0.725
    dramp.color_ramp.elements[1].color = (1, 1, 1, 1)
    nt.links.new(dots.outputs["Fac"], dramp.inputs["Fac"])
    # whole floor groups of a tower stay dark
    row = nt.nodes.new("ShaderNodeTexNoise")
    row.inputs["Scale"].default_value = 0.9
    row.inputs["Detail"].default_value = 0.0
    nt.links.new(mp.outputs["Vector"], row.inputs["Vector"])
    rramp = nt.nodes.new("ShaderNodeValToRGB")
    rramp.color_ramp.elements[0].position = 0.50
    rramp.color_ramp.elements[0].color = (0, 0, 0, 1)
    rramp.color_ramp.elements[1].position = 0.56
    rramp.color_ramp.elements[1].color = (1, 1, 1, 1)
    nt.links.new(row.outputs["Fac"], rramp.inputs["Fac"])
    mul = nt.nodes.new("ShaderNodeMixRGB")
    mul.blend_type = "MULTIPLY"
    mul.inputs["Fac"].default_value = 1.0
    nt.links.new(dramp.outputs["Color"], mul.inputs["Color1"])
    nt.links.new(rramp.outputs["Color"], mul.inputs["Color2"])
    bsdf.inputs["Base Color"].default_value = (0.008, 0.010, 0.016, 1)
    bsdf.inputs["Roughness"].default_value = 0.7
    bsdf.inputs["Emission Color"].default_value = (1.0, 0.66, 0.34, 1)
    em = nt.nodes.new("ShaderNodeMath")
    em.operation = "MULTIPLY"
    em.inputs[1].default_value = 1.6
    nt.links.new(mul.outputs["Color"], em.inputs[0])
    nt.links.new(em.outputs[0], bsdf.inputs["Emission Strength"])
    nt.links.new(bsdf.outputs[0], out.inputs["Surface"])
    return m


# ----------------------------------------------------------------------------
# environment
# ----------------------------------------------------------------------------
def build_environment():
    coll = get_collection("Environment")
    env = {}
    r = rng(4242)

    # ---- materials ----------------------------------------------------------
    m_floor = M.pbr_material("M_FloorConcrete", "concrete_floor_damaged_01", uv_scale=0.30, rough_mul=1.0,
                             wet=True, normal_strength=0.9, bump_dist=0.02, ao_mix=0.7, tint=(0.62, 0.62, 0.67))
    m_asphalt = M.pbr_material("M_RoofAsphalt", "asphalt_02", uv_scale=0.35, rough_mul=0.95, wet=True,
                               normal_strength=0.9, bump_dist=0.02, ao_mix=0.6, tint=(0.75, 0.75, 0.8))
    m_wall = M.pbr_material("M_WallConcrete", "concrete_floor_damaged_01", uv_scale=0.22, rough_mul=1.0,
                            normal_strength=1.0, bump_dist=0.03, ao_mix=0.75, tint=(0.42, 0.43, 0.47))
    m_corr = M.pbr_material("M_CorrugatedIron", "corrugated_iron_02", uv_scale=0.5, metallic=0.55,
                            rough_mul=0.95, normal_strength=1.0, bump_dist=0.015, ao_mix=0.7,
                            tint=(0.5, 0.55, 0.62))
    m_plate = M.pbr_material("M_MetalPlate", "metal_plate", uv_scale=0.45, metallic=0.85, rough_mul=0.9,
                             normal_strength=1.0, bump_dist=0.012, ao_mix=0.7, tint=(0.48, 0.5, 0.55))
    m_plate_red = M.pbr_material("M_ContainerRed", "metal_plate", uv_scale=0.45, metallic=0.5, rough_mul=0.95,
                                 normal_strength=1.0, tint=(0.42, 0.2, 0.16))
    m_plate_teal = M.pbr_material("M_ContainerTeal", "metal_plate", uv_scale=0.45, metallic=0.5, rough_mul=0.95,
                                  normal_strength=1.0, tint=(0.14, 0.3, 0.34))
    m_dark = M.simple_material("M_DarkSteel", (0.02, 0.022, 0.026), rough=0.42, metallic=0.9, noise_bump=0.25)
    m_rubber = M.simple_material("M_Rubber", (0.012, 0.012, 0.013), rough=0.65)
    m_rust = M.simple_material("M_RustSteel", (0.09, 0.045, 0.025), rough=0.6, metallic=0.7, noise_bump=0.5,
                               noise_scale=14)
    m_rock = M.simple_material("M_Rubble", (0.16, 0.155, 0.15), rough=0.85, noise_bump=0.6, noise_scale=22)
    m_concrete = M.pbr_material("M_Barrier", "concrete_floor_damaged_01", uv_scale=0.5, rough_mul=1.0,
                                normal_strength=0.8, tint=(0.55, 0.55, 0.58))
    m_amber = M.emission_material("M_NeonAmber", (1.0, 0.36, 0.07), strength=22.0)
    m_cyan = M.emission_material("M_NeonCyan", (0.08, 0.7, 1.0), strength=16.0)
    m_win = M.emission_material("M_WindowWarm", (1.0, 0.62, 0.3), strength=5.0)
    m_win_dim = M.emission_material("M_WindowDim", (0.55, 0.72, 1.0), strength=2.2)
    m_red = M.emission_material("M_WarningRed", (1.0, 0.05, 0.02), strength=30.0)
    env["m_amber"], env["m_cyan"] = m_amber, m_cyan
    env["m_win"], env["m_win_dim"] = m_win, m_win_dim

    # ---- roof floor ---------------------------------------------------------
    floor = add_plane("ENV_Floor", 40.0, 40.0, (0.0, 0.0, 0.0), m_floor, nx=1, ny=1, coll=coll)
    flood = add_plane("ENV_RoofAsphalt", 46.0, 22.0, (0.0, 21.0, -0.01), m_asphalt, nx=46, ny=22, coll=coll)
    # real displacement on the outer roof (adds geometric relief to the wet asphalt)
    tex = bpy.data.textures.new("T_RoofClouds", "CLOUDS")
    tex.noise_scale = 0.6
    tex.noise_depth = 2
    disp = flood.modifiers.new("Displace", "DISPLACE")
    disp.texture = tex
    disp.texture_coords = "LOCAL"
    disp.strength = 0.04
    disp.mid_level = 0.5

    # ---- parapet + railing on the skyline side (+Y) -------------------------
    add_box("ENV_ParapetFar", (40.0, 0.35, 0.55), (0.0, 10.0, 0.275), m_wall, coll=coll, bevel=0.03)
    for i in range(21):
        x = -20 + i * 2.0
        add_cylinder("ENV_RailPost_%02d" % i, 0.028, 1.05, (x, 10.0, 1.08), m_dark, segs=10, coll=coll)
    for z in (1.35, 1.62):
        add_cylinder("ENV_Rail_%d" % int(z * 100), 0.024, 40.0, (0.0, 10.0, z), m_dark, rot=(0, 90, 0), segs=10, coll=coll)

    # ---- warehouse on the camera side (-Y) ----------------------------------
    WY = -8.6
    add_box("ENV_WarehouseBase", (34.0, 0.6, 1.3), (0.0, WY, 0.65), m_wall, coll=coll, bevel=0.03)
    add_box("ENV_WarehouseClad", (34.0, 0.4, 8.7), (0.0, WY - 0.1, 1.3 + 4.35), m_corr, coll=coll)
    # pilasters
    for i in range(9):
        x = -16 + i * 4.0
        add_box("ENV_Pilaster_%d" % i, (0.5, 0.5, 10.0), (x, WY + 0.22, 5.0), m_wall, coll=coll, bevel=0.04)
    # cornice
    add_box("ENV_Cornice", (34.4, 0.9, 0.45), (0.0, WY + 0.1, 10.05), m_wall, coll=coll, bevel=0.05)
    # windows (warm lit industrial panes, with dark frames and mullions)
    for i, x in enumerate((-12.0, -8.0, -4.0, 4.0, 8.0, 12.0)):
        add_box("ENV_Window_%d" % i, (2.6, 0.08, 2.2), (x, WY + 0.115, 4.7), m_win if i % 3 != 1 else m_win_dim, coll=coll)
        add_box("ENV_WindowFrameT_%d" % i, (2.9, 0.16, 0.14), (x, WY + 0.16, 5.87), m_dark, coll=coll)
        add_box("ENV_WindowFrameB_%d" % i, (2.9, 0.16, 0.14), (x, WY + 0.16, 3.53), m_dark, coll=coll)
        for k in (-1, 0, 1):
            add_box("ENV_Mullion_%d_%d" % (i, k), (0.07, 0.14, 2.3), (x + k * 0.85, WY + 0.16, 4.7), m_dark, coll=coll)
    # roller shutter door
    add_box("ENV_Shutter", (4.4, 0.12, 3.6), (0.0, WY + 0.12, 1.8), m_plate, coll=coll)
    add_box("ENV_ShutterFrame", (4.8, 0.2, 0.25), (0.0, WY + 0.16, 3.72), m_dark, coll=coll)
    # big neon sign "HELIOS" + subtitle
    add_text("ENV_SignHelios", "HELIOS", 2.1, (0.0, WY + 0.32, 8.15), (90, 0, 0), m_amber, extrude=0.06, coll=coll)
    add_text("ENV_SignSub", "INDUSTRIES  -  ROOF 07", 0.42, (0.0, WY + 0.30, 6.72), (90, 0, 0), m_cyan, extrude=0.03,
             coll=coll, spacing=1.15)
    add_box("ENV_SignBoard", (12.5, 0.12, 3.6), (0.0, WY + 0.14, 7.5), m_dark, coll=coll)
    env["sign_light_pos"] = (0.0, WY + 1.2, 7.6)

    # drain pipes on the facade
    for x in (-6.0, 6.0):
        add_cylinder("ENV_Pipe_%d" % int(x), 0.09, 10.0, (x, WY + 0.33, 5.0), m_rust, segs=14, coll=coll)
    # AC units against the wall
    for i, x in enumerate((-10.5, 10.6)):
        add_box("ENV_AC_%d" % i, (1.8, 1.0, 1.25), (x, WY + 1.0, 0.65), m_plate, coll=coll, bevel=0.04)
        add_cylinder("ENV_ACFan_%d" % i, 0.46, 0.12, (x, WY + 1.52, 0.7), m_dark, rot=(90, 0, 0), segs=28, coll=coll)

    # ---- side wing on the left (-X) -----------------------------------------
    add_box("ENV_WingWall", (0.5, 19.0, 7.5), (-15.0, 0.6, 3.75), m_corr, coll=coll)
    add_box("ENV_WingBase", (0.7, 19.0, 1.0), (-14.95, 0.6, 0.5), m_wall, coll=coll)
    for i, y in enumerate((-4.0, 0.0, 4.0)):
        add_box("ENV_WingWin_%d" % i, (0.08, 1.8, 1.5), (-14.74, y, 4.4), m_win if i != 1 else m_win_dim, coll=coll)
    # water tank on the left, on a steel frame
    tx, ty, tz = -11.2, 5.0, 2.2
    for dx in (-0.85, 0.85):
        for dy in (-0.85, 0.85):
            add_cylinder("ENV_TankLeg_%d_%d" % (int(dx * 10), int(dy * 10)), 0.075, tz, (tx + dx, ty + dy, tz / 2), m_dark, segs=10, coll=coll)
    add_cylinder("ENV_WaterTank", 1.25, 2.4, (tx, ty, tz + 1.25), m_rust, segs=32, coll=coll)
    add_cylinder("ENV_WaterTankCap", 0.25, 0.5, (tx, ty, tz + 2.7), m_dark, segs=16, coll=coll)
    add_box("ENV_TankBrace", (1.9, 0.08, 0.08), (tx, ty, 1.1), m_dark, coll=coll)

    # ---- shipping containers on the right (+X) ------------------------------
    add_box("ENV_ContainerA", (6.1, 2.5, 2.6), (12.6, 2.8, 1.3), m_plate_teal, rot=(0, 0, 90), coll=coll, bevel=0.04)
    add_box("ENV_ContainerB", (6.1, 2.5, 2.6), (12.9, 3.1, 3.92), m_plate_red, rot=(0, 0, 86), coll=coll, bevel=0.04)
    add_box("ENV_ContainerC", (6.1, 2.5, 2.6), (13.2, 7.0, 1.3), m_plate, rot=(0, 0, 90), coll=coll, bevel=0.04)
    # antenna mast with red obstruction light
    for dx, dy in ((-0.25, -0.25), (0.25, -0.25), (0.25, 0.25), (-0.25, 0.25)):
        add_cylinder("ENV_MastLeg_%d_%d" % (int(dx * 10), int(dy * 10)), 0.03, 11.0, (12.0 + dx, 8.2 + dy, 2.6 + 5.5), m_dark, segs=8, coll=coll)
    add_cylinder("ENV_MastTip", 0.07, 1.6, (12.0, 8.2, 14.2), m_dark, segs=10, coll=coll)
    add_uv_sphere_simple("ENV_MastLight", (12.0, 8.2, 15.1), (0.11, 0.11, 0.11), m_red, coll=coll)
    env["mast_light"] = bpy.data.objects["ENV_MastLight"]

    # ---- arena props --------------------------------------------------------
    # concrete barriers
    for i, (x, y, rz) in enumerate(((-8.2, 3.2, 12), (8.6, 2.4, -18), (-3.2, 7.4, 4), (3.6, 7.8, -8))):
        add_box("ENV_Barrier_%d" % i, (2.0, 0.55, 0.85), (x, y, 0.42), m_concrete, rot=(0, 0, rz), coll=coll, bevel=0.07)
    # stacked crates and pallets
    for i, (x, y, z, s, rz) in enumerate(((7.0, 5.4, 0.45, 0.9, 12), (7.9, 5.7, 0.45, 0.9, -24), (7.45, 5.55, 1.3, 0.8, 30),
                                          (-7.4, 6.6, 0.4, 0.8, -12), (-6.5, 6.9, 0.4, 0.8, 20))):
        add_box("ENV_Crate_%d" % i, (s, s, s), (x, y, z), m_plate_red if i % 2 else m_plate_teal, rot=(0, 0, rz),
                coll=coll, bevel=0.03)
    # fire barrel (hero prop for the warm background light)
    fx, fy = -6.6, 4.4
    add_cylinder("ENV_FireBarrel", 0.34, 0.92, (fx, fy, 0.46), m_rust, segs=28, coll=coll)
    add_cylinder("ENV_FireBarrelInner", 0.30, 0.05, (fx, fy, 0.925), M.emission_material("M_Embers", (1.0, 0.3, 0.04), 6.0), segs=24, coll=coll)
    # steam vent pipe
    add_cylinder("ENV_VentPipe", 0.16, 0.9, (4.9, 6.3, 0.45), m_rust, segs=20, coll=coll)
    add_cylinder("ENV_VentCap", 0.26, 0.1, (4.9, 6.3, 0.95), m_dark, segs=20, coll=coll)
    env["vent_pos"] = (4.9, 6.3, 1.0)
    env["fire_pos"] = (fx, fy, 1.05)

    # floodlight poles (practical spots) at both back corners
    env["pole_targets"] = []
    for i, (x, y) in enumerate(((-9.2, 7.6), (9.4, 7.4))):
        add_cylinder("ENV_Pole_%d" % i, 0.07, 5.2, (x, y, 2.6), m_dark, segs=12, coll=coll)
        add_box("ENV_PoleHead_%d" % i, (0.5, 0.36, 0.22), (x, y - 0.12, 5.25), m_dark, rot=(-25, 0, 0), coll=coll)
        add_box("ENV_PoleLens_%d" % i, (0.4, 0.05, 0.16), (x, y - 0.29, 5.2), M.emission_material("M_LensWhite", (1.0, 0.92, 0.8), 12.0), rot=(-25, 0, 0), coll=coll)
        env["pole_targets"].append((x, y - 0.4, 5.15))

    # ---- distant city blocks beyond the roof (parallax silhouettes) ---------
    m_city = city_material()
    r = random.Random(77)
    for i in range(11):
        bx = -84 + i * 16.8 + r.uniform(-4.0, 4.0)
        by = r.uniform(88.0, 128.0)
        bw = r.uniform(8.0, 13.0)
        bd = r.uniform(8.0, 13.0)
        bh = r.uniform(14.0, 40.0)
        add_box("ENV_CityBlock_%02d" % i, (bw, bd, bh), (bx, by, bh / 2 - 12.0), m_city, rot=(0, 0, r.uniform(-8, 8)), coll=coll)
        if r.random() < 0.6:
            add_cylinder("ENV_CitySpire_%02d" % i, 0.25, r.uniform(6, 14), (bx, by, bh - 12.0 + 4.0), m_dark, segs=8, coll=coll)
            add_uv_sphere_simple("ENV_CityLight_%02d" % i, (bx, by, bh - 12.0 + 11.4), (0.45, 0.45, 0.45), m_red, coll=coll)

    env["floor"] = floor
    return env


def add_uv_sphere_simple(name, loc, scale, mat, coll=None, segs=16, rings=8):
    me = bpy.data.meshes.new(name)
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=segs, v_segments=rings, radius=1.0)
    for f in bm.faces:
        f.smooth = True
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new(name, me)
    (coll or bpy.context.scene.collection).objects.link(ob)
    ob.location = loc
    ob.scale = scale
    me.materials.append(mat)
    return ob
