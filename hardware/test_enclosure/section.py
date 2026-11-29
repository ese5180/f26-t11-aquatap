"""Side profile section (x=0 plane) of the streamlined pod -> out/pod_section.png"""
import os, importlib.util
import numpy as np, trimesh, matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Polygon

here = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("e", os.path.join(here, "aquatap_test_enclosure.py"))
e = importlib.util.module_from_spec(spec); spec.loader.exec_module(e)


def tm(wp):
    v, f = wp.val().tessellate(0.01, 0.05)
    return trimesh.Trimesh([[p.x, p.y, p.z] for p in v], f)


parts = [(tm(e.build_body()), "#2f6fb0", 0.9), (tm(e.build_cap()), "#c9ced6", 0.8),
         (tm(e.build_gasket()), "#222222", 0.95), *[(tm(w), "#%02x%02x%02x" % tuple(int(255 * c) for c in rgb), 0.95) for _, w, rgb in e.sensor_parts()],
         (tm(e.build_puck()), "#f0a030", 0.95), (tm(e.build_base()), "#2b2d31", 0.85)]
fig, ax = plt.subplots(figsize=(11, 5.6), dpi=170)
# plot Z (swim direction) horizontally, Y vertically (head side down)
xform = np.array([[0, 0, 1, 0], [0, 1, 0, 0], [-1, 0, 0, 0], [0, 0, 0, 1]])
for m, c, a in parts:
    sec = m.section(plane_origin=[0, 0, 0], plane_normal=[1, 0, 0])
    if sec is None:
        continue
    p2, _ = sec.to_2D(to_2D=xform)
    for poly in p2.polygons_full:
        ax.add_patch(Polygon(np.array(poly.exterior.coords), closed=True, fc=c, ec="k", lw=0.5, alpha=a))
        for hole in poly.interiors:
            ax.add_patch(Polygon(np.array(hole.coords), closed=True, fc="white", ec="k", lw=0.5))
ax.set_xlim(-8, 128); ax.set_ylim(-52, 42); ax.set_aspect("equal")
kw = dict(fontsize=8, bbox=dict(fc="white", ec="none", alpha=0.9), arrowprops=dict(arrowstyle="->", lw=0.6))
ax.add_patch(plt.Rectangle((e.CAV_FULL_Z + e.KEEP_CLR, -e.KEEP_Y / 2), e.KEEP_Z, e.KEEP_Y, fill=False, ls="--", ec="#e2563b", lw=1.0))
ax.annotate("60 x 50 x 40 mm electronics keep-out (dashed)\nin a 51 x 41 mm cavity, ~166 mL", xy=(40, 12), xytext=(14, 4), **kw)
yt = e.Y_HEAD - (e.GAP + e.TOP_T + e.CH_T + e.SEP_T + e.STRAP_T / 2)
ax.annotate("strap base: goggle-strap tunnel 22 x 3.2 mm\nunder a bayonet socket + 10-degree detents", xy=(e.PIV_Z + 8, yt), xytext=(48, -48), **kw)
ax.annotate("pivot puck: dovetail into the pod,\nhub turns in the base (±40°)", xy=(e.PIV_Z - 12, e.Y_HEAD + 1.5), xytext=(-6, -48), **kw)
ax.annotate("TPU lip seal", xy=(e.LIP_ROOT[0] - 1, e.NY + 0.8), xytext=(70, 36.5), **kw)
ax.annotate("snap tab + pocket", xy=(sum(e.BUMP_Z) / 2, e.NY + 0.2), xytext=(40, 38.5), **kw)
ax.annotate("nose cap snaps on;\nforward motion pushes it shut", xy=(e.H_N + 15, 16), xytext=(84, 33), **kw)
if e.SENSOR == "sen0311":
    ax.annotate("SEN0311 (A02YYUW) snapped into a cradle\non the nose face (sensor is IP67 itself)",
                xy=(e.Z_NOSE + 8, -18), xytext=(80, -40), **kw)
else:
    ax.annotate("SEN0599 sensor\n(both nuts inside the shallow cap)", xy=(103, -10), xytext=(88, -37), **kw)
ax.annotate("boat-tail", xy=(6, -20), xytext=(-6, -37), **kw)
ax.text(66, -31, "head side", fontsize=8, color="0.35")
ax.arrow(100, 26, 16, 0, width=0.6, head_width=3, color="0.45")
ax.text(100, 29, "swim direction", fontsize=8, color="0.35")
if e.SENSOR == "sen0311":
    ax.annotate("cable: flush groove, then a TPU grommet\nin a 45° bore into the nose hollow",
                xy=(e.G2_P0.z - 4, e.CAB_Y - 4), xytext=(22, 12), **kw)
else:
    ax.annotate(f"{e.CABLE_GAP:.0f} mm for the\nsensor cable", xy=(e.H_N + 4, 8), xytext=(56, 17), **kw)
ax.set_title("AquaTap test pod: side section (as worn)", fontsize=10)
ax.set_xlabel("mm along pod axis"); ax.set_ylabel("mm")
plt.tight_layout()
plt.savefig(os.path.join(here, "out_sen0311" if e.SENSOR == "sen0311" else "out", "pod_section.png"))
print("wrote pod_section.png")
