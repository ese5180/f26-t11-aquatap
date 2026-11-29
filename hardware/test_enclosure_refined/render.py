"""Preview renders for the refined AquaTap test pod (pyvista, offscreen)."""
import os, sys, importlib.util
import numpy as np
import pyvista as pv
import cadquery as cq
from PIL import Image, ImageDraw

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
puck = e.build_puck()
base = e.build_base()
coil, rxboard, led = e.build_coil(), e.build_board(), e.build_led()
env = e.build_envelope().cut(e.rx_zone())
# goggle strap (20 x 2 mm) through the base tunnel, curving away around the head
yc = e.Y_HEAD - (e.GAP + e.TOP_T + e.CH_T + e.SEP_T + e.STRAP_T / 2)
pts = [(-110, yc - 22), (-62, yc - 6), (-36, yc), (36, yc), (62, yc - 6), (110, yc - 22)]
strap = (cq.Workplane("XY").spline(pts, includeCurrent=False).offset2D(1.0)
         .extrude(10, both=True).translate((0, 0, e.PIV_Z)))
# chest mount: chest base, a 35 mm elastic strap round the torso, and the chest surface (tilted plane)
chest = e.build_chest_base()
yc2 = e.Y_HEAD - (e.GAP + e.TOP_T + e.CH_T + e.SEP_T + e.CHEST_STRAP_T / 2)
pts2 = [(-150, yc2 - 40), (-80, yc2 - 10), (-42, yc2), (42, yc2), (80, yc2 - 10), (150, yc2 - 40)]
cstrap = (cq.Workplane("XY").spline(pts2, includeCurrent=False).offset2D(1.0)
          .extrude(17.5, both=True).translate((0, 0, e.PIV_Z)))
p_l, n_l = e.chest_plane_local()
t_ = np.radians(e.CHEST_TILT)
c_l = p_l + np.array([0.0, np.cos(t_), np.sin(t_)]) * (e.CHEST_HY / np.cos(t_)) + n_l * 1.05   # under the pivot
skin = e.to_global(cq.Workplane("XY").box(150, 220, 2.0).rotate((0, 0, 0), (1, 0, 0), e.CHEST_TILT)
                   .translate(tuple(c_l)))
keep = cq.Workplane("XY").box(200, 200, 300).translate((-100, 0, 60))          # x < 0 half
top_cut = cq.Workplane("XY").box(200, 200, 300).translate((0, e.Y_SKIN - 0.1 - 100, 60))  # y < skin
POD = dict(body=body, cap=cap, gasket=gasket, sensor=sensor, nut_o=nut_o, nut_i=nut_i,
           cable=cable, washer=washer, puck=puck, coil=coil, rxboard=rxboard, led=led)
M = {k: mesh(v) for k, v in POD.items()}
M.update(base=mesh(base), strap=mesh(strap), env=mesh(env), chest=mesh(chest), cstrap=mesh(cstrap), skin=mesh(skin),
         body_cut=mesh(body.intersect(keep)), cap_cut=mesh(cap.intersect(keep)),
         gasket_cut=mesh(gasket.intersect(keep)), env_cut=mesh(env.intersect(keep)),
         coil_cut=mesh(coil.intersect(keep)), rxboard_cut=mesh(rxboard.intersect(keep)),
         body_top=mesh(body.intersect(top_cut)), coil_top=mesh(coil.intersect(top_cut)))
COL = dict(base="#2b2d31", puck="#f0a030", strap="#e2563b", body="#2f6fb0", cap="#dfe4ea", gasket="#111111",
           sensor="#9aa0a6", nut_o="#55595e", nut_i="#55595e", cable="#1a1a1a", washer="#111111",
           coil="#c8742f", rxboard="#1f8f4f", led="#ff3b30", env="#e2563b",
           chest="#2b2d31", cstrap="#3b4a5a", skin="#e8b896")
for k in list(M):
    if k not in COL:
        COL[k] = COL[k.split("_")[0]]
OPA = dict(env=0.3, env_cut=0.3, skin=0.35)
for phi in (-40, 40):
    for k, w in POD.items():
        M[f"{k}@{phi}"] = mesh(e.rotate_pod_parts(w, phi))
        COL[f"{k}@{phi}"] = COL[k]


def shot(name, parts, offsets, cam, size=(1600, 1200), zoom=1.0, opa=None):
    p = pv.Plotter(off_screen=True, window_size=size)
    p.set_background("white")
    p.enable_anti_aliasing("ssaa")
    o = dict(OPA, **(opa or {}))
    for k in parts:
        m = M[k].copy(); m.translate(offsets.get(k, (0, 0, 0)), inplace=True)
        p.add_mesh(m, color=COL[k], opacity=o.get(k, 1.0), smooth_shading=True, specular=0.25,
                   specular_power=20, ambient=0.18, diffuse=0.85)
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


pod = ["body", "cap", "gasket", "sensor", "nut_o", "nut_i", "cable", "washer", "puck"]
allp = ["base", "strap"] + pod
c = (0, -10, 45)
UP = (0, 1, 0)   # as worn: outer side up, head side (strap) down, nose pointing +Z
shot("render_pod.png", allp, {}, [(220, 130, -70), c, UP])
shot("render_pod_front.png", allp, {}, [(140, 85, 240), c, UP])
shot("render_pod_side.png", ["base", "body", "cap", "gasket", "sensor", "nut_o", "washer", "puck"], {},
     [(330, -2, 50), (0, -6, 50), UP], size=(1800, 1000))
# chest mount: same pod on the chest-strap base, tilted 10 deg away from the chest
chestset = ["chest", "cstrap", "body", "cap", "gasket", "sensor", "nut_o", "washer", "puck"]
shot("render_chest.png", chestset + ["skin"], {}, [(230, 150, 190), (0, -18, 45), UP], size=(1600, 1300))
# side-on with the chest level (camera up = away from the chest), so the pod shows its tilt
_, n_g = e.chest_plane()
shot("render_chest_side.png", [k for k in chestset if k != "cstrap"] + ["skin"], {},
     [(340, -20, 48), (0, -20, 48), tuple(-n_g)], size=(1900, 1000))
# cap pulled off: plug, snap tabs, lip gasket, LED; the electronics envelope through the bore
capset = ["cap", "gasket", "sensor", "nut_o", "nut_i", "cable", "washer", "led"]
shot("render_pod_open.png", ["base", "strap", "body", "puck", "env", "coil", "rxboard"] + capset,
     {k: (0, 0, 40) for k in capset}, [(150, 140, 230), (0, -5, 62), UP])
# exploded: base / puck / pod
off = {k: (0, 24, 0) for k in pod if k != "puck"}
off["puck"] = (0, 10, 0)
shot("render_pod_exploded.png", allp, off, [(230, 110, -100), (0, 0, 45), UP], zoom=0.95)
# pivot range, seen from outside (looking at the head): -40, 0, +40
for phi in (-40, 0, 40):
    parts = ["base", "strap"] + ([f"{k}@{phi}" for k in pod] if phi else pod)
    shot(f"_pivot_{phi}.png", parts, {}, [(0, 400, 45), (0, 0, 45), (0, 0, 1)], size=(1000, 1300), zoom=0.95)
ims = [Image.open(os.path.join(out, f"_pivot_{p}.png")) for p in (-40, 0, 40)]
h = max(i.height for i in ims); W = sum(i.width for i in ims) + 80
sheet = Image.new("RGB", (W, h + 70), "white")
d = ImageDraw.Draw(sheet)
f = e.bold_font(44)
x = 0
for im, p in zip(ims, ("-40°", "0°", "+40°")):
    sheet.paste(im, (x, 70 + (h - im.height) // 2)); d.text((x + im.width // 2 - 40, 8), p, fill="#333", font=f)
    x += im.width + 40
sheet.save(os.path.join(out, "render_pivot_range.png"))
for p in (-40, 0, 40):
    os.remove(os.path.join(out, f"_pivot_{p}.png"))
print("wrote render_pivot_range.png")
# half-section at x = 0: envelope, coil, board, plug, nut chamber
shot("render_pod_cutaway.png", ["body_cut", "cap_cut", "gasket_cut", "sensor", "nut_o", "nut_i", "cable", "washer",
                                 "puck", "base", "env_cut", "coil_cut", "rxboard_cut"],
     {}, [(330, 50, 45), c, UP])
# receiver detail: charging skin removed, looking down on the coil in its recess and the board on its rails
shot("render_receiver.png", ["body_top", "coil_top", "rxboard"], {},
     [(60, 230, e.COIL_ZC - 40), (0, 10, e.COIL_ZC), (0, 0, 1)], size=(1400, 1200))
# nose with the cap see-through: LED in its corner pocket, inner nut in its chamber
shot("render_nose_led.png", ["body", "cap", "sensor", "nut_o", "nut_i", "washer", "led", "gasket"], {},
     [(90, 70, 160), (0, 0, 72), UP], size=(1400, 1200), opa=dict(cap=0.35, body=0.6))
