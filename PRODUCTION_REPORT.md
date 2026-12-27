# Production Report — HOLLYWOOD ZERO-BUDGET: Superhero Fight

Status: **delivered**. The 15-second film was rendered by the GitHub Actions workflow in this
repository on free standard `ubuntu-latest` runners and published to the `v1.0` GitHub Release.

| Deliverable | Location |
|---|---|
| `FINAL_VIDEO.mp4` (15.8 MB) | Release `v1.0` — https://github.com/tripglobepk-sketch/hollywood-zero-budget-superhero-fight/releases/download/v1.0/FINAL_VIDEO.mp4 |
| `SUPERHERO_FIGHT.blend` (84.9 MB, packed) | Release `v1.0` — `.../releases/download/v1.0/SUPERHERO_FIGHT.blend` |
| `FINAL_VIDEO.ffprobe.txt` | Release `v1.0` and the `final-video` workflow artifact |
| Source, scripts, manifest, workflow | this public repository |

Successful pipeline run: https://github.com/tripglobepk-sketch/hollywood-zero-budget-superhero-fight/actions/runs/52159566728
(commit `b3353a58`, push to `main`, run #5, conclusion **success**).

## 1. Render farm design

`.github/workflows/render.yml`, triggered by a push to `main` or `workflow_dispatch`:

| Job | Runner | What it does |
|---|---|---|
| `build` | 1 × ubuntu-latest | installs Blender 4.2.23 LTS + MPFB 2.0.18 + CC0 packs (`scripts/setup_env.sh`), downloads Poly Haven HDRI/2K PBR textures (`scripts/get_assets.py`), builds and packs `SUPERHERO_FIGHT.blend` (`scripts/build_scene.py`), validates it (`scripts/validate_blend.py`), uploads artifact `blender-project` |
| `render` | matrix `chunk: 0..11` (12 jobs) | each job installs Blender only, downloads `blender-project`, renders its 30 frames (`--start`/`--end` from the matrix, 1280×720, 32 samples, Cycles CPU, 4 threads), checks that 30 PNGs exist, uploads `frames-chunk-N` (retention 1 day) |
| `assemble` | 1 × ubuntu-latest | downloads all 12 chunks, runs `scripts/encode.sh` (FFmpeg H.264 High, yuv420p, 24 fps, CRF 15, 0.35 s fade-in, 0.65 s fade-out, `+faststart`, ffprobe check 360 frames / 15.0 s), uploads `final-video` |
| `release` | 1 × ubuntu-latest | `softprops/action-gh-release@v2` publishes `FINAL_VIDEO.mp4`, `SUPERHERO_FIGHT.blend`, `FINAL_VIDEO.ffprobe.txt` to tag `v1.0` |

Design points from the brief:

- **No single 360-frame job.** 12 chunks of 30 frames, `fail-fast: false`, 180-minute timeout per render job
  (max allowed is 360), 4 threads per runner.
- **Each job is independent.** Every render job installs the toolchain itself and pulls the project from the
  workflow artifact; nothing depends on another render job's disk.
- **No rerender of good frames.** If one chunk fails, its artifact is missing and only that chunk needs to be
  re-run (the renderer also supports `--skip-existing`); the other 11 artifacts stay valid.
- **Retries.** Archive downloads are retried up to 5 times with an integrity check (`fetch()` in `setup_env.sh`);
  `matrix.fail-fast: false` lets the other chunks finish.
- **Artifact budget.** About 470 MB total during the run (12 × ~30 MB frames + 81 MB project + 15 MB video);
  frame chunks expire after 1 day, the project after 7 days, the final video after 30 days.
- **Concurrency.** 12 render jobs run in parallel (free public-repo limit is 20 concurrent jobs).
- **No GPU assumed.** Cycles CPU + OpenImageDenoise only.
- **Look test switch.** `workflow_dispatch` inputs: `preview_frames="107,241"` renders only those frames
  (artifact `look-test-frames`) and skips the full render; `samples` changes the sample count.

## 2. Measured run (run #5, 2026-12-27, all times UTC)

| Stage | Start | End | Duration |
|---|---|---|---|
| `build` | 19:26:35 | 19:28:06 | **1.5 min** |
| `render (0..11)` start | 19:28:11 | 19:28:27 | — |
| `assemble` | 20:52:48 | 20:53:46 | **58 s** |
| `release` | 20:53:53 | 20:54:16 | **23 s** |
| **Whole run (push → release)** | 19:26:35 | 20:54:16 | **87.7 min** |

Render job durations (includes ~25 s setup and artifact download per job):

| Chunk | Frames | Duration | ≈ per frame |
|---|---|---|---|
| 0 | 1–30 | 32.8 min | 65 s |
| 1 | 31–60 | 41.6 min | 83 s |
| 2 | 61–90 | 35.2 min | 70 s |
| 3 | 91–120 | 33.9 min | 68 s |
| 4 | 121–150 | 17.8 min | 36 s |
| 5 | 151–180 | 29.9 min | 60 s |
| 6 | 181–210 | 26.1 min | 52 s |
| 7 | 211–240 | 21.2 min | 42 s |
| 8 | 241–270 | 43.1 min | 86 s |
| 9 | 271–300 | 24.4 min | 49 s |
| 10 | 301–330 | 32.2 min | 64 s |
| 11 | 331–360 | 84.2 min | 168 s |

- **Total compute**: 422 job-minutes (≈ 7.0 runner-hours) for 360 frames; **wall time for rendering: 84.2 min**
  (slowest chunk, #11, sets the length).
- **Average**: ≈ 70 s per frame on a 2-core runner with 4 render threads (slightly oversubscribed; 2 threads
  would be marginally more efficient per core, not faster per frame).
- **Cost**: PKR 0. Public repository, standard runners, no paid services, no larger runners.
  (GitHub does not bill standard-runner minutes for public repositories; this is stated in GitHub's Actions
  billing documentation.)
- **Where the time goes**: frames without volumetric dust (chunks 4–7) are 36–60 s each. Frames 331–360 are
  the most expensive because the final-impact dust clouds expand until they surround the camera, so every
  ray marches through several volumes; chunk 11 alone used 20 % of the compute. The 180-minute job timeout
  was never close to being hit (worst job: 84.2 min).
- **Scaling note**: with the 12-chunk matrix the render step takes `max(chunk)` ≈ 85 min. Splitting the last
  two chunks into 15-frame jobs would bring wall time to about 45–50 min; the current layout was kept
  because it finished comfortably inside the limits.

## 3. Failures found and repaired while executing the workflow

The workflow was not assumed to work; it was run, inspected and fixed four times before run #5 succeeded.

| Run | Failure | Root cause | Fix |
|---|---|---|---|
| #1 | workflow invalid, line 52 | `run: "$HZ_TOOLS/blender/blender" ...` starts with a double quote, which YAML does not allow in a plain scalar | quoted the whole command |
| #2 | `build` job: Validate step failed | `build_scene.py` called `os.makedirs("")` for the relative `--out SUPERHERO_FIGHT.blend`, so the script raised before saving; Blender still exits 0 on a script error, so the build step looked green and the .blend did not exist | absolute output path in `build_scene.py`; added `--python-exit-code 1` to every Blender call |
| #3 | `build` job: toolchain step failed (exit 2) | temporary bad reply from the Blender download server: `tar -xf` got an incomplete archive | added `fetch()`: `curl -f` + `tar -tJf`/`unzip -tq` integrity check + 5 retries (`setup_env.sh`) |
| #4 | all 12 render jobs failed immediately | `START=$(( matrix.chunk * 30 + 1 ))` — GitHub does not substitute `matrix.*` inside `run:` scripts, bash failed on the literal text; also one runner hit the same flaky download from #3 | `CHUNK=${{ matrix.chunk }}` then `START=$(( CHUNK * 30 + 1 ))`; the retry logic from #3 covered the flaky download |
| #5 | — | — | **success**, all 14 artifacts, release published |

Diagnostics trick used because job logs need an authenticated token that was not available here:
`validate_blend.py` and the `setup_env.sh` error trap print `::error title=...::message` lines, which GitHub
shows as run annotations and which are visible through the GitHub API.

## 4. Deliverable verification (done locally on the downloaded release assets)

- `FINAL_VIDEO.mp4` — 15,807,748 bytes, ffprobe: `h264`, profile `High`, 1280×720, `yuv420p`, 24/1 fps,
  duration 15.000000 s, 360 frames decoded, 8.43 Mbps.
- Container: MP4 with `+faststart`; audio: none (silent film).
- Frames extracted from the downloaded MP4 with FFmpeg and reviewed as a 20-frame contact sheet across all
  five shots: crane-down establishing shot on the wet rooftop with both heroes; lunge and block with sparks;
  roundhouse kick and duck; uppercut; clash with shockwave ring, flying concrete, sparks and dust; dive-bomb;
  final impact with dust and debris; hero landing; final standing pose over the fallen opponent.
- Release `v1.0` assets: `FINAL_VIDEO.mp4` (15.08 MB), `SUPERHERO_FIGHT.blend` (80.96 MB),
  `FINAL_VIDEO.ffprobe.txt`. All downloadable without a token.
- Workflow artifacts of run #5: `blender-project`, `frames-chunk-0` … `frames-chunk-11`, `final-video` (14).

## 5. Final film settings

- Blender 4.2.23 LTS, Cycles CPU, 32 samples (adaptive threshold 0.05, min 8), OpenImageDenoise.
- AgX view transform, Medium High Contrast look, exposure +0.08.
- Motion blur on (shutter 0.42), depth of field per camera.
- 1280×720, 24 fps, 360 frames (15.0 s), 5 shots (72 frames each).
- 511 objects, 482 meshes, 281 FX objects, 72 materials, 27 images (packed).
- Characters: original metas EMBER and VOLT generated with MPFB 2.0.18 from CC0 MakeHuman packs, 52-bone
  `mixamo` rig, geometric automatic skin weights, 26 hand-authored FK poses each.
- Effects (all procedural, `scripts/hz_effects.py`): fist energy glow, impact lights, shockwave rings, core
  flashes, volumetric dust billows and smoke, ballistic concrete debris, sparks, embers, scorch cracks,
  lifted floor slabs, barrel fire, vent steam, neon sign short-circuit, hand arcs, dive trail.
- Encoding: libx264 High, CRF 15, preset slow, yuv420p, 24 fps, 0.35 s fade-in, 0.65 s fade-out.

## 6. Quality assessment and known limitations (honest)

- This is a real, complete, edited 15-second fight film with a clear five-beat structure, consistent
  characters, readable silhouettes and coherent lighting. It is a **stylized, game-engine-level look**, not
  photoreal live action: the characters are MakeHuman meshes in custom suit colours with rigid hero gear,
  and skin/cloth deformation is simple.
- Dust billows are low-subdivision volumes and read as soft-edged blobs rather than fine smoke; in frames
  331–360 they sit close to the lens.
- The dive-bomb frames rely on motion blur and are intentionally hard to read. The neon sign does not spell
  out clearly at 720p from the wide shots. There is no audio.
- The establishing shot's skyline is a stylized card of dark towers with sparse lit windows; the Poly Haven
  HDRI provides the sky and reflections.
- No claim of "photoreal" is made. The film meets the zero-budget, free-compute, reproducible-pipeline goal.

## 7. Reproducing

Push any change to `main`, or (with a GitHub account) use **Actions → Render Superhero Fight → Run workflow**.
For a cheap look test set `preview_frames` to e.g. `107,241`. Local reproduction steps are in
[README.md](README.md); all inputs are fetched by `scripts/setup_env.sh` and `scripts/get_assets.py`.
