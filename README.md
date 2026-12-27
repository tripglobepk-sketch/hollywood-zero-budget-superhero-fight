# HOLLYWOOD ZERO-BUDGET — Superhero Fight

A 15-second, 1280×720, 24 fps cinematic rooftop superhero fight between two original characters,
**EMBER** and **VOLT**, built entirely with free and open-source software (Blender 4.2 LTS + MPFB/MakeHuman,
Poly Haven CC0 assets, FFmpeg) and rendered on **free public-repository GitHub Actions runners** (2-core CPU).
Total budget: **PKR 0**.

```
1–72    Shot 1  Establishing       camera cranes down onto the rainy HELIOS rooftop; both heroes face off
73–144  Shot 2  First attack       VOLT lunges, EMBER's guard takes a punch that throws sparks
145–216 Shot 3  Counterattack      EMBER ducks, stomps, kicks VOLT's ribs and lands an uppercut
217–288 Shot 4  Destruction        fists meet: shockwave ring, flying concrete, embers, dust billows
289–360 Shot 5  Final impact       EMBER dives from the sky and drives VOLT into the roof; final pose
```

## Deliverables

| File | Where |
|---|---|
| `FINAL_VIDEO.mp4` | GitHub Release `v1.0` of this repository (and the `final-video` workflow artifact) |
| `SUPERHERO_FIGHT.blend` | GitHub Release `v1.0` (and the `blender-project` workflow artifact) |
| `ASSET_MANIFEST.md` | this repo — every external asset, source URL, license |
| `PRODUCTION_REPORT.md` | this repo — pipeline, measured run times, failures repaired, limitations, QA ([read it](PRODUCTION_REPORT.md)) |
| `/scripts/` | all scene generation, animation, effects and render scripts |
| `/.github/workflows/render.yml` | the complete CI render pipeline |

`SUPERHERO_FIGHT.blend` is **not stored in git** (it is ~85 MB, packed with textures). It is rebuilt from
scratch in about 10 s by `scripts/build_scene.py` and published as a release asset.

## How the pipeline works (`.github/workflows/render.yml`)

Triggered by a push to `main` or by **Actions → Render Superhero Fight → Run workflow**.

1. **build** (1 job; measured 1.5 min)
   `scripts/setup_env.sh` installs Blender 4.2.23 LTS, MPFB 2.0.18 and the CC0 MakeHuman packs into `/tmp/hz_tools`
   (nothing is committed). `scripts/get_assets.py` downloads the Poly Haven HDRI and 2K PBR textures into `assets/`.
   `scripts/build_scene.py` generates the two characters, rig, choreography, rooftop, effects, lights, cameras,
   compositor, packs all images and saves `SUPERHERO_FIGHT.blend`. `scripts/validate_blend.py` checks it.
2. **render** (12 parallel jobs, matrix `chunk: 0..11`, `ubuntu-latest`)
   Each job installs Blender only, downloads the `.blend` artifact and renders 30 frames with Cycles on CPU
   (`scripts/render_frames.py --start --end --samples 32 --res 1280x720`), then uploads `frames-chunk-NN`.
   Frames are never committed and are deleted after 1 day. Measured on the real render: 17.8–84.2 min per
   job (average about 70 s per frame on a 2-core runner), 87.7 min from push to published release.
3. **assemble** (1 job)
   Downloads all 12 chunks, runs `scripts/encode.sh`: FFmpeg H.264 High, yuv420p, 24 fps, CRF 15, 0.35 s fade-in,
   0.65 s fade-out, `+faststart`, then `ffprobe` validation (360 frames, 15.0 s).
4. **release**
   Publishes `FINAL_VIDEO.mp4` and `SUPERHERO_FIGHT.blend` to the `v1.0` GitHub Release.

Optional: run the workflow manually with `preview_frames = "107,241"` to render only those 1280×720 frames
(artifact `look-test-frames`, ~2 min, full render jobs are skipped).

## Reproduce locally

Requirements: Linux x86_64, Python 3, `curl`, `unzip`, ~3 GB free disk in the tools folder.
On a bare container without X11/GL libraries `setup_env.sh` extracts them from Ubuntu `.deb` files automatically.

```bash
bash scripts/setup_env.sh /tmp/hz_tools          # Blender + MPFB + CC0 packs (~1.5 GB download)
export BLENDER_USER_RESOURCES=/tmp/hz_tools/bur
export LD_LIBRARY_PATH=/tmp/hz_tools/sysroot/usr/lib/x86_64-linux-gnu:/tmp/hz_tools/sysroot/lib/x86_64-linux-gnu
python3 scripts/get_assets.py --dest assets       # Poly Haven HDRI + textures (~90 MB)

# build and validate the project
/tmp/hz_tools/blender/blender -b --factory-startup --python scripts/build_scene.py -- --out SUPERHERO_FIGHT.blend
/tmp/hz_tools/blender/blender -b SUPERHERO_FIGHT.blend --python scripts/validate_blend.py

# quick look frames (640x360, 12 samples, JPEG)
/tmp/hz_tools/blender/blender -b SUPERHERO_FIGHT.blend --python scripts/render_preview.py -- \
    --frames 8,107,241,323 --out preview --res 640x360 --samples 12 --jpeg

# full render (any frame range; chunks can run in parallel)
/tmp/hz_tools/blender/blender -b SUPERHERO_FIGHT.blend --python scripts/render_frames.py -- \
    --start 1 --end 360 --out frames --samples 32 --res 1280x720
bash scripts/encode.sh frames FINAL_VIDEO.mp4     # needs ffmpeg/ffprobe on PATH
```

## Scripts

| Script | Purpose |
|---|---|
| `hz_common.py` | paths, constants (24 fps, 360 frames, 5 shots), shot lookup, keyframe helpers |
| `hz_config.py` | hero definitions (skin, hair, suit colours, body proportions) |
| `hz_materials.py` | procedural/PBR materials: wet concrete, metal, fabric, armour, skin helpers, dust, sparks, fire |
| `hz_characters.py` | MPFB character generation, geometric auto-skinning, rigid hero gear, hair |
| `hz_animation.py` | 26 hand-authored FK poses + key sequences for both heroes |
| `hz_environment.py` | procedural rooftop set: floor, parapet, warehouse, neon sign, props, floodlights, city |
| `hz_effects.py` | fist energy, impact lights, shockwave ring, flash, dust billows, smoke, debris, sparks, scorch cracks, embers, barrel fire, neon glitch, lightning arcs |
| `hz_scene.py` | world (HDRI), lights, 5 animated cameras, compositor (bloom, lens distortion, vignette, mist), render settings |
| `build_scene.py` | master build → `SUPERHERO_FIGHT.blend` |
| `render_frames.py` / `render_preview.py` | headless Cycles CPU frame renderers (per-shot camera switching, resumable) |
| `validate_blend.py` | integrity checks on the .blend |
| `encode.sh` | FFmpeg encode + ffprobe validation |
| `setup_env.sh`, `get_assets.py` | fetch the free toolchain and CC0 assets |
| `preview_poses.py` | dev tool: contact sheets of the pose library |

## Technical summary

- **Renderer**: Cycles 4.2, CPU, 32 samples (adaptive threshold 0.05, min 8), OpenImageDenoise, AgX Medium High
  Contrast, exposure +0.08, motion blur (shutter 0.42), depth of field per camera, 1280×720, 24 fps.
- **Look**: night, rain-wet rooftop with puddles and reflections, Poly Haven HDRI (Shanghai Bund) at 0.32 strength,
  warm/cool follow key lights for each hero, floodlights, barrel fire, neon sign, compositor bloom + lens distortion
  + vignette + mist-pass haze.
- **Characters**: MPFB 2.0.18 (MakeHuman), custom geometric skin weights, props (pauldrons, gauntlets, boots, belt,
  emblem, fist energy) parented to bones through vertex groups.
- Licensing and credits: see [ASSET_MANIFEST.md](ASSET_MANIFEST.md). This is an original fan-style concept; no
  copyrighted character is used and nothing here is endorsed by any studio.
