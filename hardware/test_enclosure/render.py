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
out = os.path.join(here, "out"); os.makedirs(out, exist_ok=True)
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
sensor, nut_o, nut_i, cable, washer, *_ = e.build_sensor()
# goggle strap (20 x 2 mm) through the head-side channel, curving away around the head
yc = e.Y_HEAD + e.SKIN + e.STRAP_T / 2
pts = [(-110, yc - 22), (-62, yc - 6), (-36, yc), (36, yc), (62, yc - 6), (110, yc - 22)]
strap = (cq.Workplane("XY").spline(pts, includeCurrent=False).offset2D(1.0)
         .extrude(10, both=True).translate((0, 0, e.STRAP_ZC)))
# half-section for the cutaway view
keep = cq.Workplane("XY").box(200, 200, 300).translate((-100, 0, 60))
M = dict(strap=mesh(strap), body=mesh(body), cap=mesh(cap), gasket=mesh(gasket), sensor=mesh(sensor),
         nut_o=mesh(nut_o), nut_i=mesh(nut_i), cable=mesh(cable), washer=mesh(washer),
         body_cut=mesh(body.intersect(keep)), cap_cut=mesh(cap.intersect(keep)),
         gasket_cut=mesh(gasket.intersect(keep)))
COL = dict(strap="#e2563b", body="#2f6fb0", cap="#dfe4ea", gasket="#111111", sensor="#9aa0a6",
           nut_o="#55595e", nut_i="#55595e", cable="#1a1a1a", washer="#111111",
           body_cut="#2f6fb0", cap_cut="#dfe4ea", gasket_cut="#111111")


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


allp = ["strap", "body", "cap", "gasket", "sensor", "nut_o", "nut_i", "cable", "washer"]
c = (0, -5, 60)
UP = (0, 1, 0)   # as worn: outer side up, head side (strap) down, nose pointing +Z
shot("render_pod.png", allp, {}, [(230, 150, -60), c, UP], zoom=1.0)
off = {k: (0, 0, 45) for k in ["cap", "sensor", "nut_o", "nut_i", "cable", "washer"]}
shot("render_pod_exploded.png", allp, off, [(250, 170, -40), (0, -5, 80), UP], zoom=0.95)
shot("render_pod_front.png", allp, {}, [(70, 60, 330), c, UP], size=(1400, 1200), zoom=1.0)
shot("render_pod_cutaway.png", ["body_cut", "cap_cut", "gasket_cut", "sensor", "nut_o", "nut_i", "cable", "washer"],
     {}, [(330, 60, 60), c, UP], zoom=1.0)
