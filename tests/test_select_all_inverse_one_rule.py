"""Select > All, Select > Inverse and Select > Deselect All give one result from every way in: the Select menu, the
keys (Ctrl+Shift+A, Ctrl+Shift+I, Alt+D) and the marking menus. Scene: polyCube (pCube1 with polyCube1), polySphere
(pSphere1), a lattice on pCube1 (ffd1 with ffd1Lattice); object mode. Like Maya:

- Select > All: always the visible objects (no startup camera) in creation order, the last created the lead; the
  picked nodes (polyCube1, ffd1) leave the selection.
- Select > Inverse: the visible objects swap selected / not selected; picked nodes stay, ahead of the objects. With
  only nodes picked, the selection empties. With nothing selected: "No dag objects or components selected to
  invert.", nothing changes. In component mode it swaps the components (vtx[0:1] -> vtx[2:7]).
- Select > Deselect All: nothing selected, also with only nodes picked; from component mode back to object mode."""

from importlib import import_module

import bmesh
import bpy

import kit
import test_owner_routes as ro

cmds = import_module(kit.MODULE + ".command_line.cmds_shim")
cb = import_module(kit.MODULE + ".ui.channel_box")
menus = import_module(kit.MODULE + ".marking.menus")
modal = import_module(kit.MODULE + ".marking.modal")

ALL = ["pCube1", "pSphere1", "ffd1Lattice"]   # (the kit keeps ffd1Base as a modifier of pCube1)
INVERT_ERROR = "No dag objects or components selected to invert."


def _win():
    win = bpy.context.window_manager.windows[0]
    return bpy.context.temp_override(window=win, screen=win.screen)


def _scene():
    ro._clean()
    cb.reset_open()
    cube = cmds.polyCube()[0]
    cmds.polySphere()
    cmds.move(3, 0, 0, "pSphere1")
    cmds.select(cube)
    got = cmds.lattice(cube, divisions=(2, 2, 2), objectCentered=True)
    assert got[0] == "ffd1", got
    assert sorted(o.name for o in bpy.context.view_layer.objects if o.visible_get()) == sorted(ALL), \
        [o.name for o in bpy.context.view_layer.objects]
    cmds.select(cl=True)


STARTS = {
    "polyCube1": lambda: cmds.select("polyCube1"),
    "pCube1 + polyCube1": lambda: (cmds.select("pCube1"), cmds.select("polyCube1", add=True)),
    "ffd1": lambda: cmds.select("ffd1"),
    "pCube1": lambda: cmds.select("pCube1"),
    "nothing": lambda: cmds.select(cl=True),
}


def _key(km, key, **mods):
    def run():
        k = ro._kmi(km, key, **mods)
        return ro._op(k.idname, 'EXEC_DEFAULT', **ro._props(k))
    return run


def _menu(path):
    return lambda: bpy.ops.allset.menu_item(item=path)


def _marking(menu_name, where):
    def run():
        menu = getattr(menus, menu_name)
        if where in menu.radial:
            action = menu.radial[where][1]
        else:
            action = next(i[1] for i in menu.items if isinstance(i, tuple) and i[0] == where)
        return modal.run_action(bpy.context, action)
    return run


SELECT_ALL = {
    "menu Select > All": _menu("Select/All"),
    "Ctrl+Shift+A": _key("Object Mode", 'A', ctrl=True, shift=True),
    "object marking menu Select All": _marking("RMB_MESH", "Select All"),
    "empty-space marking menu S": _marking("RMB_EMPTY", "S"),
}
INVERSE = {
    "menu Select > Inverse": _menu("Select/Inverse"),
    "Ctrl+Shift+I": _key("Object Mode", 'I', ctrl=True, shift=True),
    "object marking menu Invert Selection": _marking("RMB_MESH", "Invert Selection"),
}
DESELECT = {
    "menu Select > Deselect All": _menu("Select/Deselect All"),
    "Alt+D": _key("Object Mode", 'D', alt=True),
    "object marking menu Deselect All": _marking("RMB_MESH", "Deselect All"),
}
COMPONENT_INVERSE = {
    "menu Select > Inverse": _menu("Select/Inverse"),
    "Ctrl+Shift+I": _key("Mesh", 'I', ctrl=True, shift=True),
    "object marking menu Invert Selection": _marking("RMB_MESH", "Invert Selection"),
}
COMPONENT_DESELECT = {
    "menu Select > Deselect All": _menu("Select/Deselect All"),
    "Alt+D": _key("Mesh", 'D', alt=True),
    "object marking menu Deselect All": _marking("RMB_MESH", "Deselect All"),
}


def _run(entries, start, want, mode='OBJECT'):
    bad = []
    for name, entry in entries.items():
        _scene()
        start()
        before = cmds.ls(sl=True)
        entry()
        got = cmds.ls(sl=True)
        lead = bpy.context.view_layer.objects.active
        if got != want:
            bad.append((name, before, got))
        elif bpy.context.mode != mode:
            bad.append((name, "mode", bpy.context.mode))
        elif got and got[-1] in bpy.data.objects and (lead is None or lead.name != got[-1]):
            bad.append((name, "lead", lead and lead.name, got))
    return bad


def test_select_all():
    with _win():
        bad = []
        for start_name, start in STARTS.items():
            bad += [(start_name,) + b for b in _run(SELECT_ALL, start, ALL)]
        assert not bad, bad


def test_select_all_in_creation_order():
    """zeta, alpha, mid made in that order: Select > All = zeta, alpha, mid (not by name), mid the lead."""
    with _win():
        bad = []
        for name, entry in SELECT_ALL.items():
            ro._clean()
            for n in ("zeta", "alpha", "mid"):
                cmds.polyCube(name=n)
            cmds.select("zeta")
            entry()
            got = cmds.ls(sl=True)
            if got != ["zeta", "alpha", "mid"] or bpy.context.view_layer.objects.active.name != "mid":
                bad.append((name, got, bpy.context.view_layer.objects.active.name))
        assert not bad, bad


INVERSE_WANT = {
    "pCube1": ["pSphere1", "ffd1Lattice"],
    "pCube1 + polyCube1": ["polyCube1", "pSphere1", "ffd1Lattice"],
    "polyCube1": [],
    "ffd1": [],
}


def test_inverse():
    with _win():
        bad = []
        for start_name, want in INVERSE_WANT.items():
            bad += [(start_name,) + b for b in _run(INVERSE, STARTS[start_name], want)]
        assert not bad, bad


def test_inverse_with_nothing_selected_reports_and_changes_nothing():
    with _win():
        bad = []
        for name, entry in INVERSE.items():
            _scene()
            cmds.select(cl=True)
            try:                        # Maya's error: an operator ERROR report, raised to a script caller
                res = entry()
            except RuntimeError as ex:
                res = str(ex).strip()
            if cmds.ls(sl=True) != [] or res != "Error: " + INVERT_ERROR:
                bad.append((name, res, cmds.ls(sl=True)))
        assert not bad, bad


def _components():
    ob = bpy.data.objects["pCube1"]
    bm = bmesh.from_edit_mesh(ob.data)
    return [v.index for v in bm.verts if v.select]


def _vertices_0_1():
    bpy.context.view_layer.objects.active = bpy.data.objects["pCube1"]
    cmds.select("pCube1")
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_mode(type='VERT')
    ob = bpy.data.objects["pCube1"]
    bm = bmesh.from_edit_mesh(ob.data)
    bm.verts.ensure_lookup_table()
    for v in bm.verts:
        v.select_set(v.index in (0, 1))
    bm.select_flush_mode()
    bmesh.update_edit_mesh(ob.data)
    assert _components() == [0, 1], _components()


def test_inverse_in_component_mode():
    with _win():
        bad = []
        for name, entry in COMPONENT_INVERSE.items():
            _scene()
            _vertices_0_1()
            entry()
            if bpy.context.mode != 'EDIT_MESH' or _components() != [2, 3, 4, 5, 6, 7]:
                bad.append((name, bpy.context.mode, _components()))
        assert not bad, bad


def test_deselect_all():
    with _win():
        bad = []
        for start_name, start in STARTS.items():
            bad += [(start_name,) + b for b in _run(DESELECT, start, [])]
        bad += [("vtx[0:1]",) + b for b in _run(COMPONENT_DESELECT, _vertices_0_1, [])]
        assert not bad, bad
    ro._clean()
