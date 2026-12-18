"""#775: a Quad Draw vertex drag with Soft Selection on moves the vertices in the radius by the falloff, and they stay
on the live surface, like Maya; with Soft Selection off only the dragged vertex moves. With symmetry on too, a radius
that reaches over the middle keeps both halves mirrored, each half moving its own way."""
import os
import sys
from importlib import import_module
from types import SimpleNamespace

import bmesh
import bpy
from bpy_extras import view3d_utils
from mathutils import Quaternion, Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sim import MODULE, setup, load_maya_layout, step, run, view3d, win, check

C = {}
R = 2.0
mod = lambda name: import_module(MODULE + '.' + name)


def override():
    a, r = view3d()
    return bpy.context.temp_override(window=win(), area=a, region=r)


@step
def prepare():
    setup()
    load_maya_layout()


@step
def scene():
    with override():
        for ob in list(bpy.data.objects):
            bpy.data.objects.remove(ob, do_unlink=True)
        bpy.ops.mesh.primitive_uv_sphere_add(radius=R, segments=64, ring_count=32)
        ref = bpy.context.object
        mod('operators.live').set_objects(bpy.context.scene, [ref])
        pts = [(x * .35, y * .35) for y in range(-2, 3) for x in range(-2, 3)]
        verts = [(x, y, (R * R - x * x - y * y) ** .5) for x, y in pts]
        faces = [(r * 5 + c, r * 5 + c + 1, r * 5 + c + 6, r * 5 + c + 5) for r in range(4) for c in range(4)]
        me = bpy.data.meshes.new('retopo')
        me.from_pydata(verts, [], faces)
        ob = bpy.data.objects.new('retopo', me)
        bpy.context.scene.collection.objects.link(ob)
        ref.select_set(False)
        ob.select_set(True)
        bpy.context.view_layer.objects.active = ob
        bpy.context.view_layer.update()
        a, r = view3d()
        rv = a.spaces.active.region_3d
        rv.view_rotation = Quaternion((1, 0, 0, 0))
        rv.view_perspective = 'ORTHO'
        rv.view_location = (0, 0, 1.5)
        rv.view_distance = 4
        bpy.ops.allset.quad_draw_start()
        C['ob'] = ob.name


def _drag(soft_on, radius=.8):
    ctx = bpy.context
    a, r = view3d()
    rv = a.spaces.active.region_3d
    q = mod('operators.quad_draw')
    qs = mod('operators.quad_draw_soft')
    ob = bpy.data.objects[C['ob']]
    ts = ctx.scene.tool_settings
    ctx.scene.allset_soft_select = soft_on
    ts.proportional_size = radius
    ts.proportional_edit_falloff = 'SMOOTH'
    ts.use_proportional_connected = False
    ts.use_proportional_projected = False
    mod('operators.preselect').invalidate()
    bm = bmesh.from_edit_mesh(ob.data)
    bm.verts.ensure_lookup_table()
    mw = ob.matrix_world
    before = [mw @ v.co for v in bm.verts]
    start = before[12]
    xy = view3d_utils.location_3d_to_region_2d(r, rv, start)
    refs = q.reference_objects(ctx)
    drag = SimpleNamespace(_ob=ob.name, _refs=refs, _press=xy, _grab=('MESH', [12], [start], start), _depth=start)
    drag._soft = qs.start(ctx, ob, [12], refs)
    q.ALLSET_OT_quad_draw._drag_to(drag, ctx, xy + Vector((40, 0)))
    after = [mw @ v.co for v in bm.verts]
    return drag, before, after, bm


@step
def soft_drag():
    with override():
        drag, before, after, bm = _drag(True)
        check('Soft Selection on: the drag keeps a soft area', drag._soft is not None)
        moved = [i for i in range(len(after)) if (after[i] - before[i]).length > 1e-5]
        dist = [(before[i] - before[12]).length for i in range(len(before))]
        inside = {i for i in range(len(before)) if 0 < dist[i] < .8 - 1e-6}
        check('the dragged vertex moved', 12 in moved)
        check('the vertices in the radius move too', inside <= set(moved))
        check('the vertices outside the radius stay', all(dist[i] < .8 for i in moved))
        near, far = 13, (14 if dist[14] < .8 else None)
        if far is not None:
            check('a nearer vertex moves further', (after[near] - before[near]).length > (after[far] - before[far]).length)
        check('a vertex in the radius moves less than the dragged one',
              (after[13] - before[13]).length < (after[12] - before[12]).length)
        off = max(abs(after[i].length - R) for i in moved)
        check('the moved vertices stay on the live surface (off by %.4f)' % off, off < .01)
        ob = bpy.data.objects[C['ob']]
        drag._soft.restore(bm)
        bm.verts[12].co = ob.matrix_world.inverted_safe() @ before[12]
        back = max((ob.matrix_world @ bm.verts[i].co - before[i]).length for i in range(len(before)))
        check('cancel puts the soft vertices back', back < 1e-6)
        bmesh.update_edit_mesh(ob.data)


@step
def hard_drag():
    with override():
        drag, before, after, bm = _drag(False)
        moved = [i for i in range(len(after)) if (after[i] - before[i]).length > 1e-5]
        check('Soft Selection off: only the dragged vertex moves', drag._soft is None and moved == [12])
        ob = bpy.data.objects[C['ob']]
        bm.verts[12].co = ob.matrix_world.inverted_safe() @ before[12]
        bmesh.update_edit_mesh(ob.data)
        bpy.context.scene.allset_soft_select = False


@step
def symmetric_soft_drag():
    """Symmetry on and a radius that reaches over the middle, each side dragged outward in turn."""
    ctx = bpy.context
    with override():
        a, r = view3d()
        ob = bpy.data.objects[C['ob']]
        q = mod('operators.quad_draw')
        qs = mod('operators.quad_draw_soft')
        state = mod('operators.quad_draw_state')
        sym = ctx.scene.allset_symmetry
        sym.on, sym.about, sym.axis = True, 'WORLD', 'X'
        mod('operators.symmetry').apply(sym, [ob])
        ctx.scene.allset_soft_select = True
        ctx.scene.tool_settings.proportional_size = 1.6
        mw = ob.matrix_world
        for index, px in ((13, 40), (11, -40)):
            mod('operators.preselect').invalidate()
            refs = q.reference_objects(ctx)
            op = SimpleNamespace(_ob=ob.name, _refs=refs, report=lambda *args: print('REPORT', args))
            check('symmetry starts for vertex %d' % index,
                  state._begin_symmetry(op, ctx, ob, coordinate_only=True) and op._sym is not None)
            bm = bmesh.from_edit_mesh(ob.data)
            bm.verts.ensure_lookup_table()
            before = [mw @ v.co for v in bm.verts]
            start = before[index]
            op._press = view3d_utils.location_3d_to_region_2d(r, a.spaces.active.region_3d, start)
            op._grab, op._depth = ('MESH', [index], [start], start), start
            op._soft = qs.start(ctx, ob, [index], refs, op._sym)
            q.ALLSET_OT_quad_draw._drag_to(op, ctx, op._press + Vector((px, 0)))
            after = [mw @ v.co for v in bm.verts]
            side = 1 if px > 0 else -1
            check('vertex %d goes outward' % index, (after[index].x - before[index].x) * side > .01)
            wrong = [i for i in range(25) if i % 5 != 2
                     and (after[i].x - before[i].x) * (1 if before[i].x > 0 else -1) < -1e-4]
            check('no vertex goes toward the middle (%s)' % wrong, not wrong)
            off = max((Vector((-after[i].x, after[i].y, after[i].z)) - after[i + 4 - 2 * (i % 5)]).length
                      for i in range(25))
            check('both halves stay mirrored (off by %.5f)' % off, off < 1e-3)
            state._close_symmetry(op)
            for v, co in zip(bm.verts, before):
                v.co = mw.inverted_safe() @ co
            bmesh.update_edit_mesh(ob.data)
        sym.on = False
        ctx.scene.allset_soft_select = False


run()
