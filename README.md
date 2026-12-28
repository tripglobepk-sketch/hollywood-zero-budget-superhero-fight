# HOLLYWOOD ZERO-BUDGET — Superhero Fight V2 (animation remake)

A 15-second, 1280×720, 24 fps rooftop superhero fight between two original characters, **EMBER** and **VOLT**,
built entirely with free and open-source software (Blender 4.2 LTS + MPFB/MakeHuman, Poly Haven CC0 assets,
FFmpeg) and rendered on **free public-repository GitHub Actions runners** (2-core CPU). Total budget: **PKR 0**.

V2 replaces the V1 animation completely. The rigs were repaired, skinning was rebuilt, and the V1 FK pose
library was replaced by a target-driven IK fight: real hand/foot targets, measured contact distances, impact
reactions, planted-foot constraints and a dedicated animation QA studio.

```
1–72    Shot 1  Face-off        camera cranes down; both fighters walk in and settle into guard
73–144  Shot 2  Exchange        VOLT's left cross is slipped and parried (f100); EMBER's right cross lands (f121)
145–216 Shot 3  Kick + uppercut front push kick into VOLT's forearms (f164); uppercut lands on the chin (f189)
217–288 Shot 4  Charge          fists collide mid-air (f241): shockwave, flying concrete, embers, dust
289–360 Shot 5  Final impact    EMBER dives onto VOLT's raised guard (f323); VOLT hits the roof (f336)
```

## Deliverables

| File | Where |
|---|---|
| `FINAL_VIDEO_V2.mp4` | GitHub Release `v2.0` of this repository (and the `final-video-v2` workflow artifact) |
| `SUPERHERO_FIGHT_V2.blend` | GitHub Release `v2.0` (and the `blender-project` workflow artifact) |
| Animation QA test renders (9 poses) | Release `v2.0` → `anim_qa_frames_v2.zip` (and the `anim-qa-frames` workflow artifact; also `qa_frames/` in the local work folder) |
| `ASSET_MANIFEST.md` | this repo — every external asset, source URL, license |
| `PRODUCTION_REPORT.md` | this repo — root causes, repairs, measured contacts, QA, run times, limitations ([read it](PRODUCTION_REPORT.md)) |
| `/scripts/` | all scene generation, rigging, animation, QA, effects and render scripts |
| `/.github/workflows/render.yml` | the complete CI render pipeline |

The `.blend` files and the QA PNGs are **not stored in git**. The project is rebuilt from scratch in about
20 s by `scripts/build_scene.py`; the QA renders are produced by `scripts/render_anim_qa.py`.

## What changed in V2

- **Rig and skin repair** (`scripts/hz_characters.py`, `scripts/inspect_rig.py`): the MPFB character is fitted with
  helper geometry and extra vertex groups, then its shape keys are baked into the mesh (no live shape-key
  drivers on the rig). The body is bound with Blender's heat weights instead of the V1 geometric auto-skin.
  The full-skin shell (body + helper geometry) is the single weight source: suit weights are transferred from
  it, head parts (eyes, teeth, lashes, hair) are rigid to the head bone, and a Corrective Smooth modifier
  (`DeformRelax`, after the Armature modifier) relaxes elbows, knees, shoulders and hips.
- **New animation engine** (`scripts/hz_animation.py`): 52-bone rigs driven by world-space IK targets for
  wrists and ankles, pelvis/hierarchy controls, twist distribution, toe-plant channels, automatic step
  detection, and a per-frame bake (about 76,000 keys per hero) with logged solver clamps.
- **New choreography** (`scripts/hz_choreo.py`): authored as IK targets at chosen frames for the whole fight
  (two heroes, 360 frames), with explicit contact frames (`F_PUNCH`, `F_COUNTER`, `F_KICK`, `F_UPPER`,
  `F_CLASH`, `F_FINAL`, `F_LAND`, `F_KNOCKDOWN` in `scripts/hz_common.py`). Each attack has anticipation,
  acceleration, contact, impact response, follow-through and recovery. Contact distances are measured on the
  solved rigs during the build; the build fails if a landed hit misses by more than 12 cm.
- **Effects follow the new contacts** (`scripts/hz_effects.py`): impact lights, sparks, shockwave, dust, debris
  and scorch marks are placed at the measured contact points, not at old hard-coded positions.
- **Cameras** (`scripts/hz_scene.py`): medium shots for the punches, kick and uppercut; wide shot for the clash;
  low tracking shot for the dive; motion-blur shutter shortened from 0.42 to 0.22 so contacts stay sharp.
- **Animation QA** (`scripts/render_anim_qa.py`): neutral grey studio (set, FX, lights and cameras hidden) that
  renders nine poses: neutral standing, punch preparation, full punch extension, contact, opponent reaction,
  recovery, kick, blocking, knockdown.

## How the pipeline works (`.github/workflows/render.yml`)

Triggered by a push to `main` or by **Actions → Render Superhero Fight V2 → Run workflow**.

1. **build** — `scripts/setup_env.sh` installs Blender 4.2.23 LTS, MPFB 2.0.18 and the CC0 MakeHuman packs into
   `/tmp/hz_tools`; `scripts/get_assets.py` downloads the Poly Haven HDRI and 2K PBR textures into `assets/`;
   `scripts/build_scene.py` builds the heroes, the fight animation, the rooftop, effects, lights, cameras and
   compositor, and saves `SUPERHERO_FIGHT_V2.blend`; `scripts/validate_blend.py` checks the file;
   `scripts/render_anim_qa.py` renders the 9 QA poses (artifact `anim-qa-frames`).
2. **render** — 18 parallel jobs (matrix `chunk: 0..17`), 20 frames each, Cycles CPU, 32 samples,
   1280×720, artifact `frames-chunk-N`; frames are never committed and expire after 1 day.
3. **assemble** — FFmpeg H.264 High, yuv420p, 24 fps, CRF 15, fade in/out, `+faststart`; `ffprobe` check
   (360 frames, 15.0 s).
4. **release** — publishes `FINAL_VIDEO_V2.mp4`, `SUPERHERO_FIGHT_V2.blend` and `FINAL_VIDEO_V2.ffprobe.txt`
   to GitHub Release `v2.0`. The QA frames stay in the `anim-qa-frames` artifact. In the V2 run they were also
   attached to the release by hand as `anim_qa_frames_v2.zip`.

Optional look test: run the workflow manually with `preview_frames = "100,121,164"` to render only those
1280×720 frames (artifact `look-test-frames`); the full render jobs are skipped.

## Reproduce locally

Requirements: Linux x86_64, Python 3, `curl`, `unzip`, ~3 GB free disk in the tools folder.

```bash
bash scripts/setup_env.sh /tmp/hz_tools          # Blender + MPFB + CC0 packs
export BLENDER_USER_RESOURCES=/tmp/hz_tools/bur
export LD_LIBRARY_PATH=/tmp/hz_tools/sysroot/usr/lib/x86_64-linux-gnu:/tmp/hz_tools/sysroot/lib/x86_64-linux-gnu
python3 scripts/get_assets.py --dest assets       # Poly Haven HDRI + textures (~90 MB)

# build and validate the project
/tmp/hz_tools/blender/blender -b --factory-startup --python scripts/build_scene.py -- --out SUPERHERO_FIGHT_V2.blend
/tmp/hz_tools/blender/blender -b SUPERHERO_FIGHT_V2.blend --python scripts/validate_blend.py

# animation QA studio frames (9 poses, 960x540)
/tmp/hz_tools/blender/blender -b SUPERHERO_FIGHT_V2.blend --python scripts/render_anim_qa.py -- \
    --out qa_frames --res 960x540 --samples 24

# quick film look frames
/tmp/hz_tools/blender/blender -b SUPERHERO_FIGHT_V2.blend --python scripts/render_preview.py -- \
    --frames 100,121,164,189 --out preview --res 640x360 --samples 12 --jpeg

# full render
/tmp/hz_tools/blender/blender -b SUPERHERO_FIGHT_V2.blend --python scripts/render_frames.py -- \
    --start 1 --end 360 --out frames --samples 32 --res 1280x720
bash scripts/encode.sh frames FINAL_VIDEO_V2.mp4
```

## Scripts

| Script | Purpose |
|---|---|
| `hz_common.py` | paths, constants (24 fps, 360 frames, shot table, contact frames), shot lookup, helpers |
| `hz_config.py` | hero definitions (skin, hair, suit colours, body proportions) |
| `hz_materials.py` | procedural/PBR materials: wet concrete, metal, fabric, armour, skin helpers, dust, sparks, fire |
| `hz_characters.py` | MPFB character generation, rig/skin repair (heat weights, weight transfer, rigid head, corrective smooth), hero gear |
| `hz_animation.py` | IK solver and timeline engine: world-space wrist/ankle targets, spine/twist, toe-plant, bake |
| `hz_choreo.py` | V2 fight choreography for both heroes: helpers, walk, guards, VOLT keys; runs the two files below in its namespace |
| `hz_choreo_ember.py` | V2 choreography, EMBER keys (executed by `hz_choreo.py`) |
| `hz_choreo_tail.py` | V2 contact aiming and measurement, bake, effect points, key tables (executed by `hz_choreo.py`) |
| `hz_environment.py` | procedural rooftop set: floor, parapet, warehouse, neon sign, props, floodlights, city |
| `hz_effects.py` | fist energy, impact lights/sparks at contact points, shockwave, dust, debris, scorch cracks, embers, arcs |
| `hz_scene.py` | world (HDRI), lights, 5 animated cameras, compositor (bloom, lens distortion, vignette, mist), render settings |
| `build_scene.py` | master build → `SUPERHERO_FIGHT_V2.blend` |
| `render_anim_qa.py` | animation QA studio: renders the 9 required poses on a neutral set |
| `render_frames.py` / `render_preview.py` | headless Cycles CPU frame renderers (per-shot camera switching, resumable) |
| `validate_blend.py` | integrity checks on the .blend |
| `encode.sh` | FFmpeg encode + ffprobe validation |
| `setup_env.sh`, `get_assets.py` | fetch the free toolchain and CC0 assets |
| `inspect_rig.py` | Phase 1 diagnostics: bone lengths, rest pose, weights, deformation measurements |

## Technical summary

- **Renderer**: Cycles 4.2, CPU, 32 samples (adaptive threshold 0.05, min 8), OpenImageDenoise, AgX Medium High
  Contrast, exposure +0.08, motion blur (shutter 0.22), depth of field per camera, 1280×720, 24 fps.
- **Look**: night, rain-wet rooftop with puddles and reflections, Poly Haven HDRI (Shanghai Bund) at 0.32 strength,
  warm/cool follow key lights for each hero, floodlights, barrel fire, neon sign, compositor bloom + lens distortion
  + vignette + mist-pass haze.
- **Characters**: MPFB 2.0.18 (MakeHuman), custom geometric hero gear (pauldrons, gauntlets, boots, belt, emblem,
  fist energy) parented to bones through vertex groups.
- Licensing and credits: see [ASSET_MANIFEST.md](ASSET_MANIFEST.md). This is an original fan-style concept; no
  copyrighted character is used and nothing here is endorsed by any studio.
