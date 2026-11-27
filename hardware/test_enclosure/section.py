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


sensor, nut_o, nut_i, cable, washer, *_ = e.build_sensor()
parts = [(tm(e.build_body()), "#2f6fb0", 0.9), (tm(e.build_cap()), "#c9ced6", 0.8),
         (tm(e.build_gasket()), "#222222", 0.95), (tm(sensor), "#9aa0a6", 0.9),
         (tm(nut_o), "#55595e", 0.9), (tm(nut_i), "#55595e", 0.9), (tm(washer), "#111111", 0.9),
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
ax.set_xlim(-8, 132); ax.set_ylim(-52, 42); ax.set_aspect("equal")
kw = dict(fontsize=8, bbox=dict(fc="white", ec="none", alpha=0.9), arrowprops=dict(arrowstyle="->", lw=0.6))
ax.annotate("open cavity, 56 x 44 mm section\n~200 mL incl. tapered ends", xy=(45, 5), xytext=(18, 8), **kw)
yt = e.Y_HEAD - (e.GAP + e.TOP_T + e.CH_T + e.SEP_T + e.STRAP_T / 2)
ax.annotate("strap base: goggle-strap tunnel 22 x 3.2 mm\nunder a bayonet socket + 10-degree detents", xy=(e.PIV_Z + 8, yt), xytext=(48, -48), **kw)
ax.annotate("pivot puck: dovetail into the pod,\nhub turns in the base (±40°)", xy=(e.PIV_Z - 12, e.Y_HEAD + 1.5), xytext=(-6, -48), **kw)
ax.annotate("TPU lip seal", xy=(e.LIP_ROOT[0] - 1, e.NY + 0.8), xytext=(70, 36.5), **kw)
ax.annotate("snap tab + pocket", xy=(sum(e.BUMP_Z) / 2, e.NY + 0.2), xytext=(40, 38.5), **kw)
ax.annotate("nose cap snaps on;\nforward motion pushes it shut", xy=(95, 18), xytext=(96, 33), **kw)
ax.annotate("SEN0599 sensor\n(both nuts inside the shallow cap)", xy=(112, -10), xytext=(92, -44), **kw)
ax.annotate("boat-tail", xy=(6, -20), xytext=(-6, -37), **kw)
ax.text(104, -31, "head side", fontsize=8, color="0.35")
ax.arrow(108, 28, 18, 0, width=0.6, head_width=3, color="0.45")
ax.text(110, 30.5, "swim direction", fontsize=8, color="0.35")
ax.set_title("AquaTap test pod: side section (as worn)", fontsize=10)
ax.set_xlabel("mm along pod axis"); ax.set_ylabel("mm")
plt.tight_layout()
plt.savefig(os.path.join(here, "out", "pod_section.png"))
print("wrote pod_section.png")
