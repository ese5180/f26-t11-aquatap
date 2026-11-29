"""
AquaTap underwater test pod, REFINED: compact, streamlined, fully printed, no screws.

Built from the compact pod (../test_enclosure_compact, itself resized from Reider's
../test_enclosure at commit da86b38) around a fixed 50 x 40 x 32 mm electronics envelope
(50 along the pod, 40 across, 32 off the head) that already includes the Adafruit #1407
inductive receiver board and coil. The sensor mount, cap, gasket, snaps and pivot
mechanism are the same; new in this version:
  - receiver coil (d38.7 x 1.75) in a recess under the outer face, 1.5 mm of wall to the charging pad,
  - receiver board (24.2 x 9.8) on card-guide rails directly under the coil,
  - 3 mm LED behind a corner of the nose face, shining through a 0.8 mm skin,
  - inner sensor nut in its own chamber in front of the plug (the plug ring is only 28 mm tall now),
  - pivot axis halfway along the housing (tail to front plastic face) and centred across,
  - 31 x 31 mm strap base with a 22 x 5 mm strap tunnel,
  - streamlined shape: a 14 mm tail fairing (Kamm tail, hollow inside), an 11.5 mm nose that
    leaves the body tangentially (no crease at the cap joint), an elliptical strap base, and the
    logo moved to the +X side.
There is no switch or button: operating and standby are set over Bluetooth.

Layout (installed coordinates): the pod's long axis is +Z, which is also the swim
direction. The sensor looks forward out of the nose (+Z). -Y is the head side
(pivot + strap base), +Y faces out and is the charging face.

Parts (all printed):
  Body ........... PETG. Tail chamfer, straight section with the coil recess and board rails,
                   seal bore at the front. Prints tail-down.
  Nose cap ....... PETG, natural/translucent so the LED shows. Nose with the sensor bulkhead,
                   LED pocket and inner-nut chamber; plug with 4 snap tabs. Prints nose-down.
  Plug gasket .... TPU. Radial lip seal on the plug, against the body's bore.
  Sensor washer .. TPU. Seals the M19 sensor in the nose bulkhead.
  Pivot puck ..... PETG. Dovetail tongue that slides into the pod's head side, plus a bayonet hub.
  Strap base ..... PETG. Goggle-strap tunnel + bayonet socket; clicks -40..+40 deg in 10 deg steps.

Usage:
    python aquatap_test_enclosure.py                  # placeholder logo
    python aquatap_test_enclosure.py path/to/logo.svg   (or .png)
Outputs (./out): print-oriented STL + installed-position STEP per printed part, the purchased
parts (sensor, coil, board, LED) and the electronics envelope as STEP, and a fit-check assembly STEP.
"""
import sys, os, io
import numpy as np
import cadquery as cq
import cv2
from PIL import Image, ImageDraw, ImageFont

V = cq.Vector

# --------------------------------------------------------------------------
# Parameters (mm)
# --------------------------------------------------------------------------
# Sensor: DFRobot SEN0599 (= DYP-L08), per DFRobot dimension drawing V1.0. Interface unchanged.
S_THREAD_D = 19.0
S_NOSE_D = 19.0
S_NOSE_L = 11.2
S_NUT_D = 28.0          # front knurled flange and the supplied inner nut
S_NUT_T = 5.0
S_BODY_L = 34.0
S_HOLE_D = 19.6         # bulkhead hole
W_ID, W_OD, W_T = 17.8, 28.0, 2.0
W_BEAD_R, W_BEAD_W0, W_BEAD_W1, W_BEAD_H = 11.6, 1.4, 0.7, 0.5

# Electronics envelope (fixed). It already includes the #1407 receiver board and coil.
KEEP_X, KEEP_Y, KEEP_Z = 40.0, 32.0, 50.0     # across (X) x off the head (Y) x along the pod (Z)
KEEP_CLR = 0.5                                # installation clearance, every side

# Cavity cross-section and walls
CX, CY = KEEP_X / 2 + KEEP_CLR, KEEP_Y / 2 + KEEP_CLR    # 41 x 33
CR = 1.0                # tight inner corners (a sharp block corner still clears by ~0.3)
WALL = 3.0
SX, SY = CX + WALL, CY + WALL       # outside 47 x 39 ...
SR = 5.0                            # ... with 5 mm corners
HEAD_EXT = 1.0                      # ... + 1 mm on the head side for the dovetail -> 47 x 40

# Tail: a streamlined fairing behind the electronics, tangent to the body where it starts and
# about 45 degrees at its truncated end (Kamm tail). Its inside is open to the cavity.
TAIL_L = 14.0                   # fairing length
TAIL_INSET = (6.5, 6.0, 1.0)    # how far the end pulls in: each side (X), outer face (+Y), head side (-Y)
TAIL_R = 6.0                    # end-face corner radius
TAIL_P = 1.5                    # profile exponent (inset ~ s**p): 0 deg at the body, ~45 deg at the end
TAIL_WALL = 2.2                 # end cap
TAIL_END_CH = 0.4               # edge break only: the fairing already meets the bed at ~45 deg
STOP_PAD = (1.5, 8.0)           # block stops on the +/-X walls at the envelope's tail end: depth, height
H_N = TAIL_L + KEEP_Z + 2 * KEEP_CLR      # front of the cavity = front of the envelope + 0.5

# Seal bore (body) and plug (cap), in front of the envelope.
# The bore has 4 mm corners for the lip seal and still passes a sharp 40 x 32 block (0.46 at its corners).
BX, BY, BR = KEEP_X / 2 + 1.5, KEEP_Y / 2 + 1.5, 4.0    # 43 x 35
CLR = 0.3               # plug -> bore, radial
PX, PY, PR = BX - CLR, BY - CLR, BR - CLR
T_TAB = 1.2             # plug wall at the snap tabs
T_SEAL = 3.2            # plug wall under the gasket groove (1.6 mm left under the groove)
L_TAB = 9.0             # from the plug's free end to the thick seal wall (slits stop 0.2 short of it)
Z_P0 = H_N              # plug's free end, right in front of the envelope
Z_TAB = Z_P0 + L_TAB
Z_G = Z_TAB - 2.0       # seal reference: the groove starts 0.5 past the tabs
Z_J = Z_G + 8.3         # joint: cap shoulder on the body rim (69.3)
RIM_CH = 0.8            # lead-in chamfer on the bore mouth

# Nose: the d28 inner nut no longer fits inside the 28 mm-tall plug ring, so it gets its own
# chamber just in front of the plug; then the 6 mm bulkhead (inner-nut seat -> washer seat).
NUT_GAP = 0.5
NOSE_WALL = 6.0
Z_NOSE = Z_J + NUT_GAP + S_NUT_T + NOSE_WALL    # front plastic face (80.8)
NOSE_HX, NOSE_HY, NOSE_R = 17.0, 17.0, 7.0      # flat nose face 34 x 34 (washer + flange seat)
NOSE_CH = 0.4           # edge break only (the cap prints nose-down)
NOSE_P = 1.6            # nose profile exponent: tangent to the body at the joint, <= ~47 deg at the face
SECTIONS = (0.0, 0.05, 0.15, 0.3, 0.5, 0.75, 1.0)   # loft stations for the nose and tail, packed near the
                                                     # body so the surface leaves it tangentially
CHAMBER = (17.5, 16.0, 6.0)     # inner-nut chamber half-widths + corner radius
CH_TRANS = (0.5, 1.5)           # 45-degree step from the seal ring into the chamber (behind / in front of the joint);
                                # it starts 0.3 past the groove shelf so 1.3 mm of wall stays round the shelf corner

# Snap tabs (on the plug) and pockets (in the bore). All on the dry side of the seal.
TAB_W = 16.0
SLIT_W = 1.2
BUMP_H = 0.55           # 0.25 mm flex over the bore: ~1.1 % peak strain at the tab root
BUMP_Z = (Z_P0 + 0.9, Z_P0 + 3.0)
POCKET_D = 0.45
POCKET_Z = (Z_P0 + 0.6, Z_P0 + 3.3)

# Plug groove + TPU lip gasket: Reider's profile, mirrored along Z (s = z - Z_G, u = outward)
G_D = 1.6
G_S0 = 7.5
G_HB = 3.4
LIP_ROOT = (4.0, 3.0)
LIP_U = 1.3
LIP_DROP = 1.5

# Inductive receiver, Adafruit #1407 (set diagram: receiver coil d38.7, receiver board 24.2 x 9.8;
# product page: coil 1.75 thick, board 3 mm at its tallest). The diagram dimensions the 29.9 mm
# inner diameter on the transmitter coil; the receiver coil is assumed to match.
COIL_OD, COIL_ID, COIL_T = 38.7, 29.9, 1.75
COIL_SKIN = 1.5         # wall between the coil and the charging pad
COIL_CLR = 0.3          # radial, recess -> coil
COIL_ZC = (TAIL_L + KEEP_CLR + H_N - KEEP_CLR) / 2       # centred on the envelope
COIL_RIBS = (0.0, 60.0, 120.0, 180.0, 240.0, 300.0)      # crush ribs (deg, from +X toward +Z)
RIB_R, RIB_GRIP = 0.5, 0.1                               # rib radius, interference with the coil
LEAD_NOTCH = (4.0, 2.5)                                  # notch for the coil leads (toward the nose)
BOARD_L, BOARD_W, BOARD_T, BOARD_PCB = 24.2, 9.8, 3.0, 1.6   # PCB thickness assumed 1.6
BOARD_GAP = 0.3         # coil underside -> board back
BOARD_DZ = 2.0          # board centre is 2 mm nose-ward of the coil centre (keeps its stop in the coil's hole)
RAIL_T, GROOVE_D, RAIL_SIDE, LIP_T = 1.6, 0.8, 0.2, 0.8
RAIL_Z = (-9.0, 12.0)   # rails, relative to the coil centre (they pass through the coil's hole)
STOP_W = 5.0            # wedge stop at the board's tail end
CHARGE_MARK = (36.0, 0.6, 0.3)   # target ring on the outer face: diameter, width, depth

# 3 mm LED (Kingbright WP7104 T-1: rim d3.2, body d2.8-2.9, 5.4 +/-0.5 tip to rim back,
# leads 0.5 sq at 2.54, first bend >= 2 mm below the base)
LED_X, LED_Y = 12.0, 12.0       # nose-face corner on the outer side
LED_BORE = 3.1
LED_RIM_D, LED_RIM_DEPTH = 4.1, 1.5
LED_WINDOW = 0.8                # skin left in front of the dome
LED_LEN, LED_RIM_T, LED_BODY_D, LED_RIM = 5.4, 1.0, 2.9, 3.2

# Pivot (axis normal to the head, through the head-side face, halfway along the housing)
PIV_Z = Z_NOSE / 2
TONGUE_L = 22.0         # was 30: the slot must end before the seal bore
DT_W0, DT_W1, DT_D = 24.0, 27.0, 2.5
DT_Z1 = PIV_Z + TONGUE_L / 2 + 0.3
DT_CLR = 0.2
DT_WEDGE, DT_WEDGE_L = 0.5, 12.0
# hub / bayonet / detent (pivot-local: z = distance from the pod face toward the head)
GAP = 0.4
TOP_T = 2.0
NECK_R = 10.0
HOLE_R = 10.25
LUG_T = 2.0
LUG_R = 12.0
LUG_HALF = 15.0
CH_T = 2.2
SEP_T = 1.0
STRAP_W = 22.0          # clear tunnel width
STRAP_T = 5.0           # clear tunnel height
SKIN = 1.2
BASE_CH = 0.7           # head-side edge chamfer (prints head-side down)
BASE_TOP_R = 1.2        # pod-side edge fillet
BASE_HX, BASE_HY = 15.5, 20.0   # elliptical plan, 31 across x 40 along the flow (bayonet + detents need r 13.45)
ARM_A0, ARM_A1 = 20.0, 80.0
ARM_T = 2.0
NUB_A = 75.0
NUB_R, NUB_CR = 0.65, 10.05
NOTCH_R, HOME_R = 0.75, 0.95
DETENTS = list(range(-40, 41, 10))
STOP = 45.0
GATE = (46.0, 50.0)
GATE_RISE = 0.2
ENTRY = 90.0

# Chest-strap base: an alternative to the goggle-strap base with the same bayonet socket, so the
# same pod and puck click onto either. A wedge on the chest side tilts the sonar away from the
# chest (toward the pool floor when swimming face-down) so it looks under the chin and arms.
CHEST_TILT = 10.0                          # deg; keeps the pool floor beyond the 3 m alert range down to ~1.2 m-deep pools
CHEST_STRAP_W, CHEST_STRAP_T = 36.0, 3.5   # clear tunnel: elastic chest straps up to ~35 mm wide
CHEST_SKIN = 1.5                           # under the strap at the base's tail end; the wedge adds more toward the nose
CHEST_HX, CHEST_HY = 26.0, 24.0            # elliptical plan: 52 along the strap x 48 along the body
CHEST_EDGE_R = 2.0                         # chest-side edge fillet
CHEST_BED_CH = 0.6                         # pod-side edge chamfer (prints pod side down)

# Logo, debossed on the +X side (the outer face carries the charging target now)
LOGO_W, LOGO_H = 30.0, 20.0
LOGO_DEPTH = 0.6
LOGO_ZC = COIL_ZC

Y_HEAD = -(SY + HEAD_EXT)      # head-side face of the body (= pod face for the pivot)
Y_SKIN = SY - COIL_SKIN        # recess floor (18.0)
Y_COIL0 = Y_SKIN - COIL_T      # coil underside (16.25)
Y_PCB1 = Y_COIL0 - BOARD_GAP   # board back (15.95)
Y_PCB0 = Y_PCB1 - BOARD_PCB    # PCB component side (14.35)
Y_GROOVE = (Y_PCB0 - 0.075, Y_PCB1 + 0.075)
Y_RAIL0 = Y_GROOVE[0] - LIP_T
BOARD_Z = (COIL_ZC + BOARD_DZ - BOARD_L / 2, COIL_ZC + BOARD_DZ + BOARD_L / 2)
# receiver zone inside the envelope: the board and its rails, + 0.3 mm (the rest of the envelope is untouched)
RX_ZONE = (BOARD_W / 2 + RAIL_SIDE - GROOVE_D + RAIL_T + 0.3,     # half-width (rails' outer faces + 0.3)
           Y_PCB1 - BOARD_T - 0.3,                                # lowest y (board components - 0.3)
           BOARD_Z[0] - 0.2 - (Y_SKIN - (Y_PCB0 + 0.3)) - 0.3,    # tail end (wedge foot - 0.3)
           BOARD_Z[1] + 0.3)                                      # nose end (board + 0.3)


# --------------------------------------------------------------------------
def rrect(hx, hy, r):
    return cq.Workplane("XY").sketch().rect(2 * hx, 2 * hy).vertices().fillet(r).finalize()


def rr_wire(hx, hy, r, z, cy=0.0):
    return rrect(hx, hy, r).extrude(0.01).translate((0, cy, z)).faces("<Z").val().outerWire()


def rr_prism(hx, hy, r, z0, h, cy=0.0):
    return rrect(hx, hy, r).extrude(h).translate((0, cy, z0))


def loft(*wires):
    return cq.Workplane().add(cq.Solid.makeLoft(list(wires)))


def cyl_y(r, x, y0, y1, z):
    return cq.Workplane().add(cq.Solid.makeCylinder(r, y1 - y0, V(x, y0, z), V(0, 1, 0)))


def cyl_z(r, x, y, z0, z1):
    return cq.Workplane().add(cq.Solid.makeCylinder(r, z1 - z0, V(x, y, z0), V(0, 0, 1)))


def yz_prism(pts_yz, x0, x1):
    """Prism with a (y, z) profile, from x0 to x1."""
    return cq.Workplane("YZ", origin=(x0, 0, 0)).polyline(pts_yz).close().extrude(x1 - x0)


def body_section():
    """Body straight section (also the cap's outline at the joint), extended HEAD_EXT on -Y."""
    return SX, SY + HEAD_EXT / 2, SR, -HEAD_EXT / 2


def taper_loft(z_full, z_end, inset, r_end, p, stations=SECTIONS):
    """Smooth loft from the body section at z_full to a section pulled in by `inset` =
    (each side, outer face, head side) at z_end. The inset grows as s**p (s = 0..1), so the
    surface leaves the body tangentially and is steepest at the end."""
    bx, by, br, bcy = body_section()
    top0, bot0 = bcy + by, bcy - by
    wires = []
    for s in stations:
        f = s ** p
        hx, top, bot = bx - f * inset[0], top0 - f * inset[1], bot0 + f * inset[2]
        wires.append(rr_wire(hx, (top - bot) / 2, br + f * (r_end - br), z_full + s * (z_end - z_full), (top + bot) / 2))
    return loft(*wires)


def tail_outer():
    return taper_loft(TAIL_L, 0.0, TAIL_INSET, TAIL_R, TAIL_P)


def tail_hollow():
    """Inside of the tail fairing, open to the cavity: walls follow the outside 3 mm in,
    the head-side floor stays level with the cavity (keeps 1.5 mm under the dovetail slot)."""
    bx, by, br, bcy = body_section()
    top0 = bcy + by
    wires = []
    for s in SECTIONS:
        z = TAIL_L - s * (TAIL_L - TAIL_WALL)
        f = ((TAIL_L - z) / TAIL_L) ** TAIL_P
        hx = bx - f * TAIL_INSET[0] - WALL
        top = top0 - f * TAIL_INSET[1] - WALL
        bot = -CY
        wires.append(rr_wire(hx, (top - bot) / 2, CR + f * (TAIL_R - SR), z, (top + bot) / 2))
    return loft(*wires)


def stop_pads():
    """Two pads on the +/-X walls the electronics block rests against (0.5 mm behind it),
    with 45-degree undersides so they print tail-down."""
    d, h = STOP_PAD
    pads = None
    for s in (1, -1):
        prof = [(s * (CX - d), TAIL_L), (s * (CX + 0.3), TAIL_L), (s * (CX + 0.3), TAIL_L - d - 0.3)]
        pad = cq.Workplane("XZ").polyline(prof).close().extrude(h / 2, both=True)
        pads = pad if pads is None else pads.union(pad)
    return pads


def sweep_profile(pts_uz, hx=PX, hy=PY, r=PR):
    """Sweep a closed (u, z) profile around a rounded-rect path (default: the plug's outer face)."""
    path = (cq.Workplane("XY").moveTo(0, -hy).lineTo(hx - r, -hy)
            .radiusArc((hx, -hy + r), -r).lineTo(hx, hy - r)
            .radiusArc((hx - r, hy), -r).lineTo(-hx + r, hy)
            .radiusArc((-hx, hy - r), -r).lineTo(-hx, -hy + r)
            .radiusArc((-hx + r, -hy), -r).close()).wire().val()
    wire = cq.Wire.makePolygon([cq.Vector(0, -hy - u, z) for u, z in pts_uz], close=True)
    return cq.Workplane().add(cq.Solid.sweep(wire, [], path, makeSolid=True, transitionMode="right"))


def _plug_z(pts_us):
    return [(u, Z_G + s) for u, s in pts_us]


def groove_profile():
    sr = G_S0 - G_HB
    return _plug_z([(0.5, G_S0), (-G_D, G_S0), (-G_D, sr), (0.0, sr - G_D), (0.5, sr - G_D - 0.5)])


def gasket_profile():
    sr = G_S0 - G_HB
    l0, l1 = LIP_ROOT
    return _plug_z([(-G_D, G_S0), (0.0, G_S0), (0.0, l0), (LIP_U, l0 + LIP_DROP),
                    (LIP_U, l1 + LIP_DROP), (0.0, l1), (0.0, sr - G_D + 0.2), (-G_D, sr + 0.2)])


def face_prism(face_dist, prof_uz, length, ang):
    """Prism with (u, z) profile on the -Y face at distance face_dist, then rotated to `ang`."""
    p = (cq.Workplane("YZ", origin=(-length / 2, 0, 0))
         .polyline([(-(face_dist + u), z) for u, z in prof_uz]).close().extrude(length))
    return p.rotate((0, 0, 0), (0, 0, 1), ang)


def faces(hx, hy):
    """(half-width to that face, rotation) for the -Y, +Y, +X and -X faces."""
    return [(hy, 0), (hy, 180), (hx, 90), (hx, -90)]


# --------------------------------------------------------------------------
# Body
# --------------------------------------------------------------------------
def body_cavity():
    """Everything cut from the inside of the body: hollow tail, cavity, seal bore + lead-in, snap pockets."""
    cav = tail_hollow().union(rr_prism(CX, CY, CR, TAIL_L, H_N - TAIL_L + 0.5))
    z_b = H_N - KEEP_CLR       # the bore starts at the envelope's front face
    cav = cav.union(rr_prism(BX, BY, BR, z_b, Z_J - z_b + 1))
    cav = cav.union(loft(rr_wire(BX, BY, BR, Z_J - RIM_CH),
                         rr_wire(BX + RIM_CH + 0.01, BY + RIM_CH + 0.01, BR + RIM_CH + 0.01, Z_J + 0.01)))
    z0, z1 = POCKET_Z
    prof = [(-0.5, z0 - 0.5), (0.0, z0), (POCKET_D, z0 + POCKET_D),
            (POCKET_D, z1 - POCKET_D), (0.0, z1), (-0.5, z1 + 0.5)]
    for d, ang in faces(BX, BY):
        cav = cav.union(face_prism(d, prof, TAB_W - 2, ang))
    return cav


def coil_recess():
    """Pocket in the inside of the outer wall for the receiver coil, plus a notch for its leads."""
    r = COIL_OD / 2 + COIL_CLR
    rec = cyl_y(r, 0, CY - 0.01, Y_SKIN, COIL_ZC)
    w, l = LEAD_NOTCH
    notch = (cq.Workplane("XY").box(w, Y_SKIN - CY + 0.01, r + l - (r - 1.0), centered=(True, False, False))
             .translate((0, CY - 0.01, COIL_ZC + r - 1.0)))
    return rec.union(notch)


def coil_ribs():
    """Crush ribs round the coil recess: 0.1 mm grip on the d38.7 coil."""
    r_c = COIL_OD / 2 - RIB_GRIP + RIB_R
    ribs = None
    for a in COIL_RIBS:
        t = np.radians(a)
        rib = cyl_y(RIB_R, r_c * np.cos(t), CY, Y_SKIN + 0.01, COIL_ZC + r_c * np.sin(t))
        ribs = rib if ribs is None else ribs.union(rib)
    return ribs


def board_rails():
    """Card-guide rails for the receiver board, hanging from the recess floor through the coil's hole,
    plus a wedge stop at the board's tail end. 45-degree undersides so they print tail-down."""
    za, zb = COIL_ZC + RAIL_Z[0], COIL_ZC + RAIL_Z[1]
    y_top = Y_SKIN + 0.05
    drop = y_top - Y_RAIL0
    x_i = BOARD_W / 2 + RAIL_SIDE - GROOVE_D          # rail inner face (4.3)
    prof = [(y_top, za), (y_top, zb), (Y_RAIL0, zb), (Y_RAIL0, za + drop)]
    g0, g1 = Y_GROOVE
    rails = None
    for s in (1, -1):
        x0, x1 = (x_i, x_i + RAIL_T) if s > 0 else (-x_i - RAIL_T, -x_i)
        rail = yz_prism(prof, x0, x1)
        gx0, gx1 = (x_i - 0.01, x_i + GROOVE_D) if s > 0 else (-x_i - GROOVE_D, -x_i + 0.01)
        rail = rail.cut(cq.Workplane("XY").box(gx1 - gx0, g1 - g0, zb - za + 2, centered=False)
                        .translate((gx0, g0, za - 1)))
        # friction bump on the lower lip near the rails' front end
        rail = rail.union(cq.Workplane("XY").box(gx1 - gx0 - 0.01, 0.16, 1.5, centered=False)
                          .translate((gx0 + 0.005, g0 - 0.01, zb - 2.5)))
        rails = rail if rails is None else rails.union(rail)
    z_s = BOARD_Z[0] - 0.2                              # stop face
    y_s = Y_PCB0 + 0.3                                  # stop reaches down past the PCB's mid-line
    wedge = yz_prism([(y_top, z_s), (y_s, z_s), (y_top, z_s - (y_top - y_s))], -STOP_W / 2, STOP_W / 2)
    return rails.union(wedge)


def charge_mark():
    """Shallow target ring on the outer face: put the charging pad's coil here."""
    d, w, dep = CHARGE_MARK
    ring = cyl_y(d / 2 + w / 2, 0, SY - dep, SY + 1, COIL_ZC).cut(cyl_y(d / 2 - w / 2, 0, SY - dep - 1, SY + 2, COIL_ZC))
    return ring


def build_body(logo_mask=None):
    bx, by, br, bcy = body_section()
    body = tail_outer().faces("<Z").edges().chamfer(TAIL_END_CH)
    body = body.union(rr_prism(bx, by, br, TAIL_L, Z_J - TAIL_L, bcy))
    body = body.cut(body_cavity())
    body = body.union(stop_pads())
    body = body.cut(coil_recess())
    body = body.union(coil_ribs())
    body = body.union(board_rails())
    body = body.cut(charge_mark())
    # dovetail slot for the pivot puck (open toward the tail, narrowing 0.5 mm over its last 12 mm)
    def dt_wire(z, shrink):
        w0, w1 = DT_W0 / 2 - shrink, DT_W1 / 2 - shrink
        return cq.Wire.makePolygon([cq.Vector(-w0, Y_HEAD - 0.5, z), cq.Vector(w0, Y_HEAD - 0.5, z),
                                    cq.Vector(w1, Y_HEAD + DT_D, z), cq.Vector(-w1, Y_HEAD + DT_D, z)], close=True)
    z_free = DT_Z1 - DT_WEDGE_L
    body = body.cut(cq.Workplane("XY").polyline([(-DT_W0 / 2, Y_HEAD - 0.5), (DT_W0 / 2, Y_HEAD - 0.5),
                                                  (DT_W1 / 2, Y_HEAD + DT_D), (-DT_W1 / 2, Y_HEAD + DT_D)])
                    .close().extrude(z_free + 1).translate((0, 0, -1)))
    body = body.cut(cq.Workplane().add(cq.Solid.makeLoft([dt_wire(z_free, 0.0), dt_wire(DT_Z1, DT_WEDGE / 2)], True)))
    # logo, debossed on the +X side: reads left to right seen from +X, letter tops toward the outer face
    if logo_mask is not None:
        lg = logo_solid(logo_mask, 0, LOGO_DEPTH + 0.5).val()
        m = cq.Matrix([[0, 0, 1, SX - LOGO_DEPTH], [0, 1, 0, -HEAD_EXT / 2], [-1, 0, 0, LOGO_ZC], [0, 0, 0, 1]])
        body = body.cut(cq.Workplane().add(lg.transformGeometry(m)))
    return body


# --------------------------------------------------------------------------
# Nose cap
# --------------------------------------------------------------------------
def cap_hollow():
    """The cap's inside: thin wall at the tabs, thick seal ring, then a 45-degree step into the
    inner-nut chamber, whose front face is the inner-nut seat."""
    z_ceil = Z_NOSE - NOSE_WALL
    ring = (PX - T_SEAL, PY - T_SEAL, max(PR - T_SEAL, 0.5))
    za, zb = Z_J - CH_TRANS[0], Z_J + CH_TRANS[1]
    cx, cy, cr = CHAMBER
    h = rr_prism(PX - T_TAB, PY - T_TAB, PR - T_TAB, Z_P0 - 1, Z_TAB - Z_P0 + 1)
    # ring, step and chamber meet face to face (an overlap leaves slivers on the loft's B-spline sides)
    h = h.union(rr_prism(*ring, Z_TAB - 0.01, za - Z_TAB + 0.01))
    h = h.union(loft(rr_wire(*ring, za), rr_wire(cx, cy, cr, zb)))
    h = h.union(rr_prism(cx, cy, cr, zb, z_ceil - zb))
    return h


def led_pocket():
    """LED pocket through the bulkhead from the chamber side, stopping LED_WINDOW short of the nose face."""
    z_ceil = Z_NOSE - NOSE_WALL
    p = cyl_z(LED_BORE / 2, LED_X, LED_Y, z_ceil - 1.0, Z_NOSE - LED_WINDOW)
    return p.union(cyl_z(LED_RIM_D / 2, LED_X, LED_Y, z_ceil - 1.0, z_ceil + LED_RIM_DEPTH))


def nose_solid():
    """Nose from the body outline at the joint (tangent, no crease) to the flat face."""
    bx, by, br, bcy = body_section()
    top0, bot0 = bcy + by, bcy - by
    inset = (bx - NOSE_HX, top0 - NOSE_HY, -NOSE_HY - bot0)
    nose = taper_loft(Z_J, Z_NOSE, inset, NOSE_R, NOSE_P)
    return nose.faces(">Z").edges().chamfer(NOSE_CH)


def build_cap():
    cap = nose_solid().union(rr_prism(PX, PY, PR, Z_P0, Z_J - Z_P0 + 0.5))
    cap = cap.cut(cap_hollow())
    cap = cap.cut(sweep_profile(groove_profile()))
    z_ceil = Z_NOSE - NOSE_WALL
    cap = cap.cut(cyl_z(S_HOLE_D / 2, 0, 0, z_ceil - 1, Z_NOSE + 1))
    cap = cap.cut(led_pocket())
    # snap tabs: slits from the plug's free end + outward bumps near it
    z0, z1 = BUMP_Z
    bprof = [(-0.4, z0), (0.0, z0), (BUMP_H, z0 + BUMP_H), (BUMP_H, z1 - BUMP_H), (0.0, z1), (-0.4, z1)]
    for d, ang in faces(PX, PY):
        for sx in (-1, 1):
            s = (cq.Workplane("XY").box(SLIT_W, T_TAB + 2, Z_TAB - 0.2 - (Z_P0 - 1), centered=(True, True, False))
                 .translate((sx * (TAB_W / 2 + SLIT_W / 2), -(d - T_TAB / 2), Z_P0 - 1)))
            cap = cap.cut(s.rotate((0, 0, 0), (0, 0, 1), ang))
        cap = cap.union(face_prism(d, bprof, TAB_W - 3, ang))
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


# --------------------------------------------------------------------------
# Logo
# --------------------------------------------------------------------------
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


def bold_font(size):
    """Poppins Bold if present (Linux), else a Windows / macOS bold, else Pillow's built-in font."""
    for p in ("/usr/share/fonts/truetype/google-fonts/Poppins-Bold.ttf",
              "C:/Windows/Fonts/segoeuib.ttf", "C:/Windows/Fonts/arialbd.ttf",
              "/Library/Fonts/Arial Bold.ttf", "/System/Library/Fonts/Supplemental/Arial Bold.ttf"):
        if os.path.exists(p):
            return ImageFont.truetype(p, size)
    return ImageFont.load_default(size)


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
    font = bold_font(300)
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
    return w.rotate((0, 0, 0), (0, 0, 1), 90 - a1)


def _at(a, r):
    t = np.radians(a)
    return (r * np.sin(t), r * np.cos(t))


def build_puck_local():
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


def _base_local(hx, hy, strap_w, strap_t, skin, tilt=0.0):
    """Strap base with the bayonet socket and detents. tilt > 0 adds a wedge on the body side,
    thickest at the nose end, so the pod leans that many degrees away from the body."""
    z_top = GAP
    z_ch = GAP + TOP_T
    z_sep = z_ch + CH_T
    z_tun = z_sep + SEP_T
    z_bot = z_tun + strap_t + skin
    if tilt:
        # chest base: wedge underneath (cut by the tilted chest plane), round body-side edge,
        # chamfered pod-side edge because it prints pod side down
        rise = 2 * hy * np.tan(np.radians(tilt))
        base = cq.Workplane("XY").ellipse(hx, hy).extrude(z_bot + rise + 1.0 - z_top).translate((0, 0, z_top))
        chest = (cq.Workplane("XY").box(400, 400, 100, centered=(True, True, False))
                 .rotate((0, 0, 0), (1, 0, 0), tilt).translate((0, -hy, z_bot)))
        base = base.cut(chest)
        base = base.faces(">Z").edges().fillet(CHEST_EDGE_R)
        base = base.faces("<Z").edges().chamfer(CHEST_BED_CH)
    else:
        # goggle base: chamfer on the head side (prints head side down), fillet toward the pod
        base = cq.Workplane("XY").ellipse(hx, hy).extrude(z_bot - z_top).translate((0, 0, z_top))
        base = base.faces(">Z").edges().chamfer(BASE_CH)
        base = base.faces("<Z").edges().fillet(BASE_TOP_R)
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
    # strap tunnel (along x), under the socket
    base = base.cut(cq.Workplane("XY").box(2 * hx + 2, strap_w, strap_t, centered=(True, True, False))
                    .translate((0, 0, z_tun)))
    # "nose" arrow on the base top so the base goes on the right way round
    base = base.cut(cq.Workplane("XY").polyline([(-2.5, hy - 4.5), (2.5, hy - 4.5), (0, hy - 1.6)])
                    .close().extrude(0.6).translate((0, 0, z_top - 0.01)))
    return base


def build_base_local():
    return _base_local(BASE_HX, BASE_HY, STRAP_W, STRAP_T, SKIN)


def build_chest_base_local():
    return _base_local(CHEST_HX, CHEST_HY, CHEST_STRAP_W, CHEST_STRAP_T, CHEST_SKIN, CHEST_TILT)


def chest_plane_local():
    """(point, inward normal) of the chest surface in the pivot-local frame (normal points into the body)."""
    t = np.radians(CHEST_TILT)
    z_bot = GAP + TOP_T + CH_T + SEP_T + CHEST_STRAP_T + CHEST_SKIN
    return np.array([0.0, -CHEST_HY, z_bot]), np.array([0.0, -np.sin(t), np.cos(t)])


def rotate_pod_parts(wp, phi):
    """Rotate pod-side geometry by pod angle phi about the pivot axis (global, through the pod face)."""
    return wp.rotate((0, Y_HEAD, PIV_Z), (0, Y_HEAD - 1, PIV_Z), -phi)


def build_puck():
    return to_global(build_puck_local())


def build_base():
    return to_global(build_base_local())


def build_chest_base():
    return to_global(build_chest_base_local())


def local_to_global(p):
    """Pivot-local point/vector -> installed coordinates (same mapping as to_global)."""
    x, y, z = p
    return np.array([x, -z, y])


def chest_plane():
    """(point, inward normal) of the chest surface in installed coordinates."""
    p, n = chest_plane_local()
    return local_to_global(p) + np.array([0.0, Y_HEAD, PIV_Z]), local_to_global(n)


# --------------------------------------------------------------------------
# Purchased parts and allowances (for fit checks; not printed)
# --------------------------------------------------------------------------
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
    cable = cyl(H_N, 4.0, z_rear - H_N)    # stub: the cable plugs into the electronics' front face here
    z_in = Z_NOSE - NOSE_WALL - S_NUT_T
    return sensor, nut(z_nut), nut(z_in), cable, washer, z_face, z_rear, z_in


def build_coil():
    """Receiver coil, seated in its recess."""
    return (cyl_y(COIL_OD / 2, 0, Y_COIL0, Y_SKIN, COIL_ZC)
            .cut(cyl_y(COIL_ID / 2, 0, Y_COIL0 - 1, Y_SKIN + 1, COIL_ZC)))


def build_board():
    """Receiver board in its rails: 1.6 mm PCB (back toward the coil) + a component allowance to 3 mm."""
    z0, z1 = BOARD_Z
    pcb = (cq.Workplane("XY").box(BOARD_W, BOARD_PCB, BOARD_L, centered=(True, False, False))
           .translate((0, Y_PCB0, z0)))
    comp = (cq.Workplane("XY").box(BOARD_W - 1.6, BOARD_T - BOARD_PCB, BOARD_L - 1.6, centered=(True, False, False))
            .translate((0, Y_PCB1 - BOARD_T, z0 + 0.8)))
    return pcb.union(comp)


def build_led():
    """3 mm LED (WP7104 envelope): dome against the window, rim behind, 4 mm of straight leads."""
    z_t = Z_NOSE - LED_WINDOW
    r = LED_BODY_D / 2
    led = cyl_z(r, LED_X, LED_Y, z_t - LED_LEN, z_t - r)
    led = led.union(cq.Workplane().add(cq.Solid.makeSphere(r, V(LED_X, LED_Y, z_t - r), angleDegrees1=0, angleDegrees2=90)))
    led = led.union(cyl_z(LED_RIM / 2, LED_X, LED_Y, z_t - LED_LEN, z_t - LED_LEN + LED_RIM_T))
    tx, ty = -1 / np.sqrt(2), 1 / np.sqrt(2)                    # leads side by side, tangential
    for s in (-1, 1):
        lx, ly = LED_X + s * 1.27 * tx, LED_Y + s * 1.27 * ty
        led = led.union(cq.Workplane("XY").box(0.5, 0.5, 4.0).translate((lx, ly, z_t - LED_LEN - 2.0)))
    return led


def build_envelope():
    """The fixed 50 x 40 x 32 electronics envelope, at its installed position."""
    k0 = H_N - KEEP_CLR - KEEP_Z
    return (cq.Workplane("XY").box(KEEP_X, KEEP_Y, KEEP_Z, centered=(True, True, False)).translate((0, 0, k0)))


def rx_zone(full_length=False):
    """Part of the envelope the receiver board and its rails occupy (top centre). With
    full_length, the channel runs back to the envelope's tail end: the electronics block has to
    pass the rails when it slides in from the front."""
    hw, y0, z0, z1 = RX_ZONE
    k0 = H_N - KEEP_CLR - KEEP_Z
    if full_length:
        z0 = k0 - 0.1
    return (cq.Workplane("XY").box(2 * hw, KEEP_Y / 2 + 1 - y0, z1 - z0, centered=(True, False, False))
            .translate((0, y0, z0)))


def build_block():
    """Electronics block used for the fit checks: the envelope minus the receiver channel."""
    return build_envelope().cut(rx_zone(full_length=True))


# --------------------------------------------------------------------------
def main():
    logo_path = sys.argv[1] if len(sys.argv) > 1 else None
    out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "out")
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
    chest_l = build_chest_base_local()                                        # pod side down
    chest_print = chest_l.translate((0, 0, -chest_l.val().BoundingBox().zmin))

    def flip_to_bed(wp):
        f = wp.rotate((0, 0, 0), (1, 0, 0), 180)
        return f.translate((0, 0, -f.val().BoundingBox().zmin))

    def to_bed(wp):
        return wp.translate((0, 0, -wp.val().BoundingBox().zmin))

    parts = {"AquaTap_Pod_Body": (body, body),                       # tail-down
             "AquaTap_Pod_NoseCap": (cap, flip_to_bed(cap)),         # nose-down
             "AquaTap_PlugGasket_TPU": (gasket, to_bed(gasket)),     # lip flares up-out
             "AquaTap_SensorWasher_TPU": (washer, washer),
             "AquaTap_Pivot_Puck": (build_puck(), puck_print),
             "AquaTap_Pivot_StrapBase": (build_base(), base_print),
             "AquaTap_Pivot_ChestBase": (build_chest_base(), chest_print)}
    for name, (inst, prn) in parts.items():
        cq.exporters.export(inst, f"{out}/{name}.step")
        cq.exporters.export(prn, f"{out}/{name}.stl", tolerance=0.02, angularTolerance=0.1)

    sensor, nut_o, nut_i, cable, washer_inst, z_face, z_rear, z_in = build_sensor()
    coil, board, led, env = build_coil(), build_board(), build_led(), build_envelope()
    bought = {"Purchased_SEN0599_dummy": sensor.union(nut_o).union(nut_i).union(cable),
              "Purchased_1407_receiver_coil": coil, "Purchased_1407_receiver_board": board,
              "Purchased_LED_3mm": led, "Electronics_envelope_50x40x32": env}
    for name, shp in bought.items():
        cq.exporters.export(shp, f"{out}/{name}.step")

    def assembly(name, base_part, base_name):
        return (cq.Assembly(name=name)
                .add(body, name="body", color=cq.Color(0.15, 0.45, 0.75, 1))
                .add(cap, name="nose_cap", color=cq.Color(0.85, 0.88, 0.92, 1))
                .add(gasket, name="plug_gasket_TPU", color=cq.Color(0.1, 0.1, 0.1, 1))
                .add(washer_inst, name="sensor_washer_TPU", color=cq.Color(0.1, 0.1, 0.1, 1))
                .add(sensor, name="SEN0599_body", color=cq.Color(0.55, 0.55, 0.55, 1))
                .add(nut_o, name="SEN0599_front_flange", color=cq.Color(0.3, 0.3, 0.3, 1))
                .add(nut_i, name="SEN0599_inner_nut", color=cq.Color(0.3, 0.3, 0.3, 1))
                .add(cable, name="SEN0599_cable", color=cq.Color(0.05, 0.05, 0.05, 1))
                .add(coil, name="receiver_coil_1407", color=cq.Color(0.8, 0.45, 0.2, 1))
                .add(board, name="receiver_board_1407", color=cq.Color(0.0, 0.6, 0.3, 1))
                .add(led, name="LED_3mm", color=cq.Color(0.9, 0.2, 0.2, 1))
                .add(env.cut(rx_zone()), name="electronics_envelope_50x40x32", color=cq.Color(0.9, 0.35, 0.25, 0.3))
                .add(build_puck(), name="pivot_puck", color=cq.Color(0.95, 0.6, 0.15, 1))
                .add(base_part, name=base_name, color=cq.Color(0.2, 0.2, 0.22, 1)))

    assembly("AquaTap_TestPod_Refined", build_base(), "goggle_strap_base").export(f"{out}/AquaTap_TestPod_assembly.step")
    assembly("AquaTap_TestPod_ChestMount", build_chest_base(), "chest_strap_base").export(
        f"{out}/AquaTap_TestPod_chest_assembly.step")

    off_head = SY - (Y_HEAD - (GAP + TOP_T + CH_T + SEP_T + STRAP_T + SKIN))
    print(f"Pod: {2*SX:.1f} wide x {2*SY + HEAD_EXT:.1f} deep, {Z_NOSE:.1f} long (+{z_face - Z_NOSE:.1f} sensor "
          f"= {z_face:.1f}); {off_head:.1f} off the head incl. base; pivot at z {PIV_Z:.1f}")
    p, n = chest_plane()
    off = lambda q: -np.dot(np.array(q) - p, n)
    print(f"Chest mount: tilted {CHEST_TILT:.0f} deg; pod's outer face {off((0, SY, PIV_Z)):.1f} mm off the chest at the "
          f"pivot, sensor face {off((0, 0, z_face)):.1f}, tail {off((0, SY, 0)):.1f}")
    print(f"Thread behind inner nut: {z_in - z_rear:.1f} mm; sensor rear -> envelope {z_rear - (H_N - KEEP_CLR):.1f} mm")
    for n, (p, _) in parts.items():
        print(f"  {n}: {p.val().Volume()/1000:.2f} cm3")


if __name__ == "__main__":
    main()
