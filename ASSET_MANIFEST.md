# Asset Manifest — HOLLYWOOD ZERO-BUDGET: Superhero Fight

Every external asset below is free and was downloaded by scripts in this repository.
Nothing is committed: `scripts/setup_env.sh` and `scripts/get_assets.py` fetch it again.
Everything not listed here (rooftop set, props, effects, cameras, lights) is generated
procedurally by the Python scripts in `/scripts/`.

## Software (free / open source)

| Tool | Version | License | Source | How it is used |
|---|---|---|---|---|
| Blender | 4.2.23 LTS | GPL-3.0 | https://download.blender.org/release/Blender4.2/ | Scene building, rendering (Cycles CPU), .blend project |
| MPFB — MakeHuman Plugin For Blender | 2.0.18 | GPL-3.0 (code), CC0 (bundled assets) | https://extensions.blender.org/add-ons/mpfb/ | Generates the two human characters (body, face, skin, rig) inside headless Blender |
| FFmpeg | runner build | LGPL/GPL | https://ffmpeg.org/ | Frame sequence → H.264 MP4, fades, ffprobe validation |

## Character assets (MakeHuman Community, CC0 1.0)

Source: https://files.makehumancommunity.org/asset_packs/ — packs are unzipped into the MPFB user data
folder by `scripts/setup_env.sh`. License: CC0 1.0 Universal (public domain, no attribution required).
Original creators: MakeHuman team and the "culturalibre" asset contributors (MakeHuman Community).

| Pack | Asset used | On which hero |
|---|---|---|
| `makehuman_system_assets_cc0.zip` | Base human mesh, eyebrows `eyebrow006`, `eyebrow003`, teeth `teeth_shape02`, eye materials, hair `hair/long01`, `hair/braid01` | EMBER, VOLT |
| `suits05_cc0.zip` | `clothes/culturalibre_heroine_suit_1` (heroine bodysuit) | EMBER, VOLT |
| `skins01_cc0.zip` | Skin `young_caucasian_female` (EMBER), `young_african_female` (VOLT) | EMBER, VOLT |
| `system_eye_materials01_cc0.zip` | Eye textures/materials | EMBER, VOLT |
| `system_hair_materials02_cc0.zip` | Hair material source (replaced by a dyed procedural shader) | EMBER, VOLT |

Notes
- No Mixamo or Sketchfab model is used. Mixamo needs an Adobe login (not scriptable without an account)
  and the free Sketchfab characters carry mixed licenses, so both original characters are generated
  from scratch with MPFB and the CC0 packs above. The rig is MPFB's `mixamo` game rig (52 bones,
  `mixamorig:` names) baked into the .blend; skin weights were computed in `hz_characters.py`
  (geometric auto-skin) because the stock weights did not deform correctly.
- Hair textures rendered pale, so both heroes use a dyed procedural hair shader (see `_tint_hair`).
- EMBER and VOLT are original characters. No copyrighted superhero is used.

## Environment assets (Poly Haven, CC0 1.0)

Source: https://polyhaven.com — downloaded through the public API by `scripts/get_assets.py`.
License: CC0 1.0 Universal. No attribution required; credited here.

| Asset | Type | Resolution | URL | Used for |
|---|---|---|---|---|
| Shanghai Bund | HDRI | 4K (.hdr) | https://polyhaven.com/a/shanghai_bund | Night sky / city light dome, reflections and fill light |
| Concrete Floor Damaged 01 | PBR texture set (Diffuse, normal, Rough, AO, Displacement) | 2K | https://polyhaven.com/a/concrete_floor_damaged_01 | Rooftop floor: base colour, normal, roughness, AO, wet-puddle mask, displacement |
| Asphalt 02 | PBR texture set (Diffuse, normal, Rough, AO) | 2K | https://polyhaven.com/a/asphalt_02 | Rooftop outer deck |
| Metal Plate | PBR texture set (Diffuse, normal, Rough, Metallic, AO) | 2K | https://polyhaven.com/a/metal_plate | Containers, vents, floodlight poles, railing |
| Corrugated Iron 02 | PBR texture set (Diffuse, normal, Rough, AO) | 2K | https://polyhaven.com/a/corrugated_iron_02 | Warehouse cladding, water tank, parapet panels |

All maps are 2K to keep the GitHub Actions render practical. They are packed into
`SUPERHERO_FIGHT.blend` at build time.

## Procedural (authored in `/scripts/`, no third-party data)

- Rooftop set: parapet with panels, railing, water tank, shipping containers, crates, barrels, floodlight poles,
  neon warehouse facade and sign "HELIOS INDUSTRIES — ROOF 07", distant city towers with lit windows.
- Hero gear: pauldrons, gauntlets, boots, belt, buckle, chest emblem, fist energy spheres.
- Materials: suit fabric (procedural noise + sheen + coat), armour plates, emissive emblems, wet concrete
  with puddles and displacement, rubble, dust/smoke volumes, sparks, flash, shockwave rings, scorch decals.
- Fight choreography: 26 hand-authored poses per hero (FK, keyed in armature space, see `hz_animation.py`).
- Cameras, lighting rig, colour management (AgX), compositor (bloom, lens distortion, vignette, mist haze).

## Attribution requirements

None of the assets above legally require attribution (all CC0 or GPL software). Credits are listed for
transparency. Blender and MPFB are GPL: the scripts that use them are provided here under the same spirit
(no warranty).
