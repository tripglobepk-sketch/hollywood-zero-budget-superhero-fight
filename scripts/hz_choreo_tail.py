# ---------------------------------------------------------------------------
# assemble both timelines, resolve the contact keys, bake to the rigs
# ---------------------------------------------------------------------------
def _key_at(T, f):
    for k in T.keys:
        if abs(k["f"] - f) < 1e-6:
            return k
    raise KeyError("no key at frame %s" % f)


def _fix_hold(T, f):
    """Hold keys (made with pre=) copy the state before frame f; refresh them after aiming."""
    src = _key_at(T, f)
    for k in T.keys:
        if abs(k.get("_hold_of", -1) - f) < 1e-6:
            for ch in ("Lhx", "Lhy", "Lhz", "Rhx", "Rhy", "Rhz", "Lfx", "Lfy", "Lfz", "Rfx", "Rfy", "Rfz"):
                k[ch] = src[ch]


def build_fight(rigE, rigV):
    skE, skV = Skel(rigE), Skel(rigV)
    TV = build_volt(skV)
    TE = build_ember(skE, skV, TV)

    # VOLT's left cross is aimed at EMBER's near cheek as she slips -> a miss
    DE, PE = skE.solve(_key_at(TE, F_PUNCH))
    aim_wrist(skV, _key_at(TV, F_PUNCH), "Left", skE.point(DE, PE, "cheekR") + Vector((0.10, -0.10, 0.0)))
    _fix_hold(TV, F_PUNCH)
    # EMBER's open left palm parries VOLT's left forearm on the way in
    DV, PV = skV.solve(_key_at(TV, F_PUNCH))
    fore = (PV[skV.N("LeftForeArm")] + PV[skV.N("LeftHand")]) * 0.5
    aim_wrist(skE, _key_at(TE, F_PUNCH), "Left", fore + Vector((-0.05, -0.07, 0.05)))
    _fix_hold(TE, F_PUNCH)

    # right cross -> VOLT's left cheek at F_COUNTER
    DV, PV = skV.solve(_key_at(TV, F_COUNTER))
    aim_wrist(skE, _key_at(TE, F_COUNTER), "Right", skV.point(DV, PV, "cheekL") + Vector((-0.02, 0.0, 0.0)))
    _fix_hold(TE, F_COUNTER)
    # front kick -> VOLT's raised forearms at F_KICK
    DV, PV = skV.solve(_key_at(TV, F_KICK))
    aim_foot(skE, _key_at(TE, F_KICK), "Right", guard_point(skV, DV, PV) + Vector((-0.04, 0.0, 0.0)))
    _fix_hold(TE, F_KICK)
    # uppercut -> VOLT's chin at F_UPPER
    DV, PV = skV.solve(_key_at(TV, F_UPPER))
    aim_wrist(skE, _key_at(TE, F_UPPER), "Right", skV.point(DV, PV, "chin") + Vector((-0.03, 0.0, 0.0)))
    # fist clash at F_CLASH
    aim_wrist(skE, _key_at(TE, F_CLASH), "Right", CLASH + Vector((-0.02, 0.04, 0.01)))
    aim_wrist(skV, _key_at(TV, F_CLASH), "Left", CLASH + Vector((0.02, -0.04, -0.01)))
    _fix_hold(TE, F_CLASH)
    _fix_hold(TV, F_CLASH)
    # dive -> VOLT's raised guard at F_FINAL
    DV, PV = skV.solve(_key_at(TV, F_FINAL))
    aim_wrist(skE, _key_at(TE, F_FINAL), "Right", guard_point(skV, DV, PV) + Vector((-0.03, 0.0, 0.0)))
    _fix_hold(TE, F_FINAL)
    return TE, TV, skE, skV


def measure_contacts(TE, TV, skE, skV):
    """Distance (m) between the striking point and its target at every contact frame."""
    out = {}
    DE, PE = skE.solve(TE.spec(F_PUNCH))
    DV, PV = skV.solve(TV.spec(F_PUNCH))
    out["F_PUNCH_volt_fist_to_ember_cheek"] = (skV.knuckle(DV, PV, "Left") - skE.point(DE, PE, "cheekR")).length
    DE, PE = skE.solve(TE.spec(F_COUNTER))
    DV, PV = skV.solve(TV.spec(F_COUNTER))
    out["F_COUNTER_ember_fist_to_volt_jaw"] = (skE.knuckle(DE, PE, "Right") - skV.point(DV, PV, "cheekL")).length
    DV, PV = skV.solve(TV.spec(F_KICK))
    out["F_KICK_ember_foot_to_volt_guard"] = (skE.ball_of_foot(*skE.solve(TE.spec(F_KICK)), "Right") - guard_point(skV, DV, PV)).length
    DV, PV = skV.solve(TV.spec(F_UPPER))
    out["F_UPPER_ember_fist_to_volt_chin"] = (skE.knuckle(*skE.solve(TE.spec(F_UPPER)), "Right") - skV.point(DV, PV, "chin")).length
    out["F_CLASH_fist_to_fist"] = (skE.knuckle(*skE.solve(TE.spec(F_CLASH)), "Right") - skV.knuckle(*skV.solve(TV.spec(F_CLASH)), "Left")).length
    DV, PV = skV.solve(TV.spec(F_FINAL))
    out["F_FINAL_ember_fist_to_volt_guard"] = (skE.knuckle(*skE.solve(TE.spec(F_FINAL)), "Right") - guard_point(skV, DV, PV)).length
    return out


def animate_fight(rigE, rigV):
    """Build, bake and apply the full V2 fight. Returns a report dict."""
    TE, TV, skE, skV = build_fight(rigE, rigV)
    infoE = bake_timeline(skE, TE, "EMBER_fight_v2")
    infoV = bake_timeline(skV, TV, "VOLT_fight_v2")
    apply_frame(rigE, skE, TE, 1)
    apply_frame(rigV, skV, TV, 1)
    return {"contacts": measure_contacts(TE, TV, skE, skV), "bakeE": infoE, "bakeV": infoV,
            "TE": TE, "TV": TV, "skE": skE, "skV": skV}


def effect_points(TE, TV, skE, skV):
    """World positions where the effects layer attaches (read from the solved fight)."""
    P = {}

    def pose(T, sk, f):
        return sk.solve(T.spec(f))

    DE, PE = pose(TE, skE, F_PUNCH)
    DV, PV = pose(TV, skV, F_PUNCH)
    P["punch"] = skV.knuckle(DV, PV, "Left").lerp(skE.knuckle(DE, PE, "Left"), 0.35)
    DE, PE = pose(TE, skE, F_COUNTER)
    DV, PV = pose(TV, skV, F_COUNTER)
    P["counter"] = skE.knuckle(DE, PE, "Right").lerp(skV.point(DV, PV, "cheekL"), 0.5)
    DE, PE = pose(TE, skE, F_KICK)
    DV, PV = pose(TV, skV, F_KICK)
    P["kick"] = skE.ball_of_foot(DE, PE, "Right").lerp(guard_point(skV, DV, PV), 0.5)
    DE, PE = pose(TE, skE, F_UPPER)
    DV, PV = pose(TV, skV, F_UPPER)
    P["upper"] = skE.knuckle(DE, PE, "Right").lerp(skV.point(DV, PV, "chin"), 0.5)
    P["clash"] = CLASH.copy()
    DE, PE = pose(TE, skE, F_FINAL)
    DV, PV = pose(TV, skV, F_FINAL)
    P["final"] = skE.knuckle(DE, PE, "Right").lerp(guard_point(skV, DV, PV), 0.5)
    P["final_ground"] = Vector((P["final"].x, P["final"].y, 0.0))
    PE = pose(TE, skE, F_LAND)[1]
    P["eland"] = Vector(((PE[skE.N("LeftFoot")].x + PE[skE.N("RightFoot")].x) * 0.5,
                         (PE[skE.N("LeftFoot")].y + PE[skE.N("RightFoot")].y) * 0.5, 0.0))
    PV = pose(TV, skV, F_KNOCKDOWN)[1]
    P["vland"] = Vector((PV[skV.N("Hips")].x, PV[skV.N("Hips")].y, 0.0))
    return P


F_KNOCKDOWN = 336


def key_tables(TE, TV, skE, skV, step=4):
    """(frame, None, hips_x, hips_z, 0, 0) rows for the FX and light followers."""
    out = {}
    for tag, T, sk in (("EMBER", TE, skE), ("VOLT", TV, skV)):
        rows = []
        for f in range(FRAME_START, FRAME_END + 1, step):
            h = sk.solve(T.spec(f))[1][sk.N("Hips")]
            rows.append((f, None, h.x, h.z, 0.0, 0.0))
        out[tag] = rows
    return out
