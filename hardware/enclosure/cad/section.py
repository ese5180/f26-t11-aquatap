"""Half-section preview meshes: cut every part STEP at y=0 and keep the y<0 half."""
import os, sys
import cadquery as cq

src, dst = sys.argv[1], sys.argv[2]
os.makedirs(dst, exist_ok=True)
cut = cq.Solid.makeBox(300, 100, 300, cq.Vector(-100, 0, -150))
for f in sorted(os.listdir(src)):
    if not f.endswith('.step'):
        continue
    s = cq.importers.importStep(os.path.join(src, f)).val()
    h = s.cut(cut)
    if h.Volume() > 1e-6:
        cq.exporters.export(cq.Workplane().add(h), os.path.join(dst, f[:-5] + '.stl'), tolerance=0.02, angularTolerance=0.15)
print('ok')
