"""
AquaTap underwater test pod: streamlined, fully printed, no screws.

Layout (installed coordinates): the pod's long axis is +Z, which is also the swim
direction. The sensor looks forward out of the nose (+Z). -Y is the head side
(pivot + strap base), +Y faces out (logo).

Parts (all printed):
  Body ........... PETG. Tapered tail, flush straight section, neck at the front.
                   Prints tail-down.
  Nose cap ....... PETG. Tapered nose carrying the SEN0599 sensor; snaps over the
                   neck on 4 tabs. Prints nose-down.
  Neck gasket .... TPU. Radial lip seal against the inside of the cap skirt.
  Sensor washer .. TPU. Seals the M19x1.5 bulkhead in the nose.
  Pivot puck ..... PETG. Dovetail tongue that slides into the pod's head side, plus a
                   bayonet hub with detent notches.
  Strap base ..... PETG. Goggle-strap tunnel + bayonet socket. A flexure arm clicks
                   the pod at -40..+40 deg in 10 deg steps (deeper click at 0), with
                   hard stops at +/-45. The pivot axis is normal to the head, like A2.

The cap is at the front, so forward motion and water pressure push it closed.
Both sensor nuts are reachable inside the shallow cap.

Two sensor variants share the body, neck gasket, pivot and strap base; only the
nose cap and its seal change:
  sen0599 (default) . DFRobot SEN0599 / DYP-L08 underwater sonar module (M19 bulkhead,
                      TPU washer). Outputs to ./out
  sen0311 ........... DFRobot SEN0311 / A02YYUW ultrasonic module (63.6 x 29.6 x 12.5 mm,
                      IP67, side cable). Snaps into a cradle on the nose face; its cable
                      runs in a flush groove and enters through a TPU grommet. Outputs to
                      ./out_sen0311

Usage:
    python3 aquatap_test_enclosure.py [--sensor sen0599|sen0311] [--cable-d 3.7] [logo.svg|png]
    (or set AQUATAP_SENSOR=sen0311; render.py and section.py honour it too)
Outputs: print-oriented STL + installed-position STEP per part, plus a fit-check
assembly STEP with a dummy sensor.
"""
import sys, os, io
import numpy as np
import cadquery as cq
import cv2
from PIL import Image, ImageDraw, ImageFont

SENSOR = os.environ.get("AQUATAP_SENSOR", "sen0599").lower()
if "--sensor" in sys.argv:
    SENSOR = sys.argv[sys.argv.index("--sensor") + 1].lower()
assert SENSOR in ("sen0599", "sen0311"), SENSOR

# --------------------------------------------------------------------------
# Parameters (mm)
# --------------------------------------------------------------------------
# Electronics keep-out: the pod is sized around this box (+ KEEP_CLR per side).
# Long axis along Z (swim direction), 50 across the strap (X), 40 off the head (Y).
KEEP_X, KEEP_Y, KEEP_Z = 50.0, 40.0, 60.0
KEEP_CLR = 0.5
CABLE_GAP = 10.0    # sensor rear -> keep-out front: room for the sensor cable to bend/plug in

# Cavity cross-section (XY) and neck
CX, CY = KEEP_X / 2 + KEEP_CLR, KEEP_Y / 2 + KEEP_CLR    # 51 x 41
CR = 1.0            # tight inner corners (a sharp 50 x 40 box corner still clears by ~0.3 mm)
WALL = 4.0
NX, NY = CX + WALL, CY + WALL       # neck outer (59 x 49)
NR = 6.5            # rounder outside than inside: corner wall 3.4 mm (1.8 mm under the gasket groove)

# Snap cap skirt (flush with the body's straight section)
CLR = 0.3
SKIRT_T = 1.8
SX, SY, SR = NX + CLR + SKIRT_T, NY + CLR + SKIRT_T, NR + CLR + SKIRT_T  # 63.2 x 53.2
HEAD_EXT = 0.0      # head-side face flush with the cap (the strap now lives in the pivot base)

# Lengths along Z
TAIL_L = 9.0        # boat-tail taper (~40 deg)
END_WALL = 3.0      # tail end wall
CAV_FULL_Z = 8.0    # cavity reaches full section here (short inner taper from the floor)
H_N = CAV_FULL_Z + KEEP_Z + 2 * KEEP_CLR    # neck top (cap seats here): keep-out ends at the neck top
SKIRT_L = 27.0
SKIRT_BOT = H_N - SKIRT_L      # = where the body steps in to the neck
NOSE_L = 15.8 + CABLE_GAP    # the sensor reaches 15.8 mm in behind the nose face; then the cable gap
NOSE_WALL = 6.0     # bulkhead thickness at the sensor
NOSE_D = 44.0       # flat nose face (washer + 28 mm nut sit on it)
NOSE_IN_D = 34.0    # flat inner face for the inner nut
TAIL_END = (24.5, 19.5, 6.0)    # tail end-face half-widths + radius

# Snap tabs (on the cap skirt) and pockets (in the neck)
TAB_W = 20.0
SLIT_W = 1.2
SLIT_TOP = H_N - 10.0          # slits stop below the seal (measured from the skirt's open end)
BUMP_H = 1.1
BUMP_Z = (H_N - 26.5, H_N - 22.5)
POCKET_D = 1.0
POCKET_Z = (H_N - 26.8, H_N - 22.2)

# Neck groove + TPU lip gasket (u = outward from the neck face)
G_D = 1.6
G_Z0 = H_N - 7.5
G_HB = 3.4
LIP_ROOT = (H_N - 4.0, H_N - 3.0)
LIP_U = 1.3
LIP_DROP = 1.5

# Pivot (axis normal to the head, through the head-side face at z = PIV_Z)
PIV_Z = 25.0
# dovetail: slot in the pod's head side along Z, open at the tail, closed at the front
DT_W0, DT_W1, DT_D = 24.0, 28.0, 3.5     # width at the face, width at the bottom, depth
DT_Z1 = PIV_Z + 15.3                     # slot's closed end (tongue 30 long)
DT_CLR = 0.2
DT_WEDGE, DT_WEDGE_L = 0.5, 12.0         # slot narrows 0.5 mm over its last 12 mm (wedge lock)
TONGUE_L = 30.0
# hub / bayonet / detent (pivot-local: z = distance from the pod face toward the head)
GAP = 0.5           # pod face -> base top
TOP_T = 2.0         # base top layer (detent level)
NECK_R = 10.0
HOLE_R = 10.25
LUG_T = 2.0         # lug thickness (45-degree retaining face)
LUG_R = 12.0
LUG_HALF = 15.0     # lug half-width, degrees
CH_T = 2.2          # chamber height
SEP_T = 1.2
STRAP_W = 22.0      # tunnel width (fits single goggle straps up to ~20 mm)
STRAP_T = 3.2       # tunnel height (~2 mm silicone strap + slide clearance)
SKIN = 1.8          # under the strap, against the head
BASE_HX, BASE_HY, BASE_R = 25.0, 20.0, 8.0
ARM_A0, ARM_A1 = 20.0, 80.0   # detent flexure arc (root, tip), degrees
ARM_T = 2.0         # radial beam thickness
NUB_A = 75.0        # nub position (base angle)
NUB_R, NUB_CR = 0.65, 10.05   # nub radius, nub center radius -> 0.6 mm interference with the neck
NOTCH_R, HOME_R = 0.75, 0.95
DETENTS = list(range(-40, 41, 10))
STOP = 45.0
GATE = (46.0, 50.0)  # pod angles where a ridge on the neck makes the nub work harder (firm gate past +45)
GATE_RISE = 0.2
ENTRY = 90.0        # pod turned 90 deg: lugs line up with the entry notches

# Sensor: DFRobot SEN0599 (= DYP-L08), per DFRobot dimension drawing V1.0
S_THREAD_D = 19.0
S_NOSE_D = 19.0
S_NOSE_L = 11.2
S_NUT_D = 28.0
S_NUT_T = 5.0
S_BODY_L = 34.0
S_HOLE_D = 19.6
W_ID, W_OD, W_T = 17.8, 28.0, 2.0
W_BEAD_R, W_BEAD_W0, W_BEAD_W1, W_BEAD_H = 11.6, 1.4, 0.7, 0.5

# Logo, debossed on the outer (+Y) side
LOGO_W, LOGO_H = 34.0, 30.0
LOGO_DEPTH = 0.6
LOGO_ZC = 25.5

# DFRobot SEN0311 / A02YYUW, per the DFRobot dimension drawing in SEN0311_Web.pdf.
# Installed with its long side across the nose (X), transducers looking +Z, cable toward +Y.
A_L, A_W, A_H, A_R = 63.6, 29.6, 12.5, 3.0     # body (corner radius estimated)
A_BOSS_X = 17.0                                # transducers 34.0 c-c
A_BOSS = [(18.0, 2.0), (12.5, 2.0)]            # stacked bosses on the face: dia, height (4.0 total)
A_EAR_HX, A_EAR_HOLE_X, A_EAR_HOLE_D, A_EAR_T, A_EAR_R = 42.3, 36.3, 3.2, 4.0, 6.0   # 84.6 over the ears
A_CONE_L, A_CONE_D0, A_CONE_D1, A_CONE_ZC = 12.8, 8.4, 4.9, 4.2   # cable strain relief (scaled off the drawing)
CABLE_D = 3.7       # scaled off the drawing: MEASURE IT and rerun with --cable-d (sets the grommet bore)
if "--cable-d" in sys.argv:
    CABLE_D = float(sys.argv[sys.argv.index("--cable-d") + 1])
# cradle on the nose face: walls round the body, two snap tabs per long side, gaps for the ears + cable
CR_CLR, CR_T = 0.3, 1.8
CR_LIP, CR_LIP_T = 0.9, 1.0                    # lip overhang onto the sensor face, lip thickness
CR_TAB = (5.5, 22.5)                           # |x| span of each snap tab (1 mm slits either side)
CR_EAR_GAP = A_EAR_R + 0.5                     # |y - A_YC| kept open at the ends for the ears
A_YC = -(SY - 0.3 - (A_W / 2 + CR_CLR + CR_T))  # sensor centre: cradle wall flush with the head side
FRONT_HX, FRONT_R = A_L / 2 + CR_CLR + CR_T + 0.1, 5.3   # nose face widens to carry the cradle
# cable: cone tip -> R6 bend over the nose edge -> flush groove along +Y -> 45-degree grommet bore
CAB_R = 6.0
CAB_Y = A_YC + A_W / 2 + A_CONE_L + CAB_R      # groove centreline (cable lies flush in the +Y face)
CH_R = CABLE_D / 2 + 0.4                       # groove radius
G2_ID = CABLE_D - 0.5                          # grommet: 0.25 mm radial squeeze on the cable
G2_OD = G2_ID + 5.0
G2_BORE = G2_OD - 0.4                          # 0.2 mm radial interference in the bore
G2_L = 8.0
G2_DZ = 15.0                                   # bore mouth height above the neck top (H_N)
if SENSOR == "sen0311":
    NOSE_WALL = 3.0     # face plate over the nose hollow

Z_NOSE = H_N + NOSE_L          # nose face
Y_HEAD = -(SY + HEAD_EXT)      # head-side face of the body (= pod face for the pivot)


# --------------------------------------------------------------------------
def rrect(hx, hy, r):
    return cq.Workplane("XY").sketch().rect(2 * hx, 2 * hy).vertices().fillet(r).finalize()


def rr_wire(hx, hy, r, z, cy=0.0):
    return rrect(hx, hy, r).extrude(0.01).translate((0, cy, z)).faces("<Z").val().outerWire()


def rr_prism(hx, hy, r, z0, h, cy=0.0):
    return rrect(hx, hy, r).extrude(h).translate((0, cy, z0))


def loft(w0, w1):
    return cq.Workplane().add(cq.Solid.makeLoft([w0, w1]))


def body_section():
    """Body straight section: flush with the cap skirt, extended HEAD_EXT on -Y."""
    return SX, SY + HEAD_EXT / 2, SR, -HEAD_EXT / 2


def sweep_profile(pts_uz):
    """Sweep a closed (u, z) profile around the neck's outer rounded-rect path."""
    hx, hy, r = NX, NY, NR
    path = (cq.Workplane("XY").moveTo(0, -hy).lineTo(hx - r, -hy)
            .radiusArc((hx, -hy + r), -r).lineTo(hx, hy - r)
            .radiusArc((hx - r, hy), -r).lineTo(-hx + r, hy)
            .radiusArc((-hx, hy - r), -r).lineTo(-hx, -hy + r)
            .radiusArc((-hx + r, -hy), -r).close()).wire().val()
    wire = cq.Wire.makePolygon([cq.Vector(0, -hy - u, z) for u, z in pts_uz], close=True)
    return cq.Workplane().add(cq.Solid.sweep(wire, [], path, makeSolid=True, transitionMode="right"))


def groove_profile():
    zt = G_Z0 + G_HB
    return [(0.5, G_Z0), (-G_D, G_Z0), (-G_D, zt), (0.0, zt + G_D), (0.5, zt + G_D + 0.5)]


def gasket_profile():
    zt = G_Z0 + G_HB
    l0, l1 = LIP_ROOT
    return [(-G_D, G_Z0), (0.0, G_Z0), (0.0, l0), (LIP_U, l0 - LIP_DROP),
            (LIP_U, l1 - LIP_DROP), (0.0, l1), (0.0, zt + G_D - 0.2), (-G_D, zt - 0.2)]


def face_prism(face_dist, prof_uz, length, ang):
    """Prism with (u, z) profile on the -Y face at distance face_dist, then rotated to `ang`."""
    p = (cq.Workplane("YZ", origin=(-length / 2, 0, 0))
         .polyline([(-(face_dist + u), z) for u, z in prof_uz]).close().extrude(length))
    return p.rotate((0, 0, 0), (0, 0, 1), ang)


FACES = [(NY, 0), (NY, 180), (NX, 90), (NX, -90)]   # (neck half-width to that face, rotation)


def build_body(logo_mask=None):
    ex, ey, er = TAIL_END
    bx, by, br, bcy = body_section()
    tail = loft(rr_wire(ex, ey, er, 0, bcy), rr_wire(bx, by, br, TAIL_L, bcy))
    straight = rr_prism(bx, by, br, TAIL_L, SKIRT_BOT - TAIL_L, bcy)
    neck = rr_prism(NX, NY, NR, SKIRT_BOT, H_N - SKIRT_BOT)
    body = tail.union(straight).union(neck)
    body = body.faces("<Z").edges().chamfer(1.0)
    # cavity: tapered at the tail, straight to the open neck
    cav = loft(rr_wire(CX - 4, CY - 4, CR, END_WALL), rr_wire(CX, CY, CR, CAV_FULL_Z))
    cav = cav.union(rr_prism(CX, CY, CR, CAV_FULL_Z, H_N - CAV_FULL_Z + 1))
    body = body.cut(cav)
    # neck groove
    body = body.cut(sweep_profile(groove_profile()))
    # snap pockets
    z0, z1 = POCKET_Z
    prof = [(0.5, z0 - 0.5), (0.0, z0), (-POCKET_D, z0 + POCKET_D),
            (-POCKET_D, z1 - POCKET_D), (0.0, z1), (0.5, z1 + 0.5)]
    for d, ang in FACES:
        body = body.cut(face_prism(d, prof, TAB_W - 2, ang))
    # dovetail slot for the pivot puck (open toward the tail)
    # The slot narrows by DT_WEDGE toward its closed end, so the tongue wedges tight as it seats
    # (forward drag pushes it in further); pull firmly toward the tail to remove it.
    def dt_wire(z, shrink):
        w0, w1 = DT_W0 / 2 - shrink, DT_W1 / 2 - shrink
        return cq.Wire.makePolygon([cq.Vector(-w0, Y_HEAD - 0.5, z), cq.Vector(w0, Y_HEAD - 0.5, z),
                                    cq.Vector(w1, Y_HEAD + DT_D, z), cq.Vector(-w1, Y_HEAD + DT_D, z)], close=True)
    z_free = DT_Z1 - DT_WEDGE_L
    body = body.cut(cq.Workplane("XY").polyline([(-DT_W0 / 2, Y_HEAD - 0.5), (DT_W0 / 2, Y_HEAD - 0.5),
                                                  (DT_W1 / 2, Y_HEAD + DT_D), (-DT_W1 / 2, Y_HEAD + DT_D)])
                    .close().extrude(z_free + 1).translate((0, 0, -1)))
    body = body.cut(cq.Workplane().add(cq.Solid.makeLoft([dt_wire(z_free, 0.0), dt_wire(DT_Z1, DT_WEDGE / 2)], True)))
    # logo, debossed on the +Y face
    if logo_mask is not None:
        lg = logo_solid(logo_mask, 0, LOGO_DEPTH + 0.5).val()
        # logo x -> -X (reads level when the wearer is upright), logo y -> +Z (letter tops
        # toward the nose/crown), extrusion -> +Y (out of the side face)
        m = cq.Matrix([[-1, 0, 0, 0], [0, 0, 1, SY - LOGO_DEPTH], [0, 1, 0, LOGO_ZC], [0, 0, 0, 1]])
        body = body.cut(cq.Workplane().add(lg.transformGeometry(m)))
    return body


def snap_features(cap):
    """Skirt slits + bumps (shared by both caps)."""
    z0, z1 = BUMP_Z
    bprof = [(0.4, z0), (0.0, z0), (-BUMP_H, z0 + BUMP_H), (-BUMP_H, z1 - BUMP_H), (0.0, z1), (0.4, z1)]
    for d, ang in FACES:
        sk_in = d + CLR
        for sx in (-1, 1):
            s = (cq.Workplane("XY").box(SLIT_W, SKIRT_T + 2, SLIT_TOP - SKIRT_BOT + 1, centered=(True, True, False))
                 .translate((sx * (TAB_W / 2 + SLIT_W / 2), -(sk_in + SKIRT_T / 2), SKIRT_BOT - 1)))
            cap = cap.cut(s.rotate((0, 0, 0), (0, 0, 1), ang))
        cap = cap.union(face_prism(sk_in, bprof, TAB_W - 3, ang))
    return cap


def skirt_mouth_chamfer(cap):
    return cap.cut(loft(rr_wire(NX + CLR + 0.8, NY + CLR + 0.8, NR + CLR + 0.8, SKIRT_BOT - 0.01),
                        rr_wire(NX + CLR, NY + CLR, NR + CLR, SKIRT_BOT + 0.8)))


def build_cap():
    if SENSOR == "sen0311":
        return build_cap_sen0311()
    # outer: skirt + nose taper
    skirt = rr_prism(SX, SY, SR, SKIRT_BOT, SKIRT_L)
    r_n = NOSE_D / 2
    nose = loft(rr_wire(SX, SY, SR, H_N), rr_wire(r_n, r_n, r_n - 1.0, Z_NOSE))
    cap = skirt.union(nose)
    cap = cap.faces(">Z").edges().chamfer(1.0)
    # inside: skirt bore over the neck, then a tapered hollow up to the bulkhead
    cap = cap.cut(rr_prism(NX + CLR, NY + CLR, NR + CLR, SKIRT_BOT - 1, SKIRT_L + 1))
    ri = NOSE_IN_D / 2
    cap = cap.cut(loft(rr_wire(CX, CY, CR, H_N - 0.01), rr_wire(ri, ri, ri - 1.0, Z_NOSE - NOSE_WALL)))
    cap = skirt_mouth_chamfer(cap)
    # sensor bulkhead hole
    cap = cap.cut(cq.Workplane("XY").circle(S_HOLE_D / 2).extrude(NOSE_WALL + 2)
                  .translate((0, 0, Z_NOSE - NOSE_WALL - 1)))
    return snap_features(cap)


# SEN0311 cable geometry (installed frame, x = 0 plane)
G2_DIR = cq.Vector(0, -1, -1).normalized()            # grommet bore axis, pointing into the cap
G2_P0 = cq.Vector(0, CAB_Y, H_N + G2_DZ)               # bore mouth centre, on the groove axis
CAB_ARC_C = (A_YC + A_W / 2 + A_CONE_L, Z_NOSE + A_CONE_ZC - CAB_R)   # bend centre (y, z)


def cable_path():
    """Cable centreline from the strain-relief tip to inside the cap."""
    yc, zc = CAB_ARC_C
    a = np.radians(45)
    tip = cq.Vector(0, yc, zc + CAB_R)
    mid = cq.Vector(0, yc + CAB_R * np.sin(a), zc + CAB_R * np.cos(a))
    end = cq.Vector(0, yc + CAB_R, zc)
    p_in = G2_P0 + G2_DIR * 24.0
    e = [cq.Edge.makeThreePointArc(tip, mid, end), cq.Edge.makeLine(end, G2_P0), cq.Edge.makeLine(G2_P0, p_in)]
    return cq.Wire.assembleEdges(e)


def build_cap_sen0311():
    # outer: skirt + nose that widens slightly to carry the cradle; nose face at Z_NOSE
    skirt = rr_prism(SX, SY, SR, SKIRT_BOT, SKIRT_L)
    nose = loft(rr_wire(SX, SY, SR, H_N), rr_wire(FRONT_HX, SY, FRONT_R, Z_NOSE))
    cap = skirt.union(nose)
    cap = cap.faces(">Z").edges().chamfer(0.6)
    cap = cap.cut(rr_prism(NX + CLR, NY + CLR, NR + CLR, SKIRT_BOT - 1, SKIRT_L + 1 - 0.3))
    # nose hollow: 45-degree pyramid so the cap prints face-up without supports. It starts at the
    # skirt bore and meets the neck's outer top edge exactly at H_N (the axial stop).
    z0 = H_N - 0.3
    hx0, hy0, r0 = NX + CLR, NY + CLR, NR + CLR
    d1 = r0 - 0.5
    z_top = Z_NOSE - NOSE_WALL
    d2 = z_top - z0
    cap = cap.cut(loft(rr_wire(hx0, hy0, r0, z0 - 0.01), rr_wire(hx0 - d1, hy0 - d1, 0.5, z0 + d1)))
    cap = cap.cut(loft(rr_wire(hx0 - d1 + 0.01, hy0 - d1 + 0.01, 0.5, z0 + d1 - 0.01),
                       rr_wire(hx0 - d2, hy0 - d2, 0.5, z_top)))
    cap = skirt_mouth_chamfer(cap)
    cap = snap_features(cap)

    # ---- cradle on the face
    zf = Z_NOSE
    hx_i, hy_i, r_i = A_L / 2 + CR_CLR, A_W / 2 + CR_CLR, A_R + CR_CLR
    hx_o, hy_o, r_o = hx_i + CR_T, hy_i + CR_T, r_i + CR_T
    h_lip = A_H + 0.1                 # lip underside: 0.1 above the sensor face
    h_w = h_lip + CR_LIP_T
    ring = rr_prism(hx_o, hy_o, r_o, zf - 0.01, h_w + 0.01, A_YC).cut(rr_prism(hx_i, hy_i, r_i, zf - 1, h_w + 2, A_YC))
    box = lambda x0, x1, y0, y1, z0_, z1_: (cq.Workplane("XY").box(x1 - x0, y1 - y0, z1_ - z0_, centered=False)
                                           .translate((x0, y0, z0_)))
    big = 40.0
    for sx in (-1, 1):
        # ear gaps at the ends
        ring = ring.cut(box(sx * hx_i - (sx < 0) * 10 + (sx > 0) * 0, sx * hx_i + (sx > 0) * 10 - (sx < 0) * 0,
                            A_YC - CR_EAR_GAP, A_YC + CR_EAR_GAP, zf - 1, zf + big))
        # slits that free the snap tabs, both long sides
        for xs in (CR_TAB[0] - 1.0, CR_TAB[1]):
            x0, x1 = (xs, xs + 1.0) if sx > 0 else (-xs - 1.0, -xs)
            ring = ring.cut(box(x0, x1, A_YC - hy_o - 1, A_YC + hy_o + 1, zf + 0.6, zf + big))
    # cable strain-relief gap in the +Y wall
    ring = ring.cut(box(-CR_TAB[0] + 1.0, CR_TAB[0] - 1.0, A_YC, A_YC + hy_o + 1, zf - 1, zf + big))
    # the walls between the tabs on the head side stay (stiff); lower everything except the tabs to h_lip
    # lips (only on the tabs): 0.9 mm over the face edge, 45-degree lead-in on top
    for sy in (-1, 1):
        y_in = A_YC + sy * hy_i
        prof = [(y_in, zf + h_lip), (y_in - sy * CR_LIP, zf + h_lip), (y_in - sy * CR_LIP, zf + h_lip + 0.15),
                (y_in, zf + h_w + 0.6), (y_in + sy * CR_T, zf + h_w + 0.6), (y_in + sy * CR_T, zf + h_lip)]
        for sx in (-1, 1):
            xa, xb = CR_TAB
            x0, x1 = (xa, xb) if sx > 0 else (-xb, -xa)
            lip = cq.Workplane("YZ", origin=(x0, 0, 0)).polyline(prof).close().extrude(x1 - x0)
            ring = ring.union(lip)
    cap = cap.union(ring)

    # ---- cable: bend over the face edge, flush groove down the +Y face, grommet bore at 45 degrees
    yc, zc = CAB_ARC_C
    # bend: a torus quarter (profile = channel circle + an outward slot), revolved about X through the bend centre
    def tor(rad_extra):
        w = (cq.Workplane("XY").moveTo(-CH_R, CAB_R).lineTo(CH_R, CAB_R).lineTo(CH_R, CAB_R + rad_extra)
             .lineTo(-CH_R, CAB_R + rad_extra).close())
        slot = w.revolve(90, (-5, 0, 0), (5, 0, 0))
        circ = cq.Workplane("XY").center(0, CAB_R).circle(CH_R).revolve(90, (-5, -CAB_R, 0), (5, -CAB_R, 0))
        return slot.union(circ)
    bend = tor(8.0)
    # revolve from +Y toward +Z or -Z depending on OCC's sense: keep the quadrant with z > 0
    bb = bend.val().BoundingBox()
    if bb.zmax < 0.1:
        bend = bend.mirror("XY")
    bend = bend.translate((0, yc, zc))
    cap = cap.cut(bend)
    # straight groove, open to the outside
    z_lo = G2_P0.z
    groove = (cq.Workplane("XY").circle(CH_R).extrude(zc - z_lo + 0.01).translate((0, CAB_Y, z_lo))
              .union(box(-CH_R, CH_R, CAB_Y, CAB_Y + 8, z_lo, zc + 0.01)))
    cap = cap.cut(groove)
    # grommet bore (45 deg inward-back), shoulder, then a lead hole into the hollow; 1 mm entry chamfer
    def cyl_along(p0, d, r, l0, l1):
        return cq.Workplane().add(cq.Solid.makeCylinder(r, l1 - l0, p0 + d * l0, d))
    cone = cq.Workplane().add(cq.Solid.makeCone(G2_BORE / 2 + 1.2, G2_BORE / 2, 1.2, G2_P0 - G2_DIR * 0.01, G2_DIR))
    cap = cap.cut(cyl_along(G2_P0, G2_DIR, G2_BORE / 2, -3.0, G2_L)).cut(cone)
    cap = cap.cut(cyl_along(G2_P0, G2_DIR, CABLE_D / 2 + 0.5, G2_L - 0.1, 30.0))
    return cap


def build_gasket():
    return sweep_profile(gasket_profile())


def build_washer():
    """Sensor bulkhead washer (TPU), flat at the origin, bead up (+Z)."""
    w = cq.Workplane("XY").circle(W_OD / 2).circle(W_ID / 2).extrude(W_T)
    ro0, ri0 = W_BEAD_R + W_BEAD_W0 / 2, W_BEAD_R - W_BEAD_W0 / 2
    ro1, ri1 = W_BEAD_R + W_BEAD_W1 / 2, W_BEAD_R - W_BEAD_W1 / 2
    prof = cq.Workplane("XZ").polyline([(ri0, W_T), (ro0, W_T), (ro1, W_T + W_BEAD_H),
                                        (ri1, W_T + W_BEAD_H)]).close().revolve(360, (0, 0, 0), (0, 1, 0))
    return w.union(prof)


def load_logo_mask(path):
    if path.lower().endswith(".svg"):
        import cairosvg
        png = cairosvg.svg2png(url=path, output_width=2000)
        im = Image.open(io.BytesIO(png)).convert("RGBA")
    else:
        im = Image.open(path).convert("RGBA")
    a = np.array(im).astype(float)
    alpha = a[..., 3] / 255
    lum = (0.299 * a[..., 0] + 0.587 * a[..., 1] + 0.114 * a[..., 2]) / 255
    if alpha.min() < 0.5:           # transparent background: use opacity
        mask = alpha > 0.5
    else:                           # opaque background: ink = differs from background
        bg = np.median(np.concatenate([lum[0], lum[-1], lum[:, 0], lum[:, -1]]))
        mask = np.abs(lum - bg) > 0.25
    return mask.astype(np.uint8) * 255


def placeholder_mask():
    """Stand-in until the real logo is supplied: wave mark + wordmark."""
    W, Hh = 1600, 1000
    im = Image.new("L", (W, Hh), 0)
    d = ImageDraw.Draw(im)
    xs = np.linspace(380, 1220, 400)
    for y0 in (260, 380):
        ys = y0 - 70 * np.sin((xs - 380) / 840 * 2 * np.pi * 1.5)
        pts = list(zip(xs, ys))
        d.line(pts, fill=255, width=46, joint="curve")
        for p in (pts[0], pts[-1]):
            d.ellipse([p[0] - 23, p[1] - 23, p[0] + 23, p[1] + 23], fill=255)
    font = ImageFont.truetype("/usr/share/fonts/truetype/google-fonts/Poppins-Bold.ttf", 300)
    tw = d.textlength("AquaTap", font=font)
    d.text(((W - tw) / 2, 520), "AquaTap", fill=255, font=font)
    return np.array(im)


def logo_solid(mask, z0, height):
    ys, xs = np.nonzero(mask)
    mask = mask[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
    mask = cv2.copyMakeBorder(mask, 4, 4, 4, 4, cv2.BORDER_CONSTANT, value=0)
    k = max(3, int(min(mask.shape) / 150) | 1)              # light smoothing of raster edges
    mask = (cv2.GaussianBlur(mask, (k, k), 0) > 127).astype(np.uint8) * 255
    h, w = mask.shape
    s = min(LOGO_W / w, LOGO_H / h)
    contours, hier = cv2.findContours(mask, cv2.RETR_CCOMP, cv2.CHAIN_APPROX_NONE)
    eps = 0.06 / s
    solid = None

    def poly(c):
        c = cv2.approxPolyDP(c, eps, True).reshape(-1, 2).astype(float)
        if len(c) < 3:
            return None
        pts = [((x - w / 2) * s, (h / 2 - y) * s) for x, y in c]
        if abs(cv2.contourArea(np.array(pts, dtype=np.float32))) < 0.15:
            return None
        return pts

    for i, c in enumerate(contours):
        if hier[0][i][3] != -1:
            continue
        p = poly(c)
        if p is None:
            continue
        shape = cq.Workplane("XY").workplane(offset=z0).polyline(p).close().extrude(height)
        j = hier[0][i][2]
        while j != -1:
            hp = poly(contours[j])
            if hp is not None:
                shape = shape.cut(cq.Workplane("XY").workplane(offset=z0 - 0.1)
                                  .polyline(hp).close().extrude(height + 0.2))
            j = hier[0][j][0]
        solid = shape if solid is None else solid.union(shape)
    return solid



# --------------------------------------------------------------------------
# Pivot: puck + strap base, built in a pivot-local frame
#   local z: from the pod face toward the head;  local y: toward the nose (+Z);  local x = X
#   angles: from local +y toward local +x
# --------------------------------------------------------------------------
def to_global(wp):
    m = cq.Matrix([[1, 0, 0, 0], [0, 0, -1, Y_HEAD], [0, 1, 0, PIV_Z], [0, 0, 0, 1]])
    return cq.Workplane().add(wp.val().transformGeometry(m))


def _rev(prof_rz, a0, a1):
    """Revolve an (r, z) profile about local z from angle a0 to a1 (degrees, from +y toward +x)."""
    w = cq.Workplane("XZ").polyline(prof_rz).close().revolve(a1 - a0, (0, 0, 0), (0, 1, 0))
    # XZ revolve starts on +x and turns toward -y; rotate so it starts at angle a0 (from +y toward +x)
    return w.rotate((0, 0, 0), (0, 0, 1), 90 - a1)


def _at(a, r):
    t = np.radians(a)
    return (r * np.sin(t), r * np.cos(t))


def build_puck_local(phi_notch_mark=True):
    w0, w1 = DT_W0 / 2 - DT_CLR, DT_W1 / 2 - DT_CLR
    tongue = (cq.Workplane("XZ").polyline([(-w0, 0.0), (w0, 0.0), (w1, -(DT_D - 0.1)), (-w1, -(DT_D - 0.1))])
              .close().extrude(TONGUE_L / 2, both=True))
    neck = cq.Workplane("XY").circle(NECK_R).extrude(GAP + TOP_T)
    z0 = GAP + TOP_T
    lug_prof = [(NECK_R - 1.0, z0), (NECK_R, z0), (LUG_R, z0 + LUG_T), (NECK_R - 1.0, z0 + LUG_T)]
    hub = neck.union(cq.Workplane("XY").circle(NECK_R - 1.0).extrude(LUG_T).translate((0, 0, z0)))
    for a in (90.0, 270.0):
        hub = hub.union(_rev(lug_prof, a - LUG_HALF, a + LUG_HALF))
    # detent notches on the neck, at the top-layer height: notch for pod angle phi sits at neck angle NUB_A - phi
    for base in (0.0, 180.0):
        for phi in DETENTS:
            r = HOME_R if phi == 0 else NOTCH_R
            x, y = _at(base + NUB_A - phi, NECK_R + 0.1)
            hub = hub.cut(cq.Workplane("XY").circle(r).extrude(TOP_T + 0.2).translate((x, y, GAP - 0.1)))
    # gate ridge: pod angles GATE put the nub over neck angles NUB_A - GATE
    for base in (0.0, 180.0):
        a0, a1 = base + NUB_A - GATE[1], base + NUB_A - GATE[0]
        hub = hub.union(_rev([(NECK_R - 0.5, GAP + 0.15), (NECK_R + GATE_RISE, GAP + 0.15),
                              (NECK_R + GATE_RISE, GAP + TOP_T - 0.15), (NECK_R - 0.5, GAP + TOP_T - 0.15)], a0, a1))
    return tongue.union(hub)


def build_base_local():
    z_top = GAP
    z_ch = GAP + TOP_T
    z_sep = z_ch + CH_T
    z_tun = z_sep + SEP_T
    z_bot = z_tun + STRAP_T + SKIN
    base = (cq.Workplane("XY").sketch().rect(2 * BASE_HX, 2 * BASE_HY).vertices().fillet(BASE_R).finalize()
            .extrude(z_bot - z_top).translate((0, 0, z_top)))
    base = base.faces(">Z").edges().chamfer(1.2)
    # neck hole
    base = base.cut(cq.Workplane("XY").circle(HOLE_R).extrude(TOP_T + 0.2).translate((0, 0, z_top - 0.1)))
    # chamber: centre disc + two lug sectors with a 45-degree ceiling (matches the lugs), stop walls between
    cc = 0.3
    base = base.cut(cq.Workplane("XY").circle(NECK_R - 0.4).extrude(CH_T).translate((0, 0, z_ch - 0.05)))
    sec_prof = [(NECK_R - 0.6, z_ch - 0.05), (HOLE_R, z_ch - 0.05), (LUG_R + cc + 0.25, z_sep), (NECK_R - 0.6, z_sep)]
    for lug0 in (90.0, 270.0):
        a0 = lug0 - STOP - LUG_HALF - 1.0
        a1 = lug0 + ENTRY + LUG_HALF + 1.0
        base = base.cut(_rev(sec_prof, a0, a1))
    # bayonet entry notches (lugs pass through the top layer at pod angle = ENTRY)
    ent_prof = [(NECK_R - 0.6, z_top - 0.1), (LUG_R + cc + 0.25, z_top - 0.1), (LUG_R + cc + 0.25, z_sep), (NECK_R - 0.6, z_sep)]
    for lug0 in (90.0, 270.0):
        a = lug0 + ENTRY
        base = base.cut(_rev(ent_prof, a - LUG_HALF - 1.5, a + LUG_HALF + 1.5))
    # detent flexure arms in the top layer: arc slot behind a curved beam + a radial release cut at the tip
    for off in (0.0, 180.0):
        r_in = HOLE_R + ARM_T
        base = base.cut(_rev([(r_in, z_top - 0.1), (r_in + 1.2, z_top - 0.1), (r_in + 1.2, z_ch), (r_in, z_ch)],
                             off + ARM_A0, off + ARM_A1 + 2.0))
        base = base.cut(_rev([(HOLE_R - 0.2, z_top - 0.1), (r_in + 1.2, z_top - 0.1), (r_in + 1.2, z_ch), (HOLE_R - 0.2, z_ch)],
                             off + ARM_A1, off + ARM_A1 + 2.0))
        x, y = _at(off + NUB_A, NUB_CR)
        nub = cq.Workplane("XY").circle(NUB_R).extrude(TOP_T - 0.3).translate((x, y, z_top + 0.15))
        base = base.union(nub)
    # goggle strap tunnel (along x), under the socket
    base = base.cut(cq.Workplane("XY").box(2 * BASE_HX + 2, STRAP_W, STRAP_T, centered=(True, True, False))
                    .translate((0, 0, z_tun)))
    # "nose" arrow on the base top edge so the base goes on the right way round
    base = base.cut(cq.Workplane("XY").polyline([(-2.5, BASE_HY - 4.5), (2.5, BASE_HY - 4.5), (0, BASE_HY - 1.5)])
                    .close().extrude(0.6).translate((0, 0, z_top - 0.01)))
    return base


def rotate_pod_parts(wp, phi):
    """Rotate pod-side geometry by pod angle phi about the pivot axis (global, through the pod face)."""
    return wp.rotate((0, Y_HEAD, PIV_Z), (0, Y_HEAD - 1, PIV_Z), -phi)


def build_puck():
    return to_global(build_puck_local())


def build_base():
    return to_global(build_base_local())


def build_grommet():
    """SEN0311 cable grommet (TPU tube), print orientation: axis vertical, z = 0 is the inner end."""
    return cq.Workplane("XY").circle(G2_OD / 2).circle(G2_ID / 2).extrude(G2_L)


def grommet_installed():
    g = build_grommet().val()
    # local +Z -> -G2_DIR (outward), local origin -> the bore's inner end
    k = np.sqrt(0.5)
    m = cq.Matrix([[1, 0, 0, 0], [0, k, k, 0], [0, -k, k, 0], [0, 0, 0, 1]])
    return cq.Workplane().add(g.transformGeometry(m).translate(G2_P0 + G2_DIR * G2_L))


def build_a02():
    """Dummy SEN0311 (A02YYUW) in its installed position: body, bosses, ears, strain relief."""
    zb = Z_NOSE
    body = rr_prism(A_L / 2, A_W / 2, A_R, zb, A_H, A_YC)
    z = zb + A_H
    for d, h in A_BOSS:
        for sx in (-1, 1):
            body = body.union(cq.Workplane("XY").circle(d / 2).extrude(h).translate((sx * A_BOSS_X, A_YC, z)))
        z += h
    for sx in (-1, 1):
        ear = (cq.Workplane("XY").center(sx * A_EAR_HOLE_X, A_YC).circle(A_EAR_R).extrude(A_EAR_T)
               .union(cq.Workplane("XY").box(A_EAR_HOLE_X - A_L / 2 + 2, 2 * A_EAR_R, A_EAR_T, centered=(False, True, False))
                      .translate((A_L / 2 - 2 if sx > 0 else -(A_EAR_HOLE_X), A_YC, 0)))
               .cut(cq.Workplane("XY").center(sx * A_EAR_HOLE_X, A_YC).circle(A_EAR_HOLE_D / 2).extrude(A_EAR_T)))
        body = body.union(ear.translate((0, 0, zb)))
    y0 = A_YC + A_W / 2 - 0.5
    cone = cq.Workplane().add(cq.Solid.makeCone(A_CONE_D0 / 2, A_CONE_D1 / 2, A_CONE_L + 0.5,
                                                 cq.Vector(0, y0, zb + A_CONE_ZC), cq.Vector(0, 1, 0)))
    return body, cone


def build_cable():
    prof = cq.Wire.makeCircle(CABLE_D / 2, cq.Vector(0, CAB_ARC_C[0], CAB_ARC_C[1] + CAB_R), cq.Vector(0, 1, 0))
    return cq.Workplane().add(cq.Solid.sweep(prof, [], cable_path(), makeSolid=True, transitionMode="round"))


def sensor_parts():
    """Named fit-check solids for the selected sensor, installed position: [(name, wp, rgb)]."""
    if SENSOR == "sen0311":
        body, cone = build_a02()
        return [("SEN0311_body", body, (0.12, 0.12, 0.13)), ("SEN0311_strain_relief", cone, (0.08, 0.08, 0.08)),
                ("SEN0311_cable", build_cable(), (0.05, 0.05, 0.05)),
                ("cable_grommet_TPU", grommet_installed(), (0.85, 0.35, 0.1))]
    sensor, nut_o, nut_i, cable, washer, *_ = build_sensor()
    return [("SEN0599_body", sensor, (0.55, 0.55, 0.55)), ("SEN0599_outer_nut", nut_o, (0.3, 0.3, 0.3)),
            ("SEN0599_inner_nut", nut_i, (0.3, 0.3, 0.3)), ("SEN0599_cable", cable, (0.05, 0.05, 0.05)),
            ("sensor_washer_TPU", washer, (0.1, 0.1, 0.1))]


def build_sensor():
    """Dummy sensor pointing +Z out of the nose; washer compressed to W_T."""
    z_nut = Z_NOSE + W_T
    z_face = z_nut + S_NUT_T + S_NOSE_L
    z_rear = z_face - S_BODY_L
    cyl = lambda z0, d, h: cq.Workplane("XY").circle(d / 2).extrude(h).translate((0, 0, z0))
    nut = lambda z0: cyl(z0, S_NUT_D, S_NUT_T).cut(cyl(z0, S_THREAD_D, S_NUT_T))
    sensor = cyl(z_face - S_NOSE_L, S_NOSE_D, S_NOSE_L).union(
        cyl(z_rear, S_THREAD_D - 0.1, S_BODY_L - S_NOSE_L))
    washer = cyl(Z_NOSE, W_OD, W_T).cut(cyl(Z_NOSE, S_THREAD_D, W_T))
    cable = cyl(z_rear - 30, 4.0, 30)
    z_in = Z_NOSE - NOSE_WALL - S_NUT_T
    return sensor, nut(z_nut), nut(z_in), cable, washer, z_face, z_rear, z_in


def main():
    flags = ("--sensor", "--cable-d")
    args = [a for i, a in enumerate(sys.argv[1:], 1) if a not in flags and sys.argv[i - 1] not in flags]
    logo_path = args[0] if args else None
    out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "out_sen0311" if SENSOR == "sen0311" else "out")
    os.makedirs(out, exist_ok=True)
    mask = load_logo_mask(logo_path) if logo_path else placeholder_mask()

    body = build_body(mask)
    cap = build_cap()
    gasket = build_gasket()
    washer = build_washer()

    puck_l = build_puck_local()
    puck_print = puck_l.translate((0, 0, -puck_l.val().BoundingBox().zmin))   # tongue down, hub up
    base_l = build_base_local().rotate((0, 0, 0), (1, 0, 0), 180)             # head side down
    base_print = base_l.translate((0, 0, -base_l.val().BoundingBox().zmin))

    def flip_to_bed(wp):
        f = wp.rotate((0, 0, 0), (1, 0, 0), 180)
        return f.translate((0, 0, -f.val().BoundingBox().zmin))

    if SENSOR == "sen0311":
        # only the nose cap and its seal differ; body, gasket, puck and base are the ones in ./out
        parts = {"AquaTap_Pod_NoseCap_SEN0311": (cap, cap.translate((0, 0, -SKIRT_BOT))),   # face-up
                 "AquaTap_CableGrommet_TPU": (grommet_installed(), build_grommet())}
    else:
        parts = {"AquaTap_Pod_Body": (body, body),                       # tail-down
                 "AquaTap_Pod_NoseCap": (cap, flip_to_bed(cap)),         # nose-down
                 "AquaTap_NeckGasket_TPU": (gasket, flip_to_bed(gasket)),  # lip flares up-out
                 "AquaTap_SensorWasher_TPU": (washer, washer),
                 "AquaTap_Pivot_Puck": (build_puck(), puck_print),
                 "AquaTap_Pivot_StrapBase": (build_base(), base_print)}
    for name, (inst, prn) in parts.items():
        cq.exporters.export(inst, f"{out}/{name}.step")
        cq.exporters.export(prn, f"{out}/{name}.stl", tolerance=0.02, angularTolerance=0.1)

    assy = (cq.Assembly(name="AquaTap_TestPod_SEN0311" if SENSOR == "sen0311" else "AquaTap_TestPod")
            .add(body, name="body", color=cq.Color(0.15, 0.45, 0.75, 1))
            .add(cap, name="nose_cap", color=cq.Color(0.85, 0.88, 0.92, 1))
            .add(gasket, name="neck_gasket_TPU", color=cq.Color(0.1, 0.1, 0.1, 1))
            .add(build_puck(), name="pivot_puck", color=cq.Color(0.95, 0.6, 0.15, 1))
            .add(build_base(), name="strap_base", color=cq.Color(0.2, 0.2, 0.22, 1)))
    for n, w, c in sensor_parts():
        assy = assy.add(w, name=n, color=cq.Color(*c, 1))
    assy.save(f"{out}/AquaTap_TestPod{'_SEN0311' if SENSOR == 'sen0311' else ''}_assembly.step")
    sensor, nut_o, nut_i, cable, washer_inst, z_face, z_rear, z_in = build_sensor()
    if SENSOR == "sen0311":
        z_face = Z_NOSE + A_H + sum(h for _, h in A_BOSS)
        print(f"Sensor centre y = {A_YC:.1f}; cable groove y = {CAB_Y:.1f} (face {SY}); grommet "
              f"{G2_OD:.1f} OD x {G2_ID:.1f} ID x {G2_L:.0f} for a {CABLE_D:.1f} mm cable")

    stack = SY - (Y_HEAD - (GAP + TOP_T + CH_T + SEP_T + STRAP_T + SKIN))
    print(f"Pod: {2*SX:.1f} wide x {2*SY:.1f} deep, {Z_NOSE:.0f} long (+{z_face - Z_NOSE:.1f} sensor); "
          f"stack off the head incl. base: {stack:.1f} mm")
    if SENSOR == "sen0599":
        print(f"Thread behind inner nut: {z_in - z_rear:.1f} mm")
    for n, (p, _) in parts.items():
        print(f"  {n}: {p.val().Volume()/1000:.2f} cm3")


if __name__ == "__main__":
    main()
