"""V2 fight choreography: EMBER vs VOLT, 360 frames @ 24 fps.

All positions are world coordinates. EMBER starts at x = -2.65 and faces +X,
VOLT starts at x = +2.65 and faces -X. Every pose is a Timeline key (see
hz_animation.Timeline); the solver turns the keys into IK-driven bone motion.

Story beats (frame numbers):
  f1-70    approach: both walk in and settle into guard 1.44 m apart
  f100     F_PUNCH   VOLT lunges in with a LEFT cross; EMBER slips right and
                     parries it with her left palm. The fist misses.
  f121     F_COUNTER EMBER steps in and lands a RIGHT cross on VOLT's jaw.
 164     F_KICK    EMBER's front push kick lands on VOLT's extended forearms.
 189     F_UPPER   EMBER's right uppercut lands on VOLT's chin.
 241     F_CLASH   both charge and their fists collide mid-air.
 323     F_FINAL   EMBER dives onto VOLT's raised guard and crushes him down.
 329     F_LAND    EMBER lands in a crouch; VOLT is knocked down (f336).

File layout (this file executes the other two in its own namespace):
  hz_choreo.py       helpers, walk-in keys, guard blocks, build_volt()
  hz_choreo_ember.py build_ember()
  hz_choreo_tail.py  build_fight(), measure_contacts(), animate_fight(),
                     effect_points(), key_tables()
"""
import math
import os

from mathutils import Vector

from hz_animation import FRAME, FRAME_END, FRAME_START, Skel, Timeline, apply_frame, bake_timeline

FPS = 24
F_PUNCH, F_COUNTER, F_KICK, F_UPPER, F_CLASH, F_FINAL, F_LAND = 100, 121, 164, 189, 241, 323, 329
CLASH = Vector((0.30, -0.05, 1.28))


# ---------------------------------------------------------------------------
# aiming helpers: move a wrist / ankle IK target until the striking point
# (knuckle or ball of foot) sits exactly on a world point
# ---------------------------------------------------------------------------
def aim_wrist(sk, st, side, point, iters=8):
    k = "L" if side == "Left" else "R"
    W = Vector((st[k + "hx"], st[k + "hy"], st[k + "hz"]))
    for _ in range(iters):
        st[k + "hx"], st[k + "hy"], st[k + "hz"] = W.x, W.y, W.z
        D, P = sk.solve(st)
        W = W + 0.8 * (point - sk.knuckle(D, P, side))
    st[k + "hx"], st[k + "hy"], st[k + "hz"] = W.x, W.y, W.z
    D, P = sk.solve(st)
    err = (point - sk.knuckle(D, P, side)).length
    if err > 0.04:
        print("WARN aim_wrist %s frame %.0f off by %.3f m (target %s)" % (side, st["f"], err, [round(v, 2) for v in point]))
    return W


def aim_foot(sk, st, side, point, iters=8):
    k = "L" if side == "Left" else "R"
    A = Vector((st[k + "fx"], st[k + "fy"], st[k + "fz"]))
    for _ in range(iters):
        st[k + "fx"], st[k + "fy"], st[k + "fz"] = A.x, A.y, A.z
        D, P = sk.solve(st)
        A = A + 0.8 * (point - sk.ball_of_foot(D, P, side))
    st[k + "fx"], st[k + "fy"], st[k + "fz"] = A.x, A.y, A.z
    D, P = sk.solve(st)
    err = (point - sk.ball_of_foot(D, P, side)).length
    if err > 0.04:
        print("WARN aim_foot %s frame %.0f off by %.3f m" % (side, st["f"], err))
    return A


def aim_last(T, sk, side, point):
    """Aim the wrist of the most recent key at a world point."""
    k = T.keys[-1]
    aim_wrist(sk, k, side, point)
    if T.state is not None and T.state["f"] == k["f"]:
        T.state = k


def aim_foot_last(T, sk, side, point):
    k = T.keys[-1]
    aim_foot(sk, k, side, point)
    if T.state is not None and T.state["f"] == k["f"]:
        T.state = k


def guard_point(sk, D, P):
    """Middle of the opponent's raised forearms (the blocking surface)."""
    N = sk.N
    m = Vector((0, 0, 0))
    for s in ("Left", "Right"):
        m += (P[N(s + "ForeArm")] + P[N(s + "Hand")]) * 0.5
    return m * 0.5


# ---------------------------------------------------------------------------
# shared stance blocks
# ---------------------------------------------------------------------------
def guard(pitch=6.0, tw=8.0, drop=-0.08):
    """Orthodox guard for EMBER (lead = left). VOLT passes tw=-8 and its mirror."""
    s = 1.0 if tw >= 0 else -1.0
    t = abs(tw)
    return dict(drop=drop, pel=(pitch, 0, t), s1=(4, 0, t * 0.35), s2=(4, 0, t * 0.35), s3=(3, 0, t * 0.25),
                nk=(-5, 0, -t * 0.3), hd=(-6, 0, -t * 0.75))


def guard_arms(T, sk, f, lead_side, drop=-0.08, hi=0.0):
    """Set both fists in guard; lead_side is 'Left' for EMBER, 'Right' for VOLT."""
    pass


WALK_E = [
    # (frame, rx, drop, feet kwargs, torso twist, hands (lead_fwd, lead_z, rear_fwd, rear_z))
    (1, -2.65, -0.050, dict(fL=(-2.57, 0.10, 80), fR=(-2.73, -0.10, 100)), 0.0, (0.02, 0.94, 0.02, 0.94)),
    (6, -2.63, -0.070, dict(tR=(-2.73, -0.10, 100, 20)), 0.0, (-0.06, 0.96, 0.12, 0.96)),
    (13, -2.30, -0.095, dict(fL=(-2.03, 0.11, 76), tR=(-2.73, -0.10, 100, 50)), 8.0, (0.16, 1.02, -0.10, 0.96)),
    (25, -1.95, -0.085, dict(fR=(-1.68, -0.11, 124), tL=(-2.03, 0.11, 76, 50)), -8.0, (-0.06, 0.97, 0.16, 1.02)),
    (37, -1.60, -0.085, dict(fL=(-1.33, 0.11, 78), tR=(-1.68, -0.11, 124, 50)), 8.0, (0.16, 1.02, -0.10, 0.96)),
    (49, -1.25, -0.085, dict(fR=(-0.98, -0.11, 124), tL=(-1.33, 0.11, 78, 50)), -8.0, (-0.06, 0.97, 0.16, 1.02)),
    (60, -0.84, -0.090, dict(fL=(-0.52, 0.10, 76), tR=(-0.98, -0.12, 124, 48)), 8.0, (0.26, 1.16, 0.30, 1.16)),
    (64, -0.78, -0.090, dict(), 8.0, (0.32, 1.19, 0.28, 1.19)),
]
WALK_V = [
    (1, 2.65, -0.050, dict(fR=(2.57, -0.10, -100), fL=(2.73, 0.10, -80)), 0.0, (0.02, 0.94, 0.02, 0.94)),
    (6, 2.63, -0.070, dict(tL=(2.73, 0.10, -80, 20)), 0.0, (0.12, 0.96, -0.06, 0.96)),
    (13, 2.30, -0.105, dict(fR=(2.03, -0.11, -104), tL=(2.73, 0.10, -80, 60)), 8.0, (0.16, 1.02, -0.10, 0.96)),
    (25, 1.95, -0.085, dict(fL=(1.68, 0.11, -56), tR=(2.03, -0.11, -104, 50)), -8.0, (-0.06, 0.97, 0.16, 1.02)),
    (37, 1.60, -0.085, dict(fR=(1.33, -0.11, -104), tL=(1.68, 0.11, -56, 50)), 8.0, (0.16, 1.02, -0.10, 0.96)),
    (49, 1.25, -0.085, dict(fL=(0.98, 0.11, -56), tR=(1.33, -0.11, -104, 50)), -8.0, (-0.06, 0.97, 0.16, 1.02)),
    (60, 0.84, -0.090, dict(fR=(0.52, -0.10, -104), tL=(0.98, 0.11, -56, 48)), 8.0, (0.26, 1.16, 0.30, 1.16)),
    (64, 0.78, -0.090, dict(), 8.0, (0.32, 1.19, 0.28, 1.19)),
]


def walk_keys(T, hero, table):
    """Walk-in keys. Twists are written for the LEAD shoulder forward (positive for
    EMBER's left lead, negative for VOLT's right lead)."""
    sgn = 1.0 if hero == "E" else -1.0
    lead = "L" if hero == "E" else "R"
    for f, rx, drop, feet, tw, (lf, lz, rf, rz) in table:
        kw = dict(rx=rx, drop=drop, pel=(4, 0, tw * sgn), s1=(3, 0, tw * 0.35 * sgn), s2=(3, 0, tw * 0.35 * sgn),
                  s3=(2, 0, tw * 0.25 * sgn), nk=(-3, 0, -tw * 0.3 * sgn), hd=(-4, 0, -tw * 0.6 * sgn))
        kw.update(feet)
        # hands: lead hand swings opposite to the lead foot, rear hand opposite
        hL = (lf, 0.21, lz) if lead == "L" else (rf, 0.21, rz)
        hR = (rf, -0.21, rz) if lead == "L" else (lf, -0.21, lz)
        if f in (60, 64):
            hL = (lf if lead == "L" else rf, 0.11, lz)
            hR = (rf if lead == "L" else lf, -0.11, rz)
        else:
            hL = (hL[0], 0.21 if f < 60 else 0.11, hL[2])
            hR = (hR[0], -0.21 if f < 60 else -0.11, hR[2])
        kw.update(hL=hL, hR=hR)
        if f == 1:
            kw.update(pL=(-0.5, 0.5, -0.4), pR=(-0.5, -0.5, -0.4), Lfc=0.4, Rfc=0.4)
        if f == 60:
            kw.update(pL=(-0.3, 0.45, -0.9), pR=(-0.3, -0.45, -0.9), Lfc=1.0, Rfc=1.0)
        T.key(f, **kw)


# ---------------------------------------------------------------------------
# VOLT (southpaw: right foot leads, throws with the left hand)
# ---------------------------------------------------------------------------
V_GUARD = dict(pel=(6, 0, -8), s1=(4, 0, -3), s2=(4, 0, -3), s3=(3, 0, -2), nk=(-5, 0, 3), hd=(-6, 0, 12),
               hL=(0.26, 0.11, 1.22), hR=(0.36, -0.07, 1.21), pL=(-0.18, 0.42, -1), pR=(-0.18, -0.42, -1))
E_GUARD = dict(pel=(6, 0, 8), s1=(4, 0, 3), s2=(4, 0, 3), s3=(3, 0, 2), nk=(-5, 0, -3), hd=(-6, 0, -12),
               hL=(0.36, 0.07, 1.21), hR=(0.26, -0.11, 1.22), pL=(-0.18, 0.42, -1), pR=(-0.18, -0.42, -1))


def build_volt(sk):
    T = Timeline("V", sk)
    walk_keys(T, "V", WALK_V)
    # guard, 1.44 m in front of EMBER
    T.key(70, rx=0.72, drop=-0.08, fL=(0.98, 0.12, -56), **V_GUARD)
    T.key(74, rx=0.72, drop=-0.085)

    # --- f76-100: steps in and throws his LEFT cross -------------------------
    T.key(80, rx=0.56, drop=-0.09, pre=2, fR=(0.26, -0.10, -104), tL=(0.98, 0.10, -56, 58))
    T.key(88, rx=0.40, drop=-0.09, tL=(0.66, 0.12, -56, 36))
    # chamber: left fist at the jaw, left shoulder coiled back
    T.key(92, rx=0.36, drop=-0.10, pel=(5, 0, -18), s1=(3, 0, -5), s2=(3, 0, -8), s3=(2, 0, -8), nk=(-4, 0, 5), hd=(-5, 0, 20),
          hL=(0.00, 0.12, 1.22), hR=(0.34, -0.08, 1.24), pL=(-0.45, 0.30, -0.7), tL=(0.64, 0.12, -56, 40))
    T.key(94, rx=0.33, drop=-0.10, pel=(5, 0, -22), s1=(3, 0, -5), s2=(3, 0, -8), s3=(2, 0, -8), tL=(0.60, 0.12, -56, 44))
    # fire: lead foot steps in, hips drive, left shoulder snaps forward
    T.key(97, rx=0.18, drop=-0.115, e="i", fR=(-0.14, -0.10, -104), tL=(0.50, 0.06, -56, 50),
          pel=(7, 0, -10), s1=(4, 0, -2), s2=(4, 0, -4), s3=(3, 0, -4), hd=(-4, 0, 14), hL=(0.06, 0.10, 1.24), hR=(0.28, -0.10, 1.16))
    T.key(100, rx=0.02, drop=-0.12, e="i", pel=(10, 0, 16), s1=(6, 0, 4), s2=(5, 0, 6), s3=(4, 0, 4), nk=(-3, 0, -4), hd=(-4, 0, -16),
          hL=(0.44, 0.00, 1.26), hR=(0.16, -0.10, 1.18), pL=(-0.30, 0.18, -0.9), tL=(0.42, 0.04, -56, 55))
    # hit stop on the miss (2 frames), then follow-through across
    T.key(102, rx=0.01, drop=-0.12, pre=2)
    T.key(106, rx=0.16, drop=-0.125, e="o", pel=(12, 0, 26), s1=(6, 0, 6), s2=(6, 0, 8), s3=(4, 0, 6), nk=(-3, 0, -10), hd=(-5, 0, -34),
          hL=(0.34, -0.14, 1.16), pL=(-0.20, 0.30, -0.9), hR=(0.22, -0.14, 1.16), tL=(0.42, 0.04, -56, 58))
    T.key(110, rx=0.16, drop=-0.125, pel=(10, 0, 22), s1=(5, 0, 5), s2=(5, 0, 6), s3=(4, 0, 4), hd=(-5, 0, -30),
          hL=(0.30, -0.02, 1.12), hR=(0.28, -0.10, 1.18))
    # starts to recover; lead hand drops, guard re-forms (too late)
    T.key(116, rx=0.34, drop=-0.115, fR=(0.06, -0.10, -104), tL=(0.50, 0.12, -56, 45),
          pel=(8, 0, 14), s1=(4, 0, 3), s2=(4, 0, 4), s3=(3, 0, 3), nk=(-4, 0, -4), hd=(-5, 0, -18),
          hL=(0.26, 0.06, 1.10), hR=(0.28, -0.08, 1.18))
    T.key(121, rx=0.50, drop=-0.10, fR=(0.24, -0.10, -104), fL=(0.72, 0.12, -56),
          pel=(8, 0, 8), s1=(4, 0, 3), s2=(4, 0, 4), s3=(3, 0, 3), nk=(-4, 0, -3), hd=(-5, 0, -12),
          hL=(0.22, 0.16, 1.12), hR=(0.28, -0.08, 1.20))
    # --- f121 reaction: left jaw hit -> head snaps to his right and back -----
    T.key(124, rx=0.66, drop=-0.10, e="o", lift=0.0, fR=(0.40, -0.10, -104), tL=(0.76, 0.12, -56, 44),
          pel=(0, 0, 4), s1=(0, 0, 0), s2=(-2, 0, -2), s3=(-3, 0, -6), nk=(-8, -4, -10), hd=(-16, -8, -22),
          hL=(0.10, 0.28, 1.06), hR=(0.24, -0.20, 1.14), pL=(-0.4, 0.5, -0.6), pR=(-0.4, -0.5, -0.6))
    T.key(130, rx=0.74, drop=-0.095, e="o", fL=(0.86, 0.13, -56), fR=(0.42, -0.10, -104),
          pel=(2, 0, 2), s2=(0, 0, -2), s3=(-2, 0, -4), nk=(-5, -2, -6), hd=(-8, -4, -14),
          hL=(0.10, 0.26, 1.02), hR=(0.22, -0.18, 1.12))
    T.key(134, rx=0.80, drop=-0.09, fR=(0.54, -0.11, -104), pel=(4, 0, -4), s3=(0, 0, -3), nk=(-5, -1, -2), hd=(-6, -1, -4),
          hL=(0.18, 0.22, 1.05), hR=(0.26, -0.12, 1.16))
    T.key(140, rx=0.82, drop=-0.085, pel=(6, 0, -8), s1=(4, 0, -3), s2=(4, 0, -3), s3=(3, 0, -2), nk=(-5, 0, 3), hd=(-6, 0, 12),
          hL=(0.22, 0.16, 1.16), hR=(0.34, -0.08, 1.20))
    T.key(146, rx=0.82, drop=-0.08, **V_GUARD)
    T.key(150, rx=0.80, drop=-0.085, fL=(0.98, 0.13, -56))
    # --- f164: raises a two-arm block to meet EMBER's kick -------------------
    T.key(157, rx=0.76, drop=-0.10, pel=(8, 0, -6), s1=(5, 0, -2), s2=(6, 0, -2), s3=(4, 0, -1), nk=(2, 0, 2), hd=(4, 0, 8),
          hL=(0.24, 0.06, 1.20), hR=(0.28, -0.06, 1.22), pL=(-0.20, 0.25, -1), pR=(-0.20, -0.25, -1))
    T.key(164, rx=0.74, drop=-0.12, pel=(10, 0, -6), s1=(5, 0, -2), s2=(7, 0, -2), s3=(4, 0, -1), nk=(3, 0, 2), hd=(5, 0, 8),
          hL=(0.34, 0.05, 1.22), hR=(0.36, -0.05, 1.25), pL=(-0.35, 0.30, -0.9), pR=(-0.35, -0.30, -0.9))
    # hold at block, then the kick shoves him back
    T.key(166, rx=0.74, drop=-0.12, pre=1)
    T.key(169, rx=0.94, drop=-0.13, e="o", lift=0.0, fR=(0.62, -0.11, -104), fL=(1.20, 0.13, -56),
          pel=(4, 0, -6), s1=(2, 0, -2), s2=(2, 0, -2), s3=(1, 0, -1), nk=(4, 0, 2), hd=(6, 0, 8),
          hL=(0.20, 0.06, 1.20), hR=(0.22, -0.06, 1.24), pL=(-0.25, 0.35, -0.9), pR=(-0.25, -0.35, -0.9))
    T.key(174, rx=0.92, drop=-0.115, e="o", fR=(0.68, -0.11, -104), fL=(1.18, 0.13, -56),
          pel=(6, 0, -6), s1=(4, 0, -2), s2=(4, 0, -2), s3=(2, 0, -1), nk=(0, 0, 2), hd=(2, 0, 8),
          hL=(0.24, 0.10, 1.14), hR=(0.28, -0.08, 1.16))
    T.key(180, rx=0.90, drop=-0.10, fR=(0.60, -0.11, -104), fL=(1.04, 0.13, -56),
          pel=(8, 0, -6), s1=(5, 0, -2), s2=(5, 0, -2), s3=(3, 0, -1), nk=(0, 0, 2), hd=(-2, 0, 8),
          hL=(0.24, 0.10, 1.12), hR=(0.28, -0.08, 1.14))
    T.key(186, rx=0.90, drop=-0.10, pel=(9, 0, -6), s1=(5, 0, -2), s2=(5, 0, -2), hd=(-4, 0, 8),
          hL=(0.26, 0.10, 1.12), hR=(0.30, -0.08, 1.16))
    T.key(189, rx=0.90, drop=-0.105, pel=(10, 0, -6), s1=(6, 0, -2), s2=(6, 0, -2), s3=(4, 0, -1), nk=(-2, 0, 2), hd=(-5, 0, 8),
          hL=(0.24, 0.10, 1.08), hR=(0.28, -0.08, 1.12))
    # --- f189 reaction: uppercut on the chin -> launched up and back ---------
    T.key(193, rx=1.22, drop=-0.02, e="o", fR=(0.90, -0.11, -104), fL=(1.36, 0.13, -56), Rfz=sk.ankle_z + 0.12, Lfz=sk.ankle_z + 0.12,
          Rfp=-20, Lfp=30, pel=(-2, 0, -2), s1=(-4, 0, 0), s2=(-5, 0, 0), s3=(-5, 0, 2), nk=(-12, 0, 4), hd=(-30, 0, 4),
          hL=(0.10, 0.30, 1.30), hR=(0.14, -0.28, 1.32), pL=(-0.30, 0.50, -0.6), pR=(-0.30, -0.50, -0.6))
    T.key(198, rx=1.34, drop=-0.16, e="i", lift=0.03, fR=(1.02, -0.12, -104), fL=(1.50, 0.13, -56), Rfp=0, Lfp=0,
          pel=(0, 0, -4), s1=(-2, 0, 0), s2=(-2, 0, 0), s3=(-2, 0, 2), nk=(-6, 0, 2), hd=(-12, 0, 4),
          hL=(0.10, 0.28, 1.10), hR=(0.18, -0.24, 1.12))
    T.key(205, rx=1.42, drop=-0.13, e="o", fR=(1.18, -0.13, -104),
          pel=(8, 0, -2), s1=(4, 0, 0), s2=(4, 0, 0), s3=(2, 0, 0), nk=(0, 0, 0), hd=(0, 0, 4),
          hL=(0.14, 0.26, 1.02), hR=(0.20, -0.22, 1.08))
    T.key(212, rx=1.46, drop=-0.10, e="o", fL=(1.62, 0.14, -56),
          pel=(10, 0, -4), s1=(5, 0, -1), s2=(5, 0, -2), s3=(3, 0, -1), nk=(-2, 0, 1), hd=(-2, 0, 6),
          hL=(0.20, 0.16, 1.08), hR=(0.26, -0.12, 1.12))
    T.key(216, rx=1.46, drop=-0.09, pel=(11, 0, -6), s1=(6, 0, -2), s2=(6, 0, -2), s3=(3, 0, -1), nk=(-3, 0, 2), hd=(-4, 0, 8),
          hL=(0.22, 0.14, 1.12), hR=(0.28, -0.08, 1.14))

    # --- f217-241: charge and LEFT fist clash --------------------------------
    T.key(222, rx=1.30, drop=-0.13, fR=(0.96, -0.11, -104), tL=(1.62, 0.14, -56, 40),
          pel=(12, 0, -10), s1=(6, 0, -3), s2=(6, 0, -4), s3=(4, 0, -4), hd=(-4, 0, 14),
          hL=(0.16, 0.18, 1.16), hR=(0.28, -0.10, 1.14))
    T.key(228, rx=1.12, drop=-0.14, fL=(1.34, 0.13, -56),
          pel=(10, 0, -18), s1=(5, 0, -5), s2=(5, 0, -8), s3=(4, 0, -8), hd=(-4, 0, 24),
          hL=(-0.02, 0.24, 1.22), hR=(0.30, -0.10, 1.16))
    T.key(233, rx=1.02, drop=-0.155, lift=0.045, fR=(0.74, -0.10, -104), tL=(1.32, 0.05, -56, 40),
          pel=(8, 0, -24), s1=(4, 0, -6), s2=(4, 0, -10), s3=(3, 0, -10), nk=(-2, 0, 10), hd=(-4, 0, 30),
          hL=(-0.16, 0.32, 1.28), pL=(-0.75, 0.55, -0.2), hR=(0.26, -0.12, 1.18))
    T.key(238, rx=0.97, drop=-0.16, tL=(1.30, 0.05, -56, 46))
    T.key(241, rx=0.90, drop=-0.16, e="i", pel=(10, 0, 26), s1=(5, 0, 8), s2=(6, 0, 8), s3=(4, 0, 6), nk=(-3, 0, -10), hd=(-6, 0, -34),
          hL=(0.46, -0.05, 1.30), pL=(-0.25, 0.15, -0.95), hR=(0.10, -0.12, 1.18), tL=(1.30, 0.05, -56, 50))
    T.key(243, rx=0.89, drop=-0.16, pre=2)
    # thrown back: slides, braces, steps back
    T.key(247, rx=1.30, drop=-0.125, e="o", lift=0.0, fR=(1.04, -0.10, -104), tL=(1.60, 0.13, -56, 35),
          pel=(-8, 0, -8), s1=(-4, 0, -2), s2=(-3, 0, -2), s3=(-2, 0, 0), nk=(-2, 0, 4), hd=(-14, 0, 10),
          hL=(0.16, -0.12, 1.26), hR=(0.24, 0.16, 1.18), pL=(-0.30, 0.30, -0.9))
    T.key(251, rx=1.48, drop=-0.12, fR=(1.26, -0.12, -104),
          pel=(-4, 0, 2), s1=(-2, 0, 0), s2=(-1, 0, 0), s3=(0, 0, 0), nk=(-2, 0, 0), hd=(-10, 0, 4),
          hL=(0.18, -0.10, 1.20), hR=(0.28, 0.12, 1.16))
    T.key(257, rx=1.58, drop=-0.12, fL=(1.90, 0.13, -56),
          pel=(0, 0, 4), s1=(0, 0, 1), s2=(0, 0, 1), s3=(0, 0, 0), nk=(-3, 0, -1), hd=(-6, 0, -2),
          hL=(0.22, 0.02, 1.16), hR=(0.30, 0.02, 1.16))
    T.key(264, rx=1.66, drop=-0.13, fR=(1.40, -0.13, -104),
          pel=(6, 0, 6), s1=(3, 0, 2), s2=(3, 0, 2), s3=(2, 0, 1), nk=(-5, 0, -2), hd=(-6, 0, -6),
          hL=(0.26, 0.12, 1.18), hR=(0.30, -0.08, 1.20))
    T.key(272, rx=1.66, drop=-0.15, pel=(10, 0, 6), s1=(5, 0, 2), s2=(5, 0, 2), s3=(3, 0, 1), nk=(-6, 0, -2), hd=(-8, 0, -6),
          hL=(0.26, 0.12, 1.16), hR=(0.30, -0.08, 1.18))
    # --- f274-323: coils, then raises a high two-arm guard for her dive ------
    T.key(280, rx=1.66, drop=-0.20, pel=(16, 0, 6), s1=(6, 0, 2), s2=(6, 0, 2), s3=(4, 0, 1), nk=(-10, 0, -2), hd=(-10, 0, -4),
          hL=(0.10, 0.26, 1.06), hR=(0.12, -0.24, 1.04), pL=(-0.4, 0.4, -0.8), pR=(-0.4, -0.4, -0.8))
    T.key(288, rx=1.66, drop=-0.23, pel=(14, 0, 4), s1=(6, 0, 1), s2=(6, 0, 1), s3=(4, 0, 1), nk=(-2, 0, -1), hd=(-4, 0, -3),
          hL=(0.32, 0.04, 1.22), hR=(0.34, -0.04, 1.24), pL=(-0.30, 0.30, -0.9), pR=(-0.30, -0.30, -0.9), Lfc=1.0, Rfc=1.0)
    T.key(310, rx=1.66, drop=-0.235)
    T.key(323, rx=1.66, drop=-0.30, e="i", pel=(18, 0, 4), s1=(7, 0, 1), s2=(7, 0, 1), s3=(4, 0, 1), nk=(2, 0, -1), hd=(2, 0, -3),
          hL=(0.30, 0.04, 1.10), hR=(0.32, -0.04, 1.12))
    # crushed down to the roof
    T.key(326, rx=1.72, drop=-0.44, e="o", fR=(1.48, -0.14, -104), fL=(1.94, 0.14, -56),
          pel=(6, 0, 2), s1=(2, 0, 0), s2=(2, 0, 0), s3=(2, 0, 0), nk=(4, 0, 0), hd=(6, 0, -2),
          hL=(0.26, 0.14, 0.86), hR=(0.28, -0.14, 0.90))
    T.key(330, rx=1.78, drop=-0.58, e="o", pel=(-14, 0, 0), s1=(-4, 0, 0), s2=(-4, 0, 0), s3=(-2, 0, 0), nk=(0, 0, 0), hd=(0, 0, 0),
          fR=(1.52, -0.18, -104), fL=(1.94, 0.18, -56), hL=(0.14, 0.30, 0.58), hR=(0.16, -0.30, 0.62))
    T.key(336, rx=1.86, drop=-0.70, e="o", pel=(-48, 0, 0), s1=(-10, 0, 0), s2=(-6, 0, 0), s3=(-4, 0, 0), nk=(-6, 0, 0), hd=(-12, 0, 0),
          fR=(1.58, -0.20, -104), fL=(1.70, 0.24, -56), Rfz=0.075, Lfz=0.075, Rfp=-35, Lfp=-28,
          kR=(0.2, -0.25, 1), kL=(0.2, 0.25, 1), hL=(-0.28, 0.34, 0.05), hR=(-0.30, -0.32, 0.05),
          pL=(-0.4, 0.5, 0.4), pR=(-0.4, -0.5, 0.4))
    T.key(344, rx=1.87, drop=-0.71, hd=(-6, 0, 2), s1=(-8, 0, 0))
    T.key(360, rx=1.87, drop=-0.70)
    return T


# ---------------------------------------------------------------------------
# assembly: contact aiming, measurement, bake, effect points, key tables
# (kept in hz_choreo_ember.py and hz_choreo_tail.py and executed in this
#  module's namespace so that the fight keys and the assembly code stay
#  readable in separate files)
# ---------------------------------------------------------------------------
with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "hz_choreo_ember.py")) as _ef:
    exec(compile(_ef.read(), "hz_choreo_ember.py", "exec"))
with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "hz_choreo_tail.py")) as _tf:
    exec(compile(_tf.read(), "hz_choreo_tail.py", "exec"))
