"""Side profile section (x=0 plane) of the refined pod -> out/pod_section.png"""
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
parts = [(tm(e.build_body(e.placeholder_mask())), "#2f6fb0", 0.9), (tm(e.build_cap()), "#c9ced6", 0.8),
         (tm(e.build_gasket()), "#222222", 0.95), (tm(sensor), "#9aa0a6", 0.9),
         (tm(nut_o), "#55595e", 0.9), (tm(nut_i), "#55595e", 0.9), (tm(washer), "#111111", 0.9),
         (tm(cable), "#1a1a1a", 0.9), (tm(e.build_coil()), "#c8742f", 0.95), (tm(e.build_board()), "#1f8f4f", 0.95),
         (tm(e.build_puck()), "#f0a030", 0.95), (tm(e.build_base()), "#2b2d31", 0.85)]
fig, ax = plt.subplots(figsize=(11, 6.2), dpi=170)
xform = np.array([[0, 0, 1, 0], [0, 1, 0, 0], [-1, 0, 0, 0], [0, 0, 0, 1]])   # Z across, Y up
for m, c, a in parts:
    sec = m.section(plane_origin=[0, 0, 0], plane_normal=[1, 0, 0])
    if sec is None:
        continue
    p2, _ = sec.to_2D(to_2D=xform)
    for poly in p2.polygons_full:
        ax.add_patch(Polygon(np.array(poly.exterior.coords), closed=True, fc=c, ec="k", lw=0.5, alpha=a))
        for hole in poly.interiors:
            ax.add_patch(Polygon(np.array(hole.coords), closed=True, fc="white", ec="k", lw=0.5))
ax.set_xlim(-8, 104); ax.set_ylim(-42, 34); ax.set_aspect("equal")
kw = dict(fontsize=7.5, bbox=dict(fc="white", ec="none", alpha=0.9), arrowprops=dict(arrowstyle="->", lw=0.6))
k0 = e.H_N - e.KEEP_CLR - e.KEEP_Z
ax.add_patch(plt.Rectangle((k0, -e.KEEP_Y / 2), e.KEEP_Z, e.KEEP_Y, fill=False, ls="--", ec="#e2563b", lw=1.0))
ax.plot([e.PIV_Z, e.PIV_Z], [-37, 22], ls=(0, (8, 2, 2, 2)), color="0.3", lw=0.7)
ax.annotate(f"{e.KEEP_Z:.0f} x {e.KEEP_X:.0f} x {e.KEEP_Y:.0f} mm electronics envelope (dashed),\n"
            f"{e.KEEP_CLR} mm clearance, {e.WALL:.0f} mm walls", xy=(10, -10), xytext=(3, -5.5), fontsize=7.5,
            bbox=dict(fc="white", ec="none", alpha=0.9))
ax.annotate(f"receiver coil in a recess:\n{e.COIL_SKIN} mm skin to the charging pad", xy=(e.COIL_ZC + 17, e.Y_COIL0 + 0.9),
            xytext=(36, 27.5), **kw)
ax.annotate("receiver board on rails,\nunder the coil", xy=(e.COIL_ZC + 8, e.Y_PCB0 + 0.5), xytext=(3, 6), **kw)
ax.annotate("snap tab + pocket", xy=(sum(e.BUMP_Z) / 2, e.PY + 0.3), xytext=(55, 23.5), **kw)
ax.annotate("TPU lip seal", xy=(e.Z_G + 4.5, e.PY + 0.6), xytext=(68, 30), **kw)
ax.annotate("inner-nut chamber,\n6 mm bulkhead", xy=(e.Z_J + 3, 12), xytext=(84, 24), **kw)
ax.annotate("SEN0599 sensor; 3 mm LED sits\nin the nose corner at x = 12",
            xy=(e.Z_NOSE + 8, -9), xytext=(70, -33), **kw)
ax.annotate(f"pivot puck ({e.TONGUE_L:.0f} mm tongue)", xy=(e.PIV_Z - 9, e.Y_HEAD + 1.2), xytext=(-6, -39), **kw)
yt = e.Y_HEAD - (e.GAP + e.TOP_T + e.CH_T + e.SEP_T + e.STRAP_T / 2)
ax.annotate(f"strap tunnel {e.STRAP_W:.0f} x {e.STRAP_T:.0f} mm (clear)", xy=(e.PIV_Z + 6, yt), xytext=(50, -39), **kw)
ax.text(e.PIV_Z - 1, 22.5, f"pivot axis: {e.PIV_Z:.1f} = half of {e.Z_NOSE:.1f}", fontsize=7.5, color="0.25", ha="right")
ax.annotate("tail chamfer", xy=(1.0, -18.6), xytext=(-6, -28), **kw)
ax.text(64, -27.5, "head side", fontsize=7.5, color="0.35")
ax.arrow(86, -21, 14, 0, width=0.6, head_width=3, color="0.45")
ax.text(86, -18.5, "swim direction", fontsize=7.5, color="0.35")
ax.set_title("AquaTap refined test pod: side section at x = 0 (as worn)", fontsize=10)
ax.set_xlabel("mm along pod axis"); ax.set_ylabel("mm")
plt.tight_layout()
plt.savefig(os.path.join(here, "out", "pod_section.png"))
print("wrote pod_section.png")
