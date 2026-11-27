"""
AquaTap underwater test pod: streamlined, fully printed, no screws.

Layout (installed coordinates): the pod's long axis is +Z, which is also the swim
direction. The sensor looks forward out of the nose (+Z). -Y is the head side
(goggle strap channel), +Y faces out (logo).

Parts (all printed):
  Body ........... PETG. Tapered tail, flush straight section, neck at the front.
                   Prints tail-down.
  Nose cap ....... PETG. Tapered nose carrying the SEN0599 sensor; snaps over the
                   neck on 4 tabs. Prints nose-down.
  Neck gasket .... TPU. Radial lip seal against the inside of the cap skirt.
  Sensor washer .. TPU. Seals the M19x1.5 bulkhead in the nose.

The cap is at the front, so forward motion and water pressure push it closed.
Both sensor nuts are reachable inside the shallow cap.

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
# Cavity cross-section (XY) and neck
CX, CY, CR = 28.0, 22.0, 10.0       # cavity half-widths + corner radius (56 x 44)
WALL = 4.0
NX, NY, NR = CX + WALL, CY + WALL, CR + WALL   # neck outer (64 x 52)

# Snap cap skirt (flush with the body's straight section)
CLR = 0.3
SKIRT_T = 1.8
SX, SY, SR = NX + CLR + SKIRT_T, NY + CLR + SKIRT_T, NR + CLR + SKIRT_T  # 68.2 x 56.2
HEAD_EXT = 3.0      # body's head-side (-Y) face sits this much proud of the cap: room for the strap channel

# Lengths along Z
TAIL_L = 14.0       # boat-tail taper
END_WALL = 4.0      # tail end wall
H_N = 84.0          # neck top (cap seats here)
SKIRT_L = 27.0
SKIRT_BOT = H_N - SKIRT_L      # = where the body steps in to the neck
NOSE_L = 20.0       # cap nose taper
NOSE_WALL = 6.0     # bulkhead thickness at the sensor
NOSE_D = 44.0       # flat nose face (washer + 28 mm nut sit on it)
NOSE_IN_D = 34.0    # flat inner face for the inner nut
TAIL_END = (24.0, 19.5, 10.0)   # tail end-face half-widths + radius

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

# Goggle strap channel in the head-side wall, running along X
STRAP_W = 22.0      # along Z
STRAP_T = 3.2       # along Y
SKIN = 1.8
STRAP_ZC = 35.0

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
LOGO_ZC = 35.0

Z_NOSE = H_N + NOSE_L          # nose face
Y_HEAD = -(SY + HEAD_EXT)      # head-side face of the body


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
    cav = loft(rr_wire(ex - 7, ey - 7, er - 4, END_WALL, bcy * 0), rr_wire(CX, CY, CR, TAIL_L + 2))
    cav = cav.union(rr_prism(CX, CY, CR, TAIL_L + 2, H_N - TAIL_L - 1))
    body = body.cut(cav)
    # neck groove
    body = body.cut(sweep_profile(groove_profile()))
    # snap pockets
    z0, z1 = POCKET_Z
    prof = [(0.5, z0 - 0.5), (0.0, z0), (-POCKET_D, z0 + POCKET_D),
            (-POCKET_D, z1 - POCKET_D), (0.0, z1), (0.5, z1 + 0.5)]
    for d, ang in FACES:
        body = body.cut(face_prism(d, prof, TAB_W - 2, ang))
    # goggle strap channel through the head-side wall, along X
    y0 = Y_HEAD + SKIN
    ch = (cq.Workplane("XY").box(2 * SX + 10, STRAP_T, STRAP_W)
          .translate((0, y0 + STRAP_T / 2, STRAP_ZC)))
    body = body.cut(ch)
    # logo, debossed on the +Y face
    if logo_mask is not None:
        lg = logo_solid(logo_mask, 0, LOGO_DEPTH + 0.5).val()
        # logo x -> -X (reads level when the wearer is upright), logo y -> +Z (letter tops
        # toward the nose/crown), extrusion -> +Y (out of the side face)
        m = cq.Matrix([[-1, 0, 0, 0], [0, 0, 1, SY - LOGO_DEPTH], [0, 1, 0, LOGO_ZC], [0, 0, 0, 1]])
        body = body.cut(cq.Workplane().add(lg.transformGeometry(m)))
    return body


def build_cap():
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
    # lead-in chamfer on the skirt mouth
    cap = cap.cut(loft(rr_wire(NX + CLR + 0.8, NY + CLR + 0.8, NR + CLR + 0.8, SKIRT_BOT - 0.01),
                       rr_wire(NX + CLR, NY + CLR, NR + CLR, SKIRT_BOT + 0.8)))
    # sensor bulkhead hole
    cap = cap.cut(cq.Workplane("XY").circle(S_HOLE_D / 2).extrude(NOSE_WALL + 2)
                  .translate((0, 0, Z_NOSE - NOSE_WALL - 1)))
    # snap tabs: slits + bumps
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
    logo_path = sys.argv[1] if len(sys.argv) > 1 else None
    out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "out")
    os.makedirs(out, exist_ok=True)
    mask = load_logo_mask(logo_path) if logo_path else placeholder_mask()

    body = build_body(mask)
    cap = build_cap()
    gasket = build_gasket()
    washer = build_washer()

    def flip_to_bed(wp):
        f = wp.rotate((0, 0, 0), (1, 0, 0), 180)
        return f.translate((0, 0, -f.val().BoundingBox().zmin))

    parts = {"AquaTap_Pod_Body": (body, body),                       # tail-down
             "AquaTap_Pod_NoseCap": (cap, flip_to_bed(cap)),         # nose-down
             "AquaTap_NeckGasket_TPU": (gasket, flip_to_bed(gasket)),  # lip flares up-out
             "AquaTap_SensorWasher_TPU": (washer, washer)}
    for name, (inst, prn) in parts.items():
        cq.exporters.export(inst, f"{out}/{name}.step")
        cq.exporters.export(prn, f"{out}/{name}.stl", tolerance=0.02, angularTolerance=0.1)

    sensor, nut_o, nut_i, cable, washer_inst, z_face, z_rear, z_in = build_sensor()
    assy = (cq.Assembly(name="AquaTap_TestPod")
            .add(body, name="body", color=cq.Color(0.15, 0.45, 0.75, 1))
            .add(cap, name="nose_cap", color=cq.Color(0.85, 0.88, 0.92, 1))
            .add(gasket, name="neck_gasket_TPU", color=cq.Color(0.1, 0.1, 0.1, 1))
            .add(washer_inst, name="sensor_washer_TPU", color=cq.Color(0.1, 0.1, 0.1, 1))
            .add(sensor, name="SEN0599_body", color=cq.Color(0.55, 0.55, 0.55, 1))
            .add(nut_o, name="SEN0599_outer_nut", color=cq.Color(0.3, 0.3, 0.3, 1))
            .add(nut_i, name="SEN0599_inner_nut", color=cq.Color(0.3, 0.3, 0.3, 1))
            .add(cable, name="SEN0599_cable", color=cq.Color(0.05, 0.05, 0.05, 1)))
    assy.save(f"{out}/AquaTap_TestPod_assembly.step")

    print(f"Pod: {2*SX:.1f} wide x {SY + SY + HEAD_EXT:.1f} deep, {Z_NOSE:.0f} long (+{z_face - Z_NOSE:.1f} sensor)")
    print(f"Thread behind inner nut: {z_in - z_rear:.1f} mm")
    for n, (p, _) in parts.items():
        print(f"  {n}: {p.val().Volume()/1000:.2f} cm3")


if __name__ == "__main__":
    main()
