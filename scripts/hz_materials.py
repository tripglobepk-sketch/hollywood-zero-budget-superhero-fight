"""Procedural and PBR-based material library (Cycles).

Every material here is built in code so the .blend is fully reproducible:
  * PBR concrete / asphalt / metal plates from Poly Haven CC0 textures
  * wet-surface puddles (roughness driven by noise)
  * procedural suit fabric (weave bump, panel seams, sheen, emissive piping)
  * brushed metal armour
  * emissive neon, energy and sparks
  * volumetric dust/smoke
"""
import os

import bpy

from hz_common import ASSETS

_MATS = {}


def _mat(name):
    if name in bpy.data.materials:
        return bpy.data.materials[name]
    return None


def _new(name):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    for n in list(nt.nodes):
        nt.nodes.remove(n)
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (600, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (250, 0)
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return m, nt, bsdf, out


def _set(node, **kw):
    for k, v in kw.items():
        key = k.replace("_", " ")
        if key in node.inputs:
            node.inputs[key].default_value = v


def _tex_node(nt, image_path, colorspace="sRGB", loc=(-700, 0), label=None):
    img = bpy.data.images.load(image_path, check_existing=True)
    try:
        img.colorspace_settings.name = colorspace
    except Exception:
        pass
    n = nt.nodes.new("ShaderNodeTexImage")
    n.image = img
    n.location = loc
    n.label = label or os.path.basename(image_path)
    return n


def _mapping(nt, tex_coord, scale=(1, 1), rot=0.0, loc=(-950, 0)):
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.location = loc
    mp.inputs["Scale"].default_value = (scale[0], scale[1], 1.0)
    mp.inputs["Rotation"].default_value = (0.0, 0.0, rot)
    nt.links.new(tex_coord.outputs["UV" if hasattr(tex_coord, "type") and False else 0], mp.inputs["Vector"])
    return mp


# ----------------------------------------------------------------------------
# PBR environment materials
# ----------------------------------------------------------------------------
def pbr_material(name, tex_id, uv_scale=1.0, metallic=0.0, tint=(1, 1, 1), rough_mul=1.0,
                 wet=False, wet_amount=0.6, normal_strength=1.0, bump_dist=0.02, ao_mix=0.6):
    """Tileable PBR material built from Poly Haven maps.

    wet=True mixes in rain puddles: low-roughness, slightly darker patches driven
    by a large-scale noise, plus a fine ripple bump.
    """
    if _mat(name):
        return _mat(name)
    m, nt, bsdf, out = _new(name)
    tdir = os.path.join(ASSETS, "textures")

    def tp(mapname, ext="jpg"):
        return os.path.join(tdir, "%s_%s_2k.%s" % (tex_id, mapname, ext))

    coord = nt.nodes.new("ShaderNodeTexCoord")
    coord.location = (-1500, 0)
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.location = (-1300, 0)
    mp.inputs["Scale"].default_value = (uv_scale, uv_scale, 1.0)
    nt.links.new(coord.outputs["UV"], mp.inputs["Vector"])

    diff = _tex_node(nt, tp("Diffuse"), "sRGB", (-1000, 300))
    nt.links.new(mp.outputs["Vector"], diff.inputs["Vector"])
    rough = _tex_node(nt, tp("Rough"), "Non-Color", (-1000, 0))
    nt.links.new(mp.outputs["Vector"], rough.inputs["Vector"])
    nor = _tex_node(nt, tp("nor_gl"), "Non-Color", (-1000, -300))
    nt.links.new(mp.outputs["Vector"], nor.inputs["Vector"])

    # tint * diffuse
    mix_tint = nt.nodes.new("ShaderNodeMixRGB")
    mix_tint.blend_type = "MULTIPLY"
    mix_tint.inputs["Fac"].default_value = 1.0
    mix_tint.inputs["Color2"].default_value = (*tint, 1.0)
    mix_tint.location = (-600, 300)
    nt.links.new(diff.outputs["Color"], mix_tint.inputs["Color1"])

    # AO from image or from AO map
    ao_path = tp("AO")
    if os.path.exists(ao_path):
        ao = _tex_node(nt, ao_path, "Non-Color", (-1000, -600))
        nt.links.new(mp.outputs["Vector"], ao.inputs["Vector"])
    else:
        ao = None

    # large-scale noise for dirt and wetness
    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.location = (-1000, 700)
    noise.inputs["Scale"].default_value = 0.9
    noise.inputs["Detail"].default_value = 4.0
    noise.inputs["Roughness"].default_value = 0.55
    nt.links.new(coord.outputs["Object"], noise.inputs["Vector"])

    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.location = (-750, 700)
    ramp.color_ramp.elements[0].position = 0.42
    ramp.color_ramp.elements[0].color = (0.0, 0.0, 0.0, 1.0)
    ramp.color_ramp.elements[1].position = 0.62
    ramp.color_ramp.elements[1].color = (1.0, 1.0, 1.0, 1.0)
    nt.links.new(noise.outputs["Fac"], ramp.inputs["Fac"])

    col_out = mix_tint.outputs["Color"]
    # dirt darkening in crevices: mix diffuse towards darker
    mix_dirt = nt.nodes.new("ShaderNodeMixRGB")
    mix_dirt.blend_type = "MIX"
    mix_dirt.location = (-350, 400)
    mix_dirt.inputs["Color2"].default_value = (tint[0] * 0.25, tint[1] * 0.25, tint[2] * 0.25, 1.0)
    nt.links.new(col_out, mix_dirt.inputs["Color1"])
    nt.links.new(ramp.outputs["Color"], mix_dirt.inputs["Fac"])
    if ao is not None:
        nt.links.new(ao.outputs["Color"], mix_dirt.inputs["Fac"])
        mix_dirt.inputs["Color2"].default_value = (tint[0] * 0.35, tint[1] * 0.35, tint[2] * 0.35, 1.0)
        # subtle AO: blend the AO map over the texture instead of hard fac
        mix_ao = nt.nodes.new("ShaderNodeMixRGB")
        mix_ao.blend_type = "MULTIPLY"
        mix_ao.inputs["Fac"].default_value = ao_mix
        mix_ao.location = (-350, 150)
        nt.links.new(mix_tint.outputs["Color"], mix_ao.inputs["Color1"])
        nt.links.new(ao.outputs["Color"], mix_ao.inputs["Color2"])
        col_out = mix_ao.outputs["Color"]

    # roughness
    r_mul = nt.nodes.new("ShaderNodeMath")
    r_mul.operation = "MULTIPLY"
    r_mul.inputs[1].default_value = rough_mul
    r_mul.use_clamp = True
    r_mul.location = (-350, -100)
    nt.links.new(rough.outputs["Color"], r_mul.inputs[0])
    rough_out = r_mul.outputs[0]

    if wet:
        # puddle mask: large noise -> colour ramp (hard-ish edge), puddles where noise > thresh
        wn = nt.nodes.new("ShaderNodeTexNoise")
        wn.location = (-1000, 1100)
        wn.inputs["Scale"].default_value = 0.32
        wn.inputs["Detail"].default_value = 3.0
        wn.inputs["Roughness"].default_value = 0.6
        wn.inputs["Distortion"].default_value = 0.35
        nt.links.new(coord.outputs["Object"], wn.inputs["Vector"])
        wramp = nt.nodes.new("ShaderNodeValToRGB")
        wramp.location = (-750, 1100)
        wramp.color_ramp.elements[0].position = 0.50
        wramp.color_ramp.elements[0].color = (0, 0, 0, 1)
        wramp.color_ramp.elements[1].position = 0.56
        wramp.color_ramp.elements[1].color = (1, 1, 1, 1)
        nt.links.new(wn.outputs["Fac"], wramp.inputs["Fac"])
        # puddle roughness -> 0.02
        wr = nt.nodes.new("ShaderNodeMixRGB")
        wr.location = (-100, -150)
        wr.inputs["Color2"].default_value = (0.025, 0.025, 0.025, 1.0)
        nt.links.new(wramp.outputs["Color"], wr.inputs["Fac"])

        def _rmul(x):
            return x
        wr.inputs["Fac"].default_value = 0.0
        # multiply rough by (1-puddle) : rough_final = mix(rough, 0.02, puddle)
        rough_mix = nt.nodes.new("ShaderNodeMixRGB")
        rough_mix.location = (50, -100)
        nt.links.new(r_mul.outputs[0], rough_mix.inputs["Color1"])
        rough_mix.inputs["Color2"].default_value = (0.025, 0.025, 0.025, 1.0)
        nt.links.new(wramp.outputs["Color"], rough_mix.inputs["Fac"])
        rough_out = rough_mix.outputs["Color"]

        # puddles darken diffuse (wet surface)
        wet_dark = nt.nodes.new("ShaderNodeMixRGB")
        wet_dark.blend_type = "MULTIPLY"
        wet_dark.location = (50, 300)
        wet_dark.inputs["Color2"].default_value = (0.42, 0.44, 0.48, 1.0)
        nt.links.new(col_out, wet_dark.inputs["Color1"])
        nt.links.new(wramp.outputs["Color"], wet_dark.inputs["Fac"])
        col_out = wet_dark.outputs["Color"]

        # rain ripples: fine noise bump inside puddles
        rip = nt.nodes.new("ShaderNodeTexNoise")
        rip.location = (-1000, 1400)
        rip.inputs["Scale"].default_value = 26.0
        rip.inputs["Detail"].default_value = 2.0
        nt.links.new(coord.outputs["Object"], rip.inputs["Vector"])

    # normal map
    nmap = nt.nodes.new("ShaderNodeNormalMap")
    nmap.location = (-350, -350)
    nmap.inputs["Strength"].default_value = normal_strength
    nt.links.new(nor.outputs["Color"], nmap.inputs["Color"])
    normal_out = nmap.outputs["Normal"]

    # macro bump: noise for uneven surface + Normal map chained
    bnoise = nt.nodes.new("ShaderNodeTexNoise")
    bnoise.location = (-1000, 950)
    bnoise.inputs["Scale"].default_value = 3.5
    bnoise.inputs["Detail"].default_value = 5.0
    nt.links.new(coord.outputs["Object"], bnoise.inputs["Vector"])
    bump = nt.nodes.new("ShaderNodeBump")
    bump.location = (-100, -380)
    bump.inputs["Strength"].default_value = 0.35
    bump.inputs["Distance"].default_value = bump_dist
    nt.links.new(bnoise.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(nmap.outputs["Normal"], bump.inputs["Normal"])
    normal_out = bump.outputs["Normal"]

    nt.links.new(col_out, bsdf.inputs["Base Color"])
    nt.links.new(rough_out, bsdf.inputs["Roughness"])
    nt.links.new(normal_out, bsdf.inputs["Normal"])
    _set(bsdf, Metallic=metallic)
    _set(bsdf, Specular_IOR_Level=0.5)
    return m


# ----------------------------------------------------------------------------
# Superhero costume & props
# ----------------------------------------------------------------------------
def suit_material(name, base, accent, emissive, metallic=0.35, rough=0.36, weave_scale=180.0):
    """Hero suit: technical fabric with weave bump, panel seams, colour blocking
    and glowing piping. `emissive` is the glow colour of the piping."""
    if _mat(name):
        return _mat(name)
    m, nt, bsdf, out = _new(name)
    coord = nt.nodes.new("ShaderNodeTexCoord")
    coord.location = (-1700, 0)
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.location = (-1500, 0)
    mp.inputs["Scale"].default_value = (9.0, 9.0, 9.0)
    nt.links.new(coord.outputs["Object"], mp.inputs["Vector"])

    # fabric micro weave (two crossed waves)
    w1 = nt.nodes.new("ShaderNodeTexWave")
    w1.location = (-1200, -300)
    w1.wave_type = "BANDS"
    w1.bands_direction = "X"
    w1.inputs["Scale"].default_value = weave_scale
    w1.inputs["Distortion"].default_value = 1.2
    w1.inputs["Detail"].default_value = 1.0
    nt.links.new(coord.outputs["Object"], w1.inputs["Vector"])
    w2 = nt.nodes.new("ShaderNodeTexWave")
    w2.location = (-1200, -550)
    w2.wave_type = "BANDS"
    w2.bands_direction = "Z"
    w2.inputs["Scale"].default_value = weave_scale
    w2.inputs["Distortion"].default_value = 1.2
    nt.links.new(coord.outputs["Object"], w2.inputs["Vector"])
    wm = nt.nodes.new("ShaderNodeMath")
    wm.operation = "MULTIPLY"
    wm.location = (-950, -400)
    nt.links.new(w1.outputs["Fac"], wm.inputs[0])
    nt.links.new(w2.outputs["Fac"], wm.inputs[1])

    # large leather-like grain
    grain = nt.nodes.new("ShaderNodeTexNoise")
    grain.location = (-1200, -800)
    grain.inputs["Scale"].default_value = 40.0
    grain.inputs["Detail"].default_value = 8.0
    grain.inputs["Roughness"].default_value = 0.65
    nt.links.new(coord.outputs["Object"], grain.inputs["Vector"])

    # armour panel seams: voronoi distance-to-edge -> thin dark/glow lines
    vor = nt.nodes.new("ShaderNodeTexVoronoi")
    vor.location = (-1200, 300)
    vor.feature = "DISTANCE_TO_EDGE"
    vor.inputs["Scale"].default_value = 2.6
    vor.inputs["Randomness"].default_value = 0.7
    nt.links.new(mp.outputs["Vector"], vor.inputs["Vector"])
    seam = nt.nodes.new("ShaderNodeValToRGB")
    seam.location = (-950, 300)
    seam.color_ramp.elements[0].position = 0.006
    seam.color_ramp.elements[0].color = (1, 1, 1, 1)
    seam.color_ramp.elements[1].position = 0.020
    seam.color_ramp.elements[1].color = (0, 0, 0, 1)
    nt.links.new(vor.outputs["Distance"], seam.inputs["Fac"])

    # colour blocking: big stretched noise blends base and accent colours
    blk = nt.nodes.new("ShaderNodeTexNoise")
    blk.location = (-1500, 600)
    blk.inputs["Scale"].default_value = 2.2
    blk.inputs["Detail"].default_value = 1.5
    nt.links.new(coord.outputs["Object"], blk.inputs["Vector"])
    blkramp = nt.nodes.new("ShaderNodeValToRGB")
    blkramp.location = (-1200, 600)
    blkramp.color_ramp.elements[0].position = 0.46
    blkramp.color_ramp.elements[0].color = (0, 0, 0, 1)
    blkramp.color_ramp.elements[1].position = 0.54
    blkramp.color_ramp.elements[1].color = (1, 1, 1, 1)
    nt.links.new(blk.outputs["Fac"], blkramp.inputs["Fac"])

    col_mix = nt.nodes.new("ShaderNodeMixRGB")
    col_mix.location = (-650, 500)
    col_mix.inputs["Color1"].default_value = (*base, 1.0)
    col_mix.inputs["Color2"].default_value = (*accent, 1.0)
    nt.links.new(blkramp.outputs["Color"], col_mix.inputs["Fac"])

    # darken seams
    seam_dark = nt.nodes.new("ShaderNodeMixRGB")
    seam_dark.blend_type = "MIX"
    seam_dark.location = (-400, 450)
    seam_dark.inputs["Color2"].default_value = (base[0] * 0.08, base[1] * 0.08, base[2] * 0.08, 1.0)
    nt.links.new(col_mix.outputs["Color"], seam_dark.inputs["Color1"])
    nt.links.new(seam.outputs["Color"], seam_dark.inputs["Fac"])

    # subtle colour variation from grain
    var = nt.nodes.new("ShaderNodeMixRGB")
    var.blend_type = "MULTIPLY"
    var.location = (-150, 450)
    var.inputs["Fac"].default_value = 0.35
    nt.links.new(seam_dark.outputs["Color"], var.inputs["Color1"])
    nt.links.new(grain.outputs["Fac"], var.inputs["Color2"])

    # roughness: base rough +- grain, seams rougher
    rr = nt.nodes.new("ShaderNodeMapRange")
    rr.location = (-650, 0)
    rr.inputs["From Min"].default_value = 0.0
    rr.inputs["From Max"].default_value = 1.0
    rr.inputs["To Min"].default_value = rough - 0.10
    rr.inputs["To Max"].default_value = rough + 0.14
    nt.links.new(grain.outputs["Fac"], rr.inputs["Value"])

    # bump: weave + grain
    mixb = nt.nodes.new("ShaderNodeMath")
    mixb.operation = "ADD"
    mixb.location = (-700, -400)
    nt.links.new(wm.outputs[0], mixb.inputs[0])
    nt.links.new(grain.outputs["Fac"], mixb.inputs[1])
    bump = nt.nodes.new("ShaderNodeBump")
    bump.location = (-350, -300)
    bump.inputs["Strength"].default_value = 0.55
    bump.inputs["Distance"].default_value = 0.004
    nt.links.new(mixb.outputs[0], bump.inputs["Height"])

    # emissive piping along seams
    em_pow = nt.nodes.new("ShaderNodeMath")
    em_pow.operation = "MULTIPLY"
    em_pow.location = (-400, 200)
    em_pow.inputs[1].default_value = 1.0
    nt.links.new(seam.outputs["Color"], em_pow.inputs[0])

    nt.links.new(var.outputs["Color"], bsdf.inputs["Base Color"])
    nt.links.new(rr.outputs["Result"], bsdf.inputs["Roughness"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    _set(bsdf, Metallic=metallic, Subsurface_Weight=0.0, Coat_Weight=0.16, Coat_Roughness=0.14,
         Sheen_Weight=0.18, Sheen_Roughness=0.45)
    # faint glow only in the seams: sep = 1 - seam_mask, small emission strength
    sep = nt.nodes.new("ShaderNodeMath")
    sep.operation = "SUBTRACT"
    sep.inputs[0].default_value = 1.0
    sep.location = (-650, 250)
    nt.links.new(seam.outputs["Color"], sep.inputs[1])
    # keep glow to a sparse subset of seams: mask with a large noise
    gmask = nt.nodes.new("ShaderNodeTexNoise")
    gmask.location = (-900, 150)
    gmask.inputs["Scale"].default_value = 1.3
    gmask.inputs["Detail"].default_value = 1.0
    nt.links.new(coord.outputs["Object"], gmask.inputs["Vector"])
    gramp = nt.nodes.new("ShaderNodeValToRGB")
    gramp.location = (-700, 100)
    gramp.color_ramp.elements[0].position = 0.52
    gramp.color_ramp.elements[0].color = (0, 0, 0, 1)
    gramp.color_ramp.elements[1].position = 0.62
    gramp.color_ramp.elements[1].color = (1, 1, 1, 1)
    nt.links.new(gmask.outputs["Fac"], gramp.inputs["Fac"])
    em_mul = nt.nodes.new("ShaderNodeMath")
    em_mul.operation = "MULTIPLY"
    em_mul.location = (-400, 220)
    nt.links.new(sep.outputs[0], em_mul.inputs[0])
    nt.links.new(gramp.outputs["Color"], em_mul.inputs[1])
    em_mul2 = nt.nodes.new("ShaderNodeMath")
    em_mul2.operation = "MULTIPLY"
    em_mul2.inputs[1].default_value = 2.2
    em_mul2.location = (-250, 220)
    nt.links.new(em_mul.outputs[0], em_mul2.inputs[0])
    n = bsdf.inputs.get("Emission Color") or bsdf.inputs.get("Emission")
    if n is not None:
        n.default_value = (*emissive, 1.0)
    nt.links.new(em_mul2.outputs[0], bsdf.inputs["Emission Strength"])
    return m


def armor_material(name, color, rough=0.24, metallic=1.0):
    if _mat(name):
        return _mat(name)
    m, nt, bsdf, out = _new(name)
    coord = nt.nodes.new("ShaderNodeTexCoord")
    coord.location = (-1000, 0)
    # brushed streaks
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.location = (-800, 0)
    mp.inputs["Scale"].default_value = (1.0, 1.0, 28.0)
    nt.links.new(coord.outputs["Object"], mp.inputs["Vector"])
    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.location = (-600, 0)
    noise.inputs["Scale"].default_value = 14.0
    noise.inputs["Detail"].default_value = 6.0
    nt.links.new(mp.outputs["Vector"], noise.inputs["Vector"])
    rr = nt.nodes.new("ShaderNodeMapRange")
    rr.location = (-400, 0)
    rr.inputs["To Min"].default_value = rough - 0.08
    rr.inputs["To Max"].default_value = rough + 0.14
    nt.links.new(noise.outputs["Fac"], rr.inputs["Value"])
    bump = nt.nodes.new("ShaderNodeBump")
    bump.location = (-400, -250)
    bump.inputs["Strength"].default_value = 0.18
    bump.inputs["Distance"].default_value = 0.002
    nt.links.new(noise.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(rr.outputs["Result"], bsdf.inputs["Roughness"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    bsdf.inputs["Base Color"].default_value = (*color, 1.0)
    _set(bsdf, Metallic=metallic, Coat_Weight=0.15, Coat_Roughness=0.08)
    return m


def simple_material(name, color, rough=0.6, metallic=0.0, coat=0.0, emission=None, emission_strength=0.0,
                    sss=0.0, noise_bump=0.0, noise_scale=20.0, spec=None):
    if _mat(name):
        return _mat(name)
    m, nt, bsdf, out = _new(name)
    bsdf.inputs["Base Color"].default_value = (*color, 1.0)
    _set(bsdf, Roughness=rough, Metallic=metallic, Coat_Weight=coat, Coat_Roughness=0.1,
         Subsurface_Weight=sss)
    if spec is not None:
        _set(bsdf, Specular_IOR_Level=spec)
    if sss > 0:
        _set(bsdf, Subsurface_Radius=(0.9, 0.35, 0.2), Subsurface_Scale=0.05)
    if emission is not None:
        en = bsdf.inputs.get("Emission Color") or bsdf.inputs.get("Emission")
        en.default_value = (*emission, 1.0)
        bsdf.inputs["Emission Strength"].default_value = emission_strength
    if noise_bump > 0:
        coord = nt.nodes.new("ShaderNodeTexCoord")
        coord.location = (-800, -200)
        noise = nt.nodes.new("ShaderNodeTexNoise")
        noise.location = (-600, -200)
        noise.inputs["Scale"].default_value = noise_scale
        noise.inputs["Detail"].default_value = 6.0
        nt.links.new(coord.outputs["Object"], noise.inputs["Vector"])
        bump = nt.nodes.new("ShaderNodeBump")
        bump.location = (-350, -200)
        bump.inputs["Strength"].default_value = noise_bump
        bump.inputs["Distance"].default_value = 0.01
        nt.links.new(noise.outputs["Fac"], bump.inputs["Height"])
        nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return m


def emission_material(name, color, strength=10.0):
    if _mat(name):
        return _mat(name)
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    for n in list(nt.nodes):
        nt.nodes.remove(n)
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    em = nt.nodes.new("ShaderNodeEmission")
    em.inputs["Color"].default_value = (*color, 1.0)
    em.inputs["Strength"].default_value = strength
    nt.links.new(em.outputs[0], out.inputs["Surface"])
    return m


def energy_material(name, color, strength=30.0):
    """Additive-ish glowing energy: emission core + fresnel falloff, alpha transparent."""
    if _mat(name):
        return _mat(name)
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    for n in list(nt.nodes):
        nt.nodes.remove(n)
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    lw = nt.nodes.new("ShaderNodeLayerWeight")
    lw.inputs["Blend"].default_value = 0.35
    em = nt.nodes.new("ShaderNodeEmission")
    em.inputs["Color"].default_value = (*color, 1.0)
    em.inputs["Strength"].default_value = strength
    tr = nt.nodes.new("ShaderNodeBsdfTransparent")
    mix = nt.nodes.new("ShaderNodeMixShader")
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.1
    ramp.color_ramp.elements[0].color = (1, 1, 1, 1)
    ramp.color_ramp.elements[1].position = 0.95
    ramp.color_ramp.elements[1].color = (0, 0, 0, 1)
    nt.links.new(lw.outputs["Facing"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], mix.inputs["Fac"])
    nt.links.new(tr.outputs[0], mix.inputs[1])
    nt.links.new(em.outputs[0], mix.inputs[2])
    nt.links.new(mix.outputs[0], out.inputs["Surface"])
    m.blend_method = "BLEND"
    return m


def dust_material(name, color=(0.55, 0.52, 0.48), density=0.6):
    """Volumetric dust / smoke puff. Density is keyframeable through the node value."""
    if _mat(name):
        return _mat(name)
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    for n in list(nt.nodes):
        nt.nodes.remove(n)
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    vol = nt.nodes.new("ShaderNodeVolumePrincipled")
    vol.inputs["Color"].default_value = (*color, 1.0)
    vol.inputs["Density"].default_value = density
    vol.inputs["Anisotropy"].default_value = 0.35
    nt.links.new(vol.outputs[0], out.inputs["Volume"])
    return m


def smoke_material(name, color=(0.05, 0.05, 0.055), density=0.5):
    return dust_material(name, color=color, density=density)


def scorch_material(name="M_Scorch", color=(1.0, 0.35, 0.08), strength=8.0):
    """Glowing crack / scorch decal for the floor: radial emission with noise breakup."""
    if _mat(name):
        return _mat(name)
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    for n in list(nt.nodes):
        nt.nodes.remove(n)
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    coord = nt.nodes.new("ShaderNodeTexCoord")
    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 24.0
    noise.inputs["Detail"].default_value = 8.0
    noise.inputs["Roughness"].default_value = 0.72
    noise.inputs["Distortion"].default_value = 0.8
    nt.links.new(coord.outputs["Object"], noise.inputs["Vector"])
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.60
    ramp.color_ramp.elements[0].color = (0, 0, 0, 1)
    ramp.color_ramp.elements[1].position = 0.675
    ramp.color_ramp.elements[1].color = (1, 1, 1, 1)
    nt.links.new(noise.outputs["Fac"], ramp.inputs["Fac"])
    em = nt.nodes.new("ShaderNodeEmission")
    em.inputs["Color"].default_value = (*color, 1.0)
    em.inputs["Strength"].default_value = strength
    tr = nt.nodes.new("ShaderNodeBsdfTransparent")
    mix = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(ramp.outputs["Color"], mix.inputs["Fac"])
    nt.links.new(tr.outputs[0], mix.inputs[1])
    nt.links.new(em.outputs[0], mix.inputs[2])
    nt.links.new(mix.outputs[0], out.inputs["Surface"])
    m.blend_method = "BLEND"
    return m
