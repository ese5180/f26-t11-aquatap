"""Render STL previews of the CAD parts. python preview.py <stl_dir> <out.png> <view: assembled|exploded|section>"""
import bpy, sys, os, math, json
from mathutils import Vector

stl_dir, out, view = sys.argv[1], sys.argv[2], sys.argv[3]
COL = {
    'pod_top_shell': '#F2F4F3', 'led_light_pipe': '#BFF6FF', 'pod_base_plate': '#0E8C93', 'gasket': '#151515',
    'bezel': '#3A4045', 'acoustic_window': '#1B1F22', 'xdcr_oring': '#151515', 'transducer_200khz': '#4A5258',
    'pcb': '#123F2A', 'lipo': '#B9BEC4', 'lra': '#C9CDD1', 'pogo_pin_1': '#E0B860', 'pogo_pin_2': '#E0B860',
    'strap_base': '#0E8C93', 'nrf52840_module': '#C9CDD1',
}
bpy.ops.wm.read_factory_settings(use_empty=True)
s = bpy.context.scene
s.render.engine = 'CYCLES'; s.cycles.samples = int(os.environ.get('SAMPLES', 40)); s.cycles.use_denoising = True
s.render.resolution_x, s.render.resolution_y = 1280, 960
try:
    s.view_settings.view_transform = 'Khronos PBR Neutral'
except Exception:
    pass
w = bpy.data.worlds.new('w'); s.world = w; w.use_nodes = True
w.node_tree.nodes['Background'].inputs[0].default_value = (0.9, 0.92, 0.93, 1)
w.node_tree.nodes['Background'].inputs[1].default_value = 0.6


def srgb(h):
    h = h.lstrip('#'); c = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    return tuple(((x + 0.055) / 1.055) ** 2.4 if x > 0.04045 else x / 12.92 for x in c)


objs = []
for f in sorted(os.listdir(stl_dir)):
    if not f.endswith('.stl'):
        continue
    name = f[:-4]
    bpy.ops.wm.stl_import(filepath=os.path.join(stl_dir, f))
    o = bpy.context.selected_objects[0]
    o.name = name
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    p = m.node_tree.nodes['Principled BSDF']
    p.inputs['Base Color'].default_value = (*srgb(COL.get(name, '#141414')), 1)
    p.inputs['Roughness'].default_value = 0.4
    if name in ('lipo', 'lra', 'nrf52840_module', 'pogo_pin_1', 'pogo_pin_2'):
        p.inputs['Metallic'].default_value = 0.9; p.inputs['Roughness'].default_value = 0.25
    o.data.materials.append(m)
    try:
        bpy.ops.object.shade_auto_smooth(angle=math.radians(35))
    except Exception:
        o.data.shade_smooth()
    if view == 'section':
        b = o.modifiers.new('b', 'BOOLEAN')
        objs.append(o)
    objs.append(o) if view != 'section' else None

if view == 'section':
    # cut everything with a half-space at y > 0 to show the internal stack
    bpy.ops.mesh.primitive_cube_add(size=1, location=(25, 100, 0)); cutter = bpy.context.active_object
    cutter.scale = (300, 200, 300); cutter.hide_render = True
    for o in objs:
        b = o.modifiers['b']; b.operation = 'DIFFERENCE'; b.object = cutter
        try:
            b.solver = 'EXACT'
        except Exception:
            pass

pts = []
for o in bpy.context.scene.objects:
    if o.type == 'MESH' and not o.hide_render:
        pts += [o.matrix_world @ Vector(c) for c in o.bound_box]
lo = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
hi = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
ctr = (lo + hi) / 2
rad = max((p - ctr).length for p in pts)
d = Vector({'assembled': (-0.55, -0.75, 0.42), 'exploded': (-0.5, -0.75, 0.45), 'section': (-0.08, 1.0, 0.2)}[view]).normalized()
lens = 70
dist = rad / math.tan(math.atan(13.5 / lens)) / 1.12
cam = bpy.data.cameras.new('c'); cam.lens = lens; cam.clip_end = 5000
co = bpy.data.objects.new('c', cam); s.collection.objects.link(co)
co.location = ctr + d * dist
co.rotation_euler = (ctr - co.location).to_track_quat('-Z', 'Y').to_euler(); s.camera = co
for nm, off, en, sz in (('k', (-1, -1.3, 1.6), 1.0, 1.4), ('f', (1.6, -0.6, 0.6), 0.35, 1.8), ('r', (0.4, 1.6, 1.2), 0.7, 1.0)):
    l = bpy.data.lights.new(nm, 'AREA'); l.size = rad * sz; l.energy = en * 60 * rad ** 2
    lo_ = bpy.data.objects.new(nm, l); s.collection.objects.link(lo_)
    lo_.location = ctr + Vector(off) * rad * 2.2
    lo_.rotation_euler = (ctr - lo_.location).to_track_quat('-Z', 'Y').to_euler()
s.render.filepath = out
bpy.ops.render.render(write_still=True)
