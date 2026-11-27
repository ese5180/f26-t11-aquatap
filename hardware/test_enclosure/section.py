"""Cross-section of the neck seal and snap (y=0 plane, +X side) -> out/seal_section.png"""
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


parts = [(tm(e.build_box()), "#2f6fb0", 0.9), (tm(e.build_cap()), "#c9ced6", 0.75),
         (tm(e.build_gasket()), "#222222", 0.95)]
fig, ax = plt.subplots(figsize=(9.0, 7.6), dpi=170)
xform = np.array([[1, 0, 0, 0], [0, 0, 1, 0], [0, -1, 0, 0], [0, 0, 0, 1]])
for m, c, a in parts:
    p2, _ = m.section(plane_origin=[0, 0, 0], plane_normal=[0, 1, 0]).to_2D(to_2D=xform)
    for poly in p2.polygons_full:
        xy = np.array(poly.exterior.coords)
        if xy[:, 0].max() < 25:
            continue
        ax.add_patch(Polygon(xy, closed=True, fc=c, ec="k", lw=0.5, alpha=a))
        for hole in poly.interiors:
            ax.add_patch(Polygon(np.array(hole.coords), closed=True, fc="white", ec="k", lw=0.5))

A = e.A
ax.set_xlim(27.5, 52); ax.set_ylim(35 + e.BASE, e.H_BOX + e.CAP_T + 1.5); ax.set_aspect("equal")
kw = dict(fontsize=7.5, bbox=dict(fc="white", ec="none", alpha=0.9), arrowprops=dict(arrowstyle="->", lw=0.6))
lz = e.LIP_ROOT[0] - e.LIP_DROP + 0.5
ax.annotate(f"TPU lip, {e.LIP_U - e.CLR:.1f} mm interference with the skirt\n"
            "(drawn uncompressed). Water pressure from\nbelow pushes it harder onto the skirt.",
            xy=(A + e.LIP_U - 0.3, lz), xytext=(38.0, 61.5 + e.BASE), **kw)
ax.annotate("TPU band in a 1.6 mm groove\n(45° top face, prints without support)",
            xy=(A - 1.0, e.G_Z0 + 1.0), xytext=(38.0, 55.0 + e.BASE), **kw)
ax.annotate(f"snap bump clicks into a {e.POCKET_D} mm pocket\n(tab flexes {e.BUMP_H - e.CLR:.1f} mm going on)",
            xy=(A - 0.5, sum(e.BUMP_Z) / 2), xytext=(38.0, 40.5 + e.BASE), **kw)
ax.annotate("cap seats on\nthe neck top", xy=(A - 2, e.H_BOX), xytext=(38.0, e.H_BOX + 3.2), **kw)
ax.annotate("slit stops below\nthe seal", xy=(A + e.CLR + 0.9, e.SLIT_TOP), xytext=(38.0, 48.5 + e.BASE), **kw)
ax.text(28.2, 36.0 + e.BASE, "cavity", fontsize=8, color="0.35")
ax.text(47.0, 36.0 + e.BASE, "water", fontsize=8, color="0.35")
ax.set_title("Neck seal + snap section (side center)", fontsize=10)
ax.set_xlabel("mm from center"); ax.set_ylabel("z (mm)")
plt.tight_layout()
plt.savefig(os.path.join(here, "out", "seal_section.png"))
print("wrote seal_section.png")
