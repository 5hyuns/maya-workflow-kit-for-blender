"""Leaving components and deleting nodes follow one rule from every entry, like Maya: Object Mode in the RMB marking
menus and Select Objects in the Shift+Q marking menu leave components the way F8 and the Status Line's object button
do (every object showing components, also those left in Edit Mode beside an active object that is not); the script
command delete refuses the startup cameras with the Delete command's message and deletes the rest."""

import contextlib
import io
from importlib import import_module

import bmesh
import bpy

import kit

menus = import_module(kit.MODULE + ".marking.menus")
cmds = import_module(kit.MODULE + ".command_line.cmds_shim")
startup_cameras = import_module(kit.MODULE + ".operators.startup_cameras")


def _action(menu, where):
    """The action of a marking menu entry: a radial direction, else a list label."""
    if where in menu.radial:
        return menu.radial[where][1]
    return next(item[1] for item in menu.items if isinstance(item, tuple) and item[0] == where)


ENTRIES = [("RMB_MESH", "NE"), ("RMB_CURVE", "NE"), ("RMB_LATTICE", "NE"), ("SELECT_COMPONENT", "Select Objects")]


def _run(action):
    op, props = action
    group, name = op.split(".")
    return getattr(getattr(bpy.ops, group), name)(**props)


OUTS = {"F8": lambda: bpy.ops.allset.toggle_sel_mode(),
        "object button": lambda: bpy.ops.allset.select_mode(mode='OBJECT')}
for _menu, _where in ENTRIES:
    OUTS[f"{_menu} {_where}"] = (lambda a: lambda: _run(a))(_action(getattr(menus, _menu), _where))


def _cubes(n):
    if bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob, do_unlink=True)
    bpy.context.window_manager.allset_mm_target = ""
    bpy.context.scene.tool_settings.mesh_select_mode = (True, False, False)
    out = []
    for i in range(n):
        bpy.ops.mesh.primitive_cube_add(location=(i * 5, 0, 0))
        out.append(bpy.context.object)
    for ob in out:
        ob.select_set(True)
    return out


def _pick_faces(ob, indices):
    bm = bmesh.from_edit_mesh(ob.data)
    for s in (bm.verts, bm.edges, bm.faces):
        for el in s:
            el.select = False
    bm.faces.ensure_lookup_table()
    for i in indices:
        bm.faces[i].select_set(True)
    bm.select_mode = {'FACE'}
    bm.select_flush_mode()
    bmesh.update_edit_mesh(ob.data)


def _picked_faces(ob):
    bm = bmesh.from_edit_mesh(ob.data)
    return {f.index for f in bm.faces if f.select}


def test_the_marking_items_leave_components_like_f8():
    for name, _ in ENTRIES:
        action = _action(getattr(menus, name), _)
        assert action[0] != "object.mode_set", (name, action)
    for name, out in OUTS.items():
        # every object leaves its components and F8 brings back the face type with its picks
        a, b = _cubes(2)
        assert bpy.ops.allset.component_mode(type='FACE') == {'FINISHED'}
        _pick_faces(b, [4])
        assert out() == {'FINISHED'}, name
        assert a.mode == b.mode == 'OBJECT', (name, a.mode, b.mode)
        bpy.ops.allset.toggle_sel_mode()
        assert a.mode == b.mode == 'EDIT', name
        assert tuple(bpy.context.scene.tool_settings.mesh_select_mode) == (False, False, True), name
        assert _picked_faces(b) == {4}, (name, _picked_faces(b))
        # objects left in Edit Mode beside an active object that is not (#782)
        bpy.ops.object.mode_set(mode='EDIT')
        c = bpy.data.objects.new("C", bpy.data.meshes.new("C"))
        bpy.context.collection.objects.link(c)
        bpy.context.view_layer.objects.active = c
        assert a.mode == b.mode == 'EDIT' and c.mode == 'OBJECT'
        out()
        assert a.mode == b.mode == 'OBJECT', (name, "left in Edit Mode", a.mode, b.mode)
        assert bpy.context.view_layer.objects.active == c, name


def _scene_with_cameras():
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob, do_unlink=True)
    sc = bpy.context.scene
    cams = startup_cameras.ensure(sc, bpy.context.view_layer)
    bpy.ops.mesh.primitive_cube_add()
    cube = bpy.context.object
    cube.name = "pCube1"
    return cams[0], cube


def test_delete_refuses_the_startup_cameras_from_every_entry():
    for entry in ("menu", "script command"):
        persp, cube = _scene_with_cameras()
        assert persp.name == "persp"
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            if entry == "menu":
                for o in bpy.context.scene.objects:
                    o.select_set(o in (persp, cube))
                bpy.context.view_layer.objects.active = cube
                bpy.ops.allset.delete()
            else:
                assert cmds.delete("persp", "pCube1") is None
        assert bpy.data.objects.get("persp") is not None, entry
        assert bpy.data.objects.get("pCube1") is None, (entry, "the rest is deleted")
        if entry == "script command":
            assert "# Error: Non-deletable node 'persp' cannot be deleted. #" in out.getvalue(), out.getvalue()
    _scene_with_cameras()
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        assert cmds.delete("persp") is None
    assert bpy.data.objects.get("persp") is not None
    assert "Non-deletable node 'persp'" in out.getvalue(), out.getvalue()
