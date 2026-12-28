# Production Report V2 — HOLLYWOOD ZERO-BUDGET: Superhero Fight (animation remake)

Status: **V2 delivered** — the 15-second film was rebuilt from the repaired rigs and the new fight animation,
validated locally with the animation QA studio, rendered by the GitHub Actions workflow on free
standard `ubuntu-latest` runners and published to the `v2.0` GitHub Release.

| Deliverable | Location |
|---|---|
| `FINAL_VIDEO_V2.mp4` | Release `v2.0` — https://github.com/tripglobepk-sketch/hollywood-zero-budget-superhero-fight/releases/download/v2.0/FINAL_VIDEO_V2.mp4 |
| `SUPERHERO_FIGHT_V2.blend` (packed) | Release `v2.0` — `.../releases/download/v2.0/SUPERHERO_FIGHT_V2.blend` |
| `FINAL_VIDEO_V2.ffprobe.txt` | Release `v2.0` and the `final-video-v2` workflow artifact |
| Animation QA test renders (9 PNG, 960×540) | Release `v2.0` → `anim_qa_frames_v2.zip` and the `anim-qa-frames` workflow artifact |
| Source, scripts, manifest, workflow | this public repository |

V1 is unchanged and still available under Release `v1.0` (`FINAL_VIDEO.mp4`, `SUPERHERO_FIGHT.blend`).

## 1. Phase 1 — what was actually wrong in V1

`scripts/inspect_rig.py` measures the project in Phase 1 (bone lengths, rest pose, weights, deformation under
known rotations) and the findings were confirmed by rendering test poses:

1. **Skinning, not the skeleton.** The MPFB `mixamo` rig (52 bones) was valid: correct hierarchy, unit scale,
   consistent bone lengths during animation. The damage came from V1's geometric auto-skin: vertices near a
   joint went to one bone only, so elbows, knees, shoulders and the waist stretched and collapsed in bent poses.
   Head parts and the suit did not follow the head/torso cleanly.
2. **No live shape-key fit.** The MPFB fit (helpers + extra vertex groups) was stored as shape keys; unless they
   are baked into the mesh, the rest shape and the armature disagree when the rig moves.
3. **FK pose library with no targets.** V1 was 26 hand-authored FK pose blocks per hero, with smooth Blender
   interpolation between them. No hand ever reached a target: punches stopped short or passed through, the
   opponent's body did not react at the contact frame, feet drifted and slid, and the two fighters were
   animated independently of each other. There was no contact data at all.
4. **No QA measurement.** "Contact" was faked by placing sparks and flashes near the fighters, not by the
   fist actually arriving where the effect was.

## 2. Phase 2 — rig and skin repair (`scripts/hz_characters.py`)

- MPFB fit with `detailed_helpers=True, extra_vertex_groups=True`; all shape keys are baked into the mesh.
- Body mesh: Blender bone-heat weighting (`unweighted_fixed=0` for both heroes in the build log).
- Full-skin shell (body + helper geometry) is the weight source; the suit weights are transferred from it.
- Head parts (eyes, teeth, lashes, hair, brows) are rigid to the head bone; gear (pauldrons, gauntlets, boots,
  belt, emblem, fist energy) is rigid to its limb bone.
- `Corrective Smooth` modifier `DeformRelax` after the Armature modifier on body and suit relaxes the joints.
- Armature scale stays 1.0; no bone scaling is animated.
- The old path is kept behind `HZ_SKIN_V1=1` only for comparison.

The validation (`scripts/validate_blend.py`) now checks: rig scale is unit, each rig has more than 20,000 keys
spanning the whole film, every skinned part has an Armature modifier to the right rig, and body and suit carry
a Corrective Smooth modifier. All checks pass on the built file.

## 3. Phase 3 & 4 — new fight choreography and contact mechanics (`scripts/hz_animation.py`, `scripts/hz_choreo.py`)

No motion-capture dataset was available without an account or a license, so the fight is authored directly as
world-space IK targets for the 52-bone rigs (hands and feet have 3D targets, pelvis has world position and
rotation, spine/torso twist is distributed over spine, chest and neck, head twist looks at the opponent).
Twelve channels per hand/foot and a toe-plant channel keep feet flat on the roof. The solver runs on every
frame (1–360) and the result is baked as one key per bone per frame: **75,960 f-curve keys per hero**.

Beat sheet (scene frames, 1-based; constants in `scripts/hz_common.py`):

| Frame | Beat | Who | What is measured |
|---|---|---|---|
| 1–72 | Face-off | both | both walk in, step, settle into guard (EMBER orthodox, VOLT southpaw) |
| 100 `F_PUNCH` | Cross thrown, slipped | VOLT | VOLT's left cross is slipped by EMBER and deflected by her left palm. **Intended miss**: fist-to-cheek gap 0.141 m — the fist passes her cheek and lands in her parry |
| 121 `F_COUNTER` | Counter punch lands | EMBER | right cross to VOLT's jaw: **fist-to-jaw gap 0.020 m**; VOLT's head snaps back, torso rocks onto the rear foot, arms fly forward |
| 164 `F_KICK` | Push kick lands | EMBER | front push kick into VOLT's raised forearms: **foot-to-guard gap 0.040 m**; VOLT is driven back, forearms fold in |
| 189 `F_UPPER` | Uppercut lands | EMBER | right uppercut to VOLT's chin: **fist-to-chin gap 0.030 m**; head snaps up, VOLT launches backward |
| 241 `F_CLASH` | Fist clash | both | fists meet side by side mid-air: **fist-to-fist gap 0.092 m** (about one fist width); shockwave blows both back |
| 323 `F_FINAL` | Dive strike lands | EMBER | diving right fist onto VOLT's raised guard: **fist-to-guard gap 0.030 m** |
| 329 `F_LAND` | Landing | EMBER | crouch landing over VOLT |
| 336 `F_KNOCKDOWN` | Knockdown | VOLT | VOLT hits the roof on his back; EMBER rises, final pose |

How each requirement is met:

- **Anticipation / acceleration / contact / response / follow-through / recovery** are explicit keys on both
  heroes around every beat (wind-up pose, fast travel, contact pose with the target position on the opponent's
  surface, the opponent's reaction keys 3–8 frames later, then both recover to guard).
- **No fake contact.** Contact distances are measured on the solved pose at the contact frame during the
  build (`hz_choreo.measure_contacts`). The build aborts if any landed contact is more than 0.12 m apart.
  Effects (impact lights, sparks, shockwave, dust, debris, scorch marks) are placed from the same measured
  points (`hz_choreo.effect_points` → `heroes["fx_points"]` → `hz_effects.build_effects`).
- **IK reach.** The solver logs every clamp (a target the limbs could not reach). On the final build:
  `EMBER IK clamps: none`, `VOLT IK clamps: none`, `missing bones: 0` on both heroes for all 360 frames.
- **Feet.** The toe-plant channel holds planted feet at constant world position. Flat-foot sliding in the
  solved animation happens only during the intended brace-shove and recovery frames (after the clash and after
  the kick), not during walking or stance.
- **Elbows and knees** keep their natural bend direction: IK pole vectors are fixed per limb; no limb is
  stretched, because the solver clamps limb reach instead of scaling bones.

## 4. Phase 5 — animation QA test scene (`scripts/render_anim_qa.py`)

A dedicated studio renders the nine required poses on a neutral grey set with the film's lights, cameras,
rooftop and effects hidden, so silhouette, joints, hands and feet can be inspected directly. Frames are
rendered locally before the film render and again by the workflow (artifact `anim-qa-frames`, 960×540).

| # | Pose | Frame | What the render shows | Result |
|---|---|---|---|---|
| 1 | Neutral standing | 70 | both in guard, feet planted flat, fists closed, natural proportions | pass |
| 2 | Punch preparation | 92 | VOLT steps in and loads the left arm; EMBER holds guard | pass |
| 3 | Full punch extension | 100 | VOLT's arm fully across; EMBER has slipped to her left and raises her palm to parry | pass |
| 4 | Actual contact | 121 | EMBER's right arm extended, fist on VOLT's jaw; head snapped back; rear foot braced | pass |
| 5 | Opponent reaction | 125 | VOLT rocking back on the rear foot, arms thrown forward, chin up | pass |
| 6 | Recovery | 139 | both back in guard, balanced on both feet | pass |
| 7 | Kick | 164 | EMBER's push kick lands on VOLT's raised forearms, support leg straight, foot planted | pass |
| 8 | Blocking | 167 | VOLT folded behind the guard, driven back; EMBER's leg follows through | pass |
| 9 | Knockdown | 338 | VOLT flat on his back on the roof, EMBER in a landing crouch over him | pass |

Inspected for stretched limbs, dislocated joints, floating or sliding feet, wrong hands, unnatural rotation and
mesh clipping: no stretched limbs, no joint collapses, no floating feet, hands closed and on the correct limbs,
no visible clipping in these nine poses. The studio renders are in `anim_qa_frames_v2.zip` on Release `v2.0`.

## 5. Phase 6 — cinematography and preservation

Kept: rooftop set, night city, HDRI, warm/cool hero key lights, floodlights, barrel fire, neons, wet floor,
debris, volumetric dust, compositor bloom/lens distortion/vignette/mist, AgX grading, 5 shots × 72 frames.

Changed for the new animation:

- Shot 2 (f73–144): medium two-shot from the front, 4.0 m → 3.4 m push-in, 40–46 mm; covers the slip/parry at
  f100 and the counter at f121 with a small impact shake on the counter.
- Shot 3 (f145–216): medium shot at 3.4–3.6 m, moves to the other side for the uppercut at f189 so EMBER no
  longer hides VOLT's chin; shake at f164 and f189.
- Shot 4 (f217–288): wide side shot centred on the clash point (x 0.30), shake at f241.
- Shot 5 (f289–360): low tracking shot following the dive; pulled back to 4.0 m at the impact (f323) and
  landing (f329) so both bodies are in frame; shake at f323 and f329; ends on the final tableau.
- Motion-blur shutter reduced from 0.42 to 0.22 to keep contact frames sharp.

The shot cameras were checked with local low-res frames from the real scene at f100, f121, f128, f164, f189,
f205, f323, f330, f340 and f356.

## 6. Phase 7 — final render pipeline

`.github/workflows/render.yml` ("Render Superhero Fight V2"), triggered by a push to `main`:

| Job | Runner | What it does |
|---|---|---|
| `build` | 1 × ubuntu-latest | installs Blender 4.2.23 LTS + MPFB 2.0.18 + CC0 packs, downloads Poly Haven assets, builds `SUPERHERO_FIGHT_V2.blend`, validates it, renders the 9 QA studio frames (`anim-qa-frames`), uploads `blender-project` |
| `render` | matrix `chunk: 0..17` (18 jobs) | each job installs Blender only, downloads `blender-project`, renders 20 frames (1280×720, 32 samples, Cycles CPU, 4 threads), checks 20 PNGs, uploads `frames-chunk-N` (1-day retention) |
| `assemble` | 1 × ubuntu-latest | downloads all 18 chunks, encodes `FINAL_VIDEO_V2.mp4` (H.264 High, yuv420p, 24 fps, CRF 15, 0.35 s fade-in, 0.65 s fade-out, `+faststart`), ffprobe check 360 frames / 15.0 s, uploads `final-video-v2` |
| `release` | 1 × ubuntu-latest | publishes `FINAL_VIDEO_V2.mp4`, `FINAL_VIDEO_V2.ffprobe.txt` and `SUPERHERO_FIGHT_V2.blend` to Release `v2.0`; the QA frames stay in the `anim-qa-frames` artifact (in this run they were also attached to the release by hand as `anim_qa_frames_v2.zip`, see section 8) |

Chunk size was reduced from 30 to 20 frames and the number of chunks increased from 12 to 18, because the
V1 measurements showed the slowest chunk (frames 331–360, volumetric dust) set the wall time.

### Measured run

Workflow run: [Render Superhero Fight V2, run 6](https://github.com/tripglobepk-sketch/hollywood-zero-budget-superhero-fight/actions/runs/52329031391),
attempt 2 — **success**. Trigger: merge of `v2-animation` into `main` (fdc79f4), 2026-12-28 15:44:30 UTC. Release `v2.0`
published 16:55:48 UTC.

| Job | Result | Time |
|---|---|---|
| `build` | success | 3.4 min (15:44:39 → 15:48:01): toolchain, assets, build, `validate_blend.py`, 9 QA studio renders |
| `render` (18 chunks × 20 frames) | 17 of 18 success in attempt 1; chunk 6 in attempt 2 | 12.9 – 45.5 min per chunk (slowest: chunk 17, frames 341–360, dust); chunk 6: 18.2 min in the re-run |
| `assemble` | success | 0.9 min |
| `release` | success | 0.3 min |

- Wall time merge → release: 71.3 min. Of that, 18.2 min were the re-run of chunk 6.
- Chunk 6 (frames 121–140) failed at minute 1.8 of attempt 1: the Blender download from `download.blender.org`
failed 5 times in a row (`setup_env.sh` retry limit reached). `Re-run failed jobs` (attempt 2) kept the 17
finished chunks and passed chunk 6.
- Critical path without that download failure: build 3.4 + slowest chunk 45.5 + assemble 0.9 + release 0.3 ≈ 50 min
(compare V1: 87.7 min).

Checks on the delivered files:

- `FINAL_VIDEO_V2.mp4` (15,511,213 bytes), ffprobe run locally on the downloaded file: H.264 High, yuv420p,
  1280×720, 24/1 fps, 360 frames, 15.000000 s, 8.27 Mbit/s. Same numbers as in `FINAL_VIDEO_V2.ffprobe.txt`.
- A contact sheet of 24 frames taken from the delivered MP4 was viewed: the same 360-frame sequence and shots
  as the locally checked look frames; all listed beats are present and the rooftop night-city look is kept.
- `SUPERHERO_FIGHT_V2.blend` (84,903,131 bytes): built and validated by `validate_blend.py` inside the `build` job
  (`VALIDATION_OK`); the same script passed on the identical local build.
- `anim_qa_frames_v2.zip` (4,143,014 bytes): 9 PNG files, checked by listing the zip. Same files as the
  `anim-qa-frames` artifact.
- Workflow artifacts: `final-video-v2`, `blender-project`, `anim-qa-frames`, `frames-chunk-0..17` (1-day retention).

## 7. Final film settings

- Blender 4.2.23 LTS, Cycles CPU, 32 samples (adaptive threshold 0.05, min 8), OpenImageDenoise.
- AgX view transform, Medium High Contrast look, exposure +0.08, motion blur shutter 0.22, depth of field per camera.
- 1280×720, 24 fps, 360 frames (15.0 s), 5 shots (72 frames each).
- Build log: 530 objects (499 meshes), 2 armatures, 17 lights, 5 cameras, 300 FX objects, 89 materials
  (84 survive save/load), 27 images (packed).
- Characters: original MPFB/MakeHuman metas EMBER and VOLT, 52-bone `mixamo` rig, repaired skinning, 75,960
  baked keys per hero.
- Effects: all procedural — fist energy glow, contact lights and sparks at measured contact points, shockwave
  rings, volumetric dust, ballistic debris, embers, scorch cracks, barrel fire, vent steam, neon glitch, arcs,
  dive trail.

## 8. Known limitations (honest)

- **Not motion capture.** The fight is a procedural IK performance authored by hand; it reads as a stylized,
  game-level fight, not as live-action stunt work. Weight and follow-through are keyed, not simulated.
- **Hands** are the MPFB hands with a custom fist curl; fingers are not individually animated, so fists are
  simplified.
- **Faces** do not act: no facial rig, no expressions.
- **f100 (slip and parry)** is the hardest beat to read: both fighters' arms are close to EMBER's face at that
  moment; the studio QA frame shows the slip clearly, the medium film shot is readable but busy.
- **Dust and smoke** billows remain soft low-subdivision volumes. In the final shot they are close to the lens.
- **CI download flakiness.** `scripts/setup_env.sh` retries each download 5 times from the same URL and has no
  mirror fallback. In this run one render job failed that way and was recovered by `Re-run failed jobs`.
- **QA frames in the release.** The `release` job of the workflow downloads the QA frames but does not upload them
  as release files, while its release text listed `anim_qa/`. After the run the 9 PNGs were attached by hand as
  `anim_qa_frames_v2.zip` and the release text was corrected. The workflow was not changed afterwards, because
  any push that changes it would start a second full 50-minute render.

## 9. Run log (V2 workflow)

Run link: https://github.com/tripglobepk-sketch/hollywood-zero-budget-superhero-fight/actions/runs/52329031391

| Time (UTC, 2026-12-28) | Event |
|---|---|
| 15:44:30 | `v2-animation` merged into `main` (fdc79f4); run 6 starts |
| 15:48:01 | `build` success (3.4 min); 9 QA frames rendered in CI |
| 15:44 – 16:36 | 17 render chunks finish (12.9 – 45.5 min each); chunk 6 fails at 1.8 min (Blender download failed 5 times) |
| 16:33:34 | Chunk 17 (frames 341–360) finishes, 45.5 min — slowest job of the run |
| 16:36:12 | Attempt 2, `Re-run failed jobs`: chunk 6 only |
| 16:54:26 | Chunk 6 success (18.2 min) |
| 16:55:27 | `assemble` success: 360 frames encoded, ffprobe check passed |
| 16:55:48 | `release` success: Release `v2.0` published |
| 17:03 | `anim_qa_frames_v2.zip` attached to Release `v2.0` |
| 17:04 | Release text corrected to list the real assets |

Follow-ups for the next run (not done now, see section 8): upload the QA frames in the `release` job, and add a
mirror fallback for the Blender download in `setup_env.sh`.
