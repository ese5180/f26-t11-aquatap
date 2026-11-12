"""AquaTap concept renders. Units: 1 Blender unit = 1 mm.
Usage: python scene.py <view> <out.png> [samples] [width] [height]
views: p_hero, p_under, p_worn, p_exploded, p_top_<deg>, export
"""
import bpy, bmesh, math, sys
from mathutils import Vector, Matrix

VIEW = sys.argv[1]
OUT = sys.argv[2]
SAMPLES = int(sys.argv[3]) if len(sys.argv) > 3 else 96
RES_X = int(sys.argv[4]) if len(sys.argv) > 4 else 1600
RES_Y = int(sys.argv[5]) if len(sys.argv) > 5 else 1200

# ---------------------------------------------------------------- scene setup
bpy.ops.wm.read_factory_settings(use_empty=True)
scn = bpy.context.scene
scn.render.engine = 'CYCLES'
scn.cycles.device = 'CPU'
scn.cycles.samples = SAMPLES
scn.cycles.use_denoising = True
try:
    scn.cycles.denoiser = 'OPENIMAGEDENOISE'
except Exception:
    pass
scn.cycles.max_bounces = 8
scn.render.resolution_x = RES_X
scn.render.resolution_y = RES_Y
scn.render.film_transparent = False
scn.render.image_settings.file_format = 'PNG'
scn.render.threads_mode = 'AUTO'
try:
    scn.view_settings.view_transform = 'Khronos PBR Neutral'
except Exception:
    pass

world = bpy.data.worlds.new("W")
scn.world = world
world.use_nodes = True
bg = world.node_tree.nodes['Background']
bg.inputs[0].default_value = (0.92, 0.94, 0.95, 1)
bg.inputs[1].default_value = 0.35


def mat(name, color, rough=0.4, metal=0.0, coat=0.0, trans=0.0, emit=None, emit_str=0.0, ior=1.45, sss=0.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    p = m.node_tree.nodes['Principled BSDF']
    p.inputs['Base Color'].default_value = (*color, 1)
    p.inputs['Roughness'].default_value = rough
    p.inputs['Metallic'].default_value = metal
    p.inputs['IOR'].default_value = ior
    if coat:
        p.inputs['Coat Weight'].default_value = coat
        p.inputs['Coat Roughness'].default_value = 0.08
    if trans:
        p.inputs['Transmission Weight'].default_value = trans
    if sss:
        p.inputs['Subsurface Weight'].default_value = sss
        p.inputs['Subsurface Radius'].default_value = (1.0, 1.0, 1.0)
        p.inputs['Subsurface Scale'].default_value = 0.6
    if emit is not None:
        p.inputs['Emission Color'].default_value = (*emit, 1)
        p.inputs['Emission Strength'].default_value = emit_str
    return m


def srgb(h):
    h = h.lstrip('#')
    c = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    return tuple(((x + 0.055) / 1.055) ** 2.4 if x > 0.04045 else x / 12.92 for x in c)


M = {
    'shell_white': mat('shell_white', srgb('#F2F4F3'), rough=0.32, coat=0.4, sss=0.05),
    'tpe_teal': mat('tpe_teal', srgb('#0E8C93'), rough=0.62),
    'window': mat('window', srgb('#1B1F22'), rough=0.18, coat=0.6),
    'bezel': mat('bezel', srgb('#3A4045'), rough=0.35, metal=0.0),
    'gold': mat('gold', srgb('#E0B860'), rough=0.2, metal=1.0),
    'led': mat('led', srgb('#BFF6FF'), rough=0.1, trans=0.6, emit=srgb('#4FE3FF'), emit_str=3.0),
    'floor': mat('floor', srgb('#E9ECEE'), rough=0.7),
    'pcb': mat('pcb', srgb('#123F2A'), rough=0.35, coat=0.5),
    'can': mat('can', srgb('#C9CDD1'), rough=0.25, metal=1.0),
    'chip': mat('chip', srgb('#141414'), rough=0.4),
    'pouch': mat('pouch', srgb('#B9BEC4'), rough=0.3, metal=0.8),
    'kapton': mat('kapton', srgb('#C8771E'), rough=0.3, trans=0.2),
    'lens': mat('lens', srgb('#20343F'), rough=0.05, trans=0.6, coat=1.0),
    'goggle_frame': mat('goggle_frame', srgb('#2A2F33'), rough=0.3),
    'strap': mat('strap', srgb('#0E8C93'), rough=0.45, sss=0.1),
    'gasket': mat('gasket', srgb('#111111'), rough=0.6),
    'ghost': None,
    'mannequin': mat('mannequin', srgb('#D9D4CF'), rough=0.55, sss=0.15),
}


def link(obj):
    bpy.context.collection.objects.link(obj)
    return obj


def mesh_obj(name, verts, faces, material=None, smooth=True):
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, [], faces)
    me.update()
    ob = bpy.data.objects.new(name, me)
    link(ob)
    if material:
        ob.data.materials.append(material)
    for p in me.polygons:
        p.use_smooth = smooth
    return ob


def apply_mods(ob):
    bpy.context.view_layer.objects.active = ob
    for o in bpy.context.view_layer.objects:
        o.select_set(False)
    ob.select_set(True)
    for m in list(ob.modifiers):
        bpy.ops.object.modifier_apply(modifier=m.name)


def sgnpow(v, e):
    return math.copysign(abs(v) ** e, v)


# ---------------------------------------------------------- lofted pod body
def loft(sections, N=72, n_up=2.6, n_dn=5.0):
    """sections: list of (x, w, hu, hd, z0). Returns verts, faces, cap face idx."""
    verts, faces = [], []
    for (x, w, hu, hd, z0) in sections:
        for i in range(N):
            th = 2 * math.pi * i / N
            c, s = math.cos(th), math.sin(th)
            up = s >= 0
            n = n_up if up else n_dn
            y = w * sgnpow(c, 2 / n)
            z = z0 + (hu if up else hd) * sgnpow(s, 2 / n)
            verts.append((x, y, z))
    S = len(sections)
    for j in range(S - 1):
        for i in range(N):
            a = j * N + i
            b = j * N + (i + 1) % N
            faces.append((a, b, b + N, a + N))
    # caps
    x0, w0, hu0, hd0, z00 = sections[0]
    c0 = len(verts)
    verts.append((x0, 0, z00 + (hu0 - hd0) / 2 * 0))
    cap_faces = []
    for i in range(N):
        faces.append((c0, (i + 1) % N, i))
        cap_faces.append(len(faces) - 1)
    x1, w1, hu1, hd1, z01 = sections[-1]
    c1 = len(verts)
    verts.append((x1 + 0.0, 0, z01))
    base = (S - 1) * N
    for i in range(N):
        faces.append((c1, base + i, base + (i + 1) % N))
    return verts, faces, cap_faces


# Concept A dimensions
A_L = 50.0


def a_profile(x):
    L = A_L
    u = x / L
    if u < 0.3:
        e = math.sin(math.pi / 2 * u / 0.3)
        w = 12 * (0.9 + 0.1 * e)
        hu = 8.6 * (0.9 + 0.1 * e)
    else:
        t = (u - 0.3) / 0.7
        w = 12 * (1 - 0.5 * t ** 1.7)
        hu = 8.6 * (1 - 0.45 * t ** 1.5)
    hd = 3.0 - 0.8 * u
    z0 = 3.2 + 1.2 * ((u - 0.45) / 0.55) ** 2
    # front shoulder round to flat transducer face
    rf, rlen = 0.84, 3.2
    if x < rlen:
        k = rf + (1 - rf) * math.sqrt(max(0, 1 - ((rlen - x) / rlen) ** 2))
        w, hu, hd = w * k, hu * k, hd * k
    # rear elliptical close
    rr = 8.0
    if x > L - rr:
        k = math.sqrt(max(0.0004, 1 - ((x - (L - rr)) / rr) ** 2))
        w, hu, hd = w * k, hu * k, hd * k
    return w, hu, hd, z0


def build_pod_A(tunnel=True, two_tone=True):
    xs = []
    S = 110
    for i in range(S):
        t = i / (S - 1)
        xs.append(A_L * (1 - math.cos(math.pi * t)) / 2)
    secs = [(x, *a_profile(x)) for x in xs]
    v, f, caps = loft(secs)
    ob = mesh_obj('podA', v, f, M['shell_white'])
    ob.data.materials.append(M['tpe_teal'])
    for i in caps:
        ob.data.polygons[i].use_smooth = False
    if tunnel:
        # strap tunnel across width (y), just above the base
        x_c = 25.5
        w_, hu_, hd_, z0_ = a_profile(x_c)
        zb = z0_ - hd_
        bpy.ops.mesh.primitive_cube_add(size=1)
        cut = bpy.context.active_object
        cut.scale = (11.0, 60, 2.0)
        cut.location = (x_c, 0, zb + 1.1 + 1.0)
        bpy.ops.object.transform_apply(scale=True)
        # bevel the cutter so the slot reads as moulded
        bv = cut.modifiers.new('bv', 'BEVEL')
        bv.width = 0.6
        bv.segments = 4
        apply_mods(cut)
        mod = ob.modifiers.new('tun', 'BOOLEAN')
        mod.operation = 'DIFFERENCE'
        mod.object = cut
        try:
            mod.solver = 'EXACT'
        except Exception:
            pass
        apply_mods(ob)
        bpy.data.objects.remove(cut, do_unlink=True)
    if two_tone:
        # parting line: TPE overmould below z0 + 0.6
        for p in ob.data.polygons:
            c = p.center
            _, _, _, z0 = a_profile(min(max(c.x, 0), A_L))
            p.material_index = 1 if c.z < z0 + 0.6 else 0
    # recompute normals
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(ob.data)
    bm.free()
    return ob


def front_center_A():
    w, hu, hd, z0 = a_profile(0.0)
    return Vector((0.0, 0.0, z0 + (hu - hd) / 2))


def add_cyl(name, r, depth, loc, rot=(0, 0, 0), material=None, verts=64, smooth=True):
    bpy.ops.mesh.primitive_cylinder_add(radius=r, depth=depth, vertices=verts, location=loc, rotation=rot)
    o = bpy.context.active_object
    o.name = name
    if material:
        o.data.materials.append(material)
    if smooth:
        o.data.shade_smooth()
        # keep caps flat
        for p in o.data.polygons:
            if abs(p.normal.dot(Vector((0, 0, 1)).__class__(p.normal))) > 0:
                pass
    return o


def bevel(o, width, seg=3):
    if tuple(o.scale) != (1.0, 1.0, 1.0):
        for x in bpy.context.view_layer.objects:
            x.select_set(False)
        o.select_set(True)
        bpy.context.view_layer.objects.active = o
        bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    b = o.modifiers.new('bv', 'BEVEL')
    b.width = width
    b.segments = seg
    b.limit_method = 'ANGLE'
    return b


def details_A(parent_shift=Vector((0, 0, 0))):
    objs = []
    fc = front_center_A()
    w, hu, hd, z0 = a_profile(0.0)
    # transducer bezel + window on flat nose
    bz = add_cyl('bezel', 4.9, 0.8, fc + Vector((-0.25, 0, 0)), rot=(0, math.pi / 2, 0), material=M['bezel'])
    bevel(bz, 0.3)
    win = add_cyl('window', 4.1, 0.6, fc + Vector((-0.55, 0, 0)), rot=(0, math.pi / 2, 0), material=M['window'])
    bevel(win, 0.25)
    objs += [bz, win]
    # LED light pipe near rear top
    xl = 38.5
    wl, hul, hdl, z0l = a_profile(xl)
    led = add_cyl('led', 0.9, 1.2, (xl, 0, z0l + hul - 0.35), material=M['led'])
    bevel(led, 0.3)
    objs.append(led)
    # charging contacts on underside
    xc = 36.5
    wc, huc, hdc, z0c = a_profile(xc)
    for yy in (-3.0, 3.0):
        g = add_cyl('pogo', 1.15, 0.8, (xc, yy, z0c - hdc + 0.25), material=M['gold'])
        bevel(g, 0.3)
        objs.append(g)
    # tactile chevron on top, pointing to the transducer (-x)
    xa = 10.5
    wa, hua, hda, z0a = a_profile(xa)
    ztop = z0a + hua
    pts = [(0, 0), (4.2, 4.0), (5.8, 4.0), (2.0, 0), (5.8, -4.0), (4.2, -4.0)]
    pts = [(xa - 2.6 + px, py) for px, py in pts]
    zlo, zhi = ztop - 1.0, ztop + 0.7
    v = [(px, py, zlo) for px, py in pts] + [(px, py, zhi) for px, py in pts]
    n = len(pts)
    faces = [tuple(range(n))[::-1], tuple(range(n, 2 * n))]
    for i in range(n):
        j = (i + 1) % n
        faces.append((i, j, j + n, i + n))
    chev = mesh_obj('chevron', v, faces, M['shell_white'], smooth=False)
    bm = bmesh.new(); bm.from_mesh(chev.data)
    bmesh.ops.triangulate(bm, faces=[f for f in bm.faces if len(f.verts) > 4])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(chev.data); bm.free()
    bevel(chev, 0.35, 3)
    objs.append(chev)
    # three tactile dots behind chevron (count = "front")
    for i, xx in enumerate((17.0, 19.6, 22.2)):
        wd, hud, hdd, z0d = a_profile(xx)
        bpy.ops.mesh.primitive_uv_sphere_add(radius=0.9, location=(xx, 0, z0d + hud - 0.25), segments=24, ring_count=12)
        d = bpy.context.active_object
        d.scale = (1, 1, 0.75)
        d.data.materials.append(M['shell_white'])
        d.data.shade_smooth()
        objs.append(d)
    return objs


def group(objs, name):
    e = bpy.data.objects.new(name, None)
    link(e)
    for o in objs:
        o.parent = e
    return e


# ---------------------------------------------------------- environment
def studio(floor_z=0.0, size=600, back_y=160, rot=0.0):
    # cyclorama sweep: floor + curved back
    verts, faces = [], []
    prof = []
    R = 80
    for i in range(30):
        prof.append((-size + i * (size + back_y - R) / 29, floor_z))
    for i in range(1, 25):
        a = (math.pi / 2) * i / 24
        prof.append((back_y - R + R * math.sin(a), floor_z + R - R * math.cos(a)))
    prof.append((back_y, floor_z + size))
    W = size
    for j, (y, z) in enumerate(prof):
        verts.append((-W, y, z)); verts.append((W, y, z))
    for j in range(len(prof) - 1):
        a = 2 * j
        faces.append((a, a + 1, a + 3, a + 2))
    ob = mesh_obj('cyc', verts, faces, M['floor'])
    ob['env'] = True
    ob.rotation_euler[2] = rot
    return ob


def area(name, loc, target, size, energy, color=(1, 1, 1)):
    l = bpy.data.lights.new(name, 'AREA')
    l.size = size
    l.energy = energy
    l.color = color
    o = bpy.data.objects.new(name, l)
    link(o)
    o.location = loc
    d = Vector(target) - Vector(loc)
    o.rotation_euler = d.to_track_quat('-Z', 'Y').to_euler()
    return o


def camera(loc, target, lens=85, dof=None):
    c = bpy.data.cameras.new('cam')
    c.lens = lens
    c.clip_start = 1
    c.clip_end = 5000
    if dof:
        c.dof.use_dof = True
        c.dof.focus_distance = dof[0]
        c.dof.aperture_fstop = dof[1]
    o = bpy.data.objects.new('cam', c)
    link(o)
    o.location = loc
    d = Vector(target) - Vector(loc)
    o.rotation_euler = d.to_track_quat('-Z', 'Y').to_euler()
    scn.camera = o
    return o


def lights_default(center, scale=1.0, key=1.0):
    c = Vector(center)
    area('key', c + Vector((-90, -120, 140)) * scale, c, 120 * scale, 3.6e5 * scale ** 2 * key)
    area('fill', c + Vector((160, -60, 60)) * scale, c, 160 * scale, 1.1e5 * scale ** 2 * key, (0.92, 0.97, 1.0))
    area('rim', c + Vector((40, 160, 110)) * scale, c, 90 * scale, 3.0e5 * scale ** 2 * key)



def frame(direction, lens=85, fill=0.8, offset=(0, 0, 0), dof=None):
    bpy.context.view_layer.update()
    pts = []
    for o in bpy.context.scene.objects:
        if o.type != 'MESH' or o.get('env'):
            continue
        for c in o.bound_box:
            pts.append(o.matrix_world @ Vector(c))
    lo = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    hi = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    ctr = (lo + hi) / 2 + Vector(offset)
    rad = max((p - ctr).length for p in pts)
    aspect = RES_Y / RES_X
    vfov = 2 * math.atan((36 * aspect / 2) / lens)
    dist = rad / math.tan(vfov / 2) / fill
    d = Vector(direction).normalized()
    cam = camera(ctr + d * dist, ctr, lens=lens, dof=(dist, dof) if dof else None)
    return ctr, dist

# ---------------------------------------------------------- views

def place(objs, loc=(0, 0, 0), rot=(0, 0, 0)):
    g = group(objs, 'grp')
    g.location = loc
    g.rotation_euler = rot
    return g


# ================================================================ A2: pulse-echo pod on pivot base
def _ghost():
    m = bpy.data.materials.new('ghost')
    m.use_nodes = True
    p = m.node_tree.nodes['Principled BSDF']
    p.inputs['Base Color'].default_value = (0.75, 0.9, 0.92, 1)
    p.inputs['Roughness'].default_value = 0.3
    p.inputs['Alpha'].default_value = 0.22
    return m
M['ghost'] = _ghost()
M['tick'] = mat('tick', srgb('#F4F6F5'), rough=0.35)

A2_L = 52.0
XP = 22.0          # pivot position along pod
WIN_R = 6.25       # 12.5 mm acoustic window


def a2_profile(x):
    L = A2_L
    u = x / L
    if u < 0.28:
        e = math.sin(math.pi / 2 * u / 0.28)
        w = 13 * (0.92 + 0.08 * e)
        hu = 14.0 * (0.95 + 0.05 * e)
    else:
        t = (u - 0.28) / 0.72
        w = 13 * (1 - 0.5 * t ** 1.6)
        hu = 14.0 * (1 - 0.58 * t ** 1.3)
    hd = 4.5 - 2.5 * u
    z0 = hd
    rf, rlen = 0.86, 3.5
    if x < rlen:
        k = rf + (1 - rf) * math.sqrt(max(0, 1 - ((rlen - x) / rlen) ** 2))
        w, hu, hd = w * k, hu * k, hd * k
    rr = 9.0
    if x > L - rr:
        k = math.sqrt(max(0.0004, 1 - ((x - (L - rr)) / rr) ** 2))
        w, hu, hd = w * k, hu * k, hd * k
    return w, hu, hd, z0


def a2_front_center():
    w, hu, hd, z0 = a2_profile(0.0)
    return Vector((0.0, 0.0, z0 + (hu - hd) / 2))


def build_pod_A2():
    S = 120
    xs = [A2_L * (1 - math.cos(math.pi * i / (S - 1))) / 2 for i in range(S)]
    secs = [(x, *a2_profile(x)) for x in xs]
    v, f, caps = loft(secs, N=80, n_up=2.6, n_dn=8.0)
    ob = mesh_obj('podA2', v, f, M['shell_white'])
    ob.data.materials.append(M['tpe_teal'])
    for i in caps:
        ob.data.polygons[i].use_smooth = False
    for p in ob.data.polygons:
        c = p.center
        _, _, hd, z0 = a2_profile(min(max(c.x, 0), A2_L))
        p.material_index = 1 if c.z < z0 * 0.55 + 0.4 else 0
    bm = bmesh.new(); bm.from_mesh(ob.data)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(ob.data); bm.free()
    return ob


def details_A2(window=True):
    objs = []
    fc = a2_front_center()
    if window:
        bz = add_cyl('bezel', WIN_R + 0.8, 0.8, fc + Vector((-0.25, 0, 0)), rot=(0, math.pi / 2, 0), material=M['bezel'])
        bevel(bz, 0.3)
        win = add_cyl('window', WIN_R, 0.6, fc + Vector((-0.55, 0, 0)), rot=(0, math.pi / 2, 0), material=M['window'])
        bevel(win, 0.25)
        objs += [bz, win]
    xl = 41.0
    wl, hul, hdl, z0l = a2_profile(xl)
    led = add_cyl('led', 0.9, 1.2, (xl, 0, z0l + hul - 0.35), material=M['led']); bevel(led, 0.3)
    objs.append(led)
    xc = 45.5
    wc, huc, hdc, z0c = a2_profile(xc)
    for yy in (-2.6, 2.6):
        g = add_cyl('pogo', 1.1, 0.8, (xc, yy, z0c - hdc + 0.25), material=M['gold']); bevel(g, 0.3)
        objs.append(g)
    xa = 11.0
    wa, hua, hda, z0a = a2_profile(xa)
    ztop = z0a + hua
    pts = [(0, 0), (4.2, 4.0), (5.8, 4.0), (2.0, 0), (5.8, -4.0), (4.2, -4.0)]
    pts = [(xa - 2.6 + px, py) for px, py in pts]
    zlo, zhi = ztop - 1.0, ztop + 0.7
    vv = [(px, py, zlo) for px, py in pts] + [(px, py, zhi) for px, py in pts]
    n = len(pts)
    faces = [tuple(range(n))[::-1], tuple(range(n, 2 * n))]
    for i in range(n):
        j = (i + 1) % n
        faces.append((i, j, j + n, i + n))
    chev = mesh_obj('chevron', vv, faces, M['shell_white'], smooth=False)
    bm = bmesh.new(); bm.from_mesh(chev.data)
    bmesh.ops.triangulate(bm, faces=[f for f in bm.faces if len(f.verts) > 4])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(chev.data); bm.free()
    bevel(chev, 0.35, 3)
    objs.append(chev)
    for xx in (17.5, 20.1, 22.7):
        wd, hud, hdd, z0d = a2_profile(xx)
        bpy.ops.mesh.primitive_uv_sphere_add(radius=0.9, location=(xx, 0, z0d + hud - 0.25), segments=24, ring_count=12)
        d = bpy.context.active_object
        d.scale = (1, 1, 0.75)
        d.data.materials.append(M['shell_white']); d.data.shade_smooth()
        objs.append(d)
    # index pointers on both flanks at the pivot (read against the base ticks)
    wp, hup, hdp, z0p = a2_profile(XP)
    for sy in (-1, 1):
        bpy.ops.mesh.primitive_cone_add(radius1=1.1, radius2=0.0, depth=2.4, vertices=32,
                                        location=(XP, sy * (wp + 0.6), 1.3),
                                        rotation=(-sy * math.pi / 2, 0, 0))
        c = bpy.context.active_object
        c.data.materials.append(M['tpe_teal']); c.data.shade_smooth()
        objs.append(c)
    return objs


B_LEN, B_HW = 38.0, 14.0   # base length along strap (y), half-width along pod (x)
B_TOP, B_BOT = -0.45, -6.6
TICK_R = 16.6


def build_base():
    objs = []
    S = 90
    secs = []
    for i in range(S):
        t = i / (S - 1)
        s_ = -B_LEN / 2 + B_LEN * (1 - math.cos(math.pi * t)) / 2
        k = max(0.02, (1 - abs(2 * s_ / B_LEN) ** 4)) ** 0.25
        hh = (B_TOP - B_BOT) / 2
        secs.append((s_, B_HW * k, hh * k ** 0.35, hh * k ** 0.35, (B_TOP + B_BOT) / 2))
    v, f, caps = loft(secs, N=64, n_up=7, n_dn=7)
    v = [(-y, x, z) for (x, y, z) in v]       # length -> y
    ob = mesh_obj('base', v, f, M['tpe_teal'])
    bm = bmesh.new(); bm.from_mesh(ob.data)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=0.001)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(ob.data); bm.free()
    for p in ob.data.polygons:
        p.use_smooth = True
    # strap tunnel along y
    bpy.ops.mesh.primitive_cube_add(size=1)
    cut = bpy.context.active_object
    cut.scale = (11.0, 80, 2.2)
    cut.location = (0, 0, -4.2)
    bpy.ops.object.transform_apply(scale=True)
    bv = cut.modifiers.new('bv', 'BEVEL'); bv.width = 0.6; bv.segments = 4
    apply_mods(cut)
    mod = ob.modifiers.new('tun', 'BOOLEAN'); mod.operation = 'DIFFERENCE'; mod.object = cut
    try:
        mod.solver = 'EXACT'
    except Exception:
        pass
    apply_mods(ob)
    bpy.data.objects.remove(cut, do_unlink=True)
    objs.append(ob)
    # pivot hub (dark seam)
    hub = add_cyl('hub', 10.5, 0.9, (0, 0, -0.1), material=M['bezel']); bevel(hub, 0.3)
    objs.append(hub)
    # tactile detent ticks: 10 deg steps, +/-40 deg, on both flanks
    for base_ang in (90, 270):
        for kk in range(-4, 5):
            a = math.radians(base_ang + kk * 10)
            major = kk == 0
            ln = 3.4 if major else 2.2
            wd = 0.95 if major else 0.6
            bpy.ops.mesh.primitive_cube_add(size=1, location=(TICK_R * math.cos(a), TICK_R * math.sin(a), B_TOP + 0.25))
            tk = bpy.context.active_object
            tk.scale = (wd, ln, 0.9)
            tk.rotation_euler = (0, 0, a - math.pi / 2)
            tk.data.materials.append(M['tick'])
            bevel(tk, 0.2, 2)
            objs.append(tk)
    return objs


def build_assembly(theta_deg=0.0, ghost=False, with_base=True, name='asm'):
    root = bpy.data.objects.new(name, None); link(root)
    piv = bpy.data.objects.new(name + '_piv', None); link(piv)
    piv.parent = root
    pod = build_pod_A2()
    parts = [pod] + details_A2()
    for o in parts:
        o.location.x -= XP
        o.parent = piv
        if ghost:
            o.data.materials.clear()
            o.data.materials.append(M['ghost'])
            for p in o.data.polygons:
                p.material_index = 0
    piv.rotation_euler[2] = math.radians(theta_deg)
    if with_base:
        for o in build_base():
            o.parent = root
    return root


def frame_dir(direction, lens, fill, offset=(0, 0, 0)):
    return frame(direction, lens=lens, fill=fill, offset=offset)


if VIEW == 'p_hero':
    r = build_assembly(15)
    r.rotation_euler[2] = math.radians(12)
    r.location.z = -B_BOT - 0.6
    studio(floor_z=-0.6, size=500)
    lights_default((0, 0, 8))
    frame((-0.55, -0.75, 0.42), lens=85, fill=1.12)

elif VIEW == 'p_range':
    r = build_assembly(0)
    r.location.z = -B_BOT - 0.6
    for th in (-40, 40):
        g = build_assembly(th, ghost=True, with_base=False, name=f'g{th}')
        g.location.z = -B_BOT - 0.6 + 0.05
    studio(floor_z=-0.6, size=500)
    lights_default((0, 0, 8))
    frame((-0.12, -0.3, 1.0), lens=70, fill=1.05)

elif VIEW.startswith('p_top_'):
    th = float(VIEW.split('_')[2])
    r = build_assembly(th)
    r.location.z = -B_BOT - 0.6
    studio(floor_z=-0.6, size=500)
    lights_default((0, 0, 8))
    camera((-4, -38, 165), (-4, 0, 3), lens=70)

elif VIEW == 'p_under':
    r = build_assembly(0)
    r.rotation_euler = (math.radians(180), 0, math.radians(112))
    r.location.z = 16.0
    studio(floor_z=-0.6, size=500)
    lights_default((0, 0, 8))
    frame((-0.25, -0.8, 0.6), lens=75, fill=1.12)

elif VIEW == 'p_worn':
    rx, ry = 74, 92
    for sx in (-1, 1):
        bpy.ops.mesh.primitive_uv_sphere_add(radius=17, location=(sx * 19, ry - 6, 0), segments=64, ring_count=32)
        cup = bpy.context.active_object
        cup.scale = (1.0, 0.55, 0.72)
        cup.data.materials.append(M['lens']); cup.data.shade_smooth()
        bpy.ops.mesh.primitive_torus_add(major_radius=16.2, minor_radius=2.1, location=(sx * 19, ry - 9, 0),
                                         rotation=(math.pi / 2, 0, 0), major_segments=96, minor_segments=24)
        gk = bpy.context.active_object
        gk.scale = (1.0, 0.74, 1.0)
        gk.data.materials.append(M['goggle_frame']); gk.data.shade_smooth()
    N = 240
    verts, faces = [], []
    sw, st = 9.0, 1.4
    for i in range(N):
        a = 2 * math.pi * i / N
        x, y = rx * math.cos(a), ry * math.sin(a) - 4
        nx, ny = math.cos(a) / rx, math.sin(a) / ry
        nl = math.hypot(nx, ny); nx, ny = nx / nl, ny / nl
        for (oz, on) in ((-sw / 2, 0), (sw / 2, 0), (sw / 2, st), (-sw / 2, st)):
            verts.append((x + nx * on, y + ny * on, oz))
    for i in range(N):
        j = (i + 1) % N
        for k in range(4):
            a0 = i * 4 + k; a1 = i * 4 + (k + 1) % 4
            b0 = j * 4 + k; b1 = j * 4 + (k + 1) % 4
            faces.append((a0, b0, b1, a1))
    mesh_obj('strap', verts, faces, M['strap'])
    r = build_assembly(20)
    r.rotation_euler = (0, math.radians(90), 0)
    r.location = (rx + 4.9, -4, 0)
    head()
    studio(floor_z=-160, size=1400, back_y=420, rot=math.atan2(330, 400) + math.pi / 2)
    lights_default((60, 30, 0), scale=2.8)
    camera((400, 330, 95), (38, 30, -12), lens=70)

elif VIEW == 'p_exploded':
    pod = build_pod_A2()
    zsplit = 3.4
    top = pod.copy(); top.data = pod.data.copy(); link(top)
    for ob, keep_top in ((top, True), (pod, False)):
        bm = bmesh.new(); bm.from_mesh(ob.data)
        bmesh.ops.bisect_plane(bm, geom=bm.verts[:] + bm.edges[:] + bm.faces[:], plane_co=(0, 0, zsplit),
                               plane_no=(0, 0, 1), clear_inner=keep_top, clear_outer=not keep_top)
        bm.to_mesh(ob.data); bm.free()
        s_ = ob.modifiers.new('sol', 'SOLIDIFY'); s_.thickness = 1.1; s_.offset = -1
        for p in ob.data.polygons:
            p.use_smooth = True
    dets = details_A2(window=False)
    bottom_parts = [o for o in dets if o.name.startswith(('pogo', 'Cone'))]
    top_parts = [o for o in dets if o not in bottom_parts]
    place([top] + top_parts, loc=(0, 0, 30))
    place([pod] + bottom_parts, loc=(0, 0, -20))
    fc = a2_front_center()
    tr = add_cyl('piezo', 5.9, 6.5, (fc.x - 12, 0, fc.z), rot=(0, math.pi / 2, 0), material=M['bezel']); bevel(tr, 0.5)
    bpy.ops.mesh.primitive_torus_add(major_radius=6.4, minor_radius=0.6, location=(fc.x - 8.4, 0, fc.z), rotation=(0, math.pi / 2, 0))
    orr = bpy.context.active_object; orr.data.materials.append(M['gasket']); orr.data.shade_smooth()
    trw = add_cyl('pwin', WIN_R, 0.8, (fc.x - 22, 0, fc.z), rot=(0, math.pi / 2, 0), material=M['window']); bevel(trw, 0.3)
    bz = add_cyl('pbez', WIN_R + 0.8, 0.8, (fc.x - 21.4, 0, fc.z), rot=(0, math.pi / 2, 0), material=M['bezel']); bevel(bz, 0.3)
    bpy.ops.mesh.primitive_cube_add(size=1, location=(24, 0, 15))
    pcb = bpy.context.active_object; pcb.scale = (30, 18, 1.0); pcb.data.materials.append(M['pcb']); bevel(pcb, 0.6, 2)
    bpy.ops.mesh.primitive_cube_add(size=1, location=(17.5, -2, 16.6))
    can = bpy.context.active_object; can.scale = (10, 10, 1.8); can.data.materials.append(M['can']); bevel(can, 0.3, 2)
    for (cx, cy, sx, sy) in ((29, 3.8, 4, 4), (29, -4.5, 2.5, 2.5), (35, 0, 3, 4), (23.5, 6, 2, 1.6), (24, -6.3, 1.6, 2.2)):
        bpy.ops.mesh.primitive_cube_add(size=1, location=(cx, cy, 15.95))
        ch = bpy.context.active_object; ch.scale = (sx, sy, 0.9); ch.data.materials.append(M['chip']); bevel(ch, 0.15, 1)
    bpy.ops.mesh.primitive_cube_add(size=1, location=(22, 0, 4.5))
    lp = bpy.context.active_object; lp.scale = (25, 17, 4); lp.data.materials.append(M['pouch']); bevel(lp, 1.2, 4)
    bpy.ops.mesh.primitive_cube_add(size=1, location=(22, 0, 6.55))
    kp = bpy.context.active_object; kp.scale = (12, 8, 0.1); kp.data.materials.append(M['kapton'])
    lra = add_cyl('lra', 4.0, 3.2, (43.5, 0, 8.5), material=M['can']); bevel(lra, 0.4)
    bb = build_base()
    place(bb, loc=(XP, 0, -38))
    studio(floor_z=-60, size=700, back_y=260)
    lights_default((22, 0, -5), scale=1.9)
    frame((-0.45, -0.75, 0.5), lens=60, fill=1.2)

elif VIEW == 'export':
    import os
    outdir = OUT
    os.makedirs(outdir, exist_ok=True)
    r = build_assembly(0)

    def bake(o):
        bpy.context.view_layer.update()
        dg = bpy.context.evaluated_depsgraph_get()
        me = bpy.data.meshes.new_from_object(o.evaluated_get(dg))
        me.transform(o.matrix_world)
        nob = bpy.data.objects.new(o.name + '_b', me); link(nob)
        nob.data.materials.clear()
        for m in o.data.materials:
            nob.data.materials.append(m)
        return nob

    def union_into(target, others):
        for o in others:
            mod = target.modifiers.new('u', 'BOOLEAN'); mod.operation = 'UNION'; mod.object = o
            try: mod.solver = 'EXACT'
            except Exception: pass
            apply_mods(target)

    srcs = [o for o in bpy.context.scene.objects if o.type == 'MESH']
    baked = {o.name: bake(o) for o in srcs}
    for o in srcs:
        bpy.data.objects.remove(o, do_unlink=True)
    for o in list(bpy.context.scene.objects):
        if o.type == 'EMPTY':
            bpy.data.objects.remove(o, do_unlink=True)
    B = list(baked.values())
    def pick(pref): return [o for o in B if o.name.startswith(pref)]
    pod = pick('podA2')[0]
    union_into(pod, pick('chevron') + pick('Sphere') + pick('Cone') + pick('led') + pick('pogo'))
    pod_vis = pod.copy(); pod_vis.data = pod.data.copy(); link(pod_vis)
    rm = pod.modifiers.new('rm', 'REMESH'); rm.mode = 'VOXEL'; rm.voxel_size = 0.09; rm.use_smooth_shade = True
    apply_mods(pod)
    dc = pod.modifiers.new('dc', 'DECIMATE'); dc.ratio = 0.12
    apply_mods(pod)
    # restore two-tone material split after remesh
    while len(pod.data.materials) < 2:
        pod.data.materials.append(M['tpe_teal'])
    for p in pod.data.polygons:
        c = p.center
        _, _, hd_, z0_ = a2_profile(min(max(c.x + XP, 0), A2_L))
        p.material_index = 1 if c.z < z0_ * 0.55 + 0.4 else 0
    win = pick('window')[0]
    union_into(win, pick('bezel'))
    base = pick('base')[0]
    union_into(base, pick('Cube') + pick('hub'))
    keep = {'pod_shell': pod, 'transducer_window': win, 'strap_base': base}
    for o in list(bpy.context.scene.objects):
        if o not in keep.values() and o is not pod_vis:
            bpy.data.objects.remove(o, do_unlink=True)
    bpy.context.view_layer.update()
    for nm, o in keep.items():
        o.name = nm; o.data.name = nm
        for x in bpy.context.scene.objects: x.select_set(False)
        o.select_set(True); bpy.context.view_layer.objects.active = o
        bpy.ops.wm.stl_export(filepath=f'{outdir}/AquaTap_A2_{nm}.stl', export_selected_objects=True, global_scale=1.0, ascii_format=False)
        me = o.data
        bm = bmesh.new(); bm.from_mesh(me)
        nm_edges = sum(1 for e in bm.edges if not e.is_manifold)
        print('PART', nm, 'tris', sum(len(f.verts) - 2 for f in bm.faces), 'non-manifold edges', nm_edges,
              'bbox', [round(max(v.co[i] for v in bm.verts) - min(v.co[i] for v in bm.verts), 1) for i in range(3)])
        bm.free()
    # visual formats use the un-remeshed pod (clean surface + colour split)
    bpy.data.objects.remove(pod, do_unlink=True)
    pod_vis.name = 'pod_shell'; pod_vis.data.name = 'pod_shell'
    keep['pod_shell'] = pod_vis
    bpy.context.view_layer.update()
    for x in bpy.context.scene.objects: x.select_set(True)
    bpy.ops.wm.obj_export(filepath=f'{outdir}/AquaTap_A2_assembly.obj', export_selected_objects=False, global_scale=1.0, export_materials=True)
    # glTF wants metres
    root = bpy.data.objects.new('AquaTap_A2', None); link(root)
    for o in keep.values(): o.parent = root
    root.scale = (0.001, 0.001, 0.001)
    bpy.ops.export_scene.gltf(filepath=f'{outdir}/AquaTap_A2.glb', export_format='GLB')
    root.scale = (1, 1, 1)
    bpy.ops.wm.save_as_mainfile(filepath=f'{outdir}/AquaTap_A2.blend')
    print('EXPORTED'); sys.exit(0)

bpy.context.view_layer.update()
scn.render.filepath = OUT
bpy.ops.render.render(write_still=True)
print('WROTE', OUT)
