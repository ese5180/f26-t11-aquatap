"""Preview renders for the AquaTap streamlined test pod (pyvista, offscreen)."""
import os, sys, importlib.util
import numpy as np
import pyvista as pv
import cadquery as cq
from PIL import Image

pv.OFF_SCREEN = True
here = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("e", os.path.join(here, "aquatap_test_enclosure.py"))
e = importlib.util.module_from_spec(spec); spec.loader.exec_module(e)
out = os.path.join(here, "out_sen0311" if e.SENSOR == "sen0311" else "out"); os.makedirs(out, exist_ok=True)
logo_path = sys.argv[1] if len(sys.argv) > 1 else None


def mesh(wp, tol=0.04):
    shape = wp.val() if hasattr(wp, "val") else wp
    v, f = shape.tessellate(tol, 0.12)
    v = np.array([[p.x, p.y, p.z] for p in v]); f = np.array(f)
    faces = np.hstack([np.full((len(f), 1), 3), f]).ravel()
    return pv.PolyData(v, faces).compute_normals(split_vertices=True, feature_angle=35)


mask = e.load_logo_mask(logo_path) if logo_path else e.placeholder_mask()
body = e.build_body(mask)
cap = e.build_cap()
gasket = e.build_gasket()
SP = e.sensor_parts()   # [(name, solid, rgb)] for the selected sensor
SK = [f"s{i}" for i in range(len(SP))]
puck = e.build_puck()
base = e.build_base()
# goggle strap (20 x 2 mm) through the base tunnel, curving away around the head
yc = e.Y_HEAD - (e.GAP + e.TOP_T + e.CH_T + e.SEP_T + e.STRAP_T / 2)
pts = [(-110, yc - 22), (-62, yc - 6), (-36, yc), (36, yc), (62, yc - 6), (110, yc - 22)]
strap = (cq.Workplane("XY").spline(pts, includeCurrent=False).offset2D(1.0)
         .extrude(10, both=True).translate((0, 0, e.PIV_Z)))
# half-section for the cutaway view
keep = cq.Workplane("XY").box(200, 200, 300).translate((-100, 0, 60))
POD = dict(body=body, cap=cap, gasket=gasket, puck=puck, **{k: w for k, (_, w, _) in zip(SK, SP)})
M = dict(base=mesh(base), strap=mesh(strap), body=mesh(body), cap=mesh(cap), gasket=mesh(gasket),
         body_cut=mesh(body.intersect(keep)), cap_cut=mesh(cap.intersect(keep)),
         gasket_cut=mesh(gasket.intersect(keep)), puck=mesh(puck))
COL = dict(base="#2b2d31", puck="#f0a030", strap="#e2563b", body="#2f6fb0", cap="#dfe4ea", gasket="#111111",
           body_cut="#2f6fb0", cap_cut="#dfe4ea", gasket_cut="#111111")
for k, (_, w, rgb) in zip(SK, SP):
    M[k] = mesh(w)
    COL[k] = "#%02x%02x%02x" % tuple(int(255 * c) for c in rgb)
for phi in (-40, 40):
    for k, w in POD.items():
        M[f"{k}@{phi}"] = mesh(e.rotate_pod_parts(w, phi))
        COL[f"{k}@{phi}"] = COL[k]


def shot(name, parts, offsets, cam, size=(1600, 1200), zoom=1.0):
    p = pv.Plotter(off_screen=True, window_size=size)
    p.set_background("white")
    p.enable_anti_aliasing("ssaa")
    for k in parts:
        m = M[k].copy(); m.translate(offsets.get(k, (0, 0, 0)), inplace=True)
        p.add_mesh(m, color=COL[k], smooth_shading=True, specular=0.25, specular_power=20,
                   ambient=0.18, diffuse=0.85)
    p.enable_lightkit()
    p.camera_position = cam
    p.camera.zoom(zoom)
    img = p.screenshot(return_img=True)
    im = Image.fromarray(img)
    a = np.array(im.convert("L")); ys, xs = np.nonzero(a < 250)
    pad = 40
    im.crop((max(xs.min() - pad, 0), max(ys.min() - pad, 0),
             min(xs.max() + pad, im.width), min(ys.max() + pad, im.height))).save(os.path.join(out, name))
    print("wrote", name)


pod = ["body", "cap", "gasket", "puck"] + SK
allp = ["base", "strap"] + pod
c = (0, -12, 60)
UP = (0, 1, 0)   # as worn: outer side up, head side (strap) down, nose pointing +Z
shot("render_pod.png", allp, {}, [(240, 140, -70), c, UP], zoom=1.0)
# exploded: base / puck / pod
off = {k: (0, 26, 0) for k in pod if k != "puck"}
off["puck"] = (0, 11, 0)
shot("render_pod_exploded.png", allp, off, [(250, 120, -110), (0, 0, 55), UP], zoom=0.95)
# nose-on 3/4 view (sensor face)
shot("render_pod_front.png", allp, {}, [(120, 150, 300), (0, -8, 60), UP], size=(1400, 1200), zoom=1.0)
# pivot range, seen from outside (looking at the head): -40, 0, +40
for phi in (-40, 0, 40):
    parts = ["base", "strap"] + ([f"{k}@{phi}" for k in pod] if phi else pod)
    shot(f"_pivot_{phi}.png", parts, {}, [(0, 400, 60), (0, 0, 60), (0, 0, 1)], size=(1000, 1300), zoom=0.95)
ims = [Image.open(os.path.join(out, f"_pivot_{p}.png")) for p in (-40, 0, 40)]
h = max(i.height for i in ims); W = sum(i.width for i in ims) + 80
sheet = Image.new("RGB", (W, h + 70), "white")
from PIL import ImageDraw, ImageFont
d = ImageDraw.Draw(sheet)
f = ImageFont.truetype("/usr/share/fonts/truetype/google-fonts/Poppins-Bold.ttf", 44)
x = 0
for im, p in zip(ims, ("-40°", "0°", "+40°")):
    sheet.paste(im, (x, 70 + (h - im.height) // 2)); d.text((x + im.width // 2 - 40, 8), p, fill="#333", font=f)
    x += im.width + 40
sheet.save(os.path.join(out, "render_pivot_range.png"))
for p in (-40, 0, 40):
    os.remove(os.path.join(out, f"_pivot_{p}.png"))
print("wrote render_pivot_range.png")
shot("render_pod_cutaway.png", ["body_cut", "cap_cut", "gasket_cut", "puck", "base"] + SK,
     {}, [(330, 60, 60), c, UP], zoom=1.0)
