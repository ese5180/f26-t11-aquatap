"""
AquaTap underwater test enclosure: fully printed, no screws, snap-on cap.

Parts (all printed):
  Box ............ PETG/ASA. 60 mm cube cavity; the top of the walls is the "neck".
  Cap ............ PETG/ASA. Plate + skirt that slides over the neck and clicks onto
                   4 snap tabs; debossed logo on top.
  Neck gasket .... TPU. Sits in a groove around the neck; a flexible lip seals
                   radially against the inside of the cap skirt.
  Sensor washer .. TPU. Seals the DFRobot SEN0599 / DYP-L08 sensor where it passes
                   through the wall (M19x1.5 thread, 28 mm nuts).

Why a radial lip seal: a printed snap can't clamp a face gasket hard enough, but a
radial seal is squeezed by geometry, not by clamp force. The snaps only have to keep
the cap from lifting off, and external water pressure pushes the cap closed anyway.

Goggle strap: thread the strap straight through the channel in the base.

Usage:
    python3 aquatap_test_enclosure.py                  # placeholder logo
    python3 aquatap_test_enclosure.py path/to/logo.svg   (or .png)
Outputs (./out): print-oriented STL + installed-position STEP per part, plus a
fit-check assembly STEP with a dummy sensor.
"""
import sys, os, io
import numpy as np
import cadquery as cq
import cv2
from PIL import Image, ImageDraw, ImageFont

# --------------------------------------------------------------------------
# Parameters (mm)
# --------------------------------------------------------------------------
CAV = 60.0          # internal cavity: CAV x CAV x CAV cube
CAV_R = 4.0         # cavity vertical-edge radius
WALL = 4.0          # side walls and floor

# Goggle-strap mount: a plinth under the floor with a channel the strap threads
# straight through (along Y, perpendicular to the sensor axis). Bottom face goes
# against the head; the cap faces out, so it can be opened while worn.
STRAP_W = 22.0      # channel width: fits single goggle straps up to ~20 mm
STRAP_T = 3.2       # channel height: ~2 mm silicone strap + slide clearance
SKIN = 1.8          # plinth skin between the channel and the head
BASE = SKIN + STRAP_T

H_BOX = BASE + WALL + CAV  # neck top (cap seats here)

# Cap
CLR = 0.3           # radial clearance, neck outer face -> skirt inner face
SKIRT_T = 1.8
SKIRT_BOT = H_BOX - 27.0   # skirt's lower edge (cap overlaps the top 27 mm of the box)
CAP_T = 4.0         # cap plate thickness

# Snap tabs: one per side, cut free from the skirt by two slits. A bump on the
# tab's inner face rides down the wall and clicks into a pocket.
TAB_W = 20.0
SLIT_W = 1.2
SLIT_TOP = H_BOX - 10.0   # slits stop below the seal zone so the lip always has skirt to seal on
BUMP_H = 1.1        # bump height from skirt inner face -> 0.8 mm interference with the wall
BUMP_Z = (H_BOX - 26.5, H_BOX - 22.5)      # bump base span (45-degree flanks)
POCKET_D = 1.0
POCKET_Z = (H_BOX - 26.8, H_BOX - 22.2)    # pocket opening span at the wall face (45-degree flanks)

# Neck groove + TPU lip gasket (profile coords: u = outward from the wall face, z)
G_D = 1.6           # groove depth into the wall
G_Z0 = H_BOX - 7.5  # groove floor
G_HB = 3.4          # groove height at its back face; top face is a 45-degree chamfer (printable)
LIP_ROOT = (H_BOX - 4.0, H_BOX - 3.0)   # lip root z-span on the band's outer face
LIP_U = 1.3         # lip reach beyond the wall face (skirt is at CLR -> 1.0 mm interference)
LIP_DROP = 1.5      # lip slopes down-and-out (pressure from below pushes it onto the skirt)

# Sensor: DFRobot SEN0599 (= DYP-L08), per DFRobot dimension drawing V1.0
S_THREAD_D = 19.0   # M19x1.5
S_NOSE_D = 19.0
S_NOSE_L = 11.2
S_NUT_D = 28.0
S_NUT_T = 5.0
S_BODY_L = 34.0
S_HOLE_D = 19.6
S_Z = BASE + WALL + 16.0   # nut clears the floor and the skirt
W_ID, W_OD, W_T = 17.8, 28.0, 2.0          # TPU washer (bore stretches over the thread)
W_BEAD_R, W_BEAD_W0, W_BEAD_W1, W_BEAD_H = 11.6, 1.4, 0.7, 0.5


LOGO_W, LOGO_H = 56.0, 36.0
LOGO_DEPTH = 0.6    # debossed (cap prints top-face-down on the bed)

# --------------------------------------------------------------------------
HALF_IN = CAV / 2
A = HALF_IN + WALL          # wall outer half-width
R_OUT = CAV_R + WALL        # wall outer corner radius
SK_IN = A + CLR             # skirt inner half-width
SK_OUT = SK_IN + SKIRT_T


def rrect(half, r):
    return cq.Workplane("XY").sketch().rect(2 * half, 2 * half).vertices().fillet(r).finalize()


def rr_wire(half, r, z):
    return rrect(half, r).extrude(0.01).translate((0, 0, z)).faces("<Z").val().outerWire()


def rr_prism(half, r, z0, h):
    return rrect(half, r).extrude(h).translate((0, 0, z0))


def sweep_profile(pts_uz):
    """Sweep a closed (u, z) profile around the wall's outer rounded-square path.
    u is measured outward from the wall face (u=0), so u<0 cuts into the wall."""
    a, r = A, R_OUT
    path = (cq.Workplane("XY").moveTo(0, -a).lineTo(a - r, -a)
            .radiusArc((a, -a + r), -r).lineTo(a, a - r)
            .radiusArc((a - r, a), -r).lineTo(-a + r, a)
            .radiusArc((-a, a - r), -r).lineTo(-a, -a + r)
            .radiusArc((-a + r, -a), -r).close()).wire().val()
    # profile lies in the x=0 plane at the path start (0, -a); outward = -Y
    wire = cq.Wire.makePolygon([cq.Vector(0, -a - u, z) for u, z in pts_uz], close=True)
    solid = cq.Solid.sweep(wire, [], path, makeSolid=True, transitionMode="right")
    return cq.Workplane().add(solid)


def groove_profile():
    zt = G_Z0 + G_HB
    return [(0.5, G_Z0), (-G_D, G_Z0), (-G_D, zt), (0.0, zt + G_D), (0.5, zt + G_D + 0.5)]


def gasket_profile():
    zt = G_Z0 + G_HB
    band_top_back = zt - 0.2
    band_top_out = zt + G_D - 0.2
    l0, l1 = LIP_ROOT
    return [(-G_D, G_Z0), (0.0, G_Z0), (0.0, l0), (LIP_U, l0 - LIP_DROP),
            (LIP_U, l1 - LIP_DROP), (0.0, l1), (0.0, band_top_out), (-G_D, band_top_back)]


def build_box():
    box = rr_prism(A, R_OUT, 0, H_BOX)
    box = box.faces("<Z").edges().chamfer(1.5)       # softer edge against the head
    box = box.faces(">Z").edges().chamfer(0.8)       # lead-in for the skirt and bumps
    box = box.cut(rr_prism(HALF_IN, CAV_R, BASE + WALL, CAV + 1))
    # neck groove
    box = box.cut(sweep_profile(groove_profile()))
    # snap pockets, one centered on each face
    for ang in (0, 90, 180, 270):
        z0, z1 = POCKET_Z
        prof = [(0.5, z0 - 0.5), (0.0, z0), (-POCKET_D, z0 + POCKET_D),
                (-POCKET_D, z1 - POCKET_D), (0.0, z1), (0.5, z1 + 0.5)]
        p = (cq.Workplane("YZ", origin=(-TAB_W / 2 + 1, 0, 0))
             .polyline([(-(A + u), z) for u, z in prof]).close().extrude(TAB_W - 2))
        # Workplane("YZ") local x = global Y -> we built the profile on the -Y face
        box = box.cut(p.rotate((0, 0, 0), (0, 0, 1), ang))
    # goggle-strap channel through the plinth, along Y
    ch = cq.Workplane("XY").box(STRAP_W, 2 * A + 2, STRAP_T, centered=(True, True, False)) \
        .translate((0, 0, SKIN))
    box = box.cut(ch)
    # flared mouths so the strap edge isn't cut by a sharp corner
    for sy in (-1, 1):
        flare = cq.Solid.makeLoft([
            cq.Wire.makePolygon([cq.Vector(x, sy * (A - 1.5), z) for x, z in
                                 [(-STRAP_W / 2, SKIN), (STRAP_W / 2, SKIN),
                                  (STRAP_W / 2, SKIN + STRAP_T), (-STRAP_W / 2, SKIN + STRAP_T)]], close=True),
            cq.Wire.makePolygon([cq.Vector(x, sy * (A + 0.01), z) for x, z in
                                 [(-STRAP_W / 2 - 1.2, SKIN - 0.9), (STRAP_W / 2 + 1.2, SKIN - 0.9),
                                  (STRAP_W / 2 + 1.2, SKIN + STRAP_T + 0.9),
                                  (-STRAP_W / 2 - 1.2, SKIN + STRAP_T + 0.9)]], close=True)], ruled=True)
        box = box.cut(cq.Workplane().add(flare))
    # sensor bulkhead hole on +X
    box = box.cut(cq.Workplane("YZ").workplane(offset=HALF_IN - 1).center(0, S_Z)
                  .circle(S_HOLE_D / 2).extrude(WALL + 2))
    return box


def build_cap():
    z_top = H_BOX + CAP_T
    cap = rr_prism(SK_OUT, R_OUT + CLR + SKIRT_T, SKIRT_BOT, z_top - SKIRT_BOT)
    cap = cap.faces(">Z").edges().fillet(1.2)
    cap = cap.cut(rr_prism(SK_IN, R_OUT + CLR, SKIRT_BOT - 1, H_BOX - SKIRT_BOT + 1))
    # lead-in chamfer on the skirt's inner lower edge
    lead = cq.Solid.makeLoft([rr_wire(SK_IN + 0.8, R_OUT + CLR + 0.8, SKIRT_BOT - 0.01),
                              rr_wire(SK_IN, R_OUT + CLR, SKIRT_BOT + 0.8)])
    cap = cap.cut(cq.Workplane().add(lead))
    for ang in (0, 90, 180, 270):
        # slits on either side of the tab
        for sx in (-1, 1):
            s = (cq.Workplane("XY").box(SLIT_W, SKIRT_T + 2, SLIT_TOP - SKIRT_BOT + 1, centered=(True, True, False))
                 .translate((sx * (TAB_W / 2 + SLIT_W / 2), -(SK_IN + SKIRT_T / 2), SKIRT_BOT - 1)))
            cap = cap.cut(s.rotate((0, 0, 0), (0, 0, 1), ang))
        # bump on the tab's inner face
        z0, z1 = BUMP_Z
        prof = [(0.4, z0), (0.0, z0), (-BUMP_H, z0 + BUMP_H), (-BUMP_H, z1 - BUMP_H), (0.0, z1), (0.4, z1)]
        b = (cq.Workplane("YZ", origin=(-TAB_W / 2 + 1.5, 0, 0))
             .polyline([(-(SK_IN + u), z) for u, z in prof]).close().extrude(TAB_W - 3))
        cap = cap.union(b.rotate((0, 0, 0), (0, 0, 1), ang))
    return cap


def build_gasket():
    """Neck gasket (TPU) in its installed position."""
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
# Logo: raster trace -> extruded polygons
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


def build_cap_with_logo(logo_path=None):
    cap = build_cap()
    mask = load_logo_mask(logo_path) if logo_path else placeholder_mask()
    z_top = H_BOX + CAP_T
    return cap.cut(logo_solid(mask, z_top - LOGO_DEPTH, LOGO_DEPTH + 0.5))


# --------------------------------------------------------------------------
# Dummy sensor (fit check only)
# --------------------------------------------------------------------------
def build_sensor():
    x_nut = A + W_T
    x_face = x_nut + S_NUT_T + S_NOSE_L
    x_rear = x_face - S_BODY_L
    yz = lambda off: cq.Workplane("YZ").workplane(offset=off).center(0, S_Z)
    nose = yz(x_face - S_NOSE_L).circle(S_NOSE_D / 2).extrude(S_NOSE_L)
    thread = yz(x_rear).circle(S_THREAD_D / 2 - 0.05).extrude(S_BODY_L - S_NOSE_L)
    hexnut = lambda x0: yz(x0).polygon(6, S_NUT_D).extrude(S_NUT_T).cut(
        yz(x0).circle(S_THREAD_D / 2).extrude(S_NUT_T))
    washer = yz(A).circle(W_OD / 2).circle(S_THREAD_D / 2).extrude(W_T)
    cable = yz(x_rear - 25).circle(2.0).extrude(25)
    return nose.union(thread), hexnut(x_nut), hexnut(HALF_IN - S_NUT_T), cable, washer, x_face, x_rear


def main():
    logo_path = sys.argv[1] if len(sys.argv) > 1 else None
    out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "out")
    os.makedirs(out, exist_ok=True)

    box = build_box()
    cap = build_cap_with_logo(logo_path)
    gasket = build_gasket()
    washer = build_washer()

    # print orientations
    z_top = H_BOX + CAP_T
    cap_print = cap.rotate((0, 0, 0), (1, 0, 0), 180).translate((0, 0, z_top))       # top face on bed
    gasket_print = gasket.rotate((0, 0, 0), (1, 0, 0), 180)                          # lip flares up-out
    bb = gasket_print.val().BoundingBox()
    gasket_print = gasket_print.translate((0, 0, -bb.zmin))

    parts = {"AquaTap_TestBox": (box, box),
             "AquaTap_TestCap": (cap, cap_print),
             "AquaTap_NeckGasket_TPU": (gasket, gasket_print),
             "AquaTap_SensorWasher_TPU": (washer, washer)}
    for name, (inst, prn) in parts.items():
        cq.exporters.export(inst, f"{out}/{name}.step")
        cq.exporters.export(prn, f"{out}/{name}.stl", tolerance=0.02, angularTolerance=0.1)

    sensor, nut_o, nut_i, cable, washer_inst, x_face, x_rear = build_sensor()
    assy = (cq.Assembly(name="AquaTap_TestEnclosure")
            .add(box, name="box", color=cq.Color(0.15, 0.45, 0.75, 1))
            .add(cap, name="cap", color=cq.Color(0.85, 0.88, 0.92, 1))
            .add(gasket, name="neck_gasket_TPU", color=cq.Color(0.1, 0.1, 0.1, 1))
            .add(washer_inst, name="sensor_washer_TPU", color=cq.Color(0.1, 0.1, 0.1, 1))
            .add(sensor, name="SEN0599_body", color=cq.Color(0.55, 0.55, 0.55, 1))
            .add(nut_o, name="SEN0599_outer_nut", color=cq.Color(0.3, 0.3, 0.3, 1))
            .add(nut_i, name="SEN0599_inner_nut", color=cq.Color(0.3, 0.3, 0.3, 1))
            .add(cable, name="SEN0599_cable", color=cq.Color(0.05, 0.05, 0.05, 1)))
    assy.save(f"{out}/AquaTap_TestEnclosure_assembly.step")

    print(f"Box: {2*A:.1f} x {2*A:.1f} x {H_BOX:.1f} mm; cap outer {2*SK_OUT:.1f} mm square, "
          f"total height {z_top:.1f} mm")
    print(f"Cavity: {CAV} mm cube")
    print(f"Lip interference with skirt: {LIP_U - CLR:.2f} mm; tab bump interference: {BUMP_H - CLR:.2f} mm")
    print(f"Thread behind inner nut: {HALF_IN - S_NUT_T - x_rear:.1f} mm")
    for n, (p, _) in parts.items():
        print(f"  {n}: {p.val().Volume()/1000:.2f} cm3")


if __name__ == "__main__":
    main()
