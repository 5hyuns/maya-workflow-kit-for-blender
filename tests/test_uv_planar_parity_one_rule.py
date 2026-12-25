"""UV > Planar on a moved, turned and unevenly scaled object, like Maya's Planar Mapping (Keep image width/height
ratio off): the projection fits the selection's box in the scene and U and V each span 0-1, from every entry (the
menu item, the option window, Planar Map X / Y / Z in the Shift+right-click Mapping menu, the UV Editor's Create >
Planar). Normal-Based and Best Plane keep the faces' width / height ratio (the shorter side centred)."""

import math
from importlib import import_module

import bmesh
import bpy
from mathutils import Euler, Matrix, Vector

import kit

menus = import_module(kit.MODULE + ".marking.menus")
modal = import_module(kit.MODULE + ".marking.modal")
option_windows = import_module(kit.MODULE + ".operators.option_windows")

# U / V scene axes of Planar X / Y / Z (operators.menu_extras.AXIS_NORMALS)
AXES = {'X': (1, 2), 'Y': (0, 2), 'Z': (0, 1)}


def _box(turned=True):
    """A 2 x 1 x 0.5 box, moved, turned and scaled unevenly, in object mode and selected."""
    if bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    me = bpy.data.meshes.new("box")
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    for v in bm.verts:
        v.co = Vector((v.co.x * 2.0, v.co.y * 0.5, v.co.z))
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new("box", me)
    bpy.context.scene.collection.objects.link(ob)
    if turned:
        ob.matrix_world = (Matrix.Translation((1.0, -3.0, 2.0)) @ Euler((math.radians(30), math.radians(10),
                           math.radians(45))).to_matrix().to_4x4() @ Matrix.Diagonal((2.0, 1.0, 0.5, 1.0)))
    bpy.context.view_layer.update()
    bpy.context.view_layer.objects.active = ob
    ob.select_set(True)
    return ob


def _uv_by_vertex(ob):
    me = ob.data
    layer = me.uv_layers.active.data
    out = {}
    for lp in me.loops:
        out.setdefault(lp.vertex_index, set()).add(tuple(round(c, 5) for c in layer[lp.index].uv))
    return out


def _expect_fill(ob, axis):
    """{vertex: (u, v)}: the vertex's scene position along the projection's U / V axis, each fitted to 0-1."""
    a, b = AXES[axis]
    pts = {v.index: ob.matrix_world @ v.co for v in ob.data.vertices}
    lo_a, hi_a = min(p[a] for p in pts.values()), max(p[a] for p in pts.values())
    lo_b, hi_b = min(p[b] for p in pts.values()), max(p[b] for p in pts.values())
    return {i: ((p[a] - lo_a) / (hi_a - lo_a), (p[b] - lo_b) / (hi_b - lo_b)) for i, p in pts.items()}


def _check_fill(ob, axis, entry):
    want = _expect_fill(ob, axis)
    got = _uv_by_vertex(ob)
    for i, uvs in got.items():
        assert len(uvs) == 1, (entry, i, uvs)
        u, v = next(iter(uvs))
        eu, ev = want[i]
        assert abs(u - eu) < 1e-4 and abs(v - ev) < 1e-4, (entry, axis, i, (u, v), (eu, ev))


def _mapping(label):
    sub = menus._mapping()[1]
    return next(a for lab, a in (i for i in sub.items if isinstance(i, tuple)) if lab == label)


def test_planar_entries_fill_0_1_in_u_and_v():
    entries = (
        ("UV > Planar", 'X', lambda: bpy.ops.allset.menu_item(item="UV/Planar")),
        ("Planar Map X", 'X', lambda: modal.run_action(bpy.context, _mapping("Planar Map X"))),
        ("Planar Map Y", 'Y', lambda: modal.run_action(bpy.context, _mapping("Planar Map Y"))),
        ("Planar Map Z", 'Z', lambda: modal.run_action(bpy.context, _mapping("Planar Map Z"))),
        ("Planar Map", 'X', lambda: modal.run_action(bpy.context, _mapping("Planar Map"))),
        ("UV Editor Create > Planar", 'X', lambda: bpy.ops.allset.menu_item(item="UV Editor/Create/Planar")),
    )
    for name, axis, run in entries:
        ob = _box()
        option_windows.store("uv_planar", None)
        res = run()
        assert res & {'FINISHED'}, (name, res)
        _check_fill(ob, axis, name)
    for label, axis in (("X axis", 'X'), ("Y axis", 'Y'), ("Z axis", 'Z')):
        ob = _box()
        option_windows.run(option_windows._BY_KEY["uv_planar"], bpy.context,
                           {"fit": "Bounding box", "project_from": label})
        _check_fill(ob, axis, "option window " + label)


def test_planar_node_width_and_height_are_the_box_sides():
    ob = _box(turned=False)        # 2 (X) x 0.5 (Y) x 1 (Z): Planar X sees Y (0.5) x Z (1)
    assert bpy.ops.allset.menu_item(item="UV/Planar") == {'FINISHED'}
    rec = import_module(kit.MODULE + ".ui.in_view").cb_record(bpy.context, ob)
    assert rec is not None and rec.name.startswith("polyPlanarProj"), rec
    assert abs(rec.params["projection_width"] - 0.5) < 1e-5, rec.params
    assert abs(rec.params["projection_height"] - 1.0) < 1e-5, rec.params


def test_normal_based_and_best_plane_keep_the_ratio():
    for path in ("UV/Normal-Based", "UV/Best Plane", "UV Editor/Create/Normal-based"):
        ob = _box(turned=False)
        bpy.ops.object.mode_set(mode='EDIT')
        bm = bmesh.from_edit_mesh(ob.data)
        for f in bm.faces:
            f.select_set(f.normal.z > 0.9)      # the 2 x 0.5 top face
        bmesh.update_edit_mesh(ob.data)
        assert bpy.ops.allset.menu_item(item=path) == {'FINISHED'}, path
        bpy.ops.object.mode_set(mode='OBJECT')
        me = ob.data
        layer = me.uv_layers.active.data
        top = next(p for p in me.polygons if p.normal.z > 0.9)
        us = [layer[i].uv.x for i in top.loop_indices]
        vs = [layer[i].uv.y for i in top.loop_indices]
        spans = sorted((round(max(us) - min(us), 4), round(max(vs) - min(vs), 4)))
        assert spans == [0.25, 1.0], (path, spans)
