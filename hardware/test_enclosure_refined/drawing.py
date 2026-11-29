"""Dimensioned views of the refined pod -> out/dimensioned_views.png and out/dimensioned_views.pdf

Side view (from +X), front view (from the nose), top view (the charging face, from +Y) and
section A-A (x = 0), all at the same scale. Outlines are projections and sections of the CAD
meshes; dashed lines are hidden edges. Dimensions in mm.
"""
import os, importlib.util
import numpy as np, trimesh, matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Polygon as MPoly, Circle, Rectangle
from shapely.geometry import Polygon
from shapely.ops import unary_union

here = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("e", os.path.join(here, "aquatap_test_enclosure.py"))
e = importlib.util.module_from_spec(spec); spec.loader.exec_module(e)

FS = 7.5
LW = 0.6
COL = dict(body="#cfe0f1", cap="#e7eaee", base="#b9bbc0", puck="#f3c58a", sensor="#c4c7cb",
           coil="#e9a46a", board="#7cc08f", led="#e2563b", gasket="#555555", nut_i="#a9adb2", cable="#555555")


def tm(wp, tol=0.03, ang=0.2):
    s = wp.val() if hasattr(wp, "val") else wp
    v, f = s.tessellate(tol, ang)
    return trimesh.Trimesh(np.array([p.toTuple() for p in v]), np.array(f), process=True)


def proj(m, ax2):
    """Silhouette of a mesh projected onto two axes (indices), as a shapely geometry."""
    tri = m.triangles[:, :, list(ax2)]
    a, b = tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]
    keep = np.abs(a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0]) > 1e-9
    return unary_union([Polygon(t) for t in tri[keep]]).buffer(0)


def draw(ax, geom, off, fc, ls="-", lw=LW, z=2):
    for g in getattr(geom, "geoms", [geom]):
        if g.is_empty:
            continue
        ax.add_patch(MPoly(np.array(g.exterior.coords) + off, closed=True, fc=fc if fc else "none",
                           ec="k", lw=lw, ls=ls, zorder=z))
        for hole in g.interiors:
            ax.add_patch(MPoly(np.array(hole.coords) + off, closed=True, fc="white" if fc else "none",
                               ec="k", lw=lw * 0.8, ls=ls, zorder=z + 0.1))


def _ext(ax, p, q):
    ax.plot([p[0], q[0]], [p[1], q[1]], "k-", lw=0.35, zorder=5)


def hdim(ax, off, x0, x1, y, txt, r0=None, r1=None, below=False):
    """Horizontal dimension at height y; r0/r1 are the y of the features (extension lines)."""
    ox, oy = off
    for x, r in ((x0, r0), (x1, r1)):
        if r is not None:
            s = 1 if y > r else -1
            _ext(ax, (x + ox, r + oy + 0.6 * s), (x + ox, y + oy + 0.8 * s))
    ax.annotate("", xy=(x0 + ox, y + oy), xytext=(x1 + ox, y + oy), zorder=5,
                arrowprops=dict(arrowstyle="<|-|>,head_length=0.35,head_width=0.12", lw=0.5, shrinkA=0, shrinkB=0, fc="k"))
    ax.text((x0 + x1) / 2 + ox, y + oy + (-1.0 if below else 0.8), txt, ha="center", va="top" if below else "bottom",
            fontsize=FS, zorder=6, bbox=dict(fc="white", ec="none", pad=0.2, alpha=0.85))


def vdim(ax, off, y0, y1, x, txt, r0=None, r1=None, left=True):
    """Vertical dimension at x; r0/r1 are the x of the features (extension lines)."""
    ox, oy = off
    for y, r in ((y0, r0), (y1, r1)):
        if r is not None:
            s = 1 if x > r else -1
            _ext(ax, (r + ox + 0.6 * s, y + oy), (x + ox + 0.8 * s, y + oy))
    ax.annotate("", xy=(x + ox, y0 + oy), xytext=(x + ox, y1 + oy), zorder=5,
                arrowprops=dict(arrowstyle="<|-|>,head_length=0.35,head_width=0.12", lw=0.5, shrinkA=0, shrinkB=0, fc="k"))
    ax.text(x + ox + (-0.9 if left else 0.9), (y0 + y1) / 2 + oy, txt, ha="center", va="bottom" if left else "top",
            fontsize=FS, rotation=90, zorder=6, bbox=dict(fc="white", ec="none", pad=0.2, alpha=0.85))


def note(ax, off, xy, xytext, txt, ha="left"):
    ox, oy = off
    ax.annotate(txt, xy=(xy[0] + ox, xy[1] + oy), xytext=(xytext[0] + ox, xytext[1] + oy),
                fontsize=FS, zorder=7, ha=ha, va="center", bbox=dict(fc="white", ec="none", pad=0.2, alpha=0.9),
                arrowprops=dict(arrowstyle="-", lw=0.4, shrinkA=0, shrinkB=1))


def title(ax, x, y, txt):
    ax.text(x, y, txt, fontsize=FS + 2, fontweight="bold", ha="left", va="bottom")


# ---------------------------------------------------------------- geometry
body = e.build_body(e.placeholder_mask())
cap = e.build_cap()
puck, base = e.build_puck(), e.build_base()
sensor, nut_o, nut_i, cable, washer, z_face, z_rear, z_in = e.build_sensor()
M = dict(body=tm(body), cap=tm(cap), gasket=tm(e.build_gasket()), puck=tm(puck), base=tm(base),
         sensor=tm(sensor.union(nut_o).union(washer)), nut_i=tm(nut_i), cable=tm(cable),
         coil=tm(e.build_coil()), board=tm(e.build_board()))
Y_BASE = e.Y_HEAD - (e.GAP + e.TOP_T + e.CH_T + e.SEP_T + e.STRAP_T + e.SKIN)
BZ0, BZ1 = e.PIV_Z - e.BASE_HY, e.PIV_Z + e.BASE_HY
k0 = e.H_N - e.KEEP_CLR - e.KEEP_Z

fig, ax = plt.subplots(figsize=(16.5, 12.4), dpi=150)
ax.set_aspect("equal"); ax.axis("off")

# ---------------------------------------------------------------- 1. side view, from +X: (z, y)
O1 = np.array([0.0, 0.0])
for k in ("base", "puck", "body", "cap", "sensor"):
    draw(ax, proj(M[k], (2, 1)), O1, COL[k])
ax.plot([e.PIV_Z, e.PIV_Z], [Y_BASE - 3, e.SY + 3], ls=(0, (8, 2, 2, 2)), color="k", lw=0.5, zorder=6)
title(ax, -18, 47, "Side view (from +X)")
hdim(ax, O1, 0, e.PIV_Z, 29, f"{e.PIV_Z:.1f}  pivot axis = half of {e.Z_NOSE:.1f}", 19.5, 19.5)
hdim(ax, O1, e.Z_J, e.Z_NOSE, 29, f"{e.Z_NOSE - e.Z_J:.1f} nose", 19.5, 17.0)
hdim(ax, O1, 0, e.Z_J, 37, f"{e.Z_J:.1f}  body, to the cap joint", 30, 19.5)
hdim(ax, O1, BZ0, BZ1, Y_BASE - 5, f"{2 * e.BASE_HY:.1f} strap base", Y_BASE, Y_BASE, below=True)
hdim(ax, O1, 0, e.Z_NOSE, Y_BASE - 12, f"{e.Z_NOSE:.1f}  tail to front plastic face", -17.5, -17.0, below=True)
hdim(ax, O1, 0, z_face, Y_BASE - 19, f"{z_face:.1f}  with the SEN0599", -17.5, -9.5, below=True)
vdim(ax, O1, e.Y_HEAD, e.SY, -6, f"{2 * e.SY + e.HEAD_EXT:.1f}", 0.5, 0.5)
vdim(ax, O1, Y_BASE, e.SY, -14, f"{e.SY - Y_BASE:.1f} off the head", BZ0, 0.5)
vdim(ax, O1, Y_BASE, e.Y_HEAD, BZ1 + 6, f"{e.Y_HEAD - Y_BASE:.1f}", BZ1, BZ1, left=False)

# ---------------------------------------------------------------- 2. front view, from the nose: (x, y)
O2 = np.array([215.0, 0.0])
for k in ("base", "body", "cap"):
    draw(ax, proj(M[k], (0, 1)), O2, COL[k])
ax.add_patch(Rectangle(O2 - (e.NOSE_HX, e.NOSE_HY), 2 * e.NOSE_HX, 2 * e.NOSE_HY, fc="none", ec="k", lw=0.4, zorder=3))
ax.add_patch(Circle(O2, e.S_NUT_D / 2, fc=COL["sensor"], ec="k", lw=LW, zorder=4))
ax.add_patch(Circle(O2, e.S_NOSE_D / 2, fc="#aeb2b7", ec="k", lw=LW, zorder=4))
ax.add_patch(Circle(O2 + (e.LED_X, e.LED_Y), e.LED_BODY_D / 2, fc=COL["led"], ec="k", lw=0.4, ls="--", zorder=5))
title(ax, O2[0] - 40, 47, "Front view (from the nose)")
hdim(ax, O2, -e.SX, e.SX, 29, f"{2 * e.SX:.1f}", 14.5, 14.5)
hdim(ax, O2, -e.NOSE_HX, e.NOSE_HX, 22.5, f"{2 * e.NOSE_HX:.0f} flat face", 17, 17)
vdim(ax, O2, -e.NOSE_HY, e.NOSE_HY, -29, f"{2 * e.NOSE_HY:.0f}", -e.NOSE_HX, -e.NOSE_HX)
vdim(ax, O2, e.Y_HEAD, e.SY, 30, f"{2 * e.SY + e.HEAD_EXT:.1f}", 18.5, 18.5, left=False)
hdim(ax, O2, -e.BASE_HX, e.BASE_HX, Y_BASE - 5, f"{2 * e.BASE_HX:.0f} strap base", Y_BASE, Y_BASE, below=True)
note(ax, O2, (e.LED_X + 1.2, e.LED_Y + 1.2), (24, 40), f"3 mm LED at ({e.LED_X:.0f}, {e.LED_Y:.0f}) from the\nsensor axis, behind a {e.LED_WINDOW} mm skin")
note(ax, O2, (-9.5, -9.5), (-34, -42), f"SEN0599: d{e.S_HOLE_D} bulkhead hole,\nd{e.S_NUT_D:.0f} flange on a d{e.W_OD:.0f} TPU washer", ha="right")

# ---------------------------------------------------------------- 3. top view (charging face), from +Y: (z, x)
O3 = np.array([0.0, -125.0])
for k in ("body", "cap", "sensor"):
    draw(ax, proj(M[k], (2, 0)), O3, COL[k])
draw(ax, proj(M["base"], (2, 0)), O3, None, ls="--", lw=0.45, z=5)
ax.add_patch(Circle(O3 + (e.COIL_ZC, 0), e.COIL_OD / 2, fc="none", ec="#b05a1a", lw=0.7, ls="--", zorder=4))
ax.add_patch(Circle(O3 + (e.COIL_ZC, 0), e.CHARGE_MARK[0] / 2, fc="none", ec="k", lw=0.5, zorder=4))
ax.add_patch(Rectangle(O3 + (e.BOARD_Z[0], -e.BOARD_W / 2), e.BOARD_L, e.BOARD_W, fc="none", ec="#2f8f4f",
                       lw=0.6, ls="--", zorder=4))
ax.plot(O3[0] + np.array([e.COIL_ZC] * 2), O3[1] + np.array([-22, 22]), ls=(0, (8, 2, 2, 2)), color="k", lw=0.4, zorder=5)
title(ax, -18, O3[1] + 38, "Top view: the charging face (from +Y)")
hdim(ax, O3, 0, e.COIL_ZC, 29, f"{e.COIL_ZC:.1f} to the coil centre", 23.5, 22)
vdim(ax, O3, -e.SX, e.SX, -6, f"{2 * e.SX:.1f}", 0.5, 0.5)
note(ax, O3, (e.COIL_ZC - 13.7, -13.7), (-14, -36), f"receiver coil d{e.COIL_OD} x {e.COIL_T} (hidden), {e.COIL_SKIN} mm under the face")
note(ax, O3, (e.COIL_ZC - 15.6, -9.0), (-14, -42), f"target ring d{e.CHARGE_MARK[0]:.0f}, {e.CHARGE_MARK[2]} deep: centre the charging pad here")
note(ax, O3, (e.BOARD_Z[0] + 3, -e.BOARD_W / 2), (-14, -48), f"receiver board {e.BOARD_L} x {e.BOARD_W} on rails under the coil (hidden)")
note(ax, O3, (BZ1 - 1, -e.BASE_HX + 1), (-14, -54), f"strap base {2 * e.BASE_HX:.0f} x {2 * e.BASE_HY:.0f}, centred on the pivot axis (hidden)")

# ---------------------------------------------------------------- 4. section A-A (x = 0): (z, y)
S4 = np.array([178.0, -125.0])
xform = np.array([[0, 0, 1, 0], [0, 1, 0, 0], [-1, 0, 0, 0], [0, 0, 0, 1]])
for k in ("body", "cap", "gasket", "puck", "base", "sensor", "nut_i", "cable", "coil", "board"):
    sec = M[k].section(plane_origin=[0, 0, 0], plane_normal=[1, 0, 0])
    if sec is None:
        continue
    p2, _ = sec.to_2D(to_2D=xform)
    for poly in p2.polygons_full:
        draw(ax, poly, S4, COL[k], lw=0.45)
ax.add_patch(Rectangle(S4 + (k0, -e.KEEP_Y / 2), e.KEEP_Z, e.KEEP_Y, fc="none", ec="#e2563b", lw=0.8, ls="--", zorder=6))
title(ax, S4[0] - 18, O3[1] + 38, "Section A-A (x = 0)")
hdim(ax, S4, k0, k0 + e.KEEP_Z, -e.KEEP_Y / 2 + 5, f"{e.KEEP_Z:.0f} electronics envelope (+{e.KEEP_CLR} all round)")
vdim(ax, S4, -e.KEEP_Y / 2, e.KEEP_Y / 2, k0 + 5, f"{e.KEEP_Y:.0f}", left=False)
vdim(ax, S4, e.CY, e.SY, -4, f"{e.WALL:.0f}", 2.5, 2.5)
vdim(ax, S4, e.Y_SKIN, e.SY, e.COIL_ZC + 22.5, f"{e.COIL_SKIN}", e.COIL_ZC + 20, e.COIL_ZC + 20, left=False)
zc = e.Z_NOSE - e.NOSE_WALL
hdim(ax, S4, zc, e.Z_NOSE, 22, f"{e.NOSE_WALL:.0f} bulkhead", 16, 17)
yt1 = e.Y_HEAD - (e.GAP + e.TOP_T + e.CH_T + e.SEP_T)
hdim(ax, S4, e.PIV_Z - e.STRAP_W / 2, e.PIV_Z + e.STRAP_W / 2, Y_BASE - 5, f"{e.STRAP_W:.0f} x {e.STRAP_T:.0f} strap tunnel (clear)",
     Y_BASE, Y_BASE, below=True)
vdim(ax, S4, yt1 - e.STRAP_T, yt1, e.PIV_Z + 19, f"{e.STRAP_T:.0f}", e.PIV_Z + 11, e.PIV_Z + 11, left=False)
note(ax, S4, (e.COIL_ZC - 17, e.Y_COIL0 + 0.9), (-14, 31), "receiver coil in its recess")
note(ax, S4, (e.COIL_ZC - 2, e.Y_PCB0 + 0.5), (-14, 26), "receiver board on rails, under the coil")
note(ax, S4, (e.Z_J + 3, 10), (106, 4), "inner nut in its chamber")
note(ax, S4, (sum(e.BUMP_Z) / 2, e.PY + 0.4), (106, 30), "snap tab + pocket")
note(ax, S4, (e.Z_G + 4.5, -(e.PY + 0.8)), (106, -12), "TPU lip seal")
note(ax, S4, (e.PIV_Z - 6, e.Y_HEAD + 1.2), (-14, -26), f"puck, {e.TONGUE_L:.0f} mm tongue", ha="right")

# ---------------------------------------------------------------- notes
off_head = e.SY - Y_BASE
txt = (f"AquaTap test pod, refined   |   dimensions in mm   |   outside {2 * e.SX:.1f} x {2 * e.SY + e.HEAD_EXT:.1f} x {e.Z_NOSE:.1f}"
       f" ({z_face:.1f} with the sensor), {off_head:.1f} off the head with the strap base   |   electronics envelope "
       f"{e.KEEP_Z:.0f} x {e.KEEP_X:.0f} x {e.KEEP_Y:.0f}, {e.KEEP_CLR} mm clearance\n"
       f"pivot axis at mid-length ({e.PIV_Z:.1f}) and on the centre line, clicks every 10 deg from -40 to +40   |   "
       f"no switch: operating / standby over Bluetooth   |   dashed = hidden")
ax.text(-18, -190, txt, fontsize=FS + 0.5, ha="left", va="top", linespacing=1.6)
ax.set_xlim(-30, 318); ax.set_ylim(-200, 54)
os.makedirs(os.path.join(here, "out"), exist_ok=True)
plt.savefig(os.path.join(here, "out", "dimensioned_views.png"), bbox_inches="tight")
plt.savefig(os.path.join(here, "out", "dimensioned_views.pdf"), bbox_inches="tight")
print("wrote dimensioned_views.png / .pdf")

# ================================================================ chest-strap mount sheet
from shapely import affinity
from shapely.geometry import Point
from matplotlib.patches import Arc

chest = e.build_chest_base()
MCH = tm(chest)
p_ch, n_ch = e.chest_plane()
T = e.CHEST_TILT
org = (p_ch[2], p_ch[1])           # side view is turned about this point so the chest lies flat


def rot(g):
    return affinity.rotate(g, T, origin=org)


def rot_pt(z, y):
    p = affinity.rotate(Point(z, y), T, origin=org)
    return p.x, p.y


fig2, ax2 = plt.subplots(figsize=(16.5, 8.6), dpi=150)
ax2.set_aspect("equal"); ax2.axis("off")
O = np.array([0.0, 0.0])
yb = org[1]
ax2.add_patch(Rectangle((org[0] - 45, yb - 7), 175, 7, fc="#f3dcc8", ec="none", zorder=0))
ax2.plot([org[0] - 45, org[0] + 130], [yb, yb], "k-", lw=0.8, zorder=1)
ax2.text(org[0] - 43, yb - 5.5, "chest", fontsize=FS, color="0.35")
for k in ("body", "cap", "sensor"):
    draw(ax2, rot(proj(M[k], (2, 1))), O, COL[k])
for m, c in ((MCH, COL["base"]), (M["puck"], COL["puck"])):
    sec = m.section(plane_origin=[0, 0, 0], plane_normal=[1, 0, 0])
    p2, _ = sec.to_2D(to_2D=xform)
    for poly in p2.polygons_full:
        draw(ax2, rot(poly), O, c, lw=0.45)
# pod axis vs chest: the tilt
a0, a1 = rot_pt(-5, -0.5), rot_pt(z_face + 4, -0.5)
ax2.plot([a0[0], a1[0]], [a0[1], a1[1]], ls=(0, (8, 2, 2, 2)), color="k", lw=0.5, zorder=6)
tail_end = rot_pt(e.PIV_Z - e.CHEST_HY, e.Y_HEAD - (e.GAP + e.TOP_T + e.CH_T + e.SEP_T + e.CHEST_STRAP_T + e.CHEST_SKIN))
ax2.plot([tail_end[0], tail_end[0] + 60], [yb + 0.3, yb + 0.3], color="#c0392b", lw=0.6, zorder=6)
ax2.add_patch(Arc(tail_end, 90, 90, angle=0, theta1=0, theta2=T, color="#c0392b", lw=0.8, zorder=6))
ax2.plot([tail_end[0], tail_end[0] + 60 * np.cos(np.radians(T))], [yb, yb + 60 * np.sin(np.radians(T))], color="#c0392b", lw=0.6, zorder=6)
ax2.text(tail_end[0] + 47, yb + 2.0, f"{T:.0f}°", color="#c0392b", fontsize=FS + 2, zorder=7)
title(ax2, -20, yb + 76, f"Chest-strap mount: side view, sonar tilted {T:.0f}° away from the chest")
# heights above the chest (perpendicular), the base and its footprint
for z, y, lab, xo in ((0.0, e.SY, "tail", -8), (e.PIV_Z, e.SY, "at the pivot", 0),
                      (z_face, 9.5, "top of the\nsensor face", 6)):
    px, py = rot_pt(z, y)
    ax2.annotate("", xy=(px + xo, yb), xytext=(px + xo, py), zorder=5,
                 arrowprops=dict(arrowstyle="<|-|>,head_length=0.35,head_width=0.12", lw=0.5, shrinkA=0, shrinkB=0, fc="k"))
    ax2.text(px + xo + 1.0, (yb + py) / 2, f"{py - yb:.1f}\n{lab}", fontsize=FS, va="center", ha="left", zorder=6,
             bbox=dict(fc="white", ec="none", pad=0.2, alpha=0.85))
nose_end = rot_pt(e.PIV_Z + e.CHEST_HY, e.Y_HEAD - (e.GAP + e.TOP_T + e.CH_T + e.SEP_T + e.CHEST_STRAP_T + e.CHEST_SKIN)
                  - 2 * e.CHEST_HY * np.tan(np.radians(T)))
ax2.annotate("", xy=(tail_end[0], yb - 10), xytext=(nose_end[0], yb - 10),
             arrowprops=dict(arrowstyle="<|-|>,head_length=0.35,head_width=0.12", lw=0.5, shrinkA=0, shrinkB=0, fc="k"))
ax2.text((tail_end[0] + nose_end[0]) / 2, yb - 11, f"{nose_end[0] - tail_end[0]:.1f} chest base on the chest", ha="center",
         va="top", fontsize=FS)
note(ax2, O, rot_pt(e.PIV_Z + 10, e.Y_HEAD - (e.GAP + e.TOP_T + e.CH_T + e.SEP_T + e.CHEST_STRAP_T / 2)),
     (org[0] + 75, yb - 14), f"elastic chest strap tunnel {e.CHEST_STRAP_W:.0f} x {e.CHEST_STRAP_T} mm (clear)")
note(ax2, O, rot_pt(e.PIV_Z + e.CHEST_HY - 3, e.Y_HEAD - 14), (org[0] + 75, yb - 21),
     f"wedge: base {e.GAP + e.TOP_T + e.CH_T + e.SEP_T + e.CHEST_STRAP_T + e.CHEST_SKIN - e.GAP:.1f} mm thick at its tail end, "
     f"{e.GAP + e.TOP_T + e.CH_T + e.SEP_T + e.CHEST_STRAP_T + e.CHEST_SKIN - e.GAP + 2 * e.CHEST_HY * np.tan(np.radians(T)):.1f} at its nose end")
note(ax2, O, rot_pt(e.PIV_Z - 6, e.Y_HEAD - 1.5), (org[0] - 40, yb + 62), "same pod and puck as the goggle mount: the hub\nclicks into either base")
ax2.arrow(org[0] + 140, yb + 62, 18, 0, width=0.6, head_width=3, color="0.45")
ax2.text(org[0] + 140, yb + 65, "toward the head / wall", fontsize=FS, color="0.35")

# front view of the chest mount (from the nose, pod frame)
O5 = np.array([org[0] + 215, yb + 45])
draw(ax2, proj(MCH, (0, 1)), O5, COL["base"])
for k in ("body", "cap"):
    draw(ax2, proj(M[k], (0, 1)), O5, COL[k])
ax2.add_patch(Circle(O5, e.S_NUT_D / 2, fc=COL["sensor"], ec="k", lw=LW, zorder=4))
ax2.add_patch(Circle(O5, e.S_NOSE_D / 2, fc="#aeb2b7", ec="k", lw=LW, zorder=4))
title(ax2, O5[0] - 30, yb + 76, "Front view (from the nose)")
Y_CB = e.Y_HEAD - (e.GAP + e.TOP_T + e.CH_T + e.SEP_T + e.CHEST_STRAP_T + e.CHEST_SKIN)
hdim(ax2, O5, -e.CHEST_HX, e.CHEST_HX, Y_CB - 14, f"{2 * e.CHEST_HX:.0f} chest base", Y_CB - 6, Y_CB - 6, below=True)
hdim(ax2, O5, -e.SX, e.SX, 23.5, f"{2 * e.SX:.1f}", 14.5, 14.5)
txt2 = (f"Chest-strap base: {2 * e.CHEST_HX:.0f} x {2 * e.CHEST_HY:.0f} mm ellipse, PETG, prints pod side down   |   tunnel "
        f"{e.CHEST_STRAP_W:.0f} x {e.CHEST_STRAP_T} mm for elastic straps up to ~35 mm   |   tilt {T:.0f} deg: the beam meets a "
        f"pool floor {(1.2 - 0.3) / np.sin(np.radians(T)):.1f} m ahead in a 1.2 m pool (chest 0.3 m deep), beyond the 3 m alert range")
ax2.text(-20, yb - 30, txt2, fontsize=FS + 0.5, ha="left", va="top")
ax2.set_xlim(-30, org[0] + 262); ax2.set_ylim(yb - 36, yb + 84)
plt.savefig(os.path.join(here, "out", "chest_mount_views.png"), bbox_inches="tight")
plt.savefig(os.path.join(here, "out", "chest_mount_views.pdf"), bbox_inches="tight")
print("wrote chest_mount_views.png / .pdf")
