"""Preview renders for the AquaTap snap-fit test enclosure (pyvista, offscreen)."""
import os, sys, importlib.util
import numpy as np
import pyvista as pv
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


box = e.build_box()
cap = e.build_cap_with_logo(logo_path)
gasket = e.build_gasket()
# two-tone preview: recess floor in the second color (filament swap at 0.6 mm)
z_top = e.H_BOX + e.CAP_T
_mask = e.load_logo_mask(logo_path) if logo_path else e.placeholder_mask()
logo_floor = e.logo_solid(_mask, z_top - e.LOGO_DEPTH - 0.02, 0.06)
sensor, nut_o, nut_i, cable, washer, _, _ = e.build_sensor()
import cadquery as cq
# goggle strap (20 x 2 mm silicone) threaded through the base channel, curving away like it would around a head
_strap_pts = [(-95, 9), (-60, 3.0), (-36, 0.4), (36, 0.4), (60, 3.0), (95, 9)]
strap = (cq.Workplane("YZ").spline([(y, e.SKIN + 0.6 - z) for y, z in _strap_pts], includeCurrent=False)
         .offset2D(1.0).extrude(10, both=True))
M = dict(strap=mesh(strap), box=mesh(box), cap=mesh(cap), logo=mesh(logo_floor), gasket=mesh(gasket), sensor=mesh(sensor),
         nut_o=mesh(nut_o), nut_i=mesh(nut_i), cable=mesh(cable), washer=mesh(washer))
COL = dict(strap="#e2563b", box="#2f6fb0", cap="#dfe4ea", logo="#2f6fb0", gasket="#111111", sensor="#9aa0a6", nut_o="#55595e",
           nut_i="#55595e", cable="#1a1a1a", washer="#111111")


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


allp = ["strap", "box", "cap", "logo", "gasket", "sensor", "nut_o", "nut_i", "cable", "washer"]
shot("render_closed.png", allp, {}, [(250, -210, 190), (3, 0, 32), (0, 0, 1)], zoom=0.9)
shot("render_exploded.png", allp, {"cap": (0, 0, 50), "logo": (0, 0, 50)},
     [(230, -260, 230), (3, 0, 50), (0, 0, 1)], zoom=0.85)
shot("render_cap_logo.png", ["cap", "logo"], {}, [(0, -70, 230), (0, 0, 60), (0, 0, 1)], size=(1400, 1200), zoom=1.2)
shot("render_box_bottom.png", ["box", "strap", "sensor", "nut_o", "washer"], {}, [(150, -170, -120), (0, 0, 20), (0, 0, 1)], size=(1400, 1200), zoom=1.05)
shot("render_cap_underside.png", ["cap"], {}, [(110, -150, -90), (0, 0, 52), (0, 0, 1)], size=(1400, 1200), zoom=1.1)
