"""Fight choreography for EMBER vs VOLT (360 frames @ 24 fps).

Poses are authored as armature-space rotations relative to the rest pose
(degrees, Rz*Ry*Rx). A pose bone's local basis rotation is solved from

    pose_b = D_b * Rest_b ;  basis_b = (Rest_parent^-1 Rest_b)^-1 * pose_parent^-1 * pose_b

so every value is intuitive: X-axis = pitch (forward/back), Y-axis = roll/side,
Z-axis = yaw/twist, in the character's own frame (character faces -Y at rest).
"""
import math

import bpy
from mathutils import Euler, Matrix, Quaternion, Vector

from hz_common import F_CLASH, F_FINAL, F_KICK, F_LAND, F_PUNCH, F_SHOVE, F_UPPER, FPS, FRAME_END, FRAME_START

# ----------------------------------------------------------------------------
# pose helpers
# ----------------------------------------------------------------------------
def merge(*ds):
    out = {}
    for d in ds:
        out.update(d)
    return out


def torso(hips=(0, 0, 0), spine=(0, 0, 0), spine1=(0, 0, 0), spine2=(0, 0, 0), neck=(0, 0, 0), head=(0, 0, 0),
          lsh=(0, 0, 0), rsh=(0, 0, 0)):
    return {"Hips": hips, "Spine": spine, "Spine1": spine1, "Spine2": spine2, "Neck": neck, "Head": head,
            "LeftShoulder": lsh, "RightShoulder": rsh}


def arm(side, down=70, fwd=0, twist=0, bend=0, hand=(0, 0, 0)):
    s = 1 if side == "Left" else -1
    return {side + "Arm": (s * twist, s * down, -s * fwd),
            side + "ForeArm": (0, 0, -s * bend),
            side + "Hand": (s * hand[0], s * hand[1], -s * hand[2])}


def leg(side, fwd=0, out=0, knee=0, twist=0, foot=0, toe=0):
    s = 1 if side == "Left" else -1
    d = {side + "UpLeg": (-fwd, -s * out, s * twist), side + "Leg": (knee, 0, 0), side + "Foot": (foot, 0, 0)}
    if toe:
        d[side + "ToeBase"] = (-toe, 0, 0)
    return d


def fist(side, curl=1.0):
    s = 1 if side == "Left" else -1
    d = {}
    for f in ("Index", "Middle", "Ring", "Pinky"):
        d[side + "Hand" + f + "1"] = (0, s * 72 * curl, 0)
        d[side + "Hand" + f + "2"] = (0, s * 88 * curl, 0)
        d[side + "Hand" + f + "3"] = (0, s * 62 * curl, 0)
    d[side + "HandThumb1"] = (s * 8 * curl, s * 22 * curl, -s * 38 * curl)
    d[side + "HandThumb2"] = (0, s * 28 * curl, 0)
    d[side + "HandThumb3"] = (0, s * 38 * curl, 0)
    return d


def open_hand(side, spread=1.0):
    s = 1 if side == "Left" else -1
    d = {}
    for f in ("Index", "Middle", "Ring", "Pinky"):
        d[side + "Hand" + f + "1"] = (0, s * 10 * spread, 0)
        d[side + "Hand" + f + "2"] = (0, s * 12 * spread, 0)
        d[side + "Hand" + f + "3"] = (0, s * 8 * spread, 0)
    d[side + "HandThumb1"] = (s * 5, s * 8, -s * 12)
    return d


def fp(pose, hands="fist"):
    """Finalise a pose: add default curled fingers for hands not otherwise specified."""
    pose = dict(pose)
    for side in ("Left", "Right"):
        if not any(k.startswith(side + "Hand" + f) for k in pose for f in ("Index", "Middle", "Ring", "Pinky")):
            pose.update(fist(side) if hands == "fist" else open_hand(side))
    return pose


# ----------------------------------------------------------------------------
# named poses
# ----------------------------------------------------------------------------
def p_idle():
    return fp(merge(
        torso(spine=(3, 0, 0), spine1=(2, 0, 0), spine2=(1, 0, 0), neck=(-2, 0, 0), head=(-2, 0, 0)),
        arm("Left", down=64, fwd=22, bend=88, twist=4), arm("Right", down=62, fwd=26, bend=94, twist=4),
        leg("Left", fwd=7, out=6, knee=12, foot=-2), leg("Right", fwd=-7, out=7, knee=14, foot=8, toe=2)))


def p_guard():
    return fp(merge(
        torso(spine=(6, 0, -3), spine1=(5, 0, -2), spine2=(3, 0, -2), neck=(-5, 0, 2), head=(-6, 0, 3)),
        arm("Left", down=52, fwd=44, bend=110, twist=6), arm("Right", down=48, fwd=52, bend=120, twist=6),
        leg("Left", fwd=17, out=7, knee=22, foot=-6), leg("Right", fwd=-13, out=9, knee=26, foot=16, toe=4)))


def p_chamber_right():
    return fp(merge(
        torso(spine=(2, 0, -20), spine1=(2, 0, -15), spine2=(0, 0, -10), neck=(0, 0, 10), head=(-2, 0, 16)),
        arm("Left", down=40, fwd=58, bend=96, twist=4), arm("Right", down=32, fwd=-40, bend=96, twist=-12),
        leg("Left", fwd=23, out=8, knee=28, foot=-8), leg("Right", fwd=-21, out=10, knee=32, foot=20, toe=6)))


def p_punch_right():
    return fp(merge(
        torso(spine=(8, 0, 14), spine1=(6, 0, 12), spine2=(4, 0, 10), neck=(-3, 0, -10), head=(-4, 0, -14)),
        arm("Left", down=50, fwd=22, bend=122, twist=4), arm("Right", down=5, fwd=88, bend=6, twist=22),
        leg("Left", fwd=31, out=7, knee=34, foot=-10), leg("Right", fwd=-31, out=11, knee=10, foot=32, toe=8)))


def p_block_catch():
    return fp(merge(
        torso(spine=(-5, 0, -8), spine1=(-3, 0, -7), spine2=(-1, 0, -5), neck=(2, 0, 6), head=(3, 0, 6)),
        arm("Left", down=26, fwd=62, bend=130, twist=12), arm("Right", down=44, fwd=40, bend=122, twist=6),
        leg("Left", fwd=9, out=8, knee=30, foot=-6), leg("Right", fwd=-23, out=9, knee=38, foot=14, toe=5)))


def p_shove():
    return fp(merge(
        torso(spine=(14, 0, 0), spine1=(10, 0, 0), spine2=(6, 0, 0), neck=(-6, 0, 0), head=(-8, 0, 0)),
        arm("Left", down=8, fwd=76, bend=18, twist=10, hand=(0, -20, 0)),
        arm("Right", down=8, fwd=76, bend=18, twist=10, hand=(0, -20, 0)),
        leg("Left", fwd=35, out=8, knee=32, foot=-10), leg("Right", fwd=-35, out=10, knee=8, foot=36, toe=8)),
        hands="open")


def p_stagger_back():
    return fp(merge(
        torso(spine=(-15, 0, 4), spine1=(-11, 0, 3), spine2=(-6, 0, 2), neck=(8, 0, -3), head=(13, 0, -4)),
        arm("Left", down=38, fwd=18, bend=62, twist=0), arm("Right", down=30, fwd=-12, bend=52, twist=0),
        leg("Left", fwd=27, out=9, knee=42, foot=-12), leg("Right", fwd=-15, out=11, knee=28, foot=18)))


def p_chamber_kick():
    return fp(merge(
        torso(hips=(0, 0, -12), spine=(2, -6, -16), spine1=(0, -5, -12), spine2=(0, -4, -8), neck=(0, 0, 8), head=(-2, 0, 14)),
        arm("Left", down=42, fwd=50, bend=100, twist=6), arm("Right", down=34, fwd=-28, bend=72, twist=0),
        leg("Left", fwd=2, out=4, knee=12, foot=0, twist=8), leg("Right", fwd=58, out=28, knee=98, foot=22)))


def p_roundhouse():
    return fp(merge(
        torso(hips=(0, 0, 16), spine=(-8, -14, 22), spine1=(-6, -10, 16), spine2=(-4, -8, 10), neck=(4, 4, -14), head=(6, 6, -24)),
        arm("Left", down=18, fwd=-32, bend=42, twist=0), arm("Right", down=54, fwd=26, bend=84, twist=0),
        leg("Left", fwd=-4, out=4, knee=8, foot=0, twist=-24), leg("Right", fwd=86, out=46, knee=10, foot=28)))


def p_duck():
    return fp(merge(
        torso(spine=(32, 0, 0), spine1=(24, 0, 0), spine2=(13, 0, 0), neck=(-12, 0, 0), head=(-18, 0, 0)),
        arm("Left", down=46, fwd=56, bend=112, twist=6), arm("Right", down=42, fwd=42, bend=102, twist=6),
        leg("Left", fwd=54, out=11, knee=88, foot=-16), leg("Right", fwd=-22, out=13, knee=72, foot=26, toe=10)))


def p_spin_finish():
    return fp(merge(
        torso(hips=(0, 0, 8), spine=(10, 0, -18), spine1=(8, 0, -14), spine2=(5, 0, -9), neck=(-2, 0, 10), head=(-3, 0, 18)),
        arm("Left", down=28, fwd=32, bend=122, twist=4), arm("Right", down=44, fwd=36, bend=126, twist=4),
        leg("Left", fwd=27, out=8, knee=38, foot=-8), leg("Right", fwd=-25, out=10, knee=36, foot=20, toe=6)))


def p_uppercut():
    return fp(merge(
        torso(hips=(0, 0, 10), spine=(11, 4, 20), spine1=(9, 3, 16), spine2=(6, 2, 10), neck=(-4, 0, -10), head=(-8, 0, -18)),
        arm("Left", down=-28, fwd=70, bend=80, twist=14), arm("Right", down=48, fwd=46, bend=122, twist=4),
        leg("Left", fwd=40, out=8, knee=34, foot=-12), leg("Right", fwd=-34, out=11, knee=8, foot=36, toe=8)))


def p_hit_launched():
    return fp(merge(
        torso(spine=(-22, 0, -4), spine1=(-18, 0, -3), spine2=(-11, 0, -2), neck=(10, 0, 2), head=(18, 0, 3)),
        arm("Left", down=-8, fwd=34, bend=40, twist=0), arm("Right", down=-14, fwd=26, bend=34, twist=0),
        leg("Left", fwd=42, out=11, knee=52, foot=20), leg("Right", fwd=20, out=13, knee=72, foot=24)))


def p_crouch_land():
    return fp(merge(
        torso(spine=(24, 0, 0), spine1=(17, 0, 0), spine2=(10, 0, 0), neck=(-10, 0, 0), head=(-18, 0, 0)),
        arm("Left", down=56, fwd=46, bend=46, twist=0), arm("Right", down=62, fwd=30, bend=40, twist=0),
        leg("Left", fwd=64, out=13, knee=102, foot=-10), leg("Right", fwd=-10, out=15, knee=100, foot=36, toe=10)))


def p_charge_right():  # Ember winds up her right fist (mirror used for Volt's left)
    return fp(merge(
        torso(spine=(14, 0, -22), spine1=(10, 0, -17), spine2=(6, 0, -11), neck=(-2, 0, 12), head=(-6, 0, 24)),
        arm("Left", down=38, fwd=64, bend=82, twist=6), arm("Right", down=20, fwd=-44, bend=96, twist=-16),
        leg("Left", fwd=31, out=10, knee=36, foot=-10), leg("Right", fwd=-29, out=12, knee=28, foot=32, toe=8)))


def p_clash_right():
    return fp(merge(
        torso(spine=(12, 0, 18), spine1=(8, 0, 14), spine2=(6, 0, 10), neck=(-4, 0, -12), head=(-6, 0, -16)),
        arm("Left", down=48, fwd=18, bend=122, twist=4), arm("Right", down=0, fwd=90, bend=4, twist=26),
        leg("Left", fwd=37, out=8, knee=30, foot=-8), leg("Right", fwd=-37, out=11, knee=6, foot=38, toe=8)))


def p_clash_left():  # Volt drives his left fist forward
    return fp(merge(
        torso(spine=(12, 0, -18), spine1=(8, 0, -14), spine2=(6, 0, -10), neck=(-4, 0, 12), head=(-6, 0, 16)),
        arm("Right", down=48, fwd=18, bend=122, twist=4), arm("Left", down=0, fwd=90, bend=4, twist=26),
        leg("Right", fwd=37, out=8, knee=30, foot=-8), leg("Left", fwd=-37, out=11, knee=6, foot=38, toe=8)))


def p_blown_back():
    return fp(merge(
        torso(spine=(-16, 0, 0), spine1=(-12, 0, 0), spine2=(-7, 0, 0), neck=(8, 0, 0), head=(12, 0, 0)),
        arm("Left", down=22, fwd=-26, bend=36, twist=0), arm("Right", down=22, fwd=-26, bend=36, twist=0),
        leg("Left", fwd=36, out=11, knee=42, foot=-10), leg("Right", fwd=-19, out=13, knee=32, foot=24)))


def p_brace_slide():
    return fp(merge(
        torso(spine=(19, 0, 0), spine1=(14, 0, 0), spine2=(8, 0, 0), neck=(-9, 0, 0), head=(-14, 0, 0)),
        arm("Left", down=44, fwd=-16, bend=32, twist=0), arm("Right", down=44, fwd=-16, bend=32, twist=0),
        leg("Left", fwd=42, out=15, knee=74, foot=-14), leg("Right", fwd=-24, out=17, knee=66, foot=24, toe=6)))


def p_hero_rise():
    return fp(merge(
        torso(spine=(-2, 0, -4), spine1=(-1, 0, -3), spine2=(0, 0, -2), neck=(2, 0, 3), head=(0, 0, 4)),
        arm("Left", down=68, fwd=8, bend=24, twist=6), arm("Right", down=66, fwd=10, bend=26, twist=6),
        leg("Left", fwd=5, out=7, knee=8, foot=-2), leg("Right", fwd=-8, out=8, knee=9, foot=7, toe=2)))


def p_leap_cock():
    return fp(merge(
        torso(spine=(-6, 0, -14), spine1=(-5, 0, -10), spine2=(-4, 0, -6), neck=(6, 0, 6), head=(10, 0, 10)),
        arm("Left", down=16, fwd=70, bend=44, twist=0), arm("Right", down=-72, fwd=16, bend=96, twist=-6),
        leg("Left", fwd=50, out=9, knee=84, foot=10), leg("Right", fwd=10, out=11, knee=98, foot=20)))


def p_dive_punch():
    return fp(merge(
        torso(spine=(16, 0, 14), spine1=(12, 0, 10), spine2=(8, 0, 6), neck=(-6, 0, -6), head=(-10, 0, -12)),
        arm("Left", down=34, fwd=20, bend=76, twist=0), arm("Right", down=18, fwd=80, bend=8, twist=22),
        leg("Left", fwd=62, out=10, knee=72, foot=10), leg("Right", fwd=-20, out=11, knee=52, foot=26)))


def p_hero_land():
    return fp(merge(
        torso(spine=(31, 0, -6), spine1=(23, 0, -4), spine2=(14, 0, -2), neck=(-16, 0, 2), head=(-22, 0, 4)),
        arm("Left", down=42, fwd=-56, bend=34, twist=0), arm("Right", down=28, fwd=52, bend=14, twist=10),
        leg("Left", fwd=73, out=15, knee=106, foot=-10), leg("Right", fwd=-12, out=15, knee=98, foot=38, toe=10)))


def p_volt_guard_up():
    return fp(merge(
        torso(spine=(10, 0, 0), spine1=(8, 0, 0), spine2=(4, 0, 0), neck=(-6, 0, 0), head=(-6, 0, 0)),
        arm("Left", down=-28, fwd=62, bend=104, twist=10), arm("Right", down=-28, fwd=62, bend=104, twist=10),
        leg("Left", fwd=25, out=10, knee=42, foot=-8), leg("Right", fwd=-25, out=12, knee=38, foot=24, toe=6)))


def p_volt_crush():
    return fp(merge(
        torso(spine=(34, 0, 0), spine1=(26, 0, 0), spine2=(16, 0, 0), neck=(-10, 0, 0), head=(-22, 0, 0)),
        arm("Left", down=-4, fwd=56, bend=96, twist=8), arm("Right", down=-4, fwd=56, bend=96, twist=8),
        leg("Left", fwd=32, out=11, knee=120, foot=10), leg("Right", fwd=-6, out=13, knee=122, foot=40, toe=10)))


def p_volt_down():
    return fp(merge(
        torso(spine=(-4, 0, 6), spine1=(-2, 0, 4), spine2=(0, 0, 2), neck=(4, 0, 8), head=(8, 0, 14)),
        arm("Left", down=16, fwd=-22, bend=26, twist=0), arm("Right", down=10, fwd=-28, bend=20, twist=0),
        leg("Left", fwd=22, out=15, knee=36, foot=10), leg("Right", fwd=4, out=13, knee=22, foot=14)),
        hands="open")


# ----------------------------------------------------------------------------
# keyframe tables: (scene_frame, pose_function, x, z, rz_extra_deg, rx_deg)
# ----------------------------------------------------------------------------
EMBER_KEYS = [
    (1, p_idle, -2.60, -0.03, 0, 0),
    (16, p_idle, -2.60, -0.03, 0, 0),
    (30, p_guard, -2.55, -0.055, 0, 0),
    (44, p_guard, -2.45, -0.055, 0, 0),
    (60, p_guard, -2.30, -0.06, 0, 0),
    (72, p_guard, -2.20, -0.06, 0, 0),
    (86, p_guard, -1.32, -0.06, 0, 0),
    (96, p_guard, -1.28, -0.06, 0, 0),
    (103, p_block_catch, -1.25, -0.115, 0, 0),
    (107, p_block_catch, -1.36, -0.125, 0, 0),
    (111, p_block_catch, -1.52, -0.12, 0, 0),
    (115, p_shove, -1.28, -0.10, 0, 0),
    (119, p_shove, -1.08, -0.10, 0, 0),
    (126, p_guard, -0.98, -0.06, 0, 0),
    (136, p_guard, -0.95, -0.06, 0, 0),
    (145, p_guard, -0.90, -0.06, 0, 0),
    (153, p_guard, -0.45, -0.07, 14, 0),
    (158, p_chamber_kick, -0.10, -0.02, -22, 0),
    (163, p_roundhouse, 0.12, 0.01, 14, 0),
    (168, p_roundhouse, 0.26, 0.01, 58, 0),
    (174, p_spin_finish, 0.34, -0.12, 74, 0),
    (180, p_spin_finish, 0.52, -0.13, 24, 0),
    (186, p_uppercut, 0.76, -0.16, 0, 0),
    (190, p_uppercut, 0.88, -0.16, 0, 0),
    (198, p_guard, 0.82, -0.06, 0, 0),
    (208, p_guard, 0.76, -0.06, 0, 0),
    (217, p_guard, 0.76, -0.06, 0, 0),
    (228, p_charge_right, 0.20, -0.12, 0, 0),
    (235, p_charge_right, -0.12, -0.05, 0, 0),
    (239, p_clash_right, -0.30, -0.03, 0, 0),
    (241, p_clash_right, -0.32, -0.02, 0, 0),
    (244, p_blown_back, -0.80, 0.14, 0, 0),
    (250, p_blown_back, -1.70, 0.06, 0, 0),
    (254, p_brace_slide, -2.15, -0.30, 0, 0),
    (260, p_brace_slide, -2.55, -0.33, 0, 0),
    (267, p_brace_slide, -2.60, -0.29, 0, 0),
    (279, p_guard, -2.60, -0.06, 0, 0),
    (289, p_charge_right, -2.52, -0.12, 0, 0),
    (296, p_charge_right, -1.35, -0.14, 0, 0),
    (301, p_charge_right, -0.25, -0.10, 0, 0),
    (306, p_leap_cock, 0.55, 0.78, 0, 0),
    (311, p_leap_cock, 1.22, 1.55, 0, 0),
    (315, p_leap_cock, 1.68, 1.92, 0, 0),
    (318, p_dive_punch, 2.00, 1.66, 0, 0),
    (321, p_dive_punch, 2.32, 0.88, 0, 0),
    (323, p_dive_punch, 2.50, 0.24, 0, 0),
    (327, p_hero_land, 2.45, -0.44, 0, 0),
    (332, p_hero_land, 2.45, -0.46, 0, 0),
    (346, p_hero_rise, 2.45, -0.02, 0, 0),
    (360, p_hero_rise, 2.45, -0.01, 0, 0),
]

VOLT_KEYS = [
    (1, p_idle, 2.60, -0.03, 0, 0),
    (16, p_idle, 2.60, -0.03, 0, 0),
    (30, p_guard, 2.55, -0.055, 0, 0),
    (44, p_guard, 2.45, -0.055, 0, 0),
    (60, p_guard, 2.30, -0.06, 0, 0),
    (72, p_guard, 2.20, -0.06, 0, 0),
    (80, p_chamber_right, 2.02, -0.08, 0, 0),
    (86, p_chamber_right, 1.86, -0.09, 0, 0),
    (92, p_chamber_right, 1.42, -0.09, 0, 0),
    (98, p_punch_right, 0.72, -0.10, 0, 0),
    (103, p_punch_right, 0.18, -0.10, 0, 0),
    (107, p_punch_right, -0.06, -0.10, 0, 0),
    (110, p_punch_right, -0.02, -0.10, 0, 0),
    (114, p_punch_right, 0.02, -0.10, 0, 0),
    (118, p_stagger_back, 0.80, -0.05, 0, 0),
    (124, p_stagger_back, 1.70, -0.05, 0, 0),
    (132, p_guard, 1.50, -0.06, 0, 0),
    (142, p_guard, 1.42, -0.06, 0, 0),
    (152, p_guard, 1.36, -0.06, 0, 0),
    (160, p_guard, 1.31, -0.09, 0, 0),
    (164, p_duck, 1.28, -0.36, 0, 0),
    (170, p_duck, 1.25, -0.38, 0, 0),
    (176, p_guard, 1.30, -0.10, 0, 0),
    (183, p_guard, 1.35, -0.07, 0, 0),
    (188, p_guard, 1.35, -0.06, 0, 0),
    (191, p_hit_launched, 1.72, 0.24, 0, 0),
    (197, p_hit_launched, 2.45, 0.56, 0, 0),
    (204, p_crouch_land, 2.96, -0.42, 0, 0),
    (209, p_crouch_land, 3.16, -0.42, 0, 0),
    (215, p_crouch_land, 3.20, -0.38, 0, 0),
    (227, p_guard, 3.12, -0.07, 0, 0),
    (236, p_clash_left, 2.15, -0.12, 0, 0),
    (239, p_clash_left, 1.20, -0.06, 0, 0),
    (241, p_clash_left, 0.86, -0.03, 0, 0),
    (244, p_blown_back, 1.40, 0.14, 0, 0),
    (250, p_blown_back, 2.25, 0.06, 0, 0),
    (254, p_brace_slide, 2.70, -0.30, 0, 0),
    (260, p_brace_slide, 3.10, -0.33, 0, 0),
    (267, p_brace_slide, 3.16, -0.29, 0, 0),
    (279, p_guard, 3.15, -0.07, 0, 0),
    (289, p_guard, 3.15, -0.07, 0, 0),
    (299, p_volt_guard_up, 3.12, -0.13, 0, 0),
    (312, p_volt_guard_up, 3.10, -0.16, 0, 0),
    (322, p_volt_guard_up, 3.10, -0.16, 0, 0),
    (324, p_volt_crush, 3.18, -0.50, 0, 0),
    (327, p_volt_crush, 3.24, -0.55, 0, 0),
    (330, p_volt_crush, 3.26, -0.55, 0, 0),
    (337, p_volt_down, 3.62, 0.16, 4, -82),
    (360, p_volt_down, 3.64, 0.16, 4, -82),
]

BASE_RZ = {"EMBER": 90.0, "VOLT": -90.0}


# ----------------------------------------------------------------------------
# pose application
# ----------------------------------------------------------------------------
def pose_bone_order(rig):
    order = []

    def rec(b):
        order.append(b)
        for c in b.children:
            rec(c)

    for b in rig.data.bones:
        if b.parent is None:
            rec(b)
    return order


def apply_pose(rig, pose, only_existing=True):
    """Set pose-bone rotation_quaternion for every bone from an armature-space pose dict."""
    deltas = {}
    rest = {}
    for b in pose_bone_order(rig):
        R0 = b.matrix_local.to_3x3()
        rest[b.name] = R0
        short = b.name.replace("mixamorig:", "")
        e = pose.get(short, (0.0, 0.0, 0.0))
        D = Euler((math.radians(e[0]), math.radians(e[1]), math.radians(e[2])), "XYZ").to_matrix()
        if b.parent is not None:
            Rp = rest[b.parent.name]
            Dp = deltas[b.parent.name]
            pose_p = Dp @ Rp
            basis = (Rp.inverted() @ R0).inverted() @ pose_p.inverted() @ (D @ R0)
        else:
            basis = R0.inverted() @ D @ R0
        deltas[b.name] = D
        pb = rig.pose.bones[b.name]
        pb.rotation_mode = "QUATERNION"
        pb.rotation_quaternion = basis.to_quaternion()


def animate_rig(rig, keys, base_rz, name="Action"):
    rig.rotation_mode = "XYZ"
    for (frame, fn, x, z, rz_extra, rx) in keys:
        pose = fn()
        apply_pose(rig, pose)
        rig.location = (x, 0.0, z)
        rig.rotation_euler = (math.radians(rx), 0.0, math.radians(base_rz + rz_extra))
        rig.keyframe_insert("location", frame=frame)
        rig.keyframe_insert("rotation_euler", frame=frame)
        for pb in rig.pose.bones:
            pb.keyframe_insert("rotation_quaternion", frame=frame)
    if rig.animation_data and rig.animation_data.action:
        rig.animation_data.action.name = name
    return rig


def quaternion_continuity(rig):
    """Make sure consecutive quaternion keys take the short path (avoid flips)."""
    ad = rig.animation_data
    if not ad or not ad.action:
        return
    groups = {}
    for fc in ad.action.fcurves:
        if fc.data_path.endswith("rotation_quaternion"):
            groups.setdefault(fc.data_path, {})[fc.array_index] = fc
    for path, fcs in groups.items():
        if len(fcs) < 4:
            continue
        prev = None
        n = len(fcs[0].keyframe_points)
        for i in range(n):
            q = Quaternion((fcs[0].keyframe_points[i].co[1], fcs[1].keyframe_points[i].co[1],
                            fcs[2].keyframe_points[i].co[1], fcs[3].keyframe_points[i].co[1]))
            if prev is not None and q.dot(prev) < 0:
                for k in range(1, 4):
                    fcs[k].keyframe_points[i].co[1] *= -1.0
                q = -q
            prev = q
        for fc in fcs.values():
            fc.update()
