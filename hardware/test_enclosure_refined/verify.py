"""Fit checks for the refined AquaTap test pod.

    python verify.py        # after aquatap_test_enclosure.py has written out/*.stl

Writes out/verification.md and out/verification.json. Fits, clashes and gaps are computed on
the B-rep parts from aquatap_test_enclosure.py (booleans and exact shape-to-shape distances).
Watertightness is checked on the exported STLs; wall thickness, bulkhead thickness and
overhangs on dense meshes.
"""
import glob
import importlib.util
import json
import os
import time

import cadquery as cq
import numpy as np
import trimesh
from scipy.spatial import cKDTree
from shapely.geometry import Point, Polygon
from shapely.ops import unary_union

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "out")
spec = importlib.util.spec_from_file_location("e", os.path.join(HERE, "aquatap_test_enclosure.py"))
e = importlib.util.module_from_spec(spec)
spec.loader.exec_module(e)

TOUCH = 1e-3                 # mm^3: a common volume below this is a touch, not a clash
PETG, TPU = 1.27, 1.21       # g/cm^3
E_PETG = 2000.0              # MPa
# earlier versions, measured from their CAD (pod only = without base and sensor)
PREV = {"blunt-tail refined": dict(width=47.0, height=40.0, length=80.8, length_sensor=99.0,
                                   off_head=51.8, frontal=1858.5, printed_g=69.0),
        "compact (60 x 50 x 40)": dict(width=57.0, height=48.0, length=85.8, length_sensor=104.0,
                                       off_head=57.4, frontal=2714.5, printed_g=105.0),
        "Reider da86b38": dict(width=63.2, height=53.2, length=94.8, length_sensor=113.0,
                               off_head=64.1, frontal=3299.0, printed_g=164.0)}
BLUNT_END = 41.0 * 34.0 - (4 - np.pi) * 2.0 ** 2     # blunt-tail refined: flat end left by its 3 mm chamfer


def outline(m, z):
    """Filled outline of a mesh's cross-section at height z, in (x, y)."""
    s = m.section(plane_origin=[0, 0, z], plane_normal=[0, 0, 1])
    p2, _ = s.to_2D(to_2D=trimesh.transformations.translation_matrix([0, 0, -z]))
    return Polygon(max(p2.polygons_full, key=lambda p: p.area).exterior.coords)


def surface_angles(m, z_start, z_stop, step=0.5):
    """Angle of the outer surface to the pod axis (deg) between successive cross-sections, from
    z_start (where the taper leaves the body) toward z_stop: the largest inward offset of each
    section from the previous one, over the step."""
    zs = np.arange(z_start, z_stop, step if z_stop > z_start else -step)
    out = []
    for za, zb in zip(zs[:-1], zs[1:]):
        a, b = outline(m, za), outline(m, zb)
        d = max(a.exterior.distance(Point(p)) for p in b.exterior.coords)
        out.append(np.degrees(np.arctan2(d, abs(zb - za))))
    return np.array(out)

rows = []


def row(group, check, value, req, ok=None, note=""):
    status = "INFO" if ok is None else ("PASS" if ok else "FAIL")
    rows.append(dict(group=group, check=check, value=value, requirement=req, status=status, note=note))
    print(f"[{status}] {group}: {check}: {value}", flush=True)


def S(x):
    return x.val() if hasattr(x, "val") else x


def common(a, b):
    c = S(a).intersect(S(b))
    return max(c.Volume(), 0.0), c


def gap(a, b):
    return S(a).distance(S(b))


def box(x0, x1, y0, y1, z0, z1):
    return cq.Workplane("XY").box(x1 - x0, y1 - y0, z1 - z0, centered=False).translate((x0, y0, z0))


def mesh(x, tol=0.01, ang=0.1):
    v, f = S(x).tessellate(tol, ang)
    return trimesh.Trimesh(np.array([p.toTuple() for p in v]), np.array(f), process=True)


def rr_area(hx, hy, r):
    return 4 * hx * hy - (4 - np.pi) * r * r


def frontal_area(meshes):
    polys = []
    for m in meshes:
        tri = m.triangles[:, :, :2]
        a, b = tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]
        keep = np.abs(a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0]) > 1e-9
        polys += [Polygon(t) for t in tri[keep]]
    return unary_union(polys).area


def steepest(m, min_area=1.0):
    """Steepest overhang (deg) that covers at least min_area mm2 of downward faces (ignores slivers)."""
    nz, cz = m.face_normals[:, 2], m.triangles_center[:, 2]
    down = (nz < -1e-6) & (cz > 0.6)
    ang = np.degrees(np.arcsin(np.clip(-nz[down], 0, 1)))
    area = m.area_faces[down]
    order = np.argsort(-ang)
    cum = np.cumsum(area[order])
    i = int(np.searchsorted(cum, min_area))
    return ang[order][min(i, len(order) - 1)], area[ang > 50].sum()


def main():
    t0 = time.time()
    mask = e.placeholder_mask()
    body_logo = e.build_body(mask)
    body = e.build_body(None)                 # fit checks: the logo only touches the outer +X face
    cap = e.build_cap()
    gasket = e.build_gasket()
    washer_flat = e.build_washer()
    puck = e.build_puck()
    base = e.build_base()
    sensor, nut_o, nut_i, cable, washer, z_face, z_rear, z_in = e.build_sensor()
    coil, board, led = e.build_coil(), e.build_board(), e.build_led()
    env, block = e.build_envelope(), e.build_block()
    k0, k1 = e.H_N - e.KEEP_CLR - e.KEEP_Z, e.H_N - e.KEEP_CLR
    print(f"built in {time.time() - t0:.0f} s", flush=True)

    # ---- parts and meshes
    printed = dict(body=body_logo, cap=cap, gasket=gasket, washer=washer_flat, puck=puck, base=base)
    vols = {}
    for n, p in printed.items():
        s = S(p)
        ns = len(p.solids().vals())
        vols[n] = s.Volume()
        row("Parts", f"{n}: valid, one solid", f"valid={s.isValid()}, solids={ns}, {vols[n] / 1000:.2f} cm3",
            "valid, 1 solid, V > 0", s.isValid() and ns == 1 and vols[n] > 0)
    for fn in sorted(glob.glob(os.path.join(OUT, "*.stl"))):
        m = trimesh.load(fn)
        row("Meshes", os.path.basename(fn),
            f"watertight={m.is_watertight}, winding={m.is_winding_consistent}, {m.volume / 1000:.2f} cm3",
            "watertight, consistent winding", bool(m.is_watertight and m.is_winding_consistent))

    # ---- electronics: envelope, receiver channel, installation
    v, _ = common(body, block)
    d = gap(body, block)
    row("Electronics", "50 x 40 x 32 block in the cavity: clash / closest wall", f"{v:.3f} mm3 / {d:.2f} mm",
        "no clash; >= 0.25 mm (sharp block corners)", v < TOUCH and d >= 0.25,
        f"{e.KEEP_CLR} mm on every flat face; the block is the envelope minus the receiver channel")
    v, _ = common(body, env.cut(e.rx_zone()))
    row("Electronics", "body inside the envelope outside the receiver zone", f"{v:.3f} mm3",
        "none: the rails and stop stay in the board's own zone", v < TOUCH)
    hw, y0, rz0, rz1 = e.RX_ZONE
    row("Electronics", "receiver zone the block must leave free (top centre)",
        f"x +/-{hw:.1f}, y {y0:.2f}..{e.KEEP_Y / 2:.0f}, z {rz0:.1f}..{rz1:.1f}; as a channel from the block's tail end",
        "", None, "where the coil and board sat in the confirmed layout; the coil itself is now outside the envelope")
    # every position of the block while it slides in from the front: channel-cut section behind
    # the receiver zone's nose end, full section in front of it
    swept = box(-e.KEEP_X / 2, e.KEEP_X / 2, -e.KEEP_Y / 2, e.KEEP_Y / 2, k0, e.Z_J + 60).cut(e.rx_zone(full_length=True))
    v, _ = common(body, swept)
    row("Electronics", "block slides in through the seal bore, past the coil and rails", f"{v:.3f} mm3 clash",
        "no clash", v < TOUCH, "bore 43 x 35 mm with 4 mm corners")
    d = gap(cap, env)
    row("Electronics", "plug's free end to the envelope", f"{d:.2f} mm", ">= 0.4 mm", d >= 0.4)
    d = gap(sensor, env)
    row("Electronics", "sensor rear to the envelope (cable + LED wire room)", f"{d:.1f} mm", ">= 6 mm", d >= 6.0,
        "put the sensor and LED connectors on the block's front face; keep ~20 mm of service loop")

    # ---- receiver coil and board
    v, c = common(coil, body)
    row("Receiver", "coil in its recess (crush ribs)", f"{v:.2f} mm3 of rib squeeze",
        "only the 6 crush ribs (0.1 mm each)", 0 < v < 2.0)
    d = gap(coil, env)
    row("Receiver", "coil to the envelope", f"{d:.2f} mm", ">= 0.2 mm (coil sits outside the envelope)", d >= 0.2)
    row("Receiver", "coil to the charging face", f"{e.COIL_SKIN:.1f} mm of PETG ({e.COIL_SKIN - e.CHARGE_MARK[2]:.1f} under the target ring)",
        "Adafruit: ~500 mA at 2-3 mm coil spacing, 100-200 mA up to 7 mm", e.COIL_SKIN <= 2.0)
    v, _ = common(board, body)
    row("Receiver", "board in its rails", f"{v:.3f} mm3 of friction-bump squeeze",
        "only the two 0.075 mm friction bumps", v < 0.5)
    d = gap(board, coil)
    row("Receiver", "board under the coil", f"{d:.2f} mm gap", ">= 0.2 mm", d >= 0.2)
    worst = 0.0
    for dz in (3.0, 8.0, 14.0, 20.0):
        v, _ = common(board.translate((0, 0, dz)), body)
        worst = max(worst, v)
    row("Receiver", "board slides in along the rails from the front", f"worst {worst:.2f} mm3 (friction bumps)",
        "only the friction bumps", worst < 0.5)
    v, _ = common(board, e.rx_zone())
    row("Receiver", "board inside the receiver zone", f"{100 * v / S(board).Volume():.0f} %", "100 %",
        abs(v - S(board).Volume()) < 1e-3)

    # ---- LED
    v, _ = common(led, cap)
    row("LED", "3 mm LED in its pocket", f"{v:.3f} mm3 clash", "no clash", v < TOUCH)
    cm = mesh(cap, 0.01, 0.1)
    loc, _, _ = cm.ray.intersects_location([[e.LED_X, e.LED_Y, e.Z_NOSE + 5]], [[0, 0, -1]])
    zs = np.sort(loc[:, 2])[::-1]
    window = zs[0] - zs[1] if len(zs) > 1 else float("nan")
    row("LED", "skin in front of the LED (outer wall unbroken)", f"{window:.2f} mm", "0.6-1.0 mm, continuous",
        0.6 <= window <= 1.0, "visible only through light or natural PETG")
    row("LED", "window clear of the washer and flange", f"{np.hypot(e.LED_X, e.LED_Y) - e.LED_BORE / 2 - e.S_NUT_D / 2:.2f} mm",
        ">= 1 mm", np.hypot(e.LED_X, e.LED_Y) - e.LED_BORE / 2 - e.S_NUT_D / 2 >= 1.0)
    d = gap(led, nut_i)
    row("LED", "LED rim and leads to the inner nut", f"{d:.2f} mm (d28 nut; {d - 0.25:.2f} to a d28.5 one)", ">= 1.0 mm",
        d - 0.25 >= 1.0, "leads exit into the nut chamber; first bend >= 2 mm below the base (Kingbright)")

    # ---- sensor interface
    for n, p in (("sensor body", sensor), ("front flange", nut_o), ("inner nut", nut_i), ("washer", washer),
                 ("cable stub", cable)):
        v, _ = common(cap, p)
        row("Sensor", f"{n} vs cap", f"{v:.3f} mm3 clash", "no clash", v < TOUCH)
    d = gap(sensor, cap)
    row("Sensor", "bulkhead hole", f"d{e.S_HOLE_D}; {d:.2f} mm round the d18.9 thread", "d19.6 kept", d > 0)
    loc, _, _ = cm.ray.intersects_location([[0, 12.0, e.Z_NOSE + 5]], [[0, 0, -1]])
    zs = np.sort(loc[:, 2])[::-1]
    bulk = zs[0] - zs[1]
    row("Sensor", "bulkhead between washer seat and nut seat", f"{bulk:.2f} mm", "6.0 mm", abs(bulk - 6.0) < 0.02)
    row("Sensor", "washer seat (flat nose face)", f"{2 * (e.NOSE_HX - e.NOSE_CH):.1f} x {2 * (e.NOSE_HY - e.NOSE_CH):.1f} mm flat",
        ">= d28 washer + 2 mm", min(e.NOSE_HX, e.NOSE_HY) - e.NOSE_CH >= e.W_OD / 2 + 2)
    row("Sensor", "inner-nut chamber round the d28 nut", f"{e.CHAMBER[1] - 14.25:.2f} mm (Y), {e.CHAMBER[0] - 14.25:.2f} mm (X)",
        ">= 1.5 mm to a worst-case d28.5 nut", e.CHAMBER[1] - 14.25 >= 1.5)
    ring_h = 2 * (e.PY - e.T_SEAL)
    proj = 28.5 * np.cos(np.radians(30)) + 5.0 * np.sin(np.radians(30))
    row("Sensor", "inner nut passes the plug ring when tilted 30 deg", f"{proj:.1f} mm vs {ring_h:.1f} mm ring",
        "fits", proj < ring_h - 0.3, "then start it on the thread with the sensor pulled ~6 mm forward")

    # ---- cap, seal, snaps
    v, _ = common(cap, body)
    row("Cap / body", "seated cap vs body", f"{v:.3f} mm3", "no clash", v < TOUCH)
    plug_only = S(cap).intersect(S(box(-40, 40, -40, 40, e.Z_P0 - 2, e.Z_J - 0.2)))
    d = gap(plug_only, body)
    row("Cap / body", "plug, tabs and bumps to the bore and pockets (seated)", f"{d:.2f} mm", ">= 0.15 mm", d >= 0.15)
    shift = (e.POCKET_Z[1] - e.BUMP_Z[0]) + 1.5
    v, c = common(cap.translate((0, 0, shift)), body)
    sols = c.Solids()
    depth = max(min(s.BoundingBox().xlen, s.BoundingBox().ylen) for s in sols) if sols else 0.0
    row("Cap / body", "pushing in: snap bumps ride on the bore", f"{len(sols)} contacts, {depth:.2f} mm deep",
        "4 contacts, = BUMP_H - CLR", len(sols) == 4 and abs(depth - (e.BUMP_H - e.CLR)) < 0.03)
    a_min = (e.Z_TAB - 0.2) - (e.BUMP_Z[1] - e.BUMP_H)
    eps = 1.5 * e.T_TAB * (e.BUMP_H - e.CLR) / a_min ** 2
    row("Cap / body", "snap tab root strain while pushing in", f"{100 * eps:.2f} % (~{E_PETG * eps:.0f} MPa)",
        "<= 1.5 %", eps <= 0.015)
    v, _ = common(gasket, cap)
    row("Seal", "gasket in the plug groove", f"{v:.3f} mm3 clash", "no clash", v < TOUCH)
    v, c = common(gasket, body)
    bb = c.BoundingBox()
    row("Seal", "lip against the bore (intended squeeze)", f"{v:.1f} mm3, {e.LIP_U - e.CLR:.1f} mm radial",
        "on the straight bore, clear of the rim lead-in", v > 0 and bb.zmax < e.Z_J - e.RIM_CH)
    d = gap(e.sweep_profile(e.groove_profile()), e.cap_hollow())
    row("Seal", "plug wall under the gasket groove", f"{d:.2f} mm", ">= 1.2 mm", d >= 1.2 - 1e-3)

    # ---- centred pivot and the cap
    row("Pivot", "pivot axis position", f"z {e.PIV_Z:.2f} of {e.Z_NOSE:.2f} (x = 0)",
        "halfway from tail to front plastic face, centred across", abs(e.PIV_Z - e.Z_NOSE / 2) < 1e-9)
    row("Pivot", "dovetail slot end to the seal bore", f"{e.H_N - e.KEEP_CLR - e.DT_Z1:.1f} mm",
        ">= 1 mm (22 mm tongue)", e.H_N - e.KEEP_CLR - e.DT_Z1 >= 1.0)
    yc = e.Y_HEAD - (e.GAP + e.TOP_T + e.CH_T + e.SEP_T + e.STRAP_T / 2)
    strap = box(-60, 60, yc - 1.0, yc + 1.0, e.PIV_Z - 10, e.PIV_Z + 10)
    worst, n = 0.0, 0
    for phi in (-45, -40, -20, 0, 20, 40, 45):
        for dz in (0, 5, 10, 15, 20):
            cp = e.rotate_pod_parts(cap.translate((0, 0, dz)), phi)
            for other in (base, puck, strap):
                v, _ = common(cp, other)
                worst = max(worst, v)
                n += 1
    row("Pivot", "cap opening path (0-20 mm out) vs base, puck and strap, -45..+45 deg",
        f"worst {worst:.3f} mm3 over {n} cases", "no clash", worst < TOUCH)
    v, _ = common(cap.translate((0, 0, e.Z_J - e.Z_P0 + 0.5)), body)
    row("Pivot", "cap free of the body once pulled out", f"{e.Z_J - e.Z_P0 + 0.5:.1f} mm travel, {v:.3f} mm3",
        "no contact", v < TOUCH)
    bmax = S(base).BoundingBox().zmax
    row("Pivot", "grip on the cap: base ends behind the joint", f"{e.Z_J - bmax:.1f} mm", ">= 8 mm", e.Z_J - bmax >= 8)
    v, c = common(puck, body)
    bb = c.BoundingBox() if v > 0 else None
    row("Pivot", "puck tongue in the dovetail (wedge lock)",
        f"{v:.2f} mm3" + (f" at z {bb.zmin:.1f}-{bb.zmax:.1f}" if bb else ""),
        "contact only at the slot's narrowing end", v < 2.0 and (bb is None or bb.zmin > e.DT_Z1 - e.DT_WEDGE_L))
    worst = 0.0
    for phi in e.DETENTS:
        v, _ = common(e.rotate_pod_parts(puck, phi), base)
        worst = max(worst, v)
    row("Pivot", "hub vs strap base at every detent (-40..+40 by 10)", f"worst {worst:.3f} mm3", "no clash", worst < TOUCH)
    v5, _ = common(e.rotate_pod_parts(puck, 5), base)
    row("Pivot", "between detents (5 deg): nub rides on the hub", f"{v5:.2f} mm3", "> 0 (the click)", v5 > 0)
    dmin = 1e9
    for phi in range(-45, 46, 5):
        for p in (body, cap, coil, board):
            dmin = min(dmin, gap(e.rotate_pod_parts(p, phi), base))
    row("Pivot", "pod to strap base over -45..+45 deg", f"min {dmin:.2f} mm", f">= {e.GAP - 0.01:.2f} mm",
        dmin >= e.GAP - 0.01)

    # ---- strap
    v, _ = common(strap, base)
    d = gap(strap, base)
    row("Strap", "20 x 2 mm goggle strap through the tunnel", f"{v:.3f} mm3 clash, {d:.2f} mm clear",
        "slides freely", v < TOUCH and d >= 0.5, f"tunnel {e.STRAP_W:.0f} x {e.STRAP_T:.0f} mm clear")
    thick = box(-60, 60, yc - 2.4, yc + 2.4, e.PIV_Z - 10, e.PIV_Z + 10)
    v, _ = common(thick, base)
    row("Strap", "a 20 x 4.8 mm strap still passes", f"{v:.3f} mm3 clash", "no clash", v < TOUCH)

    # ---- chest-strap mount (alternative base; same pod and puck)
    chest = e.build_chest_base()
    s = S(chest)
    ns = len(chest.solids().vals())
    row("Chest mount", "chest base: valid, one solid", f"valid={s.isValid()}, solids={ns}, {s.Volume() / 1000:.2f} cm3 "
        f"({PETG * s.Volume() / 1000:.0f} g)", "valid, 1 solid", s.isValid() and ns == 1)
    chm = mesh(chest, 0.02, 0.1)
    p_ch, n_ch = e.chest_plane()
    dist = (chm.triangles_center - p_ch) @ n_ch
    on = (np.abs(dist) < 0.05) & (chm.face_normals @ n_ch > 0.99)
    nn = (chm.face_normals[on] * chm.area_faces[on, None]).sum(0)
    nn /= np.linalg.norm(nn)
    tilt = np.degrees(np.arcsin(abs(nn[2])))
    row("Chest mount", "sonar tilt away from the chest (measured on the base's chest face)", f"{tilt:.2f} deg",
        f"{e.CHEST_TILT:.0f} deg, nose away from the chest", abs(tilt - e.CHEST_TILT) < 0.2 and nn[2] < 0)
    worst = 0.0
    for phi in e.DETENTS:
        v, _ = common(e.rotate_pod_parts(puck, phi), chest)
        worst = max(worst, v)
    v5, _ = common(e.rotate_pod_parts(puck, 5), chest)
    row("Chest mount", "same puck: hub vs chest base at every detent / between detents",
        f"worst {worst:.3f} mm3 / {v5:.2f} mm3 at 5 deg", "no clash at the clicks; the nub rides between",
        worst < TOUCH and v5 > 0)
    dmin = 1e9
    for phi in range(-45, 46, 15):
        for p in (body, cap, coil, board):
            dmin = min(dmin, gap(e.rotate_pod_parts(p, phi), chest))
    row("Chest mount", "pod to chest base over -45..+45 deg", f"min {dmin:.2f} mm", f">= {e.GAP - 0.01:.2f} mm",
        dmin >= e.GAP - 0.01)
    yc2 = e.Y_HEAD - (e.GAP + e.TOP_T + e.CH_T + e.SEP_T + e.CHEST_STRAP_T / 2)
    cstrap = box(-70, 70, yc2 - 1.0, yc2 + 1.0, e.PIV_Z - 17.5, e.PIV_Z + 17.5)
    v, _ = common(cstrap, chest)
    d = gap(cstrap, chest)
    row("Chest mount", "35 x 2 mm elastic chest strap through the tunnel", f"{v:.3f} mm3 clash, {d:.2f} mm clear",
        "slides freely", v < TOUCH and d >= 0.4, f"tunnel {e.CHEST_STRAP_W:.0f} x {e.CHEST_STRAP_T} mm clear")
    worst = 0.0
    for phi in (-45, 0, 45):
        for dz in (0, 10, 20):
            cp = e.rotate_pod_parts(cap.translate((0, 0, dz)), phi)
            for other in (chest, cstrap):
                worst = max(worst, common(cp, other)[0])
    bz = S(chest).BoundingBox().zmax
    row("Chest mount", "cap opening path vs chest base and strap; grip behind the joint",
        f"worst {worst:.3f} mm3; {e.Z_J - bz:.1f} mm of cap clear of the base", "no clash; >= 8 mm", worst < TOUCH and e.Z_J - bz >= 8)
    off = lambda q: -np.dot(np.array(q, dtype=float) - p_ch, n_ch)
    row("Chest mount", "off the chest (outer face at the pivot / sensor face / tail end)",
        f"{off((0, e.SY, e.PIV_Z)):.1f} / {off((0, 0, z_face)):.1f} / {off((0, e.SY, 0)):.1f} mm", "", None,
        "the tilt lifts the nose and drops the tail")
    t = np.radians(e.CHEST_TILT)
    row("Chest mount", "where the tilted beam meets the pool floor (chest 0.3 m deep)",
        f"{(1.2 - 0.3) / np.sin(t):.1f} m in a 1.2 m pool, {(2.0 - 0.3) / np.sin(t):.1f} m in a 2 m pool; "
        f"it reaches the wall {3.0 * np.tan(t) * 100:.0f} cm deeper at 3 m",
        "beyond the 3.0 m outer alert zone", (1.2 - 0.3) / np.sin(t) > 3.5,
        "in backstroke the same tilt points up toward the surface, which also echoes")
    pr = mesh(e.build_chest_base_local(), 0.02, 0.1)        # print pose: pod side down, local z up
    nz, cz = pr.face_normals[:, 2], pr.triangles_center[:, 2]
    down = (nz < -1e-6) & (cz > e.GAP + 0.3)
    ang = np.degrees(np.arcsin(np.clip(-nz[down], 0, 1)))
    sloped = ang[ang < 89.0]
    row("Printing", "chest base, pod side down: overhangs", f"steepest non-bridge {sloped.max():.0f} deg",
        "<= 56 deg; bridges over the hub chamber (~25 mm) and the strap tunnel (36 mm)", sloped.max() <= 56.0)

    # ---- body wall thickness (logo included)
    bm = mesh(body_logo, 0.01, 0.1)
    im = mesh(e.body_cavity().union(e.coil_recess()), 0.01, 0.1)
    _, d_face, _ = trimesh.proximity.ProximityQuery(im).on_surface(bm.triangles_center)
    inner_face = d_face < 0.05
    rim = bm.triangles_center[:, 2] > e.Z_J - 1.0
    # the rails, wedge, crush ribs and block stops are not pressure walls: leave their faces out of both sides
    feat = mesh(e.board_rails().union(e.coil_ribs()).union(e.stop_pads()), 0.01, 0.1)
    _, d_feat, _ = trimesh.proximity.ProximityQuery(feat).on_surface(bm.triangles_center)
    feat_face = d_feat < 0.05
    in_mesh = bm.submesh([np.where(inner_face & ~rim & ~feat_face)[0]], append=True)
    out_mesh = bm.submesh([np.where(~inner_face & ~feat_face)[0]], append=True)
    ins, _ = trimesh.sample.sample_surface_even(in_mesh, 150000)
    ins = ins[ins[:, 2] < e.Z_J - e.RIM_CH - 0.8]
    outs, _ = trimesh.sample.sample_surface_even(out_mesh, 400000)
    th, _ = cKDTree(outs).query(ins)
    pq_out = trimesh.proximity.ProximityQuery(out_mesh)
    zones = [("tail fairing", ins[:, 2] < e.TAIL_L + 0.5),
             ("over the coil (charging skin)", (np.hypot(ins[:, 0], ins[:, 2] - e.COIL_ZC) < e.COIL_OD / 2 + 0.5)
              & (ins[:, 1] > e.CY + 0.1)),
             ("walls round the electronics", (ins[:, 2] >= e.TAIL_L + 0.5) & (ins[:, 2] < e.H_N)
              & ~((np.hypot(ins[:, 0], ins[:, 2] - e.COIL_ZC) < e.COIL_OD / 2 + 0.5) & (ins[:, 1] > e.CY + 0.1))),
             ("seal bore + snap pockets", ins[:, 2] >= e.H_N)]
    for name, sel in zones:
        idx = np.where(sel)[0]
        cand = idx[np.argsort(th[idx])[:1500]]
        _, te, _ = pq_out.on_surface(ins[cand])
        i = int(np.argmin(te))
        x, y, z = ins[cand[i]]
        row("Walls", f"thinnest: {name}", f"{te[i]:.2f} mm at ({x:.1f}, {y:.1f}, {z:.1f})", ">= 1.2 mm", te[i] >= 1.2 - 1e-3)

    # ---- printing
    cpm = mesh(cap, 0.01, 0.1)
    cpm.apply_transform(trimesh.transformations.rotation_matrix(np.pi, [1, 0, 0]))
    cpm.apply_translation([0, 0, -cpm.bounds[0][2]])
    a_max, a50 = steepest(cpm)
    row("Printing", "nose cap, nose-down: steepest overhang (worst 1 mm2)", f"{a_max:.0f} deg; {a50:.0f} mm2 past 50 deg",
        "<= 56 deg, no supports", a_max <= 56.0)
    nz, cz = bm.face_normals[:, 2], bm.triangles_center[:, 2]
    down = (nz < -1e-6) & (cz > 0.6)
    ang = np.degrees(np.arcsin(np.clip(-nz[down], 0, 1)))
    steep = down.copy()
    steep[down] = ang > 56.0
    a = bm.area_faces[steep].sum()
    row("Printing", "body, tail-down: faces steeper than 56 deg", f"{a:.0f} mm2",
        "short bridges only", None,
        "tops of the 1.5 mm coil recess, its lead notch, the 2.5 mm dovetail end, the 0.6 mm logo and 0.3 mm target ring")

    # ---- hydrodynamic shape (geometry only: no flow simulation)
    bx, by, br, _ = e.body_section()
    sec = mesh(body, 0.02, 0.1).section(plane_origin=[0, 0, e.TAIL_END_CH + 0.05], plane_normal=[0, 0, 1])
    end_area = sum(Polygon(p.exterior.coords).area for p in sec.to_2D()[0].polygons_full)
    full = rr_area(bx, by, br)
    row("Hydro", "tail end (wake) area", f"{end_area:.0f} mm2 = {100 * end_area / full:.0f} % of the {full:.0f} mm2 section",
        "smaller than the blunt tail's", end_area < BLUNT_END,
        f"blunt-tail refined: {BLUNT_END:.0f} mm2 flat end behind a 3 mm 45-degree chamfer, i.e. the flow saw the full section")
    nm = mesh(e.nose_solid(), 0.005, 0.05)
    a_j = surface_angles(nm, e.Z_J + 0.02, e.Z_J + 0.25, step=0.2)[0]
    ang = surface_angles(nm, e.Z_J + 0.05, e.Z_NOSE - e.NOSE_CH - 0.05)
    row("Hydro", "nose: angle to the axis at the cap joint (first 0.2 mm) / steepest", f"{a_j:.1f} deg / {ang.max():.0f} deg",
        "no crease (< 8 deg at the joint), <= 50 deg", a_j < 8 and ang.max() <= 50,
        "the slope then grows smoothly; steepest at the face corners; the cap prints nose-down")
    tmh = mesh(e.tail_outer(), 0.005, 0.05)
    a_j = surface_angles(tmh, e.TAIL_L - 0.02, e.TAIL_L - 0.25, step=0.2)[0]
    ang = surface_angles(tmh, e.TAIL_L - 0.05, 0.05)
    row("Hydro", "tail: angle to the axis where it leaves the body (first 0.2 mm) / steepest", f"{a_j:.1f} deg / {ang.max():.0f} deg",
        "no crease (< 8 deg at the junction), <= 50 deg", a_j < 8 and ang.max() <= 50,
        "gentle where the flow has to stay attached; steepest only at the truncated end")
    d_eq = 2 * np.sqrt(full / np.pi)
    row("Hydro", "slenderness L/D (equivalent diameter)", f"{e.Z_NOSE / d_eq:.2f} ({z_face / d_eq:.2f} with the sensor), "
        f"D = {d_eq:.1f} mm", "", None, f"blunt-tail refined: {80.8 / d_eq:.2f}")
    row("Hydro", "strap base plan", f"ellipse {2 * e.BASE_HX:.0f} x {2 * e.BASE_HY:.0f} mm, long axis along the flow",
        "", None, "was a 31 x 31 rounded square")

    # ---- size
    pod_area = rr_area(bx, by, br)
    off_head = e.SY - (e.Y_HEAD - (e.GAP + e.TOP_T + e.CH_T + e.SEP_T + e.STRAP_T + e.SKIN))
    size = dict(width=2 * e.SX, height=2 * e.SY + e.HEAD_EXT, length=e.Z_NOSE, length_sensor=z_face,
                off_head=off_head, frontal=pod_area)
    labels = dict(width="width (across)", height="height (pod only)", length="length, tail to front plastic face",
                  length_sensor="length with the sensor", off_head="height off the head with the strap base",
                  frontal="frontal area, pod only (mm2)")
    for k, label in labels.items():
        comp = ", ".join(f"{n}: {p[k]:.1f} ({100 * (size[k] / p[k] - 1):+.0f} %)" for n, p in PREV.items())
        row("Size", label, f"{size[k]:.1f}  [{comp}]", "", None)
    fa = frontal_area([mesh(p, 0.05, 0.3) for p in (body, cap, puck, base, sensor, nut_o, washer)])
    row("Size", "frontal area, whole assembly incl. base and sensor (mm2)", f"{fa:.0f}", "", None)
    hollow = e.body_cavity().union(e.cap_hollow())
    air = S(hollow).cut(S(cap)).cut(S(gasket)).cut(S(sensor)).cut(S(nut_i)).cut(S(cable)).cut(S(led))
    air = air.intersect(S(box(-40, 40, -40, 40, -1, e.Z_NOSE - e.NOSE_WALL)))
    m_print = PETG * (vols["body"] + vols["cap"] + vols["puck"] + vols["base"]) / 1000 + \
        TPU * (vols["gasket"] + vols["washer"]) / 1000
    v_disp = (sum(vols.values()) + air.Volume()) / 1000
    row("Size", "free air inside, closed (sensor in, electronics out)", f"{air.Volume() / 1000:.0f} mL", "", None,
        "the 50 x 40 x 32 envelope is 64 mL of it")
    row("Size", "printed mass", f"{m_print:.0f} g (solid PETG {PETG}, TPU {TPU} g/cm3)", "", None,
        "compact: 105 g, Reider's: about 164 g")
    row("Size", "lift in fresh water before sensor and electronics", f"{v_disp - m_print:+.0f} g", "", None)

    ok = all(r["status"] != "FAIL" for r in rows)
    json.dump(dict(all_pass=ok, rows=rows, size=size), open(os.path.join(OUT, "verification.json"), "w"), indent=1)
    lines = ["# Refined test pod: fit checks", "",
             f"Generated by `verify.py` from `aquatap_test_enclosure.py`. **{'All checks pass' if ok else 'SOME CHECKS FAIL'}.**",
             "", "| Group | Check | Result | Requirement | Status |", "|---|---|---|---|---|"]
    for r in rows:
        note = f" ({r['note']})" if r["note"] else ""
        lines.append(f"| {r['group']} | {r['check']} | {r['value']}{note} | {r['requirement']} | {r['status']} |")
    open(os.path.join(OUT, "verification.md"), "w", encoding="utf-8").write("\n".join(lines) + "\n")
    print(f"{'ALL PASS' if ok else 'FAILURES'} in {time.time() - t0:.0f} s")


if __name__ == "__main__":
    main()
