"""Select > Convert Selection > To Shell and To UV Shell, like Maya on a cube whose every edge is a UV cut (six UV
shells): To Shell takes the whole connected mesh from a face, a vertex or an edge; To UV Shell keeps a face in its own
shell, a vertex takes the three faces round it, an edge the two faces beside it."""
from importlib import import_module

import bmesh
import bpy

import kit

convert = import_module(kit.MODULE + ".operators.select_convert")


def _cut_cube():
    if bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    bpy.ops.mesh.primitive_cube_add(size=2)
    ob = bpy.context.object
    bpy.ops.object.mode_set(mode='EDIT')
    bm = bmesh.from_edit_mesh(ob.data)
    uv = bm.loops.layers.uv.verify()
    for f in bm.faces:                     # every face its own UV island
        for i, loop in enumerate(f.loops):
            loop[uv].uv = ((0, 0), (1, 0), (1, 1), (0, 1))[i]
    bmesh.update_edit_mesh(ob.data)
    return ob


def _pick(ob, kind, index):
    bm = bmesh.from_edit_mesh(ob.data)
    for seq in (bm.verts, bm.edges, bm.faces):
        for e in seq:
            e.select = False
    bpy.context.tool_settings.mesh_select_mode = (kind == 'VERT', kind == 'EDGE', kind == 'FACE')
    seq = {'VERT': bm.verts, 'EDGE': bm.edges, 'FACE': bm.faces}[kind]
    seq.ensure_lookup_table()
    seq[index].select = True
    bm.select_history.clear()
    bmesh.update_edit_mesh(ob.data)


def _count(ob, kind):
    bm = bmesh.from_edit_mesh(ob.data)
    seq = {'VERT': bm.verts, 'EDGE': bm.edges, 'FACE': bm.faces}[kind]
    return sum(1 for e in seq if e.select)


def _run(kind):
    return bpy.ops.allset.select_convert(kind=kind)


def test_to_shell_takes_the_whole_mesh_over_uv_cuts():
    ob = _cut_cube()
    for kind, total in (('FACE', 6), ('VERT', 8), ('EDGE', 12)):
        _pick(ob, kind, 0)
        assert _run('SHELL') == {'FINISHED'}
        assert _count(ob, kind) == total, (kind, _count(ob, kind))


def test_to_uv_shell_keeps_to_the_uv_shells():
    ob = _cut_cube()
    _pick(ob, 'FACE', 0)
    assert _run('UV_SHELL') == {'FINISHED'}
    assert _count(ob, 'FACE') == 1, "a face stays in its own UV shell"
    _pick(ob, 'VERT', 0)
    _run('UV_SHELL')
    assert _count(ob, 'VERT') == 7, ("a corner: the three faces round it", _count(ob, 'VERT'))
    _pick(ob, 'EDGE', 0)
    _run('UV_SHELL')
    assert _count(ob, 'EDGE') == 7, ("an edge: the two faces beside it", _count(ob, 'EDGE'))
