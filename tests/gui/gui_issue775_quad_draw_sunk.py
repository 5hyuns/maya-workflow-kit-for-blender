"""#775: Quad Draw vertices a little below the live surface are picked like their edges: a drag takes the vertex (not the
edge beside it), it welds onto another sunk vertex and Shift+click fills between them, like Maya. A vertex far behind
the surface stays out of reach."""
import os
import sys
from importlib import import_module

import bmesh
import bpy
from bpy_extras import view3d_utils
from mathutils import Quaternion, Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sim import MODULE, setup, load_maya_layout, step, run, view3d, win, check, ev

mod = lambda name: import_module(MODULE + '.' + name)


def override():
    a, r = view3d()
    return bpy.context.temp_override(window=win(), area=a, region=r)


@step
def prepare():
    setup()
    load_maya_layout()


def scene(depth, dots=False):
    """Two quads (or their eight corners as dots) ``depth`` below a live plane, a one unit hole between them."""
    def build():
        with override():
            if bpy.context.mode != 'OBJECT':
                bpy.ops.object.mode_set(mode='OBJECT')
            for ob in list(bpy.data.objects):
                bpy.data.objects.remove(ob, do_unlink=True)
            bpy.ops.mesh.primitive_plane_add(size=12)
            ref = bpy.context.object
            mod('operators.live').set_objects(bpy.context.scene, [ref])
            me = bpy.data.meshes.new('retopo')
            co = [(x, y, -depth) for x in (-1.5, -.5, .5, 1.5) for y in (-.5, .5)]
            me.from_pydata(co, [], [] if dots else [(0, 2, 3, 1), (4, 6, 7, 5)])
            ob = bpy.data.objects.new('retopo', me)
            bpy.context.scene.collection.objects.link(ob)
            ref.select_set(False)
            ob.select_set(True)
            bpy.context.view_layer.objects.active = ob
            rv = view3d()[0].spaces.active.region_3d
            rv.view_rotation = Quaternion((1, 0, 0, 0))
            rv.view_perspective = 'ORTHO'
            rv.view_location = (0, 0, 0)
            rv.view_distance = 8
            bpy.context.view_layer.update()
            bpy.ops.allset.quad_draw_start()
    return build


def mesh():
    bm = bmesh.from_edit_mesh(bpy.context.edit_object.data)
    return [v.co.copy() for v in bm.verts], len(bm.faces)


def at(x, y):
    a, r = view3d()
    p = view3d_utils.location_3d_to_region_2d(r, a.spaces.active.region_3d, Vector((x, y, 0)))
    return dict(x=round(p.x) + r.x, y=round(p.y) + r.y)


def picked(x, y):
    a, r = view3d()
    p = view3d_utils.location_3d_to_region_2d(r, a.spaces.active.region_3d, Vector((x, y, 0)))
    with override():
        hit = mod('operators.quad_draw').component_at(bpy.context, r, a.spaces.active.region_3d, p,
                                                      bpy.context.edit_object)
    return hit and hit[0]


def drag(start, end):
    step(lambda: ev('MOUSEMOVE', 'NOTHING', **at(*start)))
    step(lambda: ev('LEFTMOUSE', 'PRESS', **at(*start)))
    for t in (.3, .6, .9, 1):
        step(lambda t=t: ev('MOUSEMOVE', 'NOTHING', **at(*(Vector(start).lerp(Vector(end), t)))))
    step(lambda: ev('LEFTMOUSE', 'RELEASE', **at(*end)))
    step(lambda: None)


def grab(depth):
    step(scene(depth))
    step(lambda: None)
    step(lambda: check(f"{depth} below: the vertex is under the mouse ({picked(.5, .5)})", picked(.5, .5) == 'VERT'))
    drag((.5, .5), (.5, 1.0))

    def result():
        co, _n = mesh()
        flat = [i for i, p in enumerate(co) if abs(p.z + depth) > 1e-4 or abs(abs(p.y) - .5) > 1e-3]
        check(f"{depth} below: only that vertex moved ({flat}), onto the surface",
              flat == [5] and abs(co[5].y - 1.0) < .05 and abs(co[5].z) < 1e-3)
    step(result)


for d in (.001, .1, .4):
    grab(d)


def weld(depth):
    step(scene(depth))
    step(lambda: None)
    drag((-.5, .5), (.5, .5))
    step(lambda: check(f"{depth} below: welded ({len(mesh()[0])} vertices)", len(mesh()[0]) == 7))


weld(.001)
weld(.1)


def fill(depth, dots=False):
    step(scene(depth, dots))
    step(lambda: None)
    step(lambda: ev('MOUSEMOVE', 'NOTHING', shift=True, **at(0, 0)))
    step(lambda: ev('LEFTMOUSE', 'PRESS', shift=True, **at(0, 0)))
    step(lambda: ev('LEFTMOUSE', 'RELEASE', shift=True, **at(0, 0)))
    step(lambda: None)
    step(lambda: check(f"{depth} below{', dots' if dots else ''}: filled ({mesh()[1]} faces)",
                       mesh()[1] == (1 if dots else 3)))


fill(.1)
fill(.4)
fill(.01, dots=True)
step(scene(3.0))
step(lambda: None)
step(lambda: check(f"far behind the surface: nothing is picked ({picked(.5, .5)})", picked(.5, .5) is None))

run()
