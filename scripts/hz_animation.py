"""V2 fight animation engine for EMBER vs VOLT (360 frames @ 24 fps).

Why this file was rewritten
---------------------------
V1 stored a sparse list of hand-authored FK poses (degrees per bone) and
translated the armature object along X.  That produced: arms that never reached
the opponent (measured contact gaps 0.64 - 2.07 m), feet that sank 15 cm into or
floated 28 cm above the floor, and quaternion component curves interpolated
between sparse keys.

V2 authors the fight as *world-space targets* and solves the skeleton with
two-bone IK every frame:

  * root        : hips position (x, y, z) + facing yaw + pelvis tilt
  * spine chain : FK (pitch / roll / twist per joint)
  * arms        : wrist target + elbow pole + wrist rotation + finger curl  -> IK
  * legs        : ankle target + foot yaw/pitch/roll + toe + knee pole      -> IK

Feet stay at their world position while planted and travel on a lifted arc when
they step, so there is no foot sliding.  Contact is authored explicitly: at an
impact frame the striking knuckle (or the ball of the foot) is placed on the
opponent's jaw / guard / chest point, which is read from the opponent's own
solved pose.  Attack keys use eased, accelerating timing and a 1-3 frame
"hit stop" at contact, then the reaction keys follow.

Coordinate conventions (rest pose, armature space, character faces -Y):
  +X = character's left, +Y = behind, -Y = forward, +Z = up.
  yaw = +90 makes the character face +X (EMBER), -90 faces -X (VOLT).
"""
import math

import bpy
from mathutils import Matrix, Quaternion, Vector

from hz_common import FPS, FRAME_END, FRAME_START

# ----------------------------------------------------------------------------
# small math helpers
# ----------------------------------------------------------------------------
D2R = math.pi / 180.0


def Rx(a):
    return Matrix.Rotation(a * D2R, 3, "X")


def Ry(a):
    return Matrix.Rotation(a * D2R, 3, "Y")


def Rz(a):
    return Matrix.Rotation(a * D2R, 3, "Z")


def E3(pitch=0.0, roll=0.0, twist=0.0):
    """pitch about X (forward bend), roll about Y (side bend), twist about Z."""
    return Rz(twist) @ Ry(roll) @ Rx(pitch)


def ease(t, mode):
    t = 0.0 if t < 0.0 else (1.0 if t > 1.0 else t)
    if mode == "l":
        return t
    if mode == "i":          # accelerate (slow start, fast arrival)
        return t * t
    if mode == "o":          # decelerate (fast start, soft arrival)
        return 1.0 - (1.0 - t) * (1.0 - t)
    if mode == "h":          # hard hold: no movement until the end of the interval
        return 0.0 if t < 1.0 else 1.0
    return t * t * (3.0 - 2.0 * t)   # smooth


def two_bone(S, T, L1, L2, pole):
    """Analytic two-bone IK. Returns (elbow_joint, reachable_target, clamped)."""
    v = T - S
    d = v.length
    lo = abs(L1 - L2) + 0.015
    hi = (L1 + L2) * 0.998
    clamped = False
    if d > hi:
        v = v * (hi / d)
        d = hi
        clamped = True
    elif d < lo:
        v = (v / d * lo) if d > 1e-6 else Vector((0, 0, -lo))
        d = lo
        clamped = True
    n = v / d
    a = (L1 * L1 - L2 * L2 + d * d) / (2.0 * d)
    hh = L1 * L1 - a * a
    h = math.sqrt(hh) if hh > 0.0 else 0.0
    p = Vector(pole) - n * Vector(pole).dot(n)
    if p.length < 1e-6:
        p = Vector((0, 0, 1)) - n * n.z
        if p.length < 1e-6:
            p = Vector((0, 1, 0))
    p.normalize()
    return S + n * a + p * h, S + v, clamped


# ----------------------------------------------------------------------------
# skeleton wrapper
# ----------------------------------------------------------------------------
FINGERS = ("Index", "Middle", "Ring", "Pinky")
CURL = {"Index": (78.0, 92.0, 58.0), "Middle": (82.0, 94.0, 60.0), "Ring": (84.0, 94.0, 60.0),
        "Pinky": (86.0, 92.0, 58.0)}
THUMB = ("Thumb", (22.0, 30.0, 48.0))


class Skel:
    """Rest-pose facts of one hero rig + the per-frame IK solver."""

    def __init__(self, rig):
        self.rig = rig
        bones = rig.data.bones
        self.N = lambda s: "mixamorig:" + s
        self.parent = {b.name: (b.parent.name if b.parent else None) for b in bones}
        self.head = {b.name: b.head_local.copy() for b in bones}
        self.tail = {b.name: b.tail_local.copy() for b in bones}
        self.rot = {b.name: b.matrix_local.to_3x3() for b in bones}
        self.rdir = {b.name: (b.tail_local - b.head_local).normalized() for b in bones}
        self.length = {b.name: b.length for b in bones}
        self.order = []

        def rec(b):
            self.order.append(b.name)
            for c in b.children:
                rec(c)

        for b in bones:
            if b.parent is None:
                rec(b)
        self.L_arm = self.length[self.N("LeftArm")]
        self.L_fore = self.length[self.N("LeftForeArm")]
        self.L_upleg = self.length[self.N("LeftUpLeg")]
        self.L_leg = self.length[self.N("LeftLeg")]
        self.hips_z = self.head[self.N("Hips")].z
        self.ankle_z = self.head[self.N("LeftFoot")].z
        self.toe_z = self.head[self.N("LeftToeBase")].z
        self._hinges()

    # -- finger hinge axes (rest pose): rotation axis that curls a finger toward the palm
    def _hinges(self):
        self.hinge = {}
        self.knuckle_off = {}
        for side, sx in (("Left", 1.0), ("Right", -1.0)):
            h = self.head
            palm = sum((h[self.N(side + "Hand" + f + "1")] for f in FINGERS), Vector((0, 0, 0))) / 4.0
            fing = (h[self.N(side + "HandMiddle1")] - h[self.N(side + "Hand")]).normalized()
            across = h[self.N(side + "HandPinky1")] - h[self.N(side + "HandIndex1")]
            n = across.cross(fing)
            if n.length < 1e-9:
                n = Vector((sx, 0, 0))
            n.normalize()
            if (h[self.N(side + "HandThumb1")] - palm).dot(n) < 0.0:
                n = -n
            ax = fing.cross(n)
            ax.normalize()
            self.hinge[side] = ax
            self.knuckle_off[side] = h[self.N(side + "HandMiddle1")] - h[self.N(side + "Hand")]
            # thumb hinge: roughly across the palm, perpendicular to the thumb bone
            tb = (self.tail[self.N(side + "HandThumb1")] - h[self.N(side + "HandThumb1")]).normalized()
            tax = tb.cross(n)
            if tax.length < 1e-9:
                tax = ax
            tax.normalize()
            self.hinge[side + "_thumb"] = tax

    # -- anatomical points (rest coordinates, relative to the bone head)
    def rest_point(self, name, kind):
        h = self.head
        if kind == "head":
            return h[self.N("Head")] + Vector((0, -0.085, 0.115))
        if kind == "chin":
            return h[self.N("Head")] + Vector((0, -0.075, 0.058))
        if kind == "cheekL":
            return h[self.N("Head")] + Vector((0.055, -0.070, 0.090))
        if kind == "cheekR":
            return h[self.N("Head")] + Vector((-0.055, -0.070, 0.090))
        if kind == "chest":
            return h[self.N("Spine2")] + Vector((0, -0.095, 0.070))
        if kind == "gut":
            return h[self.N("Spine1")] + Vector((0, -0.090, 0.060))
        raise KeyError(kind)

    def point(self, D, P, kind):
        """World position of an anatomical point for a solved pose."""
        bone = {"head": "Head", "chin": "Head", "cheekL": "Head", "cheekR": "Head",
                "chest": "Spine2", "gut": "Spine1"}[kind]
        b = self.N(bone)
        return P[b] + D[b] @ (self.rest_point(bone, kind) - self.head[b])

    def solve(self, spec):
        """Solve one frame. Returns (D, P): armature-space delta rotation and posed bone heads."""
        N = self.N
        ch = self.head
        D = {}
        P = {}
        yaw = spec["yaw"]
        Ryaw = Rz(yaw)
        hips = N("Hips")
        D[hips] = Ryaw @ E3(spec["pel_p"], spec["pel_r"], spec["pel_t"])
        P[hips] = ch[hips] + Vector((spec["rx"], spec["ry"], spec["rz"] - ch[hips].z))
        # spine chain
        chain = [("Spine", "s1"), ("Spine1", "s2"), ("Spine2", "s3"), ("Neck", "nk"), ("Head", "hd")]
        for bone, key in chain:
            b = N(bone)
            par = self.parent[b]
            D[b] = D[par] @ E3(spec[key + "_p"], spec[key + "_r"], spec[key + "_t"])
            P[b] = P[par] + D[par] @ (ch[b] - ch[par])
        # shoulders (clavicles)
        for side, key in (("Left", "shL"), ("Right", "shR")):
            b = N(side + "Shoulder")
            par = self.parent[b]
            D[b] = D[par] @ E3(spec[key + "_p"], spec[key + "_r"], spec[key + "_t"])
            P[b] = P[par] + D[par] @ (ch[b] - ch[par])
        # legs
        for side, key in (("Left", "L"), ("Right", "R")):
            up, lg, ft, toe = N(side + "UpLeg"), N(side + "Leg"), N(side + "Foot"), N(side + "ToeBase")
            H = P[hips] + D[hips] @ (ch[up] - ch[hips])
            P[up] = H
            tgt = Vector((spec[key + "fx"], spec[key + "fy"], spec[key + "fz"]))
            pole = Vector((spec[key + "k_x"], spec[key + "k_y"], spec[key + "k_z"]))
            K, A, clamped = two_bone(H, tgt, self.L_upleg, self.L_leg, pole)
            D[up] = (D[hips] @ self.rdir[up]).rotation_difference((K - H).normalized()).to_matrix() @ D[hips]
            P[lg] = K
            D[lg] = (D[up] @ self.rdir[lg]).rotation_difference((A - K).normalized()).to_matrix() @ D[up]
            D[ft] = Rz(spec[key + "fyaw"]) @ Rx(spec[key + "fp"]) @ Ry(spec[key + "fr"])
            P[ft] = A
            P[toe] = A + D[ft] @ (ch[toe] - ch[ft])
            D[toe] = D[ft] @ Rx(-(spec[key + "ftoe"] + max(0.0, spec[key + "fp"])))
            spec["_clamp_" + key + "_leg"] = clamped
        # arms
        for side, key in (("Left", "L"), ("Right", "R")):
            sh, arm, farm, hand = N(side + "Shoulder"), N(side + "Arm"), N(side + "ForeArm"), N(side + "Hand")
            S = P[sh] + D[sh] @ (ch[arm] - ch[sh])
            P[arm] = S
            tgt = Vector((spec[key + "hx"], spec[key + "hy"], spec[key + "hz"]))
            pole = Vector((spec[key + "p_x"], spec[key + "p_y"], spec[key + "p_z"]))
            E, W, clamped = two_bone(S, tgt, self.L_arm, self.L_fore, pole)
            D[arm] = (D[sh] @ self.rdir[arm]).rotation_difference((E - S).normalized()).to_matrix() @ D[sh]
            P[farm] = E
            D[farm] = (D[arm] @ self.rdir[farm]).rotation_difference((W - E).normalized()).to_matrix() @ D[arm]
            D[hand] = D[farm] @ E3(spec[key + "wp"], spec[key + "wr"], spec[key + "wt"])
            P[hand] = W
            spec["_clamp_" + key + "_arm"] = clamped
            # fingers
            curl = spec[key + "fc"]
            ax = self.hinge[side]
            for f in FINGERS:
                par = hand
                for i in range(1, 4):
                    b = N(side + "Hand" + f + str(i))
                    D[b] = D[par] @ Matrix.Rotation(CURL[f][i - 1] * curl * D2R, 3, ax)
                    P[b] = P[par] + D[par] @ (ch[b] - ch[par])
                    par = b
            par = hand
            tax = self.hinge[side + "_thumb"]
            for i in range(1, 4):
                b = N(side + "HandThumb" + str(i))
                D[b] = D[par] @ Matrix.Rotation(THUMB[1][i - 1] * curl * D2R, 3, tax)
                P[b] = P[par] + D[par] @ (ch[b] - ch[par])
                par = b
        return D, P

    def knuckle(self, D, P, side):
        """World position of the striking knuckle of a solved hand."""
        hand = self.N(side + "Hand")
        return P[hand] + D[hand] @ self.knuckle_off[side]

    def ball_of_foot(self, D, P, side):
        toe = self.N(side + "ToeBase")
        return P[toe].copy()


# ----------------------------------------------------------------------------
# timeline: keys hold the previous state, overrides are given per key
# ----------------------------------------------------------------------------
BASE_YAW = {"E": 90.0, "V": -90.0}
# character frame: forward unit vector and left unit vector in world space
FRAME = {"E": (Vector((1, 0, 0)), Vector((0, 1, 0))), "V": (Vector((-1, 0, 0)), Vector((0, -1, 0)))}
HERO_RIG = {"E": "EMBER", "V": "VOLT"}

# channel defaults (guard stance, relative to a root at (0, 0), hips dropped 0.07)
COMMON_DEFAULTS = dict(
    ry=0.0, rz=0.0, pel_p=6.0, pel_r=0.0, pel_t=0.0,
    s1_p=4.0, s1_r=0.0, s1_t=0.0, s2_p=4.0, s2_r=0.0, s2_t=0.0, s3_p=3.0, s3_r=0.0, s3_t=0.0,
    nk_p=-5.0, nk_r=0.0, nk_t=0.0, hd_p=-6.0, hd_r=0.0, hd_t=0.0,
    shL_p=0.0, shL_r=0.0, shL_t=0.0, shR_p=0.0, shR_r=0.0, shR_t=0.0,
    Lfc=1.0, Rfc=1.0, Lwp=0.0, Lwr=0.0, Lwt=0.0, Rwp=0.0, Rwr=0.0, Rwt=0.0,
    Lfp=0.0, Lfr=0.0, Rfp=0.0, Rfr=0.0, Rftoe=0.0, Lftoe=0.0,
)
# lateral foot yaw offsets (deg) from the body yaw: lead foot, rear foot
STANCE_YAW = {"lead": -14.0, "rear": 34.0}


class Timeline:
    def __init__(self, hero, skel):
        self.hero = hero
        self.skel = skel
        self.keys = []
        self.state = None

    # -- authoring -----------------------------------------------------------
    def _resolve(self, st, kw):
        hero = self.hero
        fwd, left = FRAME[hero]

        def rel(v):
            # root position is read at call time, so "rx" may be given in the same key
            return Vector((st["rx"], st["ry"], 0.0)) + fwd * v[0] + left * v[1] + Vector((0, 0, v[2]))

        def pol(v):
            w = fwd * v[0] + left * v[1] + Vector((0, 0, v[2]))
            return w.normalized() if w.length > 1e-6 else Vector((0, 0, -1))

        for k, v in kw.items():
            if k in ("f", "pre", "lift", "e", "toe_auto", "tag"):
                continue
            if k in ("hL", "hR"):
                p = rel(v)
                st[k[1] + "hx"], st[k[1] + "hy"], st[k[1] + "hz"] = p.x, p.y, p.z
            elif k in ("hLw", "hRw"):
                st[k[0] + "hx"], st[k[0] + "hy"], st[k[0] + "hz"] = v[0], v[1], v[2]
            elif k in ("pL", "pR"):
                p = pol(v)
                st[k[0] + "p_x"], st[k[0] + "p_y"], st[k[0] + "p_z"] = p.x, p.y, p.z
            elif k in ("kL", "kR"):
                p = pol(v)
                st[k[0] + "k_x"], st[k[0] + "k_y"], st[k[0] + "k_z"] = p.x, p.y, p.z
            elif k in ("fL", "fR"):
                # absolute world foot plant (x, y, foot_yaw_deg)
                sd = k[1]
                st[sd + "fx"], st[sd + "fy"] = v[0], v[1]
                st[sd + "fz"] = self.skel.ankle_z
                st[sd + "fp"] = 0.0
                if len(v) > 2:
                    st[sd + "fyaw"] = v[2]
            elif k in ("tL", "tR"):
                # toe stays on the floor, heel lifts: (x, y, foot_yaw_deg, foot_pitch_deg)
                sd = k[1]
                fpit = v[3] if len(v) > 3 else 35.0
                Dft = Rz(v[2]) @ Rx(fpit)
                N_ = self.skel.N
                off = Dft @ (self.skel.head[N_("LeftFoot")] - self.skel.head[N_("LeftToeBase")])
                st[sd + "fx"], st[sd + "fy"] = v[0] + off.x, v[1] + off.y
                st[sd + "fz"] = self.skel.toe_z + off.z
                st[sd + "fyaw"], st[sd + "fp"] = v[2], fpit
            elif k in ("shL", "shR", "pel", "s1", "s2", "s3", "nk", "hd", "wL", "wR"):
                pre = {"shL": "shL", "shR": "shR", "pel": "pel", "s1": "s1", "s2": "s2", "s3": "s3",
                       "nk": "nk", "hd": "hd", "wL": "Lw", "wR": "Rw"}[k]
                # twists are authored as "left side forward"; the skeleton frame
                # turns that into "right shoulder forward", so negate once here
                st[pre + "_p"], st[pre + "_r"], st[pre + "_t"] = v[0], v[1], -v[2]
            elif k == "drop":
                st["rz"] = self.skel.hips_z + v
            elif k in ("rx", "yaw"):
                st[k] = v
            elif k in st:
                st[k] = v
            else:
                raise KeyError("unknown channel " + k)
        return st

    def key(self, f, pre=0, lift=0.07, e="s", toe_auto=True, **kw):
        if self.state is None:
            st = dict(COMMON_DEFAULTS)
            st["rx"], st["rz"], st["yaw"] = 0.0, self.skel.hips_z, BASE_YAW[self.hero]
            fwd, left = FRAME[self.hero]
            # default guard hands/feet in the character frame
            st.update(Lhx=left.x * 0.07 + fwd.x * 0.34, Lhy=left.y * 0.07 + fwd.y * 0.34, Lhz=1.42,
                      Rhx=-left.x * 0.10 + fwd.x * 0.22, Rhy=-left.y * 0.10 + fwd.y * 0.22, Rhz=1.40,
                      Lp_x=fwd.x * -0.25 + left.x * 0.55, Lp_y=fwd.y * -0.25 + left.y * 0.55, Lp_z=-1.0,
                      Rp_x=fwd.x * -0.25 - left.x * 0.55, Rp_y=fwd.y * -0.25 - left.y * 0.55, Rp_z=-1.0,
                      Lk_x=fwd.x, Lk_y=fwd.y + left.y * 0.35, Lk_z=0.0,
                      Rk_x=fwd.x, Rk_y=fwd.y - left.y * 0.35, Rk_z=0.0,
                      Lfx=fwd.x * 0.22, Lfy=left.y * 0.11, Lfz=self.skel.ankle_z, Lfyaw=BASE_YAW[self.hero] + STANCE_YAW["lead"],
                      Rfx=fwd.x * 0.20, Rfy=-left.y * 0.11, Rfz=self.skel.ankle_z, Rfyaw=BASE_YAW[self.hero] + STANCE_YAW["rear"])
            if self.hero == "V":      # southpaw: right foot leads
                st.update(Lfx=fwd.x * 0.20, Lfy=left.y * 0.11, Lfyaw=BASE_YAW[self.hero] + STANCE_YAW["rear"],
                          Rfx=fwd.x * 0.22, Rfy=-left.y * 0.11, Rfyaw=BASE_YAW[self.hero] + STANCE_YAW["lead"])
        else:
            st = dict(self.state)
        if pre and self.state is not None:
            pk = dict(self.state)
            pk["f"] = f - pre
            pk["e"] = "s"
            pk["_hold_of"] = self.state["f"]
            pk["stepL"] = pk["stepR"] = False
            self.keys.append(pk)
        st["f"] = f
        st["e"] = e
        st = self._resolve(st, kw)
        # feet: a foot that moves along the floor is stepping (lifted arc + travel);
        # small changes (heel lift, pivot) and slides (lift=0) do not arc
        def moved(sd):
            if self.state is None:
                return False
            return abs(st[sd + "fx"] - self.state[sd + "fx"]) + abs(st[sd + "fy"] - self.state[sd + "fy"]) > 0.03
        st["Llift"] = lift if moved("L") else 0.0
        st["Rlift"] = lift if moved("R") else 0.0
        self.state = st
        self.keys.append(dict(st))
        return st

    # -- sampling ------------------------------------------------------------
    def spec(self, f):
        ks = self.keys
        if f <= ks[0]["f"]:
            return dict(ks[0])
        if f >= ks[-1]["f"]:
            return dict(ks[-1])
        lo, hi = 0, len(ks) - 1
        while hi - lo > 1:
            mid = (lo + hi) // 2
            if ks[mid]["f"] <= f:
                lo = mid
            else:
                hi = mid
        a, b = ks[lo], ks[hi]
        span = max(1, b["f"] - a["f"])
        t = (f - a["f"]) / span
        te = ease(t, b["e"])
        out = {}
        arc = math.sin(math.pi * t)
        for k, vb in b.items():
            if not isinstance(vb, (int, float)) or isinstance(vb, bool):
                continue
            va = a.get(k, vb)
            v = va + (vb - va) * te
            if k in ("Lfz", "Lfp", "Rfz", "Rfp") and arc > 0.0:
                v += (b["Llift"] if k[0] == "L" else b["Rlift"]) * arc
            out[k] = v
        out["f"] = f
        return out


# ----------------------------------------------------------------------------
# baking a timeline to the rig
# ----------------------------------------------------------------------------
def bake_timeline(skel, timeline, action_name):
    rig = skel.rig
    rig.rotation_mode = "XYZ"
    rig.animation_data_clear()
    rig.animation_data_create()
    act = bpy.data.actions.new(action_name)
    rig.animation_data.action = act
    for pb in rig.pose.bones:
        pb.rotation_mode = "QUATERNION"
    hips = skel.N("Hips")
    prev = {}
    info = {"clamps": {}, "missing": 0}
    for f in range(FRAME_START, FRAME_END + 1):
        spec = timeline.spec(f)
        D, P = skel.solve(spec)
        for side in ("L", "R"):
            for kind in ("leg", "arm"):
                if spec.get("_clamp_%s_%s" % (side, kind)):
                    nm = {"L": "Left", "R": "Right"}[side] + "_" + kind
                    info["clamps"].setdefault(nm, []).append(f)
        for name in skel.order:
            pb = rig.pose.bones.get(name)
            if pb is None:
                info["missing"] += 1
                continue
            R = skel.rot[name]
            if skel.parent[name] is None:
                q = (R.inverted() @ D[name] @ R).to_quaternion()
            else:
                q = (R.inverted() @ (D[skel.parent[name]].inverted() @ D[name]) @ R).to_quaternion()
            p = prev.get(name)
            if p is not None and q.dot(p) < 0.0:
                q.negate()
            prev[name] = q
            pb.rotation_quaternion = q
            pb.keyframe_insert("rotation_quaternion", frame=f, group=name)
        pb = rig.pose.bones[hips]
        loc = skel.rot[hips].inverted() @ (P[hips] - skel.head[hips])
        pb.location = loc
        pb.keyframe_insert("location", frame=f, group=hips)
    for fc in act.fcurves:
        for kp in fc.keyframe_points:
            kp.interpolation = "LINEAR"
        fc.update()
    return info


def apply_frame(rig, skel, timeline, f):
    """Set the rig to the solved pose of frame f (used by tools / QA renders)."""
    spec = timeline.spec(f)
    D, P = skel.solve(spec)
    for name in skel.order:
        pb = rig.pose.bones.get(name)
        if pb is None:
            continue
        pb.rotation_mode = "QUATERNION"
        R = skel.rot[name]
        if skel.parent[name] is None:
            q = (R.inverted() @ D[name] @ R).to_quaternion()
        else:
            q = (R.inverted() @ (D[skel.parent[name]].inverted() @ D[name]) @ R).to_quaternion()
        pb.rotation_quaternion = q
    hips = skel.N("Hips")
    rig.pose.bones[hips].location = skel.rot[hips].inverted() @ (P[hips] - skel.head[hips])
    rig.location = (0, 0, 0)
    rig.rotation_euler = (0, 0, 0)
    bpy.context.view_layer.update()
    return D, P
