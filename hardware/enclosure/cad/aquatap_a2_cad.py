"""AquaTap Concept A2 - solid-body CAD (CadQuery / OpenCascade). Units: mm.

Coordinate frame (pod frame): +X runs from the transducer nose (x=0) to the tail,
+Z is up out of the head, the pivot axis is the vertical line through (XP, 0).

Usage:  python aquatap_a2_cad.py <out_dir>
Writes: <out_dir>/AquaTap_A2_assembly.step   (assembled, named + coloured parts)
        <out_dir>/AquaTap_A2_exploded.step   (same parts, exploded)
        <out_dir>/parts/<part>.step          (one file per part)
        <out_dir>/stl/<part>.stl            (preview meshes, assembled + exploded)
        <out_dir>/report.json               (volumes, mass estimate, interference check)
"""
import json
import math
import os
import sys

import cadquery as cq
from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeVertex
from OCP.BRepOffsetAPI import BRepOffsetAPI_ThruSections
from OCP.gp import gp_Pnt

V = cq.Vector

# ------------------------------------------------------------------ parameters
L = 52.0            # pod length
XP = 22.0           # pivot position along the pod
T = 1.4             # nominal wall thickness
Z_SPLIT = 2.0       # top shell / base plate parting plane
WIN_R = 6.25        # acoustic window radius (12.5 mm)
PORT_R = 6.35       # port bore in the front wall
BEZEL_RO, BEZEL_RI = 6.65, 5.85
ZC = 8.9            # transducer axis height
GASKET_Z = (1.4, 2.15)   # gasket sits in a 0.6 mm groove, 0.15 mm squeeze

# strap base
B_X, B_Y, B_H = 28.0, 38.0, 7.5
B_TOP = -0.45
B_BOT = B_TOP - B_H
TUNNEL_Z = (-5.4, -3.2)
TUNNEL_W = 11.0
RECESS_R, RECESS_BOT = 9.8, -2.1
GROOVE_R, GROOVE_TOP = 10.45, -1.45
TICK_R = 16.6
DETENT_STEP, DETENT_N = 10, 4     # +/-40 deg in 10 deg steps

# pod hub (snaps into the base recess)
HUB_R, HUB_BOT = 9.6, -1.95
LIP_R, LIP_TOP = 10.25, -1.55


def profile(x):
    """Outer section parameters at station x: half-width, height above / depth below z0, z0."""
    u = x / L
    if u < 0.28:
        e = math.sin(math.pi / 2 * u / 0.28)
        w = 13 * (0.92 + 0.08 * e)
        hu = 14.0 * (0.95 + 0.05 * e)
    else:
        t = (u - 0.28) / 0.72
        w = 13 * (1 - 0.5 * t ** 1.6)
        hu = 14.0 * (1 - 0.58 * t ** 1.3)
    hd = 4.5 - 2.5 * u
    z0 = hd
    rf, rlen = 0.86, 3.5
    if x < rlen:
        k = rf + (1 - rf) * math.sqrt(max(0, 1 - ((rlen - x) / rlen) ** 2))
        w, hu, hd = w * k, hu * k, hd * k
    rr = 9.0
    if x > L - rr:
        k = math.sqrt(max(0.0, 1 - ((x - (L - rr)) / rr) ** 2))
        w, hu, hd = w * k, hu * k, hd * k
    return w, hu, hd, z0


def sgnpow(v, e):
    return math.copysign(abs(v) ** e, v)


def section(x, off, n_up=2.6, n_dn=8.0, N=36):
    w, hu, hd, z0 = profile(x)
    w, hu, hd = w - off, hu - off, hd - off
    pts = []
    for i in range(N):
        th = 2 * math.pi * i / N
        c, s = math.cos(th), math.sin(th)
        n = n_up if s >= 0 else n_dn
        pts.append(V(x, w * sgnpow(c, 2 / n), z0 + (hu if s >= 0 else hd) * sgnpow(s, 2 / n)))
    e = cq.Edge.makeSpline(pts, periodic=True)
    return cq.Wire.assembleEdges([e]), (w, hu, hd, z0)


def body(off=0.0, n_sec=20):
    """Loft of the pod body, offset inward by `off` (0 = outer skin)."""
    x0 = off
    # last station where the offset section is still >= 0.35 mm in every direction
    x1 = L - 0.6
    while x1 > x0:
        w, hu, hd, _ = profile(x1)
        if min(w, hu, hd) - off >= 0.35:
            break
        x1 -= 0.1
    xs = [x0 + (x1 - x0) * (1 - math.cos(math.pi * i / (n_sec - 1))) / 2 for i in range(n_sec)]
    ts = BRepOffsetAPI_ThruSections(True, False, 1e-6)
    last = None
    for x in xs:
        wre, last = section(x, off)
        ts.AddWire(wre.wrapped)
    w, hu, hd, z0 = last
    tail = gp_Pnt(x1 + min(1.2, (L - off) - x1), 0, z0 + (hu - hd) / 2)
    ts.AddVertex(BRepBuilderAPI_MakeVertex(tail).Vertex())
    ts.CheckCompatibility(False)
    ts.Build()
    return cq.Shape.cast(ts.Shape()).Solids()[0]


def box(x0, x1, y0, y1, z0, z1):
    return cq.Solid.makeBox(x1 - x0, y1 - y0, z1 - z0, V(x0, y0, z0))


def cyl_x(r, x0, x1, y=0.0, z=ZC):
    return cq.Solid.makeCylinder(r, x1 - x0, V(x0, y, z), V(1, 0, 0))


def cyl_z(r, z0, z1, x=XP, y=0.0):
    return cq.Solid.makeCylinder(r, z1 - z0, V(x, y, z0), V(0, 0, 1))


def top_z(x):
    w, hu, hd, z0 = profile(x)
    return z0 + hu


def bot_z(x):
    w, hu, hd, z0 = profile(x)
    return z0 - hd


# ------------------------------------------------------------------ pod shells
print('lofting body...')
OUTER = body(0.0)
INNER = body(T)
HOLLOW = OUTER.cut(INNER)
BIG = 200

def outline(off, z, step=0.25, n_dn=8.0):
    """2-D outline of the body offset `off` cut at height z (z below the section centre)."""
    pts_up = []
    x = off
    while x < L:
        w, hu, hd, z0 = profile(x)
        wo, hdo = w - off, hd - off
        if hdo > 0 and wo > 0:
            rel = (z0 - z) / hdo
            if rel < 1:
                pts_up.append((x, wo * (1 - max(rel, 0) ** n_dn) ** (1 / n_dn)))
        x += step
    pts_up = pts_up[::4] + [pts_up[-1]]
    pts = pts_up + [(px, -py) for px, py in reversed(pts_up[:-1])]
    # one smooth spline from the front-left corner round the tail to the front-right corner, closed by a line at the nose
    return (cq.Workplane('XY', origin=(0, 0, GASKET_Z[0])).moveTo(*pts[0])
            .spline(pts[1:], includeCurrent=True).close())


zg = sum(GASKET_Z) / 2
gasket = (outline(0.35, zg).extrude(GASKET_Z[1] - GASKET_Z[0]).val()
          .cut(outline(1.05, zg).extrude(GASKET_Z[1] - GASKET_Z[0]).val()))

# --- top shell (cup)
top = HOLLOW.intersect(box(-10, 70, -40, 40, Z_SPLIT, 60))
top = top.cut(cyl_x(PORT_R, -2, T + 0.3))                    # transducer port
xl = 41.0
top = top.cut(cyl_z(0.95, top_z(xl) - 4, top_z(xl) + 2, x=xl))  # LED light-pipe hole
# tactile chevron (points at the transducer) and three dots
xa = 11.0
zt = top_z(xa)
chev_pts = [(0, 0), (4.2, 4.0), (5.8, 4.0), (2.0, 0), (5.8, -4.0), (4.2, -4.0)]
chev = (cq.Workplane('XY', origin=(xa - 2.6, 0, zt - 1.2)).polyline(chev_pts).close()
        .extrude(1.9).edges('|Z').fillet(0.3).val())
top = top.fuse(chev.intersect(OUTER.fuse(box(-10, 70, -40, 40, zt - 1.3, zt + 0.7))))
for xx in (17.5, 20.1, 22.7):
    dot = cq.Workplane('XY').sphere(0.95).val().translate(V(xx, 0, top_z(xx) - 0.3))
    top = top.fuse(dot)
top = top.clean()

# --- base plate (floor, gasket groove, hub, pogo holes, index pointers)
plate = HOLLOW.intersect(box(-10, 70, -40, 40, -10, Z_SPLIT))
plate = plate.cut(gasket)
hub = cyl_z(HUB_R, HUB_BOT, 0.6).fuse(cyl_z(LIP_R, HUB_BOT, LIP_TOP))
for a in (90, 270):  # detent nubs that click into the base notches
    r = HUB_R + 0.15
    hub = hub.fuse(cyl_z(0.42, -1.35, -0.55, x=XP + r * math.cos(math.radians(a)), y=r * math.sin(math.radians(a))))
hub = hub.cut(INNER)                                          # don't intrude into the cavity
plate = plate.fuse(hub)
w_p = profile(XP)[0]
for sy in (-1, 1):
    cone = cq.Solid.makeCone(0.9, 0.0, 2.2, V(XP, sy * (w_p - 0.3), 0.9), V(0, sy, 0))
    plate = plate.fuse(cone)
XC = 45.5
for yy in (-2.6, 2.6):
    plate = plate.cut(cyl_z(1.12, -2, 4, x=XC, y=yy))
plate = plate.clean()

# ------------------------------------------------------------------ strap base (TPE)
print('strap base...')
sb = (cq.Workplane('XY').box(B_X, B_Y, B_H).edges('|Z').fillet(6.0)
      .faces('>Z').edges().fillet(1.2).faces('<Z').edges().fillet(1.2)
      .val().translate(V(XP, 0, B_BOT + B_H / 2)))
# concave underside to sit on the head (curves along the strap)
sb = sb.cut(cq.Solid.makeCylinder(75, 60, V(XP - 30, 0, B_BOT + 1.0 - 75), V(1, 0, 0)))
tun = (cq.Workplane('XY').box(TUNNEL_W, 80, TUNNEL_Z[1] - TUNNEL_Z[0]).edges('|Y').fillet(0.6)
       .val().translate(V(XP, 0, sum(TUNNEL_Z) / 2)))
sb = sb.cut(tun)
sb = sb.cut(cyl_z(RECESS_R, RECESS_BOT, B_TOP + 1))
sb = sb.cut(cyl_z(GROOVE_R, RECESS_BOT, GROOVE_TOP))
for base_a in (90, 270):
    for kk in range(-DETENT_N, DETENT_N + 1):
        a = math.radians(base_a + kk * DETENT_STEP)
        sb = sb.cut(cyl_z(0.5, GROOVE_TOP, B_TOP + 1, x=XP + RECESS_R * math.cos(a), y=RECESS_R * math.sin(a)))
        major = kk == 0
        ln, wd = (3.4, 0.95) if major else (2.2, 0.6)
        tick = (cq.Workplane('XY').box(wd, ln, 1.2).edges('|Z').fillet(0.25).val()
                .rotate(V(0, 0, 0), V(0, 0, 1), math.degrees(a) - 90)
                .translate(V(XP + TICK_R * math.cos(a), TICK_R * math.sin(a), B_TOP + 0.15)))
        sb = sb.fuse(tick)
sb = sb.clean()

# ------------------------------------------------------------------ front stack
bezel = cyl_x(BEZEL_RO, -0.8, 0.0).cut(cyl_x(BEZEL_RI, -1, 1))
window = cyl_x(WIN_R, 0.0, T)
oring = cq.Solid.makeTorus(6.75, 0.35, V(T + 0.35 + 0.01, 0, ZC), V(1, 0, 0))
xdcr = cyl_x(5.8, T + 0.05, 8.0).fuse(cyl_x(7.2, T + 0.72, T + 1.32))

# ------------------------------------------------------------------ internals
pcb = box(8.5, 34.0, -8.0, 8.0, 6.0, 7.0)
parts_pcb = {
    'nrf52840_module': box(11.0, 21.0, -6.0, 4.0, 7.0, 8.8),
    'ultrasonic_afe': box(23.0, 27.0, 1.5, 5.5, 7.0, 7.9),       # TUSS4470-class, 4x4 QFN
    'haptic_driver': box(23.5, 26.0, -5.5, -3.0, 7.0, 7.9),
    'imu': box(28.5, 31.0, 1.5, 4.0, 7.0, 7.9),
    'charger': box(28.5, 31.5, -5.0, -2.0, 7.0, 7.9),
}
lipo = (cq.Workplane('XY').box(23.0, 15.6, 3.8).edges('|Z').fillet(1.2).edges('not |Z').fillet(0.8)
        .val().translate(V(9.5 + 11.5, 0, 1.55 + 1.9)))
lra = cyl_z(4.0, 1.55, 4.75, x=40.0)
pogo = [cyl_z(1.1, -0.15, 3.0, x=XC, y=yy).fuse(cyl_z(1.5, 1.75, 2.45, x=XC, y=yy)) for yy in (-2.6, 2.6)]
led = cyl_z(0.9, top_z(xl) - 3.2, top_z(xl) + 0.05, x=xl)

# ------------------------------------------------------------------ assembly table
WHITE = (0.95, 0.96, 0.95)
TEAL = (0.05, 0.55, 0.58)
DARK = (0.10, 0.12, 0.13)
GREY = (0.24, 0.27, 0.29)
METAL = (0.75, 0.77, 0.80)
GOLD = (0.85, 0.68, 0.30)
GREEN = (0.07, 0.30, 0.18)
BLACK = (0.06, 0.06, 0.06)

# name: (shape, colour, explode offset, material, density g/cm3 or fixed mass g)
P = {
    'pod_top_shell':     (top, WHITE, (0, 0, 32), 'PC/ABS', 1.15),
    'led_light_pipe':    (led, (0.75, 0.95, 1.0), (0, 0, 46), 'clear PC', 1.2),
    'pod_base_plate':    (plate, TEAL, (0, 0, -14), 'PC/ABS', 1.15),
    'gasket':            (gasket, BLACK, (0, 0, -5), 'silicone', 1.15),
    'bezel':             (bezel, GREY, (-34, 0, 0), 'PC/ABS', 1.15),
    'acoustic_window':   (window, DARK, (-27, 0, 0), 'urethane', 1.1),
    'xdcr_oring':        (oring, BLACK, (-20, 0, 0), 'silicone', 1.15),
    'transducer_200khz': (xdcr, GREY, (-12, 0, 0), 'piezo assy', '3.0'),
    'pcb':               (pcb, GREEN, (0, 0, 18), 'FR4', 1.9),
    'lipo':              (lipo, METAL, (0, 0, 9), 'Li-Po ~120 mAh', '3.0'),
    'lra':               (lra, METAL, (0, 0, 13), 'LRA', '1.0'),
    'pogo_pin_1':        (pogo[0], GOLD, (0, 0, -7), 'brass', '0.1'),
    'pogo_pin_2':        (pogo[1], GOLD, (0, 0, -7), 'brass', '0.1'),
    'strap_base':        (sb, TEAL, (0, 0, -32), 'TPE 70A', 1.1),
}
for k, s in parts_pcb.items():
    P[k] = (s, METAL if k == 'nrf52840_module' else BLACK, (0, 0, 18), 'component', '0.15')


def build_assy(exploded):
    a = cq.Assembly(name='AquaTap_A2' + ('_exploded' if exploded else ''))
    for name, (shp, col, off, mat, dens) in P.items():
        loc = cq.Location(V(*off)) if exploded else cq.Location()
        a.add(shp, name=name, loc=loc, color=cq.Color(*col))
    return a


def main(out):
    os.makedirs(f'{out}/parts', exist_ok=True)
    os.makedirs(f'{out}/stl/assembled', exist_ok=True)
    os.makedirs(f'{out}/stl/exploded', exist_ok=True)
    rep = {'parts': {}, 'interference_mm3': {}}
    total = 0.0
    for name, (shp, col, off, mat, dens) in P.items():
        assert shp.isValid(), name
        vol = shp.Volume()
        mass = float(dens) if isinstance(dens, str) else vol / 1000 * dens
        total += mass
        bb = shp.BoundingBox()
        rep['parts'][name] = {'material': mat, 'volume_mm3': round(vol, 1), 'mass_g': round(mass, 2),
                              'bbox_mm': [round(bb.xlen, 2), round(bb.ylen, 2), round(bb.zlen, 2)],
                              'solids': len(shp.Solids())}
        cq.exporters.export(cq.Workplane().add(shp), f'{out}/parts/{name}.step')
        cq.exporters.export(cq.Workplane().add(shp), f'{out}/stl/assembled/{name}.stl', tolerance=0.02, angularTolerance=0.15)
        cq.exporters.export(cq.Workplane().add(shp.translate(V(*off))), f'{out}/stl/exploded/{name}.stl',
                            tolerance=0.02, angularTolerance=0.15)
    rep['mass_total_g'] = round(total, 1)
    for ex in (False, True):
        fn = f'{out}/AquaTap_A2_{"exploded" if ex else "assembly"}.step'
        assy = build_assy(ex)
        try:
            assy.export(fn)
        except Exception:
            assy.save(fn)
        print('wrote', fn, flush=True)
    json.dump(rep, open(f'{out}/report.json', 'w'), indent=1)

    def overlap(a, b, m=0.05):
        A, B = a.BoundingBox(), b.BoundingBox()
        return (A.xmin < B.xmax + m and B.xmin < A.xmax + m and A.ymin < B.ymax + m and B.ymin < A.ymax + m
                and A.zmin < B.zmax + m and B.zmin < A.zmax + m)
    names = list(P)
    for i in range(len(names)):
        for j in range(i + 1, len(names)):
            a, b = P[names[i]][0], P[names[j]][0]
            if not overlap(a, b):
                continue
            try:
                v = a.intersect(b).Volume()
            except Exception:
                v = -1
            print('pair', names[i], names[j], round(v, 3), flush=True)
            if abs(v) > 1e-3:
                rep['interference_mm3'][f'{names[i]} x {names[j]}'] = round(v, 3)
    rep['interference_note'] = 'pod_top_shell x gasket is the intended 0.15 mm gasket squeeze; any other entry is a clash'
    json.dump(rep, open(f'{out}/report.json', 'w'), indent=1)
    json.dump(rep, open(f'{out}/report.json', 'w'), indent=1)
    print(json.dumps(rep, indent=1))


if __name__ == '__main__':
    main(sys.argv[1] if len(sys.argv) > 1 else 'out')
