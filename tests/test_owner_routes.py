"""Every way into a Maya action reaches the one function that decides its result (its owner): the menu item, the
key, the marking menu, the Channel Box menu, the Attribute Editor control and the script command look-alike. Each
row below names an action, its owner (``module.function`` under the add-on) and its entries; the test wraps the
owner with a counter (the module attribute and every ``from x import y`` copy other modules hold), builds a small
scene, runs each entry and checks the counter moved. So a later change cannot make one entry quietly decide the
result on its own. A deliberate difference, or one not routed yet, goes in ALLOW with its reason; an allowed entry
that starts reaching the owner fails too, so the list stays true."""

import contextlib
import json
import sys
from importlib import import_module

import bmesh
import bpy

import kit


def _mod(name):
    return import_module(kit.MODULE + "." + name)


cmds = _mod("command_line.cmds_shim")
cb = _mod("ui.channel_box")
dag = _mod("operators.dag")
menus = _mod("marking.menus")
modal = _mod("marking.modal")

# (action, entry) -> reason. "KNOWN GAP: ..." = the entry decides the result itself today; route it, then drop the line.
ALLOW = {}


# --- the counter ---------------------------------------------------------------------------------------------------

def _resolve(owner):
    """(holder, attribute name, function) of ``owner`` = "module.function" or "module.Class.method"."""
    parts = owner.split(".")
    for cut in range(len(parts) - 1, 0, -1):
        try:
            holder = _mod(".".join(parts[:cut]))
        except ImportError:
            continue
        for name in parts[cut:-1]:
            holder = getattr(holder, name)
        return holder, parts[-1], getattr(holder, parts[-1])
    raise AssertionError(f"no owner {owner}")


@contextlib.contextmanager
def counting(owner, stub=None):
    """Counts the calls of ``owner`` while the block runs. ``stub``: a function run instead of the owner (an owner
    that would load another file)."""
    holder, name, real = _resolve(owner)
    calls = []

    def counted(*args, **kwargs):
        calls.append(1)
        return (stub or real)(*args, **kwargs)

    if isinstance(holder, type):
        def counted(self, context):             # noqa: F811 - Blender passes an operator method as many arguments
            calls.append(1)                     # as its signature names
            return (stub or real)(self, context)

    patched = [(holder, name)]
    setattr(holder, name, counted)
    if not isinstance(holder, type):
        for m in list(sys.modules.values()):
            if m is holder or not getattr(m, "__name__", "").startswith(kit.MODULE):
                continue
            for k, v in list(vars(m).items()):
                if v is real:
                    setattr(m, k, counted)
                    patched.append((m, k))
    try:
        yield calls
    finally:
        for h, k in patched:
            setattr(h, k, real)


class Static:
    """An entry checked by its source (it calls the owner by name): one that needs an editor a headless Blender has
    no region for."""

    def __init__(self, func):
        self.func = func


def check(action, owner, setup, entries, stub=None):
    """Runs each entry (name -> function of what ``setup`` returned) on a fresh ``setup()`` and checks it reached
    ``owner``. Returns the list of problems."""
    bad = []
    for name, entry in entries.items():
        if isinstance(entry, Static):
            reached = _static_calls(entry.func, owner.rsplit(".", 1)[1])
            if reached == bool(ALLOW.get((action, name))):
                bad.append((action, name, f"static: calls {owner} = {reached}, allowed = {(action, name) in ALLOW}"))
            continue
        state = setup()
        with counting(owner, stub) as calls:
            try:
                entry(state)
            except Exception as e:                  # noqa: BLE001 - an entry that fails is reported with the row
                bad.append((action, name, f"raised {type(e).__name__}: {e}"))
                continue
        reached = bool(calls)
        allowed = ALLOW.get((action, name))
        if allowed and reached:
            bad.append((action, name, f"reaches {owner} now: drop it from ALLOW"))
        elif not allowed and not reached:
            bad.append((action, name, f"does not reach {owner}"))
    return bad


def run_rows(rows):
    bad = []
    for row in rows:
        bad += check(*row)
    for b in bad:
        print("ROUTE", b)
    assert not bad, bad
    print("rows:", len(rows), "entries:", sum(len(r[3]) for r in rows))


# --- entries -------------------------------------------------------------------------------------------------------

def _menu(path, view3d=False):
    """A Maya menu item. ``view3d``: clicked with the pointer over a 3D View."""
    def run(_state):
        with _view3d() if view3d else contextlib.nullcontext():
            res = bpy.ops.allset.menu_item(item=path)
        assert res == {'FINISHED'}, (path, res)
    return run


def _view3d():
    win = bpy.context.window_manager.windows[0]
    area = next(a for a in win.screen.areas if a.type == 'VIEW_3D')
    region = next(r for r in area.regions if r.type == 'WINDOW')
    return bpy.context.temp_override(window=win, area=area, region=region)


def _op(idname, *args, **props):
    group, name = idname.split(".")
    return getattr(getattr(bpy.ops, group), name)(*args, **props)


def _kmi(km_name, key, ctrl=False, shift=False, alt=False):
    """The add-on key item that wins for ``key`` in keymap ``km_name`` (the effective order). A global hotkey's item for
    the parts of the window that are no editor (allset.global_key) passes in the editor itself."""
    km = kit.maya_kc().keymaps[km_name]
    for k in km.keymap_items:
        if (k.active and k.type == key and k.value in ('PRESS', 'CLICK') and bool(k.ctrl) == ctrl
                and bool(k.shift) == shift and bool(k.alt) == alt and not k.oskey
                and k.idname != "allset.global_key"):
            return k
    raise AssertionError(f"no {km_name} key {key} ctrl={ctrl} shift={shift} alt={alt}")


def _props(kmi):
    out = {}
    for p in kmi.properties.bl_rna.properties:
        if p.identifier != "rna_type" and kmi.properties.is_property_set(p.identifier):
            v = getattr(kmi.properties, p.identifier)
            out[p.identifier] = v[:] if hasattr(v, "__len__") and not isinstance(v, str) else v
    return out


def _key(km_name, key, how='EXEC_DEFAULT', **mods):
    """A key: its add-on key item's operator with the item's properties."""
    def run(_state):
        k = _kmi(km_name, key, **mods)
        res = _op(k.idname, how, **_props(k))
        assert res & {'FINISHED', 'RUNNING_MODAL'}, (k.idname, res)
    return run


def _marking(menu_name, where):
    """A marking menu entry (a radial direction or a list label), run the way the marking menu runs it."""
    def run(_state):
        menu = getattr(menus, menu_name)
        if where in menu.radial:
            action = menu.radial[where][1]
        else:
            action = next(i[1] for i in menu.items if isinstance(i, tuple) and i[0] == where)
        res = modal.run_action(bpy.context, action)
        assert res & {'FINISHED', 'RUNNING_MODAL'}, (menu_name, where, res)
    return run


def _shelf(label):
    """A factory shelf button, clicked."""
    def run(_state):
        store = _mod("ui.shelf_store")
        shelf, index = next((tab[0], i) for tab in _mod("ui.shelf_data").SHELVES
                            for i, lab, _a, _icon in store.all_buttons(tab[0]) if lab == label)
        res = bpy.ops.allset.shelf_button(shelf=shelf, index=index)
        assert res == {'FINISHED'}, (label, res)
    return run


def _ok(res):
    assert res & {'FINISHED', 'RUNNING_MODAL'}, res


# --- scenes --------------------------------------------------------------------------------------------------------

def _clean():
    if bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    bpy.context.scene.allset_auto_key = False
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    for a in list(bpy.data.actions):
        bpy.data.actions.remove(a)
    bpy.context.scene.frame_set(1)
    cb.set_selected_channels([])


def _pick(*obs):
    dag.set_picked(bpy.context, list(obs))
    bpy.context.view_layer.objects.active = obs[-1] if obs else None
    bpy.context.view_layer.update()


def _cube(name="pCube1", x=0.0):
    bpy.ops.mesh.primitive_cube_add(location=(x, 0, 0))
    ob = bpy.context.active_object
    ob.name = name
    return ob


def _picked_cube():
    _clean()
    ob = _cube()
    _pick(ob)
    cb.set_selected_channels(["tx"])
    return ob


def _three_keys():
    """pCube1 picked, Translate X keyed 0 / 10 / 0 at frames 1 / 10 / 20; the current time 10."""
    ob = _picked_cube()
    for f, v in ((1, 0.0), (10, 10.0), (20, 0.0)):
        cmds.setKeyframe("pCube1", at="tx", t=f, v=v)
    bpy.context.scene.frame_set(10)
    return ob


# --- animation -----------------------------------------------------------------------------------------------------

def _rows_keys():
    key_scope = _mod("operators.key_scope")
    edits = _mod("operators.graph_key_edits")

    def graph_delete(ob):
        import test_keys_one_rule as kr
        for kp in kr._fc(ob).keyframe_points:
            kp.select_control_point = abs(kp.co.x - 10) < 1e-3
        with kr.Editor():
            edits.delete_selected(bpy.context)

    rows = [
        ("Set Key", "ui.cb_values.keyframe", _three_keys, {
            "Key > Set Key": _menu("Key/Set Key"),
            "S": _key("Object Mode", 'S'),
            "Key > Set Key on Translate": _menu("Key/Set Key on Translate"),
            "Shift+W": _key("Screen", 'W', shift=True),
            "Key > Set Breakdown Key": _menu("Key/Set Breakdown Key"),
            "Key > Set Key on Animated": _menu("Key/Set Key on Animated", view3d=True),
            "shelf Set Key on Animated": _shelf("Set Key on Animated"),
            "script setKeyframe -animated": lambda _s: cmds.setKeyframe(animated=True),
            "Channel Box Key Selected": lambda _s: _ok(bpy.ops.allset.cb_key_selected()),
            "Channel Box Key All Keyable": lambda _s: _ok(bpy.ops.allset.cb_key_all()),
            "Channel Box Breakdown Selected": lambda _s: _ok(bpy.ops.allset.cb_breakdown_selected()),
            "script setKeyframe": lambda _s: cmds.setKeyframe(),
            "script setKeyframe -attribute": lambda _s: cmds.setKeyframe("pCube1", at="tx"),
        }),
        ("Delete keys", "operators.key_scope.after_removal", _three_keys, {
            "Time Slider Delete": lambda _s: _ok(bpy.ops.allset.time_keys(action='DELETE')),
            "Delete Keys Options Apply": lambda _s: key_scope.delete_scope(
                bpy.context, key_scope.KeyScope(time_range="Start/End", start=10, end=10)),
            "Key > Delete Keys (plain click)": _menu("Key/Delete Keys", view3d=True),
            "Edit > Keys > Delete Keys (plain click)": _menu("Edit/Keys/Delete Keys", view3d=True),
            "script cutKey": lambda _s: cmds.cutKey("pCube1", t=(10, 10), at="tx"),
            "Graph Editor Edit > Delete": graph_delete,
        }),
        ("Insert key", "operators.key_insert.insert_keys", _three_keys, {
            "Key > Insert Key": _menu("Key/Insert Key"),
            "Key > Hold Current Keys": _menu("Key/Hold Current Keys"),
        }),
    ]
    return rows


def test_animation_rows():
    run_rows(_rows_keys())


def _rows_key_moves():
    import test_keys_one_rule as kr
    import test_key_rules_one_rule as rules
    insert = _mod("operators.key_insert")

    def graph_nudge(ob):
        kr._pick(ob, (10,))
        with kr.Editor():
            insert.nudge(bpy.context, 1)

    def slider_nudge(_ob):
        bpy.context.scene.frame_set(10)
        _ok(bpy.ops.allset.nudge_keys(delta=1))

    def nudge_key(ob):
        bpy.context.scene.frame_set(10)
        _key("Screen", 'ZERO', shift=True)(ob)

    def keyframe_tc(ob):
        cmds.keyframe(ob.name + ".tx", e=True, t=(10, 10), r=True, tc=3)

    moves = {
        "Graph Editor nudge": graph_nudge,
        "Time Slider Nudge Keys": slider_nudge,
        "Shift+0 (Nudge Keys)": nudge_key,
        "script keyframe -timeChange": keyframe_tc,
    }
    lands = {           # Nudge Keys keeps both keys (move_keys 'BESIDE', the "Move keys in time" row)
        "Graph Editor drag": rules._graph_drag,
        "Time Slider drag": rules._slider_drag,
    }
    return [
        ("Move keys in time", "operators.key_insert.move_keys", rules._fresh, moves),
        ("A moved key replaces the key it lands on", "operators.time_range.clashes", rules._fresh, lands),
    ]


def _rows_auto_key():
    import test_auto_key_one_rule as ak
    entries = {f.__name__.strip("_"): (lambda f: lambda ob: f(ob, "tx", 4.0))(f) for f in ak.TRANSLATE_ENTRIES}
    entries["rotate"] = lambda ob: ak._rotate(ob, "ry", 30.0)
    return [("Auto Key", "operators.auto_key.key_changed", ak._cube, entries)]


def test_key_move_and_auto_key_rows():
    run_rows(_rows_key_moves() + _rows_auto_key())


def _rows_insert_clipboard_tangents():
    import test_keys_one_rule as kr
    graph_keys = _mod("operators.graph_keys")
    key_scope = _mod("operators.key_scope")

    def at5():
        ob = _three_keys()
        for fc in kit.fcurves(ob):
            fc.select = True
        bpy.context.scene.frame_set(5)
        return ob

    def in_editor(ui_type, run):
        def entry(state):
            with kr.Editor(ui_type):
                run(state)
        return entry

    def tool_insert(_ob):
        graph_keys.insert_on(graph_keys.insert_curves(list(bpy.context.visible_fcurves)), 5)

    def key_10_picked():
        ob = _three_keys()
        kr._pick(ob, (10,))
        return ob

    def copied_outside():
        ob = _three_keys()
        key_scope.copy_scope(bpy.context, key_scope.KeyScope())
        bpy.context.scene.frame_set(40)
        return ob

    def editor_tangent(ui_type):
        return in_editor(ui_type, lambda _s: _ok(bpy.ops.allset.set_tangent(kind="FLAT")))

    return [
        ("Insert Key keeps the curve shape", "operators.key_insert.insert_keep_shape", at5, {
            "Key > Insert Key": _menu("Key/Insert Key"),
            "Dope Sheet Edit > Transformation Tools > Insert Keys": in_editor('DOPESHEET', _menu(
                "Dope Sheet/Edit/Transformation Tools/Insert Keys")),
            "Graph Editor right-click Insert Key": in_editor('FCURVES', lambda _s: _ok(
                bpy.ops.allset.graph_insert_key_at(frame=5))),
            "Graph Editor Insert Key Tool (its insert)": in_editor('FCURVES', tool_insert),
        }),
        ("Animation clipboard: copy", "operators.key_scope._fill_clipboard", key_10_picked, {
            "Key > Copy Keys": _menu("Key/Copy Keys"),
            "Time Slider Copy": lambda _s: _ok(bpy.ops.allset.time_keys(action='COPY')),
            "Graph Editor Copy": in_editor('FCURVES', lambda _s: _ok(bpy.ops.allset.key_edit(action="COPY"))),
            "Dope Sheet Copy": in_editor('DOPESHEET', lambda _s: _ok(bpy.ops.allset.key_edit(action="COPY"))),
            "Channel Box Copy Selected": lambda _s: _ok(bpy.ops.allset.cb_clipboard(action="COPY")),
            "Channel Box Cut Selected": lambda _s: _ok(bpy.ops.allset.cb_clipboard(action="CUT")),
            "script cutKey": lambda _s: cmds.cutKey("pCube1", t=(10, 10), at="tx"),
        }),
        ("Animation clipboard: paste", "operators.key_scope.clipboard_nodes", copied_outside, {
            "Key > Paste Keys": _menu("Key/Paste Keys"),
            "Time Slider Paste": lambda _s: _ok(bpy.ops.allset.time_keys(action='PASTE')),
            "Graph Editor Paste": in_editor('FCURVES', lambda _s: _ok(bpy.ops.allset.key_edit(action="PASTE"))),
            "Channel Box Paste Selected": lambda _s: _ok(bpy.ops.allset.cb_clipboard(action="PASTE")),
        }),
        ("Cut keys of channels (Channel Box locks kept)", "operators.key_scope.cut_channels", _three_keys, {
            "Channel Box Delete Selected": lambda _s: _ok(bpy.ops.allset.cb_delete_keys()),
            "Channel Box Cut Selected": lambda _s: _ok(bpy.ops.allset.cb_clipboard(action="CUT")),
            "script cutKey": lambda _s: cmds.cutKey("pCube1", at="tx"),
            "script cutKey -clear": lambda _s: cmds.cutKey("pCube1", at="tx", clear=True),
        }),
        ("Tangents", "operators.time_keys.apply_tangent", key_10_picked, {
            "Graph Editor Tangents > Flat": editor_tangent('FCURVES'),
            "Dope Sheet Tangents > Flat": editor_tangent('DOPESHEET'),
            "Time Slider Tangents > Flat": lambda _s: _ok(bpy.ops.allset.time_keys(action='TANGENT', tangent='FLAT')),
            "Shift+S Tangents > Flat outside the key editors": lambda _s: _ok(bpy.ops.allset.set_tangent(kind="FLAT")),
        }),
    ]


def test_insert_clipboard_and_tangent_rows():
    run_rows(_rows_insert_clipboard_tangents())


# --- Channel Box, Attribute Editor, values -------------------------------------------------------------------------

def _rows_channels():
    import test_transform_values_one_rule as tv

    def value_cube():
        tv._clean()
        ob = tv._cube()
        tv._pick(ob)
        return ob

    values = {name: (lambda f: lambda ob: f(ob, "tx", 2.0))(f) for name, f in tv.ENTRIES.items()}
    values["rotate"] = lambda ob: tv._by_command(ob, "ry", 30.0)
    values["scale"] = lambda ob: tv._by_command(ob, "sx", 2.0)
    flags = {
        "Channel Box Lock Selected": lambda _s: _ok(bpy.ops.allset.cb_lock(lock=True)),
        "Channel Box Hide Selected": lambda _s: _ok(bpy.ops.allset.cb_hide(lock=False)),
        "Channel Box Lock and Hide Selected": lambda _s: _ok(bpy.ops.allset.cb_hide(lock=True)),
        "Channel Box Make Selected Nonkeyable": lambda _s: _ok(bpy.ops.allset.cb_keyable(keyable=False)),
        "script setAttr -lock": lambda _s: cmds.setAttr("pCube1.tx", lock=True),
        "script setAttr -keyable": lambda _s: cmds.setAttr("pCube1.tx", keyable=False),
        "script setAttr -channelBox": lambda _s: cmds.setAttr("pCube1.tx", keyable=False, channelBox=True),
    }
    for idname, text, props in cb.RMB_ITEMS:               # the Channel Box right-click menu
        if idname in ("allset.cb_lock", "allset.cb_hide", "allset.cb_keyable"):
            flags[f"Channel Box right-click {text}"] = (lambda i, p: lambda _s: _ok(_op(i, **p)))(idname, props)
    import test_rotate_value_one_rule as rv
    turns = {
        "Status Line Relative Rotate": lambda _ob: rv._input(["", "30", ""], True),
        "Status Line field, Relative Rotate": lambda _ob: rv._field((0, 30, 0), 'REL'),
        "script rotate -r": lambda ob: cmds.rotate(0, 30, 0, ob.name, r=True),
        "script rotate -r -os": lambda ob: cmds.rotate(0, 30, 0, ob.name, r=True, os=True),
        "script rotate -r (selection)": lambda _ob: cmds.rotate(0, 30, 0, r=True),
        "script xform -r -ro": lambda ob: cmds.xform(ob.name, r=True, ro=(0, 30, 0)),
        "script xform -r -os -ro": lambda ob: cmds.xform(ob.name, r=True, os=True, ro=(0, 30, 0)),
        "script xform -r -ws -ro": lambda ob: cmds.xform(ob.name, r=True, ws=True, ro=(0, 30, 0)),
        "script xform -ws -ro": lambda ob: cmds.xform(ob.name, ws=True, ro=(10, 20, 30)),
    }
    return [
        ("Translate / Rotate / Scale values", "ui.cb_values.write_attr", value_cube, values),
        ("A relative or world-space rotation value", "ui.cb_values.turned_channels", value_cube, turns),
        ("Channel lock / hide / keyable", "ui.cb_keys.set_channel_flags", _picked_cube, flags),
    ]


def test_channel_box_and_attribute_rows():
    run_rows(_rows_channels())


# --- objects, hierarchy, names ---------------------------------------------------------------------------------------

def _static_calls(func, name):
    """True when the source of ``func`` calls ``name`` (``name(...)`` or ``x.name(...)``): for an entry that needs an
    editor a headless Blender has no region for."""
    import ast
    import inspect
    import textwrap
    tree = ast.parse(textwrap.dedent(inspect.getsource(func)))
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            f = node.func
            if (isinstance(f, ast.Name) and f.id == name) or (isinstance(f, ast.Attribute) and f.attr == name):
                return True
    return False


def _hierarchy_scene():
    _clean()
    col = bpy.context.scene.collection
    obs = {}
    for name in ("group1", "pCube1", "pSphere1", "pCone1"):
        obs[name] = bpy.data.objects.new(name, None)
        col.objects.link(obs[name])
    obs["pCube1"].parent = obs["group1"]
    obs["pSphere1"].parent = obs["group1"]
    _pick(obs["pCone1"], obs["group1"])
    bpy.context.window_manager.allset_mm_target = "group1"
    return obs


def _two_cubes():
    _clean()
    a, b = _cube("pCube1"), _cube("pCube2", 3.0)
    _pick(a, b)
    return a, b


def _skeleton():
    import test_joint_delete_one_rule as jd
    jd._clean()
    names, _cube_name = jd._skeleton(1, 0.0)
    return names


def _picked_joints():
    import test_joint_delete_one_rule as jd
    names = _skeleton()
    jd._pick_joints(names[1:2])
    return names


def _rows_objects():
    tree_edit = _mod("ui.outliner_tree_edit")
    outliner_drag = _mod("operators.outliner_drag")
    il = _mod("ui.input_line")
    return [
        ("Select Hierarchy nodes", "operators.dag.hierarchy", _hierarchy_scene, {
            "Select > Hierarchy": _menu("Select/Hierarchy"),
            "RMB marking menu Select Hierarchy": _marking("RMB_MESH", "Select Hierarchy"),
            "script select -hierarchy": lambda _s: cmds.select("group1", hi=True),
        }),
        ("Delete objects", "operators.dag.delete_objects", _picked_cube, {
            "Edit > Delete": _menu("Edit/Delete"),
            "Delete": _key("Object Mode", 'DEL'),
            "Backspace": _key("Object Mode", 'BACK_SPACE'),
            "Edit > Cut": _menu("Edit/Cut"),
            "Outliner Delete (tree)": lambda _s: tree_edit.delete_selected(bpy.context),
            "Outliner Delete key (static)": Static(dag.ALLSET_OT_outliner_delete.execute),
            "script delete <name>": lambda _s: cmds.delete("pCube1"),
            "script delete (selection)": lambda _s: cmds.delete(),
        }),
        ("Delete joints", "operators.dag.delete_joints", _picked_joints, {
            "Edit > Delete": _menu("Edit/Delete"),
            "Delete (Pose Mode)": _key("Pose", 'DEL'),
            "Outliner Delete (tree)": lambda _s: tree_edit.delete_selected(bpy.context),
            "script delete <names>": lambda names: cmds.delete(names[1]),
            "script delete (selection)": lambda _s: cmds.delete(),
        }),
        ("Parent objects", "operators.parenting.parent_maya", _two_cubes, {
            "Edit > Parent": _menu("Edit/Parent"),
            "P": _key("Object Mode", 'P'),
            "script parent": lambda _s: cmds.parent("pCube1", "pCube2"),
            "Outliner drag (drop)": lambda s: outliner_drag.reparent([s[0]], s[1]),
        }),
        ("Parent: the children become the selection", "operators.parenting.select_children", _two_cubes, {
            "Edit > Parent": _menu("Edit/Parent"),
            "P": _key("Object Mode", 'P'),
            "script parent": lambda _s: cmds.parent("pCube1", "pCube2"),
        }),
        ("Rename", "operators.naming.rename_object", _picked_cube, {
            "Channel Box name field": lambda _s: setattr(bpy.context.scene.allset_cb, "lead_name", "box"),
            "Attribute Editor name field": lambda _s: setattr(bpy.context.scene.allset_cb, "ae_name", "box"),
            "Status Line rename": lambda _s: il.rename(bpy.context, "box"),
            "Modify > Prefix Hierarchy Names": lambda _s: _ok(bpy.ops.allset.prefix_hierarchy(prefix="L_")),
            "script rename": lambda _s: cmds.rename("pCube1", "box"),
        }),
    ]


def test_object_rows():
    run_rows(_rows_objects())


# --- modeling ------------------------------------------------------------------------------------------------------

def _faces_picked():
    """A cube in Edit Mode, face mode, face 0 picked."""
    ob = _picked_cube()
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.context.tool_settings.mesh_select_mode = (False, False, True)
    bm = bmesh.from_edit_mesh(ob.data)
    bm.faces.ensure_lookup_table()
    for f in bm.faces:
        f.select_set(f.index == 0)
    bm.select_flush_mode()
    bmesh.update_edit_mesh(ob.data)
    return ob


def _rows_modeling():
    import test_extrude_entries_one_rule as xr
    manip = _mod("operators.manip")

    def extrude_scene():
        return xr._cube('FACE', xr.FACES)

    def shift_drag(_ob):
        manip.cleanup(manip.start_extrude(bpy.context))

    def soften_scene():
        ob = _picked_cube()
        return ob

    def ae(angle):
        return lambda _s: _ok(bpy.ops.allset.ae_on_node(op="allset.soften_harden",
                                                         args=json.dumps({"angle": angle, "method": 'ANGLE'})))

    hide = {f"Display > {p.split('/', 1)[1]}": _menu(p) for p in (
        "Display/Hide/Hide Selection", "Display/Hide/Hide Unselected Objects", "Display/Show/Show Selection",
        "Display/Show/Show Last Hidden", "Display/Toggle Show/Hide")}
    hide.update({
        "Ctrl+H": _key("Mesh", 'H', ctrl=True),
        "Alt+H": _key("Mesh", 'H', alt=True),
        "Shift+H": _key("Mesh", 'H', shift=True),
        "Ctrl+Shift+H": _key("Mesh", 'H', ctrl=True, shift=True),
    })
    return [
        ("Extrude faces", "operators.extrude.extrude_faces", extrude_scene, {
            "Edit Mesh > Extrude": _menu("Edit Mesh/Extrude"),
            "Ctrl+E": _key("Mesh", 'E', ctrl=True),
            "Shift+drag with the Move manipulator": shift_drag,
            "script polyExtrudeFacet": lambda ob: cmds.polyExtrudeFacet(*[f"{ob.name}.f[{i}]" for i in xr.FACES]),
        }),
        ("Hide / show components", "operators.component_visibility.apply", _faces_picked, hide),
        ("Soften / Harden Edge", "operators.soften_harden_edges.ALLSET_OT_soften_harden.execute", soften_scene, {
            "Mesh Display > Soften Edge": _menu("Mesh Display/Soften Edge"),
            "Mesh Display > Harden Edge": _menu("Mesh Display/Harden Edge"),
            "Mesh Display > Soften/Harden Edges": _menu("Mesh Display/Soften/Harden Edges"),
            "Attribute Editor Soften Edge": ae(180.0),
            "Attribute Editor Harden Edge": ae(0.0),
            "Attribute Editor Soften/Harden Edges": ae(30.0),
        }),
    ]


def test_modeling_rows():
    run_rows(_rows_modeling())


# --- rigging: constraint nodes ---------------------------------------------------------------------------------------

def _rows_constraints():
    import test_constraints_one_rule as cr

    def made():
        a, b, cube = cr._scene()
        cmds.pointConstraint("A", "B", "pCube1")
        return a, b, cube

    def remove_target_menu(s):
        _pick(s[1], s[2])
        _menu("Constrain/Remove Target")(s)

    def delete_by_type(s):
        _pick(s[2])
        _menu("Edit/Delete by Type/Constraints")(s)

    return [
        ("Constrain (node)", "operators.constraint_nodes.create", cr._scene, {
            "Constrain > Parent": _menu("Constrain/Parent"),
            "Constrain > Point": _menu("Constrain/Point"),
            "script parentConstraint": lambda _s: cmds.parentConstraint("A", "B", "pCube1"),
            "script pointConstraint": lambda _s: cmds.pointConstraint("A", "B", "pCube1"),
        }),
        ("Remove constraint targets", "operators.constraint_nodes.remove_targets", made, {
            "Constrain > Remove Target": remove_target_menu,
            "script pointConstraint -remove": lambda _s: cmds.pointConstraint("B", "pCube1", rm=True),
        }),
        ("Delete a constraint node", "operators.constraint_nodes.delete", made, {
            "Edit > Delete by Type > Constraints": delete_by_type,
            "script delete <node>": lambda _s: cmds.delete("pCube1_pointConstraint1"),
        }),
    ]


def test_constraint_rows():
    run_rows(_rows_constraints())


# --- scene and modes -------------------------------------------------------------------------------------------------

def _rows_scene():
    import os
    import tempfile

    path = os.path.join(tempfile.mkdtemp(prefix="allset_owner_routes_"), "scene.blend")

    def saved():
        _picked_cube()
        bpy.ops.wm.save_as_mainfile(filepath=path, copy=True)
        return path

    def edit_mode():
        ob = _faces_picked()
        bpy.context.window_manager.allset_mm_target = ""
        return ob

    def status_line(_s):
        _ok(bpy.ops.allset.select_mode(mode='OBJECT'))

    return [
        ("Open Scene", "operators.project.open_scene_file", saved, {
            "File > Open Scene": lambda _s: _ok(bpy.ops.allset.open_scene('INVOKE_DEFAULT')),
            "Ctrl+O": _key("Window", 'O', how='INVOKE_DEFAULT', ctrl=True),
            "script file -open": lambda p: cmds.file(p, o=True, f=True),
        }, lambda *a, **k: {'FINISHED'}),
        ("Leave components (Object Mode)", "operators.mode_selection.leave_components", edit_mode, {
            "F8": _key("Object Non-modal", 'F8'),
            "Select > Object/Component": _menu("Select/Object/Component"),
            "Status Line object button": status_line,
            "RMB marking menu (mesh) Object Mode": _marking("RMB_MESH", "NE"),
            "Shift+Q marking menu Select Objects": _marking("SELECT_COMPONENT", "Select Objects"),
        }),
    ]


def test_scene_and_mode_rows():
    run_rows(_rows_scene())

# --- joints, skin, attributes, connections, template, sets, smooth level ----------------------------------------------

def _rows_rig_display():
    import test_joint_names_one_rule as jn
    import test_joint_orient_one_rule as jo
    import test_skin_normalize_one_rule as sn
    import test_break_connections_one_rule as bc
    import test_add_attribute_one_rule as aa
    import test_set_members_one_rule as sm
    ae_rows = _mod("ui.ae_rows")
    ce = _mod("ui.connection_editor")

    def picked_cubes():
        obs = sm._cubes()
        dag.set_picked(bpy.context, obs[:3])
        return obs

    def set_scene():
        return sm._set_scene()

    def smooth_cube():
        ob = _picked_cube()
        _ok(bpy.ops.allset.smooth_preview(level=3))
        return ob

    def tool_chain():
        return jo._tool_chain().pose.bones["joint2"]

    return [
        ("Create Joints: names", "operators.joint_common.next_joint_name", jn._scene, {
            "Skeleton > Create Joints (Joint Tool)": lambda _s: jn._joint_tool(),
            "script joint": lambda _s: jn._script(),
        }),
        ("jointOrient (read)", "operators.joint_frames.joint_orient", tool_chain, {
            "Attribute Editor Joint Orient": lambda pb: ae_rows.joint_orient(pb),
            "script getAttr .jointOrient": lambda pb: cmds.getAttr(pb.name + ".jointOrient"),
            "script getAttr .jointOrientX": lambda pb: cmds.getAttr(pb.name + ".jointOrientX"),
        }),
        ("Normalize Weights", "operators.skin_influences.normalize", sn._skinned, {
            "Skin > Normalize Weights > Normalize Weights": _menu("Skin/Normalize Weights/Normalize Weights"),
        }),
        ("Break Connections", "ui.cb_values.break_connection", bc._connected, {
            "Channel Box Channels > Break Connections": lambda _b: _ok(bpy.ops.allset.cb_break_connections()),
            "Channel Box right-click Break Connections": bc._rmb_break,
            "Connection Editor Break": lambda b: ce.disconnect(b, "translateX"),
            "script disconnectAttr": lambda _b: cmds.disconnectAttr("A.translateX", "B.translateX"),
        }),
        ("Add Attribute", "operators.rig_tools.add_attribute", aa._picked_joint, {
            "Modify > Add Attribute": lambda _s: _ok(bpy.ops.allset.add_attribute(long_name="foo")),
            "script addAttr": lambda _s: cmds.addAttr(ln="foo", at="double", k=True),
            "script addAttr <joint>": lambda _s: cmds.addAttr("joint2", ln="foo", at="double", k=True),
        }),
        ("Template", "ui.display_layers.set_template", _picked_cube, {
            "Display > Object Display > Template": _menu("Display/Object Display/Template"),
            "Attribute Editor Template": lambda ob: setattr(ob, "allset_templated", True),
        }),
        ("Create Set", "operators.sets.gather", picked_cubes, {
            "Create > Sets > Set": _menu("Create/Sets/Set"),
            "script sets": lambda _s: cmds.sets(),
        }),
        ("Select set members", "operators.sets.select_members", set_scene, {
            "Outliner / Quick Select Sets Select Set Members":
                lambda c: _ok(bpy.ops.allset.select_set_members(name=c.name)),
            "script select <set>": lambda c: cmds.select(c.name),
            "script select <set> -toggle": lambda c: cmds.select(c.name, tgl=True),
        }),
        ("Smooth preview level", "operators.display.set_smoothing_level", smooth_cube, {
            "Page Up": _key("Object Mode", 'PAGE_UP'),
            "Page Down": _key("Object Mode", 'PAGE_DOWN'),
            "Attribute Editor Division Levels": lambda ob: setattr(ob, "allset_smooth_level", 2),
        }),
    ]


def test_rig_and_display_rows():
    run_rows(_rows_rig_display())



# --- component-mode Edit keys, UV rotate, the Cut brush, deformer node lists ---------------------------------------

def _component_command(path):
    """A component-mode Edit item that may refuse (Maya warns): run, the result not checked."""
    def run(_state):
        bpy.ops.allset.menu_item(item=path)
    return run


def _component_key(key, **mods):
    def run(_state):
        k = _kmi("Mesh", key, **mods)
        _op(k.idname, 'EXEC_DEFAULT', **_props(k))
    return run


def _uv_scene():
    if bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    _clean()
    bpy.ops.mesh.primitive_plane_add(size=2)
    ob = bpy.context.active_object
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.context.scene.tool_settings.use_uv_select_sync = True
    bpy.ops.mesh.select_all(action='SELECT')
    return ob


def _in_uv_editor(fn):
    def run(state):
        win = bpy.context.window_manager.windows[0]
        area = next(a for a in win.screen.areas if a.type in ('VIEW_3D', 'IMAGE_EDITOR'))
        area.ui_type = 'UV'
        region = next(r for r in area.regions if r.type == 'WINDOW')
        with bpy.context.temp_override(window=win, area=area, region=region, space_data=area.spaces.active):
            res = fn(state)
        area.ui_type = 'VIEW_3D'
        return res
    return run


def _grid_with_seam():
    import test_uv_cut_one_rule as cr
    ob, = cr._grids()
    for e in cr._line(ob, -1.0, 0.0):
        e.seam = True
    return ob


def _cut_entry(name):
    import test_uv_cut_one_rule as cr

    def run(ob):
        cr.CUTS[name](ob, cr._line(ob, 0.0, 1.0))
    return run


def _lattice_cube():
    _clean()
    ob = _cube()
    _pick(ob)
    _ok(bpy.ops.allset.deformer(kind='LATTICE'))
    return ob


def _rows_components_uv_deformers():
    ae_nodes = _mod("ui.ae_nodes")
    ow = _mod("operators.option_windows")
    return [
        ("Duplicate with Transform (component mode)", "ui.menu_item_ops._run_on_owners", _faces_picked, {
            "Edit > Duplicate with Transform": _menu("Edit/Duplicate with Transform"),
            "Shift+D": _component_key('D', shift=True),
        }),
        ("Duplicate Special (component mode)", "ui.menu_item_ops.ALLSET_OT_component_command.execute",
         _faces_picked, {
             "Edit > Duplicate Special": _component_command("Edit/Duplicate Special"),
             "Ctrl+Shift+D": _component_key('D', shift=True, ctrl=True),
         }),
        ("Group (component mode)", "operators.create.create", _faces_picked, {
            "Edit > Group": _menu("Edit/Group"),
            "Ctrl+G": _component_key('G', ctrl=True),
        }),
        ("UV Rotate", "operators.uv_transform.rotate_selected", _uv_scene, {
            "UV Editor > Modify > Rotate": _in_uv_editor(lambda _s: _ok(bpy.ops.allset.uv_rotate())),
            "Modify > Rotate option box": _in_uv_editor(
                lambda _s: ow.run(ow.find_path("UV Editor/Modify/Rotate"), bpy.context, {"angle": 45.0})),
            "Shift+RMB Rotate Clockwise": _in_uv_editor(
                lambda _s: _ok(modal.run_action(bpy.context, menus.SHIFT_UV.radial["S"][1].radial["E"][1]))),
            "UV Toolkit Rotate": _in_uv_editor(lambda _s: _ok(bpy.ops.allset.uv_rotate_step())),
        }),
        ("UV cut line", "operators.uv_tools.cut_line", _grid_with_seam, {
            "UV Editor > Cut/Sew > Cut": _cut_entry("Cut"),
            "Cut brush release": _cut_entry("Cut brush"),
            "3D Cut and Sew tool": _cut_entry("3D tool"),
        }),
        ("Deformer node list", "ui.cb_inputs.shown_inputs", _lattice_cube, {
            "Channel Box INPUTS": lambda ob: _mod("ui.cb_inputs").wanted_rows(ob),
            "Attribute Editor tabs": lambda ob: ae_nodes.tabs(ob),
            "script listHistory": lambda ob: cmds.listHistory(ob.name),
        }),
    ]


def test_component_uv_and_deformer_rows():
    run_rows(_rows_components_uv_deformers())


# --- Inbetween, locked Break Connections, Blend Shape, Unfold Along, Copy Skin Weights, addAttr defaults ----------

def _refused(run):
    """An entry that fails on a locked channel (the script command's error): the failure is its result."""
    try:
        run()
    except (RuntimeError, ValueError):
        pass


def _rows_key_rig_uv():
    import test_inbetween_one_rule as ib
    import test_break_locked_one_rule as bl
    import test_break_connections_one_rule as bc
    import test_blend_shape_one_rule as bs
    import test_unfold_along_one_rule as ua
    import test_copy_skin_weights_one_rule as cs
    import test_add_attribute_default_one_rule as aad
    ce = _mod("ui.connection_editor")

    def keyed():
        return ib._scene()

    def locked():
        b = bc._connected()
        bl._lock(b)
        return b

    def base_alone():
        cube, _plane = bs._scene()
        bs._pick(cube)
        return cube

    def target_and_base():
        cube, plane = bs._scene()
        bs._pick(plane, cube)
        return cube, plane

    def add_selection(s):
        cube, plane = s
        bs._pick(cube)
        _ok(bpy.ops.allset.shape_create())
        bpy.context.window_manager.allset_se_current = cube.data.shape_keys.name
        bs._pick(plane, cube)
        _ok(bpy.ops.allset.shape_add_selection())

    def script_edit(s):
        cmds.blendShape("pCube1")
        cmds.blendShape(s[0].data.shape_keys.name, e=True, t=("pCube1", 0, "pPlane1", 1.0))

    marking_add = menus.KEY_TANGENT.radial["W"][1].radial["SE"][1]
    return [
        ("Add / Remove Inbetween", "operators.graph_key_edits.inbetween_curves", keyed, {
            "Time Slider Keys > Add Inbetween": lambda _s: _ok(bpy.ops.allset.time_keys(action='ADD_INBETWEEN')),
            "Time Slider Keys > Remove Inbetween":
                lambda _s: _ok(bpy.ops.allset.time_keys(action='REMOVE_INBETWEEN')),
            "Key marking menu Add Inbetween": lambda _s: _ok(modal.run_action(bpy.context, marking_add)),
            "Graph Editor Keys > Add Inbetween":
                lambda _s: ib._in('FCURVES', lambda: _ok(bpy.ops.allset.graph_inbetween(delta="ADD")))(),
            "Dope Sheet Keys > Remove Inbetween":
                lambda _s: ib._in('DOPESHEET', lambda: _ok(bpy.ops.allset.graph_inbetween(delta="REMOVE")))(),
            "Graph Editor marking menu Add Inbetween":
                lambda _s: ib._in('FCURVES', lambda: _ok(modal.run_action(bpy.context, marking_add)))(),
        }),
        ("Break Connections (locked channel)", "ui.cb_values.break_connection", locked, {
            "Channel Box Channels > Break Connections": lambda _b: _ok(bpy.ops.allset.cb_break_connections()),
            "Channel Box right-click Break Connections": bc._rmb_break,
            "Connection Editor Break": lambda b: _refused(lambda: ce.disconnect(b, "translateX")),
            "script disconnectAttr": lambda _b: _refused(
                lambda: cmds.disconnectAttr("A.translateX", "B.translateX")),
        }),
        ("Blend Shape node", "operators.blend_targets.node", base_alone, {
            "Deform > Blend Shape": _menu("Deform/Blend Shape"),
            "Shape Editor Create Blend Shape": lambda _s: _ok(bpy.ops.allset.shape_create()),
            "script blendShape": lambda _s: cmds.blendShape("pCube1"),
        }),
        ("Blend Shape check topology", "operators.blend_targets.check", target_and_base, {
            "Deform > Blend Shape": _menu("Deform/Blend Shape"),
            "Shape Editor Add Selection as Target": add_selection,
            "script blendShape": lambda _s: cmds.blendShape("pPlane1", "pCube1"),
            "script blendShape -e -t": script_edit,
        }),
        ("Blend Shape add target", "operators.blend_targets.add_target", target_and_base, {
            "Deform > Blend Shape": _menu("Deform/Blend Shape"),
            "Shape Editor Add Selection as Target": add_selection,
            "script blendShape": lambda _s: cmds.blendShape("pPlane1", "pCube1"),
            "script blendShape -e -t": script_edit,
        }),
        ("Unfold Along U / V", "operators.uv_toolkit_ops.unfold_along", lambda: ua._plane(), {
            "UV Toolkit Unfold Along": lambda _s: _ok(bpy.ops.allset.uv_unfold_along(axis='U')),
            "UV marking menu Unfold Along U": lambda _s: _ok(modal.run_action(
                bpy.context, menus._UNFOLD.radial["NW"][1])),
            "hotkey UVToolkitUnfoldAlongV": lambda _s: _ok(ua._hotkey("UVToolkitUnfoldAlongV")()),
        }),
        ("Copy Skin Weights", "operators.skin_copy_mirror.copy_weights", cs._scene, {
            "Skin > Copy Skin Weights": lambda _s: cs._error(
                lambda: bpy.ops.allset.menu_item(item="Skin/Copy Skin Weights")),
            "Copy Skin Weights Options Copy": lambda _s: cs._error(cs._options_copy),
            "script copySkinWeights": lambda _s: cs._error(lambda: cmds.copySkinWeights(noMirror=True)),
        }),
        ("Add Attribute default", "operators.rig_tools.attribute_default", aad._cube, {
            "Modify > Add Attribute": lambda _s: _ok(bpy.ops.allset.add_attribute(long_name="foo")),
            "script addAttr": lambda _s: cmds.addAttr(ln="foo", at="double", min=0, max=10, dv=20),
        }),
    ]


def test_key_rig_uv_rows():
    run_rows(_rows_key_rig_uv())


# --- deformer node attributes (Channel Box INPUTS / Attribute Editor) and a lattice's node list --------------------

def test_deformer_attribute_and_lattice_rows():
    import types
    ae_nodes = _mod("ui.ae_nodes")
    ae_rows = _mod("ui.ae_rows")
    cb_inputs = _mod("ui.cb_inputs")

    def cube_ffd():
        ob = _lattice_cube()
        md = ob.modifiers["ffd1"]
        _pick(ob)
        wm = bpy.context.window_manager
        wm.allset_ae_tab, wm.allset_ae_kind = f"M:{md.name}", "M"
        return ob, md

    def lattice():
        ob = _lattice_cube()
        return bpy.data.objects["ffd1Lattice"]

    def cb_row(s):
        ob, md = s
        row = types.SimpleNamespace(kind="INPUT", name="maya:envelope", mod_type=md.type, nth=0)
        assert cb.apply_row_entry(row, "0.5") == 1

    def ae_field(s):
        ob, _md = s
        setattr(ob, ae_rows.INPUT_TEXT.format(0), "0.5")

    run_rows([
        ("Deformer node attribute", "ui.cb_inputs._row_write", cube_ffd, {
            "Channel Box INPUTS row": cb_row,
            "Attribute Editor field": ae_field,
        }),
        ("Deformer node list (lattice)", "ui.cb_inputs.shown_inputs", lattice, {
            "Channel Box INPUTS": lambda ob: cb_inputs.wanted_rows(ob),
            "Attribute Editor tabs": lambda ob: ae_nodes.tabs(ob),
            "script listHistory": lambda ob: cmds.listHistory(ob.name),
        }),
    ])


# --- Bounding Box, set edits, empty group, Group Options, component P, Freeze / Delete History, UV projections ------

def _rows_display_group_freeze():
    import test_set_members_one_rule as sm
    import test_issue748_proj_node as pn
    tree_edit = _mod("ui.outliner_tree_edit")
    sets = _mod("operators.sets")
    ow = _mod("operators.option_windows")

    def rmb_cube():
        ob = _picked_cube()
        bpy.context.window_manager.allset_mm_target = ob.name
        return ob

    def cubes_and_set():
        obs = sm._cubes()
        coll = sets.create("set1", [obs[3]])
        dag.set_picked(bpy.context, obs[:2])
        return coll

    def faces_and_object():
        ob = _faces_picked()
        bpy.context.window_manager.allset_mm_target = ""
        return ob

    def group_window(_s):
        res = ow.run(ow.find_path("Edit/Group"), bpy.context, {"group_under": "World", "pivot": "Center"})
        _ok(res)

    return [
        ("Bounding Box", "ui.display_layers.set_bounding_box", rmb_cube, {
            "Display > Object Display > Bounding Box": _menu("Display/Object Display/Bounding Box"),
            "Display > Object Display > No Bounding Box": _menu("Display/Object Display/No Bounding Box"),
            "right-click Actions > Bounding Box": lambda _s: _ok(bpy.ops.allset.mm_bounding_box()),
        }),
        ("Set: add / remove the selection", "operators.sets.edit_selection", cubes_and_set, {
            "set right-click Add Selected Objects": lambda c: _ok(bpy.ops.allset.set_edit(name=c.name, action='ADD')),
            "set right-click Remove Selected Objects":
                lambda c: _ok(bpy.ops.allset.set_edit(name=c.name, action='REMOVE')),
            "script sets -add": lambda c: cmds.sets(add=c.name),
            "script sets -remove": lambda c: cmds.sets(rm=c.name),
        }),
        ("Rename a set", "operators.sets.rename", cubes_and_set, {
            "Outliner name field": lambda c: tree_edit.rename(('SET', c.name, ""), "my set"),
            "set right-click Rename...":
                lambda c: _ok(bpy.ops.allset.set_edit(name=c.name, action='RENAME', new_name="my set")),
            "script rename": lambda c: cmds.rename(c.name, "my set"),
        }),
        ("Empty Group", "operators.group.empty_group", _picked_cube, {
            "Create > Empty Group": _menu("Create/Empty Group"),
            "script group -em": lambda _s: cmds.group(em=True),
        }),
        ("Empty Group (component mode)", "operators.group.empty_group", faces_and_object, {
            "Create > Empty Group": _menu("Create/Empty Group"),
            "Edit > Group": _menu("Edit/Group"),
            "Ctrl+G": _component_key('G', ctrl=True),
        }),
        ("Group under World / pivot Center", "operators.group.make_group", _two_cubes, {
            "Group Options (World, Center)": group_window,
            "script group -world": lambda _s: cmds.group("pCube1", "pCube2", w=True),
        }),
        ("Parent / Unparent (component mode)", "ui.menu_item_ops.ALLSET_OT_component_command.execute",
         _faces_picked, {
             "Edit > Parent": _component_command("Edit/Parent"),
             "Edit > Unparent": _component_command("Edit/Unparent"),
             "P": _component_key('P'),
             "Shift+P": _component_key('P', shift=True),
         }),
        ("Freeze Transformations", "operators.freeze.freeze_command", _picked_cube, {
            "Modify > Freeze Transformations": _menu("Modify/Freeze Transformations"),
            "Channel Box Freeze > All": lambda _s: _ok(bpy.ops.allset.freeze_transform()),
            "script makeIdentity -apply": lambda _s: cmds.makeIdentity("pCube1", apply=True),
        }),
        ("Delete History", "operators.history.delete_history_command", _picked_cube, {
            "Edit > Delete by Type > History": _menu("Edit/Delete by Type/History"),
            "Alt+Shift+D": _key("Object Mode", 'D', shift=True, alt=True),
            "Edit > Delete All by Type > History":
                lambda _s: _ok(bpy.ops.allset.delete_by_type(type='HISTORY', all=True)),
            "script delete -ch": lambda _s: cmds.delete("pCube1", ch=True),
        }),
        ("UV Cylindrical / Spherical from object mode", "operators.uv_projection.note_object_state", pn._box, {
            "UV > Cylindrical": _menu("UV/Cylindrical"),
            "UV Editor > Create > Cylindrical": _menu("UV Editor/Create/Cylindrical"),
            "UV > Spherical": _menu("UV/Spherical"),
            "UV Editor > Create > Spherical": _menu("UV Editor/Create/Spherical"),
        }),
    ]


def _rows_snap_scale_convert_range():
    """Snap Keys, Scale Keys, Convert to Key / Breakdown and the playback range: every entry reaches one owner."""
    import test_keys_one_rule as kr
    ow = _mod("operators.option_windows")
    bookmarks = _mod("operators.bookmarks")
    range_bar = _mod("ui.range_bar")
    menu_map = _mod("ui.menu_map")
    trax = _mod("operators.trax_clips")

    def key_10_picked():
        ob = _three_keys()
        kr._pick(ob, (10,))
        return ob

    def in_editor(ui_type, run):
        def entry(state):
            with kr.Editor(ui_type):
                run(state)
        return entry

    def window(path, **values):
        def run(_state):
            res = ow.run(ow.find_path(path), bpy.context, values)
            assert not isinstance(res, str), res
        return run

    def same_as(path, twin, run):
        """``path`` runs the very action of ``twin`` (a window opener a headless run can't show), then ``run``."""
        def entry(state):
            assert menu_map.spec(path) == menu_map.spec(twin), (menu_map.spec(path), menu_map.spec(twin))
            run(state)
        return entry

    def bookmark(_ob):
        m = bookmarks.create(bpy.context, start=5, end=15)
        bookmarks.frame(bpy.context.scene, m)

    scale = {"time_scale": 2.0}
    return [
        ("Snap Keys", "operators.key_scope.snap_points", key_10_picked, {
            "Key > Snap Keys": _menu("Key/Snap Keys"),
            "Edit > Keys > Snap Keys": _menu("Edit/Keys/Snap Keys"),
            "Snap Keys Options Apply": window("Key/Snap Keys"),
            "Time Slider Snap": lambda _s: _ok(bpy.ops.allset.time_keys(action='SNAP')),
            "Graph Editor Edit > Snap": in_editor('FCURVES', _menu("Graph Editor/Edit/Snap")),
            "Dope Sheet Edit > Snap": in_editor('DOPESHEET', _menu("Dope Sheet/Edit/Snap")),
            "Graph Editor Snap Options Apply": in_editor('FCURVES', window("Graph Editor/Edit/Snap")),
        }),
        ("Scale Keys", "operators.key_scope.scale_points", key_10_picked, {
            "Scale Keys Options Apply": window("Key/Scale Keys", **scale),
            "Graph Editor Scale Options Apply": in_editor('FCURVES', window("Graph Editor/Edit/Scale", **scale)),
            "Graph Editor Edit > Scale (the Scale Keys window)": in_editor('FCURVES', same_as(
                "Graph Editor/Edit/Scale", "Key/Scale Keys", window("Graph Editor/Edit/Scale", **scale))),
            "Dope Sheet Edit > Scale (the Scale Keys window)": in_editor('DOPESHEET', same_as(
                "Dope Sheet/Edit/Scale", "Key/Scale Keys", window("Dope Sheet/Edit/Scale", **scale))),
        }),
        ("A key command that names no channel takes the keyable channels' curves",
         "operators.key_scope.keyable_curves", key_10_picked, {
             "Key > Delete Keys": _menu("Key/Delete Keys"),
             "Key > Cut Keys": _menu("Key/Cut Keys"),
             "Key > Copy Keys": _menu("Key/Copy Keys"),
             "Key > Snap Keys": _menu("Key/Snap Keys"),
             "Scale Keys Options Apply": window("Key/Scale Keys", **scale),
             "Time Slider Delete": lambda _s: _ok(bpy.ops.allset.time_keys(action='DELETE')),
             "Time Slider Cut": lambda _s: _ok(bpy.ops.allset.time_keys(action='CUT')),
             "Time Slider Copy": lambda _s: _ok(bpy.ops.allset.time_keys(action='COPY')),
             "Time Slider Snap": lambda _s: _ok(bpy.ops.allset.time_keys(action='SNAP')),
         }),
        ("A script key command on a node takes its keyable channels", "operators.key_scope.keyable_channels",
         key_10_picked, {
             "script cutKey": lambda _s: cmds.cutKey(),
             "script cutKey on the node": lambda ob: cmds.cutKey(ob.name),
             "script keyframe -query": lambda _s: cmds.keyframe(q=True, kc=True),
             "script keyframe -query on the node": lambda ob: cmds.keyframe(ob.name, q=True, kc=True),
             "script keyframe -edit": lambda _s: cmds.keyframe(e=True, r=True, tc=30),
             "script keyframe -edit on the node": lambda ob: cmds.keyframe(ob.name, e=True, r=True, tc=30),
         }),
        ("Convert to Key / Breakdown", "operators.time_keys.convert_keys", key_10_picked, {
            "Time Slider Keys > Convert to Breakdown": lambda _s: _ok(
                bpy.ops.allset.time_keys(action='TO_BREAKDOWN')),
            "Graph Editor Keys > Convert to Breakdown": in_editor('FCURVES', _menu(
                "Graph Editor/Keys/Convert to Breakdown")),
            "Dope Sheet Keys > Convert to Breakdown": in_editor('DOPESHEET', _menu(
                "Dope Sheet/Keys/Convert to Breakdown")),
            "Shift+S Keys > Convert to Key in the Graph Editor": in_editor('FCURVES', lambda _s: _ok(
                bpy.ops.allset.key_edit(action="TO_KEY"))),
        }),
        ("Set playback range", "ui.range_bar.set_playback", _three_keys, {
            "Playback > Set Range to > Min/Max": _menu("Playback/Set Range to/Min/Max"),
            "Time Slider Set Range to > Start/End": lambda _s: _ok(bpy.ops.allset.time_set_range(mode='START_END')),
            "Range Slider playback start field": lambda _s: setattr(bpy.context.scene, "allset_playback_start", 5),
            "Range Slider playback end field": lambda _s: setattr(bpy.context.scene, "allset_playback_end", 30),
            "Range Slider drag (static)": Static(range_bar.ALLSET_OT_range_bar_drag.modal),
            "Time Slider bookmark: frame it": bookmark,
            "Set Range to > Enabled Clips (static)": Static(trax.ALLSET_OT_trax_tracks.execute),
            "script playbackOptions": lambda _s: cmds.playbackOptions(min=2, max=30),
        }),
    ]


def test_display_set_group_freeze_and_projection_rows():
    run_rows(_rows_display_group_freeze())


def test_snap_scale_convert_and_range_rows():
    run_rows(_rows_snap_scale_convert_range())


def test_mute_value_character_and_save_rows():
    """Mute Channel, a key's value (Stats field, drag, script keyframe -e), Set Key / Set Breakdown Key with a
    current character set, File > Save Scene: every entry reaches one owner."""
    import os
    import tempfile
    import test_keys_one_rule as kr
    icon_row = _mod("ui.editor_icon_row")
    move = _mod("operators.graph_move")
    status_line = _mod("ui.status_line")

    def in_editor(ui_type, run):
        def entry(state):
            with kr.Editor(ui_type):
                run(state)
        return entry

    def key_10_picked():
        ob = _three_keys()
        kr._pick(ob, (10,))
        return ob

    def stats_value(_ob):
        icon_row._stats_set("value")(bpy.context.scene, "5")

    def drag(_ob):
        keys = move.KeySet(bpy.context)
        assert keys
        keys.apply(0.0, 1.0, True)
        keys.finish()

    def character():
        _clean()
        a, b = _cube("pCube1"), _cube("pCube2", 3.0)
        _pick(a)
        cb.set_selected_channels(["tx"])
        assert bpy.ops.allset.character_create(attributes='CHANNEL_BOX') == {'FINISHED'}
        cb.set_selected_channels([])
        _pick(b)
        return b

    def saved_scene():
        _clean()
        path = os.path.join(tempfile.mkdtemp(prefix="allset_routes_"), "scene1.blend")
        bpy.ops.wm.save_as_mainfile(filepath=path)

    def s_key(state):
        k = _kmi("Object Mode", 'S')
        assert k.idname == "allset.set_key", k.idname
        _key("Object Mode", 'S')(state)

    rows = [
        ("Mute Channel", "operators.graph_keys.mute_channels", key_10_picked, {
            "Graph Editor Curves > Mute Channel": in_editor('FCURVES', _menu("Graph Editor/Curves/Mute Channel")),
            "Graph Editor Curves > Unmute Channel": in_editor('FCURVES', _menu(
                "Graph Editor/Curves/Unmute Channel")),
            "Dope Sheet Channels > Mute Channel": in_editor('DOPESHEET', _menu("Dope Sheet/Channels/Mute Channel")),
        }),
        ("Change a key's value", "operators.key_nodes.may_edit", key_10_picked, {
            "Graph Editor Stats value field": in_editor('FCURVES', stats_value),
            "Graph Editor drag": in_editor('FCURVES', drag),
            "script keyframe -e -vc": lambda _s: cmds.keyframe("pCube1.tx", e=True, t=(10, 10), vc=5),
        }),
        ("Set Key with a current character set", "operators.character_sets.key_current", character, {
            "Key > Set Key": _menu("Key/Set Key"),
            "Key > Set Breakdown Key": _menu("Key/Set Breakdown Key"),
            "S": s_key,
        }),
        ("Save Scene", "operators.project.ALLSET_OT_save_scene.execute", saved_scene, {
            "File > Save Scene": _menu("File/Save Scene"),
            "Ctrl+S": _key("Window", 'S', ctrl=True),
        }),
    ]
    run_rows(rows)
    import inspect          # the Status Line's Save icon is File > Save Scene's operator
    assert '"allset.save_scene"' in inspect.getsource(status_line), "Status Line Save icon"


def test_skin_attribute_rows():
    """skinCluster Skinning Method and Normalize Weights: Channel Box INPUTS rows, Attribute Editor, Skin menu."""
    import test_skin_attrs_one_rule as sa

    def cb_row(name, text):
        return lambda s: sa._type(s[1], name, text)

    def ae_method(s):
        s[0].allset_skinning_method = "DUAL_QUATERNION"

    run_rows([
        ("Skinning Method", "operators.skin_method.set_method", sa._scene, {
            "Attribute Editor skinCluster Skinning Method": ae_method,
            "Channel Box INPUTS Skinning Method": cb_row("maya:skinningMethod", "Dual Quaternion"),
        }),
        ("Normalize Weights mode", "operators.skin_normalize_weights.apply_mode", sa._scene, {
            "Skin > Normalize Weights > Enable Weight Post Normalization":
                _menu("Skin/Normalize Weights/Enable Weight Post Normalization"),
            "Channel Box INPUTS Normalize Weights": cb_row("maya:normalizeWeights", "Post"),
        }),
    ])


def test_connect_attr_rows():
    """Connecting onto a keyed / connected attribute: Connection Editor Auto Connect and Make, script connectAttr."""
    import test_connect_attr_one_rule as ca

    run_rows([
        ("Connect attributes", "ui.connection_editor.connect", ca._scene, {
            "Connection Editor Auto Connect pick": lambda _c: ca._pick("translateX"),
            "Connection Editor Make": ca._make,
            "script connectAttr -f": lambda _c: cmds.connectAttr("locator1.translateX", "pCube1.translateX", f=True),
            "script connectAttr (refused)": lambda _c: _refused(
                lambda: cmds.connectAttr("locator1.translateX", "pCube1.translateX")),
        }),
    ])


def test_connect_components_rows():
    """Edit Mesh > Connect and Mesh Tools > Connect on picked faces: menu and Shift+right-click marking menu."""
    import test_connect_components_one_rule as cc

    def entry(run):
        return lambda _ob: run()

    edit, tool = cc._entries('FACE')
    run_rows([
        ("Edit Mesh > Connect (faces)", "operators.poly_connect.connect", lambda: cc._cube('FACE'),
         {name: entry(run) for name, run in edit.items()}),
        ("Mesh Tools > Connect (faces)", "operators.poly_connect.tool_face_edges", lambda: cc._cube('FACE'),
         {name: entry(run) for name, run in tool.items()}),
    ])


def test_snap_for_tool_rows():
    """Which snap a Move / Rotate / Scale drag takes (grid / curve / point snap Move only, like Maya)."""
    manip_move = _mod("operators.manip_move")
    manip_rotate = _mod("operators.manip_rotate")
    rows = [
        ("Snap for the drag's tool", "operators.snap_align.tool_snap_kinds",
         lambda: bpy.context.scene.tool_settings, {
             "Move manipulator drag": lambda ts: manip_move.snap_kinds(ts),
             "Rotate manipulator drag": lambda ts: manip_rotate.snap_kinds(ts),
         }),
    ]
    run_rows(rows)


def test_group_nothing_selected_rows():
    """Group with nothing selected in Object Mode: the empty group nullN from every entry."""
    def nothing():
        _clean()
        _cube()
        _pick()
    rows = [
        ("Group with nothing selected", "operators.group.empty_group", nothing, {
            "Edit > Group": _menu("Edit/Group"),
            "Ctrl+G": _key("Object Mode", 'G', ctrl=True),
            "Create > Empty Group": _menu("Create/Empty Group"),
            "script group -em": lambda _s: cmds.group(em=True),
        }),
    ]
    run_rows(rows)


def test_attributes_menu_target_rows():
    """Add / Delete Attributes: the selected node, not the node the Attribute Editor shows."""
    def ae_on_another_node():
        _clean()
        cube = _cube("pCube1")
        sphere = _cube("pSphere1", 3.0)
        sphere["barB"] = 0.0
        _pick(sphere)
        cb.set_selected_channels([cb.CUSTOM_PREFIX + "barB"])
        _ok(bpy.ops.allset.ae_show_node(name=cube.name))
        return sphere
    rows = [
        ("Add / Delete Attributes target", "operators.rig_tools.selected_nodes", ae_on_another_node, {
            "Attribute Editor Attributes > Add Attributes":
                lambda _s: _ok(bpy.ops.allset.add_attribute(long_name="foo")),
            "Attribute Editor Attributes > Delete Attributes":
                lambda _s: _ok(bpy.ops.allset.delete_attribute()),
            "script addAttr": lambda _s: cmds.addAttr(ln="foo", at="double", k=True),
        }),
    ]
    run_rows(rows)


def test_pick_walk_rows():
    """Pick walk in Object Mode: arrows and Ctrl+Page Up / Down (walk in / out) through pickwalk.walk."""
    def group_picked():
        _clean()
        grp = bpy.data.objects.new("group1", None)
        bpy.context.scene.collection.objects.link(grp)
        cube = _cube()
        cube.parent = grp
        _pick(grp)
        return grp
    rows = [
        ("Pick walk", "operators.pickwalk.walk", group_picked, {
            "Down arrow": _key("Object Mode", 'DOWN_ARROW'),
            "Ctrl+Page Up (walk in)": _key("Object Mode", 'PAGE_UP', ctrl=True),
            "Ctrl+Page Down (walk out)": _key("Object Mode", 'PAGE_DOWN', ctrl=True),
        }),
    ]
    run_rows(rows)


def test_set_delete_rows():
    """Delete a set: the set's own Delete Set, Delete with its Outliner row picked, the script command delete."""
    sets = _mod("operators.sets")
    tree = _mod("ui.outliner_tree")
    tree_edit = _mod("ui.outliner_tree_edit")

    def set_row_picked():
        _clean()
        for c in [c for c in bpy.data.collections if sets.is_set(c)]:
            bpy.data.collections.remove(c)
        coll = sets.create("set1", [_cube("pCube1"), _cube("pCube2", 2.0)])
        _pick()
        rows = tree.tail_rows(bpy.context.scene, tree.default_options())
        tree.select_row(bpy.context, rows, next(i for i, r in enumerate(rows) if r.kind == 'SET'), 'REPLACE')
        return coll
    rows = [
        ("Delete a set", "operators.sets.delete", set_row_picked, {
            "set right-click Delete Set": lambda c: _ok(bpy.ops.allset.set_edit(name=c.name, action='DELETE')),
            "Outliner Delete key": lambda _c: tree_edit.delete_selected(bpy.context),
            "Edit > Delete": _menu("Edit/Delete"),
            "script delete set1": lambda c: cmds.delete(c.name),
        }),
    ]
    run_rows(rows)


def test_skin_weight_rows():
    """One vertex's skin weight: Component Editor cell, Paint Skin Weights Flood and brush stroke end, script
    skinPercent -tv."""
    import test_skin_paint_stroke_one_rule as ps
    import test_skin_weight_one_rule as sk

    def entry(fn):
        return lambda ob: fn(ob, 0, "joint1", 0.7)
    run_rows([
        ("Skin weight of a vertex", "operators.skin_set_weight.set_weights", sk._scene, {
            "Component Editor Smooth Skins cell": entry(sk.component_editor),
            "Paint Skin Weights Flood Replace": entry(sk.flood_replace),
            "Paint Skin Weights Flood Scale": entry(sk.flood_scale),
            "script skinPercent -tv": entry(sk.script),
            "Paint Skin Weights brush stroke end": entry(ps.brush_stroke),
        }),
    ])


def test_joint_pick_walk_in_out_rows():
    """Walk in / out on a joint (Pose Mode Ctrl+Page Up / Down) and the arrows: joint_pick_walk.walk_bone."""
    import test_joint_pick_walk_one_rule as jw

    def joint2_picked():
        arm = jw._skeleton()
        jw._pose_pick(arm, ["joint2"])
        return arm
    run_rows([
        ("Pick walk on joints", "operators.joint_pick_walk.walk_bone", joint2_picked, {
            "Ctrl+Page Up (walk in)": _key("Pose", 'PAGE_UP', ctrl=True),
            "Ctrl+Page Down (walk out)": _key("Pose", 'PAGE_DOWN', ctrl=True),
            "Up arrow": _key("Pose", 'UP_ARROW'),
        }),
    ])
    _clean()


def test_step_snap_with_held_keys_rows():
    """J held: every Move / Rotate / Scale drag takes its step snapping from snap_align.stepping."""
    hold = _mod("operators.hold")
    snap_align = _mod("operators.snap_align")
    manip_rotate = _mod("operators.manip_rotate")

    def j_held():
        ts = bpy.context.scene.tool_settings
        hold.end_all(ts)
        hold.begin(ts, "step")
        return ts
    try:
        run_rows([
            ("Step snap with J held", "operators.snap_align.stepping", j_held, {
                "Rotate manipulator drag": lambda ts: manip_rotate.snap_kinds(ts),
                "Scale manipulator drag": lambda ts: snap_align.step_snap_mode(ts, 'RESIZE'),
                "component Scale drag (middle mouse)": Static(
                    _mod("operators.component_scale").ALLSET_OT_component_scale._update),
                "live-surface Move drag": Static(_mod("operators.live_translate").ALLSET_OT_live_translate._update),
            }),
        ])
    finally:
        hold.end_all(bpy.context.scene.tool_settings)


def test_connect_face_block_rows():
    """Edit Mesh > Connect and Mesh Tools > Connect on a 2 x 2 face block: menu and Shift+right-click marking menu."""
    import test_connect_faces_one_rule as cf

    def entry(run):
        return lambda _ob: run()
    run_rows([
        ("Edit Mesh > Connect (face block)", "operators.poly_connect.connect", lambda: cf._cube(True),
         {name: entry(run) for name, run in cf.EDIT.items()}),
        ("Mesh Tools > Connect (face block)", "operators.poly_connect.tool_face_edges", lambda: cf._cube(True),
         {name: entry(run) for name, run in cf.TOOL.items()}),
    ])


def test_blend_weight_keys_rows():
    """Set Blend Shape Target Weight Keys (the Key menu sets no key, like Maya 2026) and Channel Box Key Selected on
    a weight row (keys the weight)."""
    def blend_cube():
        ob = _picked_cube()
        ob.shape_key_add(name="Basis")
        ob.shape_key_add(name="smile")
        cb.set_selected_channels(["bw:smile"])
        return ob
    run_rows([
        ("Set Blend Shape Target Weight Keys (sets no key)", "operators.deformer_order.set_target_weight_keys",
         blend_cube, {
            "Key > Set Blend Shape Target Weight Keys": _menu("Key/Set Blend Shape Target Weight Keys"),
            "operator allset.key_blend_shape_weights": lambda _s: _ok(bpy.ops.allset.key_blend_shape_weights()),
        }),
        ("Key a blend shape target weight", "ui.cb_values.key_blend_weight", blend_cube, {
            "Channel Box Key Selected (weight row)": lambda _s: _ok(bpy.ops.allset.cb_key_selected()),
        }),
    ])
    _clean()


def test_modify_selection_rows():
    """The nodes Modify > Center Pivot / Freeze / Reset act on: menus, Channel Box Freeze, script xform -cp and
    makeIdentity all read the selection list from dag.picked."""
    run_rows([
        ("Nodes a Modify command acts on", "operators.dag.picked", _picked_cube, {
            "Modify > Center Pivot": _menu("Modify/Center Pivot"),
            "Modify > Freeze Transformations": _menu("Modify/Freeze Transformations"),
            "Modify > Reset Transformations": _menu("Modify/Reset Transformations"),
            "Channel Box Freeze > All": lambda _s: _ok(bpy.ops.allset.freeze_transform()),
            "script xform -cp": lambda _s: cmds.xform(cp=True),
            "script makeIdentity -apply": lambda _s: cmds.makeIdentity(apply=True),
            "script makeIdentity": lambda _s: cmds.makeIdentity(),
        }),
    ])
    _clean()


def test_skin_weight_held_and_heat_map_rows():
    """A skin weight with every other influence held, and on a Heat Map skin: Component Editor cell and script
    skinPercent -tv reach skin_set_weight.share (the rule) and Bind Skin stores the bind method it reads."""
    import test_skin_hold_bind_one_rule as sh
    import test_skin_weight_one_rule as sk

    def held():
        ob = sk._scene(start=(0.5, 0.5, 0.0))
        for n in ("joint2", "joint3"):
            ob.vertex_groups[n].lock_weight = True
        return ob

    def entry(fn):
        return lambda ob: fn(ob, 0, "joint1", 0.3)
    run_rows([
        ("Skin weight, other influences held", "operators.skin_set_weight.share", held, {
            "Component Editor Smooth Skins cell": entry(sk.component_editor),
            "script skinPercent -tv": entry(sk.script),
        }),
        ("Skin weight, Heat Map skin", "operators.skin_set_weight._end_shares", sh._heat_map, {
            "Component Editor Smooth Skins cell": entry(sk.component_editor),
            "script skinPercent -tv": entry(sk.script),
        }),
    ])


def test_connect_mixed_pick_rows():
    """Edit Mesh > Connect and Mesh Tools > Connect with an edge and a face picked: menus and marking menu items ask
    poly_connect.pick_kind what is picked."""
    import test_connect_faces_one_rule as cf
    import test_connect_picks_one_rule as cp

    def entry(run):
        def go(_ob):
            try:
                run()
            except RuntimeError:
                pass
        return go
    run_rows([
        ("Connect on an edge and a face", "operators.poly_connect.pick_kind",
         lambda: cp._scene([cp.FRONT_TR], True), {name: entry(run) for name, run in {**cf.EDIT, **cf.TOOL}.items()}),
    ])


def test_pick_walk_nothing_selected_rows():
    """Walk in / out with nothing selected (selects the first top-level node): both keys through pickwalk.walk."""
    def nothing_picked():
        _clean()
        grp = bpy.data.objects.new("group1", None)
        bpy.context.scene.collection.objects.link(grp)
        cube = _cube()
        cube.parent = grp
        for ob in bpy.context.view_layer.objects:
            ob.select_set(False)
        return grp
    run_rows([
        ("Pick walk in / out, nothing selected", "operators.pickwalk.walk", nothing_picked, {
            "Ctrl+Page Up (walk in)": _key("Object Mode", 'PAGE_UP', ctrl=True),
            "Ctrl+Page Down (walk out)": _key("Object Mode", 'PAGE_DOWN', ctrl=True),
        }),
    ])
    _clean()


def test_scale_step_rows():
    """Scale tool Step Snap: the Scale manipulator drag and the component Scale drag step through
    manip_scale.step_factor."""
    from types import SimpleNamespace
    ms = _mod("operators.manip_scale")

    def drag(_state):
        op = SimpleNamespace(_press=(0.0, 0.0), _mode='AXIS', _dir=(1.0, 0.0), _len=100.0, _depth0=1.0,
                             _depth_tip=1.0, _snap='ABSOLUTE', _starts=(1.0, 1.0, 1.0), _channels=(True, False, False),
                             _clamp=False)
        ms.drag_factors(op, 40.0, 0.0)
    run_rows([
        ("Scale step snap", "operators.manip_scale.step_factor", _picked_cube, {
            "Scale manipulator drag": drag,
            "component Scale drag (middle mouse)": Static(
                _mod("operators.component_scale").ALLSET_OT_component_scale._update),
        }),
    ])
    _clean()


def test_layer_plug_edit_rows():
    """The curve a script keyframe -edit on pCube1.tx edits (animation layers: the selected unlocked layer, else
    BaseAnimation): key_nodes.plug_curve."""
    def tx_keyed():
        ob = _picked_cube()
        for t, v in ((1, 0.0), (10, 10.0)):
            ob.location[0] = v
            ob.keyframe_insert("location", index=0, frame=t)
        return ob
    run_rows([
        ("Curve a script keyframe -edit on an attribute edits", "operators.key_nodes.plug_curve", tx_keyed, {
            "script keyframe -e -vc": lambda _s: cmds.keyframe("pCube1.tx", e=True, t=(10, 10), vc=5),
            "script keyframe -e -tc": lambda _s: cmds.keyframe("pCube1.tx", e=True, t=(10, 10), r=True, tc=2),
        }),
    ])
    _clean()

def _curve_cvs_picked():
    """A NURBS curve in Edit Mode with two of its five CVs picked."""
    _clean()
    data = bpy.data.curves.new("curveShape1", 'CURVE')
    data.dimensions = '3D'
    sp = data.splines.new('NURBS')
    sp.points.add(4)
    for i, p in enumerate(sp.points):
        p.co = (float(i), 0.0, float(i % 2), 1.0)
        p.select = i in (1, 2)
    ob = bpy.data.objects.new("curve1", data)
    bpy.context.scene.collection.objects.link(ob)
    _pick(ob)
    bpy.ops.object.mode_set(mode='EDIT')
    return ob


def _rows_deformer_points():
    ow = _mod("operators.option_windows")

    def box(path):
        return lambda _s: _ok(ow.run(ow.find_path(path), bpy.context, {}))

    nonlinear = {f"Deform > Nonlinear > {k}": _menu(f"Deform/Nonlinear/{k}")
                 for k in ("Bend", "Flare", "Sine", "Squash", "Twist", "Wave")}
    return [
        ("Points a new deformer takes (curve CVs)", "operators.deform_points.points", _curve_cvs_picked, {
            "Deform > Lattice": _menu("Deform/Lattice"),
            "Deform > Lattice option box": box("Deform/Lattice"),
            "shelf Create Lattice": _shelf("Create Lattice"),
            "Deform > Cluster": _menu("Deform/Cluster"),
            "shelf Create Cluster": _shelf("Create Cluster"),
            "Deform > Nonlinear > Bend option box": box("Deform/Nonlinear/Bend"),
            **nonlinear,
        }),
    ]


def test_deformer_points_rows():
    run_rows(_rows_deformer_points())



def test_scale_tool_step_snap_start_rows():
    """The Scale tool's Step Snap mode (Absolute until one is picked) and step value: every stepped scale reads them
    from snap_align.step_kind and manip_scale.tool_step."""
    hold = _mod("operators.hold")
    snap_align = _mod("operators.snap_align")
    manip_scale = _mod("operators.manip_scale")
    component_scale = _mod("operators.component_scale")

    def fresh():
        ts = bpy.context.scene.tool_settings
        hold.end_all(ts)
        bpy.context.scene.pop(snap_align.STEP_PROP, None)
        ts.use_snap = False
        return ts

    def j_held(ts):
        hold.begin(ts, "step")
        try:
            return snap_align.step_snap_mode(ts, 'RESIZE')
        finally:
            hold.end(ts, "step")
    try:
        run_rows([
            ("Scale tool Step Snap mode", "operators.snap_align.step_kind", fresh, {
                "Scale options marking menu > Snap Scale": _marking("OPT_SCALE", "E"),
                "J held (Scale manipulator drag)": j_held,
                "component Scale drag (middle mouse)": Static(component_scale.ALLSET_OT_component_scale._update),
            }),
            ("Scale tool step value", "operators.manip_scale.tool_step", fresh, {
                "Scale manipulator drag": Static(manip_scale.ALLSET_OT_manip_scale._invoke),
                "component Scale drag (middle mouse)": Static(component_scale.ALLSET_OT_component_scale._update),
            }),
        ])
    finally:
        fresh()


def test_deformer_command_points_rows():
    """The script commands lattice, cluster, nonLinear, sculpt and wire take their points where the Deform menu
    takes them: deform_points.points (the named components or objects, else the selection)."""
    def cube_and_curve():
        _clean()
        ob = _cube()
        data = bpy.data.curves.new("curveShape1", 'CURVE')
        data.dimensions = '3D'
        sp = data.splines.new('POLY')
        sp.points.add(1)
        sp.points[0].co = (-2.0, 0.0, 1.0, 1.0)
        sp.points[1].co = (2.0, 0.0, 1.0, 1.0)
        curve = bpy.data.objects.new("curve1", data)
        bpy.context.scene.collection.objects.link(curve)
        _pick(ob)
        return ob
    run_rows([
        ("Points a new deformer takes (script commands)", "operators.deform_points.points", cube_and_curve, {
            "Deform > Lattice": _menu("Deform/Lattice"),
            "script lattice": lambda _s: cmds.lattice("pCube1.vtx[0:3]", oc=True),
            "script cluster": lambda _s: cmds.cluster("pCube1.vtx[0:3]"),
            "script nonLinear -type bend": lambda _s: cmds.nonLinear("pCube1.vtx[0:3]", type="bend"),
            "script nonLinear -type wave": lambda _s: cmds.nonLinear("pCube1", type="wave"),
            "script sculpt": lambda _s: cmds.sculpt("pCube1.vtx[0:3]", oc=True),
            "script wire": lambda _s: cmds.wire("pCube1", w="curve1"),
            "script lattice (selection)": lambda _s: cmds.lattice(oc=True),
        }),
    ])
    _clean()


def _then_timer(entry, timer):
    """``entry``, then the timer it registered, run now (a headless Blender runs no timers): File > New Scene opens
    the new file once the operator has finished."""
    def run(state):
        entry(state)
        assert bpy.app.timers.is_registered(timer), "no new scene timer"
        bpy.app.timers.unregister(timer)
        timer()
    return run


def _rows_more():
    first_start = _mod("first_start")

    def object_mode_cube():
        ob = _picked_cube()
        bpy.context.window_manager.allset_mm_target = ""
        return ob

    return [
        ("Group", "operators.group.make_group", _two_cubes, {
            "Edit > Group": _menu("Edit/Group"),
            "Ctrl+G": _key("Object Mode", 'G', ctrl=True),
            "script group": lambda _s: cmds.group("pCube1", "pCube2"),
        }),
        ("Component type (Vertex)", "operators.mode_selection.switch", object_mode_cube, {
            "F9": _key("Object Non-modal", 'F9'),
            "Select > Components > Vertex": _menu("Select/Components/Vertex"),
            "RMB marking menu (mesh) Vertex": _marking("RMB_MESH", "W"),
        }),
        # last: a new scene leaves a headless Blender's context without a window
        ("New Scene", "first_start.load_new_scene", lambda: None, {
            "File > New Scene": _then_timer(_menu("File/New Scene"), first_start._open_layout),
            "Ctrl+N": _then_timer(_key("Window", 'N', ctrl=True), first_start._open_layout),
            "script file -new": lambda _s: cmds.file(new=True, f=True),
        }),
    ]


def test_group_component_and_new_scene_rows():
    run_rows(_rows_more())




def test_move_rotate_step_snap_rows():
    """The Move and Rotate tools' Step Snap mode (Absolute until one is picked, kept through Off): every toggle, J
    held and the Move manipulator drag read it from snap_align.step_kind; Reset Tool sets it back through
    snap_align.reset_step_snap."""
    hold = _mod("operators.hold")
    snap_align = _mod("operators.snap_align")
    manip_move = _mod("operators.manip_move")
    tool_settings = _mod("ui.tool_settings")

    def fresh():
        ts = bpy.context.scene.tool_settings
        hold.end_all(ts)
        bpy.context.scene.pop(snap_align.STEP_PROP, None)
        ts.use_snap = False
        return ts

    def j_held(kind):
        def run(ts):
            hold.begin(ts, "step")
            try:
                return snap_align.step_snap_mode(ts, kind)
            finally:
                hold.end(ts, "step")
        return run

    def in_window(entry):
        # a test before this one opened a new file: a headless context has no window then
        def run(ts):
            with bpy.context.temp_override(window=bpy.context.window_manager.windows[0]):
                return entry(ts)
        return run

    def discrete_move(_ts):
        action = menus.OPT_MOVE.radial["E"][1].radial["E"][1]
        assert modal.run_action(bpy.context, action) & {'FINISHED'}

    def reset(kind):
        return lambda _ts: tool_settings.reset_maya_options(bpy.context, kind)
    try:
        run_rows([
            ("Move / Rotate tool Step Snap mode", "operators.snap_align.step_kind", fresh, {
                "Move options marking menu > Snap > Discrete Move": in_window(discrete_move),
                "Rotate options marking menu > Discrete Rotate": in_window(_marking("OPT_ROTATE", "SE")),
                "J held (Move manipulator drag)": j_held('TRANSLATE'),
                "J held (Rotate manipulator drag)": j_held('ROTATE'),
                "Move manipulator drag (step offset)": Static(manip_move.DragOffset._offset),
                "transform start (tool change, manipulator press)": lambda ts: snap_align.apply_tool(ts, 'ROTATE'),
            }),
            ("Step Snap back to the start mode", "operators.snap_align.reset_step_snap", fresh, {
                "Move Tool Settings > Reset Tool": reset('TRANSLATE'),
                "Rotate Tool Settings > Reset Tool": reset('ROTATE'),
                "Scale Tool Settings > Reset Tool": reset('RESIZE'),
            }),
        ])
    finally:
        fresh()


def test_step_snap_modes_rows():
    """Rotate steps (Relative = the turn, Absolute = the value reached) go through manip_rotate.step_angle; the
    options marking menus' Relative items flip only the snap relative through snap_align.toggle_relative; the Move
    axis leaving World turns its snap relative on through snap_align.follow_move_axis; the extrude manipulator's move
    reads the Move tool's mode from snap_align.step_kind."""
    hold = _mod("operators.hold")
    snap_align = _mod("operators.snap_align")
    settings_follow = _mod("operators.settings_follow")
    manip_rotate = _mod("operators.manip_rotate")
    extrude_manipulator = _mod("ui.extrude_manipulator")

    def fresh():
        ts = bpy.context.scene.tool_settings
        hold.end_all(ts)
        bpy.context.scene.pop(snap_align.STEP_PROP, None)
        bpy.context.scene.transform_orientation_slots[1].type = 'GLOBAL'
        ts.use_snap = False
        return ts

    def object_axis():
        ts = fresh()
        bpy.context.scene.transform_orientation_slots[1].type = 'LOCAL'
        return ts

    def in_window(entry):
        def run(ts):
            with bpy.context.temp_override(window=bpy.context.window_manager.windows[0]):
                return entry(ts)
        return run

    def move_relative_mode(_ts):
        action = next(i[1] for i in menus.OPT_MOVE.radial["E"][1].items if i[0] == "Relative Mode")
        assert modal.run_action(bpy.context, action) & {'FINISHED'}

    def button(mode):
        return lambda _ts: bpy.ops.allset.step_snap('EXEC_DEFAULT', True, kind='TRANSLATE', mode=mode)
    try:
        run_rows([
            ("Rotate tool step (Relative / Absolute)", "operators.manip_rotate.step_angle", fresh, {
                "Rotate manipulator ring drag (LMB / MMB)": Static(manip_rotate.ALLSET_OT_manip_rotate._value),
            }),
            ("Step Snap Relative item", "operators.snap_align.toggle_relative", fresh, {
                "Move options marking menu > Snap > Relative Mode": in_window(move_relative_mode),
                "Rotate options marking menu > Relative": in_window(_marking("OPT_ROTATE", "Relative")),
                "Scale options marking menu > Relative": in_window(_marking("OPT_SCALE", "SE")),
            }),
            ("Move axis other than World: snap relative on", "operators.snap_align.follow_move_axis", object_axis, {
                "axis orientation changed (message bus)": lambda _ts: settings_follow._move_axis(),
                "Move Tool Settings > Step Snap buttons": button('ABSOLUTE'),
                "Move options marking menu > Snap > Discrete Move": in_window(_marking_sub("OPT_MOVE", "E", "E")),
                "transform start (tool change, manipulator press)": lambda ts: snap_align.apply_tool(ts, 'TRANSLATE'),
            }),
            ("Move tool Step Snap mode (extrude manipulator)", "operators.snap_align.step_kind", fresh, {
                "extrude manipulator move drag": Static(extrude_manipulator.ALLSET_OT_extrude_drag._snap),
            }),
        ])
    finally:
        fresh()


def _marking_sub(menu_name, where, sub_where):
    """A radial item of a radial submenu of a marking menu, run the way the marking menu runs it."""
    def run(_state):
        action = getattr(menus, menu_name).radial[where][1].radial[sub_where][1]
        res = modal.run_action(bpy.context, action)
        assert res & {'FINISHED', 'RUNNING_MODAL'}, (menu_name, where, sub_where, res)
    return run


def _curve_cvs_and_wire():
    """curve1 with CVs 1 - 2 picked and curve2 (the wire curve, active), both in Edit Mode: the Wire Tool's order."""
    ob = _curve_cvs_picked()
    bpy.ops.object.mode_set(mode='OBJECT')
    data = bpy.data.curves.new("curveShape2", 'CURVE')
    sp = data.splines.new('POLY')
    sp.points.add(1)
    sp.points[0].co = (-1.0, 0.0, 1.0, 1.0)
    sp.points[1].co = (5.0, 0.0, 1.0, 1.0)
    for p in sp.points:
        p.select = False
    curve2 = bpy.data.objects.new("curve2", data)
    bpy.context.scene.collection.objects.link(curve2)
    _pick(ob, curve2)
    bpy.ops.object.mode_set(mode='EDIT')
    return ob


def test_wire_sculpt_curve_rows():
    """Wire and Sculpt on a curve's CVs: every entry takes the points from deform_points.points and gives the node
    its shape through nonlinear_math.add_node (the shape key the other deformers on CVs use)."""
    ow = _mod("operators.option_windows")

    def box(path):
        return lambda _s: _ok(ow.run(ow.find_path(path), bpy.context, {}))

    def script(f):
        def run(_s):
            bpy.ops.object.mode_set(mode='OBJECT')
            f()
        return run
    entries = {
        "Deform > Wire": _menu("Deform/Wire"),
        "Deform > Wire option box": box("Deform/Wire"),
        "script wire": script(lambda: cmds.wire("curve1.cv[1:2]", w="curve2")),
        "Deform > Sculpt": _menu("Deform/Sculpt"),
        "Deform > Sculpt option box": box("Deform/Sculpt"),
        "script sculpt": script(lambda: cmds.sculpt("curve1.cv[1:2]")),
    }
    win = bpy.context.window_manager.windows[0]
    with bpy.context.temp_override(window=win, screen=win.screen):        # a New Scene row before leaves no window
        run_rows([
            ("Points a new deformer takes (curve CVs, Wire / Sculpt)", "operators.deform_points.points",
             _curve_cvs_and_wire, entries),
            ("Shape of a wire / sculpt on curve CVs", "operators.nonlinear_math.add_node", _curve_cvs_and_wire,
             entries),
        ])
        _clean()


def _cube_points_and_sphere():
    """pCube1 with four points picked, then pSphere1 (the influence / target, active), both in Edit Mode."""
    _clean()
    ob = _cube()
    bpy.ops.mesh.primitive_uv_sphere_add(radius=1.5)
    sph = bpy.context.active_object
    sph.name = "pSphere1"
    for o, picked in ((ob, (0, 1, 2, 3)), (sph, ())):
        for v in o.data.vertices:
            v.select = v.index in picked
        for e in o.data.edges:
            e.select = False
        for f in o.data.polygons:
            f.select = False
    _pick(ob, sph)
    bpy.ops.object.mode_set(mode='EDIT')
    return ob


def _cube_and_curve():
    _clean()
    ob = _cube()
    data = bpy.data.curves.new("curveShape1", 'CURVE')
    sp = data.splines.new('POLY')
    sp.points.add(1)
    sp.points[1].co = (2.0, 0.0, 0.0, 1.0)
    curve = bpy.data.objects.new("curve1", data)
    bpy.context.scene.collection.objects.link(curve)
    _pick(ob, curve)
    return ob


def test_wrap_shrink_wrap_curve_warp_sculpt_rows():
    """Wrap / ShrinkWrap take the picked vertices from deform_points.points (Edit Mode); Curve Warp reads its points
    there too (picked ones make no node); a sculpt in Stretch mode on curve CVs moves them by stretch_local, the
    rule the Geometry Nodes sculpt on a mesh is built from."""
    ow = _mod("operators.option_windows")

    def box(path):
        return lambda _s: _ok(ow.run(ow.find_path(path), bpy.context, {}))

    def script(f):
        def run(_s):
            bpy.ops.object.mode_set(mode='OBJECT')
            f()
        return run
    win = bpy.context.window_manager.windows[0]
    with bpy.context.temp_override(window=win, screen=win.screen):        # a New Scene row before leaves no window
        run_rows([
            ("Points a new deformer takes (picked vertices, Wrap / ShrinkWrap)", "operators.deform_points.points",
             _cube_points_and_sphere, {
                 "Deform > Wrap": _menu("Deform/Wrap"),
                 "Deform > Wrap option box": box("Deform/Wrap"),
                 "Deform > ShrinkWrap": _menu("Deform/ShrinkWrap"),
                 "Deform > ShrinkWrap option box": box("Deform/ShrinkWrap"),
             }),
            ("Points a new deformer takes (Curve Warp)", "operators.deform_points.points", _cube_and_curve, {
                "Deform > Curve Warp": _menu("Deform/Curve Warp"),
            }),
            ("Sculpt Stretch point rule", "operators.tension_solidify_sculpt_nodes.stretch_local", _curve_cvs_picked, {
                "Deform > Sculpt": _menu("Deform/Sculpt"),
                "Deform > Sculpt option box": box("Deform/Sculpt"),
                "script sculpt": script(lambda: cmds.sculpt("curve1.cv[1:2]")),
            }),
        ])
        _clean()


def _cube_and_sphere():
    """pCube1, then pSphere1 (the target, active), whole objects."""
    _clean()
    ob = _cube()
    bpy.ops.mesh.primitive_uv_sphere_add(radius=1.5)
    sph = bpy.context.active_object
    sph.name = "pSphere1"
    _pick(ob, sph)
    return ob


def _shrink_wrapped_and_cube():
    """pCube1 shrink-wrapped onto pSphere1 (Toward Inner Object), then pCube2 and pSphere1 picked."""
    ob = _cube_and_sphere()
    sph = bpy.context.active_object
    _ok(bpy.ops.allset.menu_item(item="Deform/ShrinkWrap"))
    other = _cube("pCube2", x=3.0)
    _pick(other, sph)
    return ob


def _points_left_in_edit():
    """pCube1 in Edit Mode with four points picked, then pSphere1 picked (active) in Object Mode."""
    _clean()
    bpy.ops.mesh.primitive_uv_sphere_add(radius=1.5)
    sph_ob = bpy.context.active_object
    sph_ob.name = "pSphere1"
    ob = _cube()
    for v in ob.data.vertices:
        v.select = v.index in (0, 1, 2, 3)
    for e in ob.data.edges:
        e.select = False
    for f in ob.data.polygons:
        f.select = False
    _pick(ob)
    bpy.ops.object.mode_set(mode='EDIT')
    sph_ob.select_set(True)
    bpy.context.view_layer.objects.active = sph_ob
    return ob


def test_shrink_wrap_proximity_wrap_rows():
    """ShrinkWrap (every projection; here the toward-centre ones) is made by shrink_wrap_nodes.add from the menu, the
    option box and Add surfaces; Proximity Wrap takes the picked vertices
    from deform_points.points; picked vertices left in Edit Mode while the target is picked in Object Mode are read
    by deform_points._picked_left_in_edit for Wrap, ShrinkWrap and Proximity Wrap."""
    ow = _mod("operators.option_windows")

    def box(path, values=None):
        return lambda _s: _ok(ow.run(ow.find_path(path), bpy.context, values or {}))
    win = bpy.context.window_manager.windows[0]
    with bpy.context.temp_override(window=win, screen=win.screen):
        run_rows([
            ("ShrinkWrap toward-centre point rule", "operators.shrink_wrap_nodes.add", _cube_and_sphere, {
                "Deform > ShrinkWrap": _menu("Deform/ShrinkWrap"),
                "Deform > ShrinkWrap option box": box("Deform/ShrinkWrap"),
                "option box Toward Center": box("Deform/ShrinkWrap", {"projection": "Toward Center"}),
                "option box Parallel To Axes, no axis": box("Deform/ShrinkWrap", {"projection": "Parallel To Axes"}),
            }),
            ("ShrinkWrap toward-centre point rule (Add surfaces)", "operators.shrink_wrap_nodes.add",
             _shrink_wrapped_and_cube, {
                 "Deform > ShrinkWrap > Add surfaces": _menu("Deform/ShrinkWrap#2/Add surfaces"),
             }),
            ("Points a new deformer takes (picked vertices, Proximity Wrap)", "operators.deform_points.points",
             _cube_points_and_sphere, {
                 "Deform > Proximity Wrap": _menu("Deform/Proximity Wrap"),
                 "Deform > Proximity Wrap option box": box("Deform/Proximity Wrap"),
             }),
            ("Picked vertices left in Edit Mode, then an object", "operators.deform_points._picked_left_in_edit",
             _points_left_in_edit, {
                 "Deform > Wrap": _menu("Deform/Wrap"),
                 "Deform > ShrinkWrap": _menu("Deform/ShrinkWrap"),
                 "Deform > Proximity Wrap": _menu("Deform/Proximity Wrap"),
             }),
        ])
        _clean()


def _shrink_wrapped():
    """pCube1 shrink-wrapped onto pSphere1 (Toward Inner Object), pCube1 picked, its shrinkWrap1 tab in the AE."""
    ob = _cube_and_sphere()
    _ok(bpy.ops.allset.menu_item(item="Deform/ShrinkWrap"))
    _pick(ob)
    md = ob.modifiers["shrinkWrap1"]
    wm = bpy.context.window_manager
    wm.allset_ae_tab = _mod("ui.ae_nodes").modifier_tab_key(ob, md)
    wm.allset_ae_kind = wm.allset_ae_tab.split(":", 1)[0]
    return ob


def _sw_projection_by_channel_box(ob):
    import types
    md = ob.modifiers["shrinkWrap1"]
    row = types.SimpleNamespace(kind="INPUT", name="maya:projection", mod_type=md.type,
                                nth=_mod("ui.cb_inputs")._nth_of_type(ob, md))
    assert cb.apply_row_entry(row, "Vertex Normals") == 1


def _sw_projection_by_ae(ob):
    ae_rows = _mod("ui.ae_rows")
    i = next(i for i, (_k, a) in enumerate(ae_rows.tab_inputs(ob)) if a.key == "projection")
    setattr(ob, ae_rows.INPUT_TEXT.format(i), "Vertex Normals")


def _proximity_driverless():
    """pCube1 with a Proximity Wrap made on it alone (no driver), then pCube1 and pSphere1 at x 0.2 picked."""
    _clean()
    ob = _cube()
    _pick(ob)
    _ok(bpy.ops.allset.menu_item(item="Deform/Proximity Wrap"))
    bpy.ops.mesh.primitive_uv_sphere_add(radius=1.5, location=(0.2, 0.0, 0.0))
    sph = bpy.context.active_object
    sph.name = "pSphere1"
    _pick(ob, sph)
    return ob


def _proximity_driven():
    """pCube1's proximityWrap1 driven by pSphere1, pSphere1 picked."""
    ob = _proximity_driverless()
    _manage_drivers("Add Selected as Driver")(ob)
    _pick(bpy.data.objects["pSphere1"])
    return ob


def _manage_drivers(text):
    """The AE proximityWrap1 tab's Manage Drivers > ``text``, as its menu draws it."""
    import types

    def run(ob):
        ops = []

        class _Lay:
            def operator(self, idname, text="", **_k):
                props = types.SimpleNamespace()
                ops.append((idname, text, props))
                return props

            def separator(self, **_k):
                pass
        menu = _mod("ui.ae_menus").ALLSET_MT_ae_proximity_drivers
        menu.draw(types.SimpleNamespace(layout=_Lay()),
                  types.SimpleNamespace(allset_proximity_wrap=ob.modifiers["proximityWrap1"]))
        idname, _t, props = next(e for e in ops if e[1] == text)
        mod, name = idname.split(".")
        _ok(getattr(getattr(bpy.ops, mod), name)(**vars(props)))
    return run


def test_shrink_wrap_projection_and_proximity_driver_rows():
    """Every ShrinkWrap projection is the one node shrink_wrap_nodes.add makes (Vertex Normals, Closest and Parallel
    To Axes with an axis on too); a Projection typed on a node in the Channel Box or the Attribute Editor goes through
    shrink_wrap_nodes.set_; a Proximity Wrap's driver is given by deformers.proximity_add_driver from Deform > Proximity
    Wrap (driver picked last), its option box and the Attribute Editor's Manage Drivers > Add Selected as Driver, and
    taken off by deformers.proximity_remove_driver (Remove Selected as Driver)."""
    ow = _mod("operators.option_windows")

    def box(path, values=None):
        return lambda _s: _ok(ow.run(ow.find_path(path), bpy.context, values or {}))
    win = bpy.context.window_manager.windows[0]
    with bpy.context.temp_override(window=win, screen=win.screen):
        run_rows([
            ("ShrinkWrap point rule, every projection", "operators.shrink_wrap_nodes.add", _cube_and_sphere, {
                "option box Vertex Normals": box("Deform/ShrinkWrap", {"projection": "Vertex Normals"}),
                "option box Closest": box("Deform/ShrinkWrap", {"projection": "Closest"}),
                "option box Parallel To Axes, Along Z": box("Deform/ShrinkWrap", {"projection": "Parallel To Axes",
                                                                                  "along_z": True}),
                "option box Toward Center, Bounding Box Center": box("Deform/ShrinkWrap", {
                    "projection": "Toward Center", "bounding_box_center": True}),
            }),
            ("ShrinkWrap attribute change on a node", "operators.shrink_wrap_nodes.set_", _shrink_wrapped, {
                "Channel Box Projection": _sw_projection_by_channel_box,
                "Attribute Editor Projection": _sw_projection_by_ae,
            }),
            ("Proximity Wrap driver", "operators.deformers.proximity_add_driver", _proximity_driverless, {
                "Deform > Proximity Wrap (driver picked last)": _menu("Deform/Proximity Wrap"),
                "Deform > Proximity Wrap option box": box("Deform/Proximity Wrap"),
                "AE Manage Drivers > Add Selected as Driver": _manage_drivers("Add Selected as Driver"),
            }),
            ("Proximity Wrap driver taken off", "operators.deformers.proximity_remove_driver", _proximity_driven, {
                "AE Manage Drivers > Remove Selected as Driver": _manage_drivers("Remove Selected as Driver"),
            }),
        ])
        _clean()


def _sw_axes_by_channel_box(ob):
    import types
    md = ob.modifiers["shrinkWrap1"]
    for key, text in (("projection", "Parallel To Axes"), ("alongX", "on"), ("alongZ", "on")):
        row = types.SimpleNamespace(kind="INPUT", name="maya:" + key, mod_type=md.type,
                                    nth=_mod("ui.cb_inputs")._nth_of_type(ob, md))
        assert cb.apply_row_entry(row, text) == 1


def _sw_reverse_by_ae(ob):
    ae_rows = _mod("ui.ae_rows")
    for key in ("reverse", "bidirectional"):
        i = next(i for i, (_k, a) in enumerate(ae_rows.tab_inputs(ob)) if a.key == key)
        setattr(ob, ae_rows.INPUT_ON.format(i), True)


def test_shrink_wrap_axes_reverse_offset_rows():
    """Parallel To Axes with several axes on, Reverse with Bidirectional and Offset are the one node
    shrink_wrap_nodes.add makes from the option box; the same values typed on a node in the Channel Box or the
    Attribute Editor go through shrink_wrap_nodes.set_."""
    ow = _mod("operators.option_windows")

    def box(values):
        return lambda _s: _ok(ow.run(ow.find_path("Deform/ShrinkWrap"), bpy.context, values))
    win = bpy.context.window_manager.windows[0]
    with bpy.context.temp_override(window=win, screen=win.screen):
        run_rows([
            ("ShrinkWrap axes sum, Reverse + Bidirectional, Offset", "operators.shrink_wrap_nodes.add",
             _cube_and_sphere, {
                 "option box Parallel To Axes, Along X + Z": box({"projection": "Parallel To Axes", "along_x": True,
                                                                  "along_z": True}),
                 "option box Reverse + Bidirectional": box({"reverse": True, "bidirectional": True}),
                 "option box Closest, Offset": box({"projection": "Closest", "offset": 0.2}),
             }),
            ("ShrinkWrap axes / Reverse change on a node", "operators.shrink_wrap_nodes.set_", _shrink_wrapped, {
                "Channel Box Parallel To Axes, Along X + Z": _sw_axes_by_channel_box,
                "Attribute Editor Reverse + Bidirectional": _sw_reverse_by_ae,
            }),
        ])
        _clean()


# --- one lattice on two objects: one ffd node ------------------------------------------------------------------------

def test_lattice_on_two_objects_rows():
    """Deform > Lattice on pCube1 + pCube2 is one ffd1 (operators.deformers._lattice); a value typed for ffd1 and its
    Attribute Editor Delete reach every modifier of the node through operators.deformers.node_modifiers."""
    import types
    ae_nodes = _mod("ui.ae_nodes")
    ae_rows = _mod("ui.ae_rows")
    cb_inputs = _mod("ui.cb_inputs")
    ow = _mod("operators.option_windows")

    def _data_cube(name, x):
        me = bpy.data.meshes.new(name)
        bm = bmesh.new()
        bmesh.ops.create_cube(bm, size=2.0)
        bm.to_mesh(me)
        bm.free()
        ob = bpy.data.objects.new(name, me)
        ob.location.x = x
        bpy.context.scene.collection.objects.link(ob)
        return ob

    def two_cubes():
        _clean()
        a, b = _data_cube("pCube1", 0.0), _data_cube("pCube2", 3.0)
        _pick(a, b)
        return a, b

    def two_cubes_lattice():
        a, b = two_cubes()
        _ok(bpy.ops.allset.deformer(kind='LATTICE'))
        return a, b, bpy.data.objects["ffd1Lattice"]

    def cb_row(s):
        a, _b, _lat = s
        _pick(a)
        md = a.modifiers["ffd1"]
        row = types.SimpleNamespace(kind="INPUT", name="maya:envelope", mod_type=md.type,
                                    nth=cb_inputs._nth_of_type(a, md))
        assert cb.apply_row_entry(row, "0.5") == 1

    def _tab(ob):
        _pick(ob)
        key = next(k for k, label, _t in ae_nodes.tabs(ob) if label == "ffd1")
        wm = bpy.context.window_manager
        wm.allset_ae_tab, wm.allset_ae_kind = key, key.split(":", 1)[0]
        return key

    def ae_field(s):
        _tab(s[2])
        setattr(s[2], ae_rows.INPUT_TEXT.format(0), "0.5")

    def ae_delete(s):
        lat = s[2]
        _ok(bpy.ops.allset.ae_modifier(modifier=_tab(lat), action='REMOVE'))

    # the window context the other deformer rows run in (a headless test run can leave none behind)
    win = bpy.context.window_manager.windows[0]
    with bpy.context.temp_override(window=win, screen=win.screen):
        run_rows([
            ("Lattice on two objects", "operators.deformers._lattice", two_cubes, {
                "Deform > Lattice": _menu("Deform/Lattice"),
                "Deform > Lattice option box": lambda _s: ow.run(ow.find_path("Deform/Lattice"), bpy.context, {}),
                "script lattice": lambda _s: cmds.lattice("pCube1", "pCube2", oc=True),
            }),
            ("Deformer node on two objects", "operators.deformers.node_modifiers", two_cubes_lattice, {
                "Channel Box INPUTS row on pCube1": cb_row,
                "Attribute Editor field on ffd1Lattice": ae_field,
                "Attribute Editor Delete on ffd1Lattice": ae_delete,
            }),
        ])


def test_ae_deformer_attribute_drag_rows():
    """A kit deformer's Maya attribute dragged in the Attribute Editor (Ctrl+drag on its field) is written by
    cb_inputs._row_write, like the value typed in the field and the Channel Box INPUTS row."""
    import types
    import test_ae_deformer_drag_one_rule as dd
    ae_rows = _mod("ui.ae_rows")

    def cube_ffd():
        _clean()
        return dd._scene("ffd")

    def ae_drag(s):
        ob, _md = s
        assert dd._drag(dd._field(ob, 0), dd.PIXELS)[0] == {'FINISHED'}

    def ae_typed(s):
        ob, _md = s
        setattr(ob, ae_rows.INPUT_TEXT.format(0), "1.3")

    def cb_row(s):
        _ob, md = s
        row = types.SimpleNamespace(kind="INPUT", name="maya:envelope", mod_type=md.type, nth=0)
        assert cb.apply_row_entry(row, "1.3") == 1

    with dd._view3d():
        run_rows([
            ("Deformer node attribute drag (AE)", "ui.cb_inputs._row_write", cube_ffd, {
                "Attribute Editor Ctrl+drag": ae_drag,
                "Attribute Editor field": ae_typed,
                "Channel Box INPUTS row": cb_row,
            }),
        ])
        _clean()


def test_deformer_node_key_rows():
    """A key, Auto Key, Delete / Mute Selected and Break Connections on an attribute of a deformer node on two
    objects (one ffd1 on pCube1 and pCube2) act on the node's modifier on every object, through
    cb_values.input_owners."""
    import test_node_key_two_objects_one_rule as nk

    def scene():
        _clean()
        return nk._scene()[0]

    def keyed():
        _clean()
        return nk._keyed_both()[0]

    def auto(entry):
        def run(cubes):
            bpy.context.scene.frame_set(10)
            bpy.context.scene.allset_auto_key = True
            try:
                entry(cubes)
            finally:
                bpy.context.scene.allset_auto_key = False
        return run

    keys = dict(nk.KEY_ENTRIES)
    keys["Key > Set Key on Animated"] = _menu("Key/Set Key on Animated", view3d=True)
    edits = {
        "Channel Box Mute Selected": lambda _s: _ok(bpy.ops.allset.cb_mute(mute=True)),
        "Channel Box Delete Selected": lambda _s: _ok(bpy.ops.allset.cb_delete_keys()),
        "Channel Box Break Connections": lambda _s: _ok(bpy.ops.allset.cb_break_connections()),
    }
    edits.update({f"Auto Key: {name}": auto(e) for name, e in nk.AUTO_KEY_ENTRIES.items()})
    win = bpy.context.window_manager.windows[0]
    with bpy.context.temp_override(window=win, screen=win.screen):
        run_rows([
            ("Deformer node attribute key", "ui.cb_values.input_owners", scene, keys),
            ("Deformer node attribute animation", "ui.cb_values.input_owners", keyed, edits),
        ])
    _clean()


def test_shrink_wrap_closest_if_no_intersection_rows():
    """ShrinkWrap's Closest If No Intersection is set by shrink_wrap_nodes.set_ from the option box (a new node), the
    Channel Box INPUTS row and the Attribute Editor field (a node made with it off)."""
    import types
    ow = _mod("operators.option_windows")
    ae_rows = _mod("ui.ae_rows")

    def box(_s):
        _ok(ow.run(ow.find_path("Deform/ShrinkWrap"), bpy.context, {"closest_if_no_intersection": True}))

    def cb_row(ob):
        md = ob.modifiers["shrinkWrap1"]
        row = types.SimpleNamespace(kind="INPUT", name="maya:closestIfNoIntersection", mod_type=md.type,
                                    nth=_mod("ui.cb_inputs")._nth_of_type(ob, md))
        assert cb.apply_row_entry(row, "on") == 1

    def ae_field(ob):
        i = next(i for i, (_k, a) in enumerate(ae_rows.tab_inputs(ob)) if a.key == "closestIfNoIntersection")
        setattr(ob, ae_rows.INPUT_ON.format(i), True)

    win = bpy.context.window_manager.windows[0]
    with bpy.context.temp_override(window=win, screen=win.screen):
        run_rows([
            ("ShrinkWrap Closest If No Intersection", "operators.shrink_wrap_nodes.set_", _cube_and_sphere, {
                "Deform > ShrinkWrap option box": box,
            }),
            ("ShrinkWrap Closest If No Intersection on a node", "operators.shrink_wrap_nodes.set_", _shrink_wrapped, {
                "Channel Box INPUTS row": cb_row,
                "Attribute Editor field": ae_field,
            }),
        ])


def test_deformer_node_one_curve_rows():
    """A deformer node on two objects (one ffd1 on pCube1 and pCube2) has one curve per attribute: an edit of its
    copy on either cube (a Graph Editor key move or Delete, Channel Box Cut / Paste Selected) reaches
    node_curves.sync, which gives the other cube the same curve; Copy Selected names it once (node_curves.copies)."""
    import test_node_key_two_objects_one_rule as nk
    import test_node_one_curve_one_rule as oc

    def keyed():
        _clean()
        return oc._keyed()[0]

    def move(cubes):
        fc = nk._curves(cubes)[1]
        fc.keyframe_points[1].co.y = 0.6
        fc.update()
        oc._update()

    def delete(cubes):
        fc = nk._curves(cubes)[1]
        for kp in fc.keyframe_points:
            kp.select_control_point = kp.co.x > 5
        assert oc.graph_key_edits.delete_selected(oc._graph([fc])) == 1
        oc._update()

    def paste(_cubes):
        _ok(bpy.ops.allset.cb_clipboard(action="COPY"))
        _ok(bpy.ops.allset.cb_clipboard(action="PASTE"))

    win = bpy.context.window_manager.windows[0]
    with bpy.context.temp_override(window=win, screen=win.screen):
        run_rows([
            ("Deformer node attribute curve edit", "operators.node_curves.sync", keyed, {
                "Graph Editor key move (pCube2 picked)": move,
                "Graph Editor Delete key (pCube2 picked)": delete,
                "Channel Box Cut Selected": lambda _c: _ok(bpy.ops.allset.cb_clipboard(action="CUT")),
                "Channel Box Paste Selected": paste,
            }),
            ("Deformer node attribute curve copy", "operators.node_curves.copies", keyed, {
                "Channel Box Copy Selected": lambda _c: _ok(bpy.ops.allset.cb_clipboard(action="COPY")),
            }),
        ])
    _clean()


def test_shrink_wrap_offset_on_a_node_rows():
    """ShrinkWrap's Offset typed on a node in the Channel Box INPUTS row or the Attribute Editor field goes through
    shrink_wrap_nodes.set_ (the node then puts a place on an edge on the same face every run)."""
    import types
    ae_rows = _mod("ui.ae_rows")

    def cb_row(ob):
        md = ob.modifiers["shrinkWrap1"]
        row = types.SimpleNamespace(kind="INPUT", name="maya:offset", mod_type=md.type,
                                    nth=_mod("ui.cb_inputs")._nth_of_type(ob, md))
        assert cb.apply_row_entry(row, "0.2") == 1

    def ae_field(ob):
        i = next(i for i, (_k, a) in enumerate(ae_rows.tab_inputs(ob)) if a.key == "offset")
        setattr(ob, ae_rows.INPUT_TEXT.format(i), "0.2")

    win = bpy.context.window_manager.windows[0]
    with bpy.context.temp_override(window=win, screen=win.screen):
        run_rows([
            ("ShrinkWrap Offset on a node", "operators.shrink_wrap_nodes.set_", _shrink_wrapped, {
                "Channel Box INPUTS row": cb_row,
                "Attribute Editor field": ae_field,
            }),
        ])
    _clean()


def test_script_deformer_node_attribute_rows():
    """The script commands reach a deformer node's attribute (ffd1.envelope on one ffd1 on pCube1 and pCube2) through
    the Channel Box INPUTS owners: the node by its name (cb_inputs.input_node), a value written like a value typed in
    the row (cb_values.set_value), a key on every object of the node (cb_values.input_owners), a cut by the cutKey
    owner (key_scope.cut_channels)."""
    import test_cmds_deformer_attrs_one_rule as cd
    import test_node_key_two_objects_one_rule as nk

    def scene():
        _clean()
        return nk._scene()[0]

    def keyed():
        _clean()
        return cd._keyed(cd._key_by_cb)[0]

    def cb_type(cubes):
        nk._type_cb(cubes, "0.4")

    script = {
        "getAttr ffd1.envelope": lambda _c: cmds.getAttr("ffd1.envelope"),
        "setAttr ffd1.envelope": lambda _c: cmds.setAttr("ffd1.envelope", 0.4),
        "setKeyframe ffd1.envelope": lambda _c: cmds.setKeyframe("ffd1.envelope"),
        "setKeyframe -at envelope ffd1": lambda _c: cmds.setKeyframe("ffd1", at="envelope"),
        "keyframe -q ffd1.envelope": lambda _c: cmds.keyframe("ffd1.envelope", q=True, kc=True),
        "cutKey ffd1.envelope": lambda _c: cmds.cutKey("ffd1.envelope"),
        "listAttr ffd1": lambda _c: cmds.listAttr("ffd1"),
        "select ffd1": lambda _c: cmds.select("ffd1"),
    }
    win = bpy.context.window_manager.windows[0]
    with bpy.context.temp_override(window=win, screen=win.screen):
        run_rows([
            ("Deformer node by name (script)", "ui.cb_inputs.input_node", scene, script),
            ("Deformer node attribute value", "ui.cb_values.set_value", scene, {
                "Channel Box typed value": cb_type,
                "setAttr ffd1.envelope": script["setAttr ffd1.envelope"],
            }),
            ("Deformer node attribute key (script)", "ui.cb_values.input_owners", scene, {
                "Channel Box Key Selected": lambda _c: _ok(bpy.ops.allset.cb_key_selected()),
                "setKeyframe ffd1.envelope": script["setKeyframe ffd1.envelope"],
                "setKeyframe -at envelope ffd1": script["setKeyframe -at envelope ffd1"],
                "setKeyframe -t 5 -v 0.1 ffd1.envelope": lambda _c: cmds.setKeyframe("ffd1.envelope", t=5, v=0.1),
            }),
            ("Deformer node attribute cut", "operators.key_scope.cut_channels", keyed, {
                "Channel Box Delete Selected": lambda _c: _ok(bpy.ops.allset.cb_delete_keys()),
                "cutKey ffd1.envelope": script["cutKey ffd1.envelope"],
            }),
        ])
    _clean()


def test_script_shape_row_key_rows():
    """The script command setKeyframe on a SHAPES channel (pointLight1.intensity), at the current time or with
    -time / -value, keys the row like Channel Box Key Selected: the SHAPES row's own keying (cb_values.keyframe on
    the shape data)."""
    def light():
        _clean()
        for lt in list(bpy.data.lights):
            bpy.data.lights.remove(lt)
        _ok(bpy.ops.allset.create(kind='POINT_LIGHT'))
        ob = bpy.context.view_layer.objects.active
        cb.set_selected_channels(["sh:energy"])
        return ob

    def no_rows(entry):
        def run(ob):
            cb.set_selected_channels([])
            entry(ob)
        return run

    win = bpy.context.window_manager.windows[0]
    with bpy.context.temp_override(window=win, screen=win.screen):
        run_rows([
            ("SHAPES row key (script)", "ui.cb_values.keyframe", light, {
                "Channel Box Key Selected": lambda _ob: _ok(bpy.ops.allset.cb_key_selected()),
                "setKeyframe pointLight1.intensity": no_rows(lambda ob: cmds.setKeyframe(f"{ob.name}.intensity")),
                "setKeyframe -at intensity": no_rows(lambda ob: cmds.setKeyframe(ob.name, at="intensity")),
                "setKeyframe -v 5": no_rows(lambda ob: cmds.setKeyframe(f"{ob.name}.intensity", v=5)),
                "setKeyframe -t 10": no_rows(lambda ob: cmds.setKeyframe(f"{ob.name}.intensity", t=10)),
                "setKeyframe -t 10 -v 5": no_rows(lambda ob: cmds.setKeyframe(f"{ob.name}.intensity", t=10, v=5)),
            }),
        ])
    _clean()


def test_script_deformer_maya_rule_rows():
    """The script commands' Maya rules for a deformer node's attributes have one owner each: the short name
    (deformers.long_name: setAttr, getAttr, setKeyframe -at, keyframe, cutKey), the hard limits setAttr refuses
    (deformers.hard_limits: cmds and the Command Line) and the node's keyable attributes in Maya's order
    (cmds_node_attrs.keyable: listAttr -k, setKeyframe on the node, setKeyframe with the node selected)."""
    import test_cmds_deformer_maya_rules_one_rule as mr
    import test_node_key_two_objects_one_rule as nk
    runner = _mod("command_line.runner")

    def bend():
        _clean()
        return mr._scene("bend")

    def keyed():
        ob, md = bend()
        cmds.setKeyframe("bend1.curvature")
        return ob, md

    def two_cubes():
        _clean()
        return nk._scene()[0]

    def past(run):
        def entry(_s):
            try:
                run()
            except RuntimeError as e:
                assert "past its maximum value" in str(e), e
            else:
                raise AssertionError("no error")
        return entry

    def selected_then_key(_c):
        cmds.select("ffd1")
        assert cmds.setKeyframe() == 4          # envelope, localInfluenceS / T / U

    win = bpy.context.window_manager.windows[0]
    with bpy.context.temp_override(window=win, screen=win.screen):
        run_rows([
            ("Deformer attribute short name (script)", "operators.deformers.long_name", bend, {
                "setAttr bend1.cur": lambda _s: cmds.setAttr("bend1.cur", 20.0),
                "getAttr bend1.cur": lambda _s: cmds.getAttr("bend1.cur"),
                "setKeyframe -at cur bend1": lambda _s: cmds.setKeyframe("bend1", at="cur"),
                "objExists bend1.cur": lambda _s: cmds.objExists("bend1.cur"),
            }),
            ("Deformer attribute short name, keys (script)", "operators.deformers.long_name", keyed, {
                "keyframe -q bend1.cur": lambda _s: cmds.keyframe("bend1.cur", q=True, kc=True),
                "cutKey bend1.cur": lambda _s: cmds.cutKey("bend1.cur"),
            }),
            ("Deformer attribute hard limit (script)", "operators.deformers.hard_limits", bend, {
                "setAttr bend1.envelope 3": past(lambda: cmds.setAttr("bend1.envelope", 3)),
                "setAttr bend1.envelope 0.5": lambda _s: cmds.setAttr("bend1.envelope", 0.5),
                "Command Line setAttr": lambda _s: runner.run('cmds.setAttr("bend1.envelope", 0.5)',
                                                              remember=False),
            }),
            ("Deformer node keyable attributes (script)", "command_line.cmds_node_attrs.keyable", two_cubes, {
                "listAttr -k ffd1": lambda _c: cmds.listAttr("ffd1", k=True),
                "setKeyframe ffd1": lambda _c: cmds.setKeyframe("ffd1"),
                "select ffd1; setKeyframe": selected_then_key,
            }),
        ])
    _clean()


def test_script_more_deformer_maya_rule_rows():
    """The same owners for the nonlinear, wrap, proximityWrap and textureDeformer nodes and for bool / enum
    attributes: the short name (deformers.long_name), the hard limit setAttr refuses, bool 0..1 and enum ranges
    included (deformers.hard_limits: cmds and the Command Line), and listAttr -k in Maya's order
    (cmds_node_attrs.keyable)."""
    import test_cmds_deformer_attrs_more_one_rule as mo
    runner = _mod("command_line.runner")

    def scene(base):
        def make():
            _clean()
            return mo._scene(base)
        return make

    def refused(run, text):
        def entry(_s):
            try:
                run()
            except RuntimeError as e:
                assert text in str(e), e
            else:
                raise AssertionError("no error")
        return entry

    win = bpy.context.window_manager.windows[0]
    with bpy.context.temp_override(window=win, screen=win.screen):
        run_rows([
            ("Nonlinear attribute short name (script)", "operators.deformers.long_name", scene("squash"), {
                "setAttr squash1.mp": lambda _s: cmds.setAttr("squash1.mp", 0.4),
                "getAttr squash1.mp": lambda _s: cmds.getAttr("squash1.mp"),
                "objExists squash1.mp": lambda _s: cmds.objExists("squash1.mp"),
                "setKeyframe -at mp squash1": lambda _s: cmds.setKeyframe("squash1", at="mp"),
            }),
            ("Nonlinear attribute hard limit (script)", "operators.deformers.hard_limits", scene("sine"), {
                "setAttr sine1.wav 0": refused(lambda: cmds.setAttr("sine1.wav", 0), "below its minimum"),
                "setAttr sine1.dropoff 0.5": lambda _s: cmds.setAttr("sine1.dropoff", 0.5),
                "Command Line setAttr": lambda _s: runner.run('cmds.setAttr("sine1.dr", 0.5)', remember=False),
            }),
            ("Bool / enum attribute range (script)", "operators.deformers.hard_limits", scene("shrinkWrap"), {
                "setAttr shrinkWrap1.rev 2": refused(lambda: cmds.setAttr("shrinkWrap1.rev", 2),
                                                     "'shrinkWrap1.reverse' past its maximum value of 1."),
                "setAttr shrinkWrap1.projection 7": refused(lambda: cmds.setAttr("shrinkWrap1.projection", 7),
                                                            "past its maximum value of 4."),
                "Command Line setAttr": lambda _s: runner.run('cmds.setAttr("shrinkWrap1.prj", 2)', remember=False),
            }),
            ("Nonlinear / wrap / texture keyable attributes (script)", "command_line.cmds_node_attrs.keyable",
             scene("wave"), {
                 "listAttr -k wave1": lambda _s: cmds.listAttr("wave1", k=True),
                 "setKeyframe wave1": lambda _s: cmds.setKeyframe("wave1"),
             }),
        ])
    _clean()


# S and Key > Set Key key with -shape 0, like Maya: the transform's channels, never the shape's attributes
ALLOW.update({
    ("Shape attributes keyed with the node", "S"): "Maya keys with -shape 0: the transform's channels only",
    ("Shape attributes keyed with the node", "Key > Set Key"): "Maya keys with -shape 0: the transform's channels "
                                                                "only",
    ("Shape attributes keyed with the node", "setKeyframe -shape 0"): "the transform's channels only",
})


def test_shape_attribute_rows():
    """The shape's keyable attributes keyed with a node have one owner (time_keys.keyable_shape_channels: the
    script command setKeyframe, Key All Keyable; S and Key > Set Key key with -shape 0), and a shape attribute's
    Maya name has one owner (cb_inputs.shape_row: getAttr / setAttr / setKeyframe / objExists on the transform or
    the shape)."""
    def camera():
        _clean()
        assert bpy.ops.allset.create(kind='CAMERA') == {'FINISHED'}
        ob = bpy.context.active_object
        _pick(ob)
        return ob

    def spot():
        _clean()
        assert bpy.ops.allset.create(kind='SPOT_LIGHT') == {'FINISHED'}
        ob = bpy.context.active_object
        _pick(ob)
        return ob

    win = bpy.context.window_manager.windows[0]
    with bpy.context.temp_override(window=win, screen=win.screen):
        run_rows([
            ("Shape attributes keyed with the node", "operators.time_keys.keyable_shape_channels", camera, {
                "script setKeyframe": lambda _ob: cmds.setKeyframe(),
                "script setKeyframe -t 10": lambda _ob: cmds.setKeyframe(t=10),
                "script setKeyframe camera1": lambda ob: cmds.setKeyframe(ob.name),
                "script setKeyframe cameraShape1": lambda ob: cmds.setKeyframe(cmds.shape_of(ob)),
                "Channel Box Key All Keyable": lambda _ob: _ok(bpy.ops.allset.cb_key_all()),
                "S": _key("Object Mode", 'S'),
                "Key > Set Key": _menu("Key/Set Key"),
                "setKeyframe -shape 0": lambda _ob: cmds.setKeyframe(shape=False),
            }),
            ("Shape attribute names (script)", "ui.cb_inputs.shape_row", spot, {
                "getAttr spotLight1.coneAngle": lambda ob: cmds.getAttr(f"{ob.name}.coneAngle"),
                "getAttr spotLightShape1.intensity": lambda ob: cmds.getAttr(f"{cmds.shape_of(ob)}.intensity"),
                "setAttr spotLight1.color": lambda ob: cmds.setAttr(f"{ob.name}.color", 1, 0, 0),
                "setKeyframe spotLight1.dropoff": lambda ob: cmds.setKeyframe(f"{ob.name}.dropoff"),
                "setKeyframe -at shadColor": lambda ob: cmds.setKeyframe(ob.name, at="shadColor"),
                "objExists spotLight1.penumbraAngle": lambda ob: cmds.objExists(f"{ob.name}.penumbraAngle"),
            }),
        ])
    _clean()


def test_key_all_keyable_rows():
    """Key All Keyable keys what the script command setKeyframe keys (time_keys.keyable_attributes), with channels
    picked or not; every light type's keyable shape attributes have the same owner
    (time_keys.keyable_shape_channels)."""
    def picked(kind, keys):
        def setup():
            _clean()
            assert bpy.ops.allset.create(kind=kind) == {'FINISHED'}
            ob = bpy.context.active_object
            _pick(ob)
            cb.set_selected_channels(keys(ob))
            return ob
        return setup

    def key_all(_ob):
        _ok(bpy.ops.allset.cb_key_all())

    win = bpy.context.window_manager.windows[0]
    with bpy.context.temp_override(window=win, screen=win.screen):
        run_rows([
            ("Key All Keyable with channels picked", "operators.time_keys.keyable_attributes",
             picked('CAMERA', lambda _ob: ["tx"]), {
                 "Channel Box Key All Keyable, Translate X picked": key_all,
                 "script setKeyframe": lambda _ob: cmds.setKeyframe(),
             }),
            ("Key All Keyable with channels picked", "operators.time_keys.keyable_attributes",
             picked('CAMERA', lambda ob: cb.shape_keys(ob)[:1]), {
                 "Channel Box Key All Keyable, a SHAPES row picked": key_all,
             }),
        ] + [
            ("Light shape attributes keyed with the node", "operators.time_keys.keyable_shape_channels",
             picked(kind, lambda _ob: []), {
                 f"{kind} script setKeyframe": lambda _ob: cmds.setKeyframe(),
                 f"{kind} script setKeyframe on the shape": lambda ob: cmds.setKeyframe(cmds.shape_of(ob)),
                 f"{kind} Channel Box Key All Keyable": key_all,
             }) for kind in ('POINT_LIGHT', 'DIRECTIONAL_LIGHT', 'AREA_LIGHT', 'SPOT_LIGHT')
        ])
    _clean()


# --- a deformer node picked by name (select ffd1) -------------------------------------------------------------------

def test_picked_deformer_node_rows():
    """The nodes picked beside the object selection have one owner (cb_nodes.set_picked_nodes: the script command
    select, a click on a deformer node's name in the Channel Box INPUTS); with a deformer node leading the selection,
    what the keys key is the node's keyable attributes (cmds_node_attrs.keyable: setKeyframe, S, Key > Set Key, Key All
    Keyable), and typing on its Channel Box rows writes the INPUTS row's value (cb_inputs._row_write, like setAttr)."""
    cb_inputs = _mod("ui.cb_inputs")

    def cube_ffd():
        ob = _lattice_cube()
        _pick(ob)
        return ob

    def picked():
        ob = cube_ffd()
        cmds.select("ffd1")
        cb_inputs.rebuild_rows(bpy.context)
        return ob

    def added():
        ob = cube_ffd()
        header(ob)
        return ob

    def header(ob):
        md = ob.modifiers["ffd1"]
        _ok(bpy.ops.allset.cb_node_toggle(node=cb_inputs.mod_node(md)))

    def block_row(_ob):
        row = next(r for r in bpy.context.scene.allset_cb.rows if r.kind == "INPUT" and r.name == "maya:envelope")
        assert cb.apply_row_entry(row, "0.5") >= 1

    win = bpy.context.window_manager.windows[0]
    with bpy.context.temp_override(window=win, screen=win.screen):
        run_rows([
            ("Deformer node picked by name", "ui.cb_nodes.set_picked_nodes", cube_ffd, {
                "select ffd1": lambda _ob: cmds.select("ffd1"),
                "select -addFirst ffd1": lambda _ob: cmds.select("ffd1", addFirst=True),
                "Channel Box INPUTS header click": header,
            }),
            ("Keyable attributes of the picked deformer node", "command_line.cmds_node_attrs.keyable", picked, {
                "script setKeyframe": lambda _ob: cmds.setKeyframe(),
                "S": _key("Object Mode", 'S'),
                "Key > Set Key": _menu("Key/Set Key"),
                "Channel Box Key All Keyable": lambda _ob: _ok(bpy.ops.allset.cb_key_all()),
            }),
            ("Keyable attributes of a deformer node added by its INPUTS name", "operators.time_keys.picked_node_keys",
             added, {
                 "S": _key("Object Mode", 'S'),
                 "Key > Set Key": _menu("Key/Set Key"),
                 "Channel Box Key All Keyable": lambda _ob: _ok(bpy.ops.allset.cb_key_all()),
             }),
            ("Picked deformer node attribute value", "ui.cb_inputs._row_write", picked, {
                "Channel Box row of the node": block_row,
                "setAttr ffd1.envelope": lambda _ob: cmds.setAttr("ffd1.envelope", 0.5),
            }),
        ])
    _clean()


def test_smooth_preview_cage_rows():
    """Smooth Mesh Preview 1 / 2 / 3: every entry sets the preview through display.set_smooth_preview; the wire of a
    mesh in 3 (its base edges only) is decided by display.cage_edge_count for the selection wire, the wireframe
    shading wire and the edge display wire alike (all read selection_wire_edges.edges_of)."""
    selection_wire = _mod("ui.selection_wire")
    edge_display = _mod("ui.edge_display")

    def ae(level):
        def run(ob):
            wm = bpy.context.window_manager
            wm.allset_ae_auto_load = False
            wm.allset_ae_node = ob.name
            _ok(bpy.ops.allset.ae_on_node(op="allset.smooth_preview", args=json.dumps({"level": level})))
        return run

    def in_edit(entry):
        def run(ob):
            bpy.ops.object.mode_set(mode='EDIT')
            try:
                entry(ob)
            finally:
                bpy.ops.object.mode_set(mode='OBJECT')
        return run

    def smooth_cube():
        ob = _picked_cube()
        _ok(bpy.ops.allset.smooth_preview(level=3))
        return ob

    def wire(ob):
        bpy.context.view_layer.update()
        _mod("ui.selection_wire_edges").edges_of(ob, bpy.context.evaluated_depsgraph_get())

    rows = [
        (f"Smooth Mesh Preview {level}", "operators.display.set_smooth_preview", _picked_cube, {
            f"{level} key": _key("Object Mode", key),
            f"numpad {level}": _key("Object Mode", "NUMPAD_" + str(level)),
            f"{level} key in component mode": in_edit(_key("Mesh", key)),
            f"Attribute Editor {level}": ae(level),
        }) for level, key in ((1, 'ONE'), (2, 'TWO'), (3, 'THREE'))
    ] + [
        ("Wire of a mesh in Smooth Mesh Preview 3", "operators.display.cage_edge_count", smooth_cube, {
            "selection wire / wireframe shading wire (edges_of)": wire,
        }),
        ("Wire of a mesh in Smooth Mesh Preview 3", "ui.selection_wire_edges.edges_of", smooth_cube, {
            "selection wire batch (wire_of)": Static(_mod("ui.selection_wire_edges").wire_of),
            "edge display batch": Static(edge_display._object_batches),
        }),
    ]
    win = bpy.context.window_manager.windows[0]
    with bpy.context.temp_override(window=win, screen=win.screen):
        run_rows(rows)
        _clean()


def test_smooth_preview_mode2_wire_rows():
    """Smooth Mesh Preview 2 draws the cage (the base mesh's edges, straight) and the same edges as curves on the smooth
    surface: display.cage_edge_count picks the curves and display.preview_cage decides the cage, for the selection
    wire, the unselected cage and the component mode curves alike (selection_wire_edges.wire_of joins them)."""
    selection_wire = _mod("ui.selection_wire")
    edges = _mod("ui.selection_wire_edges")
    component_colors = _mod("ui.component_colors")

    def mode2_cube():
        ob = _picked_cube()
        _ok(bpy.ops.allset.smooth_preview(level=2))
        bpy.context.view_layer.update()
        return ob

    def wire(ob):
        edges.wire_of(ob, bpy.context.evaluated_depsgraph_get())

    def unselected(ob):
        ob.select_set(False)
        assert selection_wire.cage_objects(bpy.context) == [ob]

    rows = [
        ("Curves of a mesh in Smooth Mesh Preview 2", "operators.display.cage_edge_count", mode2_cube, {
            "selection wire (wire_of)": wire,
            "component mode curves": Static(component_colors._curves),
        }),
        ("Cage of a mesh in Smooth Mesh Preview 2", "operators.display.preview_cage", mode2_cube, {
            "selection wire (wire_of)": wire,
            "unselected cage": unselected,
        }),
        ("Wire of a mesh in Smooth Mesh Preview 2", "ui.selection_wire_edges.wire_of", mode2_cube, {
            "selection wire batch": Static(selection_wire._entry),
        }),
    ]
    win = bpy.context.window_manager.windows[0]
    with bpy.context.temp_override(window=win, screen=win.screen):
        run_rows(rows)
        _clean()


# --- history nodes in the selection (select -add ffd1, a click on a node's name in the INPUTS) ----------------------

def test_picked_history_node_rows():
    """A click on a history or deformer node's name in the Channel Box INPUTS has one owner (cb_inputs.pick_input_node:
    the node joins the selection in place of the history node picked before); the nodes picked beside the objects
    have one owner (cb_nodes.set_picked_nodes: select -add ffd1, that click); a plain click, a marquee and Deselect All
    replace the whole selection and drop them (dag.drop_hidden_picks)."""
    from types import SimpleNamespace
    cb_inputs = _mod("ui.cb_inputs")
    cb_nodes = _mod("ui.cb_nodes")
    sp = _mod("operators.select_priority")
    marquee = _mod("operators.marquee")

    def cube_ffd():
        _clean()
        cb.reset_open()
        ob = bpy.data.objects[cmds.polyCube()[0]]           # pCube1 with its creation node polyCube1
        _pick(ob)
        _ok(bpy.ops.allset.deformer(kind='LATTICE'))
        _pick(ob)
        return ob

    def picked():
        ob = cube_ffd()
        cmds.select("ffd1")
        return ob

    def header(node):
        return lambda _ob: _ok(bpy.ops.allset.cb_node_toggle(node=node))

    def click(_ob):
        with _view3d():
            region = bpy.context.region
            event = SimpleNamespace(mouse_region_x=region.width - 2, mouse_region_y=region.height - 2, shift=False,
                                    ctrl=False, alt=False, value='CLICK')
            sp.ALLSET_OT_select_priority._invoke(SimpleNamespace(), bpy.context, event)

    def box(_ob):
        with _view3d():
            marquee.drop_hidden_selection(bpy.context, SimpleNamespace(shift=False, ctrl=False))

    win = bpy.context.window_manager.windows[0]
    with bpy.context.temp_override(window=win, screen=win.screen):
        cube_ffd()
        assert cb_nodes.deformer_node("ffd1") is not None
        run_rows([
            ("History node picked by its INPUTS name", "ui.cb_inputs.pick_input_node", cube_ffd, {
                "Channel Box INPUTS header click on ffd1": header("mod:ffd1"),
                "Channel Box INPUTS header click on polyCube1": header("node:polyCube1"),
            }),
            ("Nodes picked beside the object selection", "ui.cb_nodes.set_picked_nodes", cube_ffd, {
                "select -add ffd1": lambda _ob: cmds.select("ffd1", add=True),
                "Channel Box INPUTS header click on polyCube1": header("node:polyCube1"),
            }),
            ("A replacing pick drops the picked nodes", "operators.dag.drop_hidden_picks", picked, {
                "plain click in the view": click,
                "marquee": box,
                "Deselect All": lambda _ob: bpy.ops.allset.select_all(action='DESELECT'),
            }),
        ])
    _clean()


# --- shrinkWrap1 Envelope, softMod1 Falloff Center X / Y / Z --------------------------------------------------------

def test_deformer_rows_more():
    """shrinkWrap1 Envelope is written by its node input (shrink_wrap_nodes.set_) and softMod1 Falloff Center by the
    INPUTS row owner (cb_inputs._row_write), from the Channel Box row, the Attribute Editor field and setAttr."""
    import test_deformer_rows_more_one_rule as more

    def entries(node, key, short):
        return {how: (lambda s, run=run: run(*s, 0.5)) for how, run in more._entries(node, key, short).items()}

    win = bpy.context.window_manager.windows[0]
    with bpy.context.temp_override(window=win, screen=win.screen):
        run_rows([
            ("shrinkWrap Envelope", "operators.shrink_wrap_nodes.set_", more._shrink_wrap,
             entries("shrinkWrap1", "envelope", "en")),
            ("softMod Falloff Center", "ui.cb_inputs._row_write", more._soft_mod,
             entries("softMod1", "falloffCenterX", "fcx")),
        ])


# --- shape nodes in the selection (select cameraShape1) ------------------------------------------------------------

def test_picked_shape_rows():
    """A shape picked by name without its transform (select cameraShape1) has one owner (cb_nodes.shape_only): ls -sl,
    the Channel Box lead block, the Attribute Editor tabs, the Outliner's band, S / Key > Set Key (nothing keyed),
    setKeyframe and Key All Keyable (the shape's attributes) read it; the transform joining after it (Shift+click,
    Outliner Ctrl+click) has one owner (cb_nodes.keep_through_click)."""
    from types import SimpleNamespace
    cb_nodes = _mod("ui.cb_nodes")
    ae_nodes = _mod("ui.ae_nodes")
    sp = _mod("operators.select_priority")
    rows_select = _mod("ui.outliner_tree_select")
    outliner_tree = _mod("ui.outliner_tree")

    def camera_shape():
        _clean()
        _ok(bpy.ops.allset.create(kind='CAMERA'))
        ob = bpy.context.active_object
        _pick(ob)
        cmds.select(ob.data.name)
        assert cmds.ls(sl=True) == [ob.data.name], cmds.ls(sl=True)
        return ob

    def row_click(mode):
        return lambda ob: rows_select._select_row(
            bpy.context, [SimpleNamespace(kind='OBJECT', ob=ob.name, sub="", label=ob.name)], 0, mode)

    def set_key(_ob):
        bpy.ops.allset.set_key()

    win = bpy.context.window_manager.windows[0]
    with bpy.context.temp_override(window=win, screen=win.screen):
        run_rows([
            ("Shape picked by name stands alone", "ui.cb_nodes.shape_only", camera_shape, {
                "ls -sl": lambda _ob: cmds.ls(sl=True),
                "Channel Box lead block": lambda _ob: cb_nodes.lead_shape(bpy.context),
                "Attribute Editor tabs": lambda ob: ae_nodes.tabs(ob),
                "S / Key > Set Key": set_key,
                "setKeyframe": lambda _ob: cmds.setKeyframe(),
                "Channel Box Key All Keyable": lambda _ob: bpy.ops.allset.cb_key_all(),
                "Outliner row band": Static(outliner_tree._draw_rows),
            }),
            ("Transform joins after its picked shape", "ui.cb_nodes.keep_through_click", camera_shape, {
                "Shift+click on the object": lambda ob: sp.apply(bpy.context, ob, True, False),
                "Outliner Ctrl+click": row_click('TOGGLE'),
            }),
            ("Shape picked by name", "ui.cb_nodes.set_picked_nodes", lambda: (_clean(), _ok(
                bpy.ops.allset.create(kind='CAMERA')), bpy.context.active_object)[-1], {
                "select cameraShape1": lambda ob: cmds.select(ob.data.name),
                "select -add cameraShape1": lambda ob: cmds.select(ob.data.name, add=True),
            }),
        ])
    _clean()


# --- clicks, Outliner shape rows and wildcards with picked shapes / nodes ---------------------------------------------

def test_picked_shape_click_rows():
    """A Shift / Ctrl click on an object with nodes picked by name keeps them (cb_nodes.keep_through_click): the view's
    click, a selection handle / priority pick (select_priority.apply) and an Outliner Ctrl+click. A shape row of the
    Outliner selects the shape node by the script command's rule (cmds_misc.select_names); a plain click drops the
    picked nodes (cb_nodes.set_picked_nodes). ls and select share one wildcard matcher (cmds_misc.match_nodes for
    the non-DAG nodes)."""
    import test_shape_pick_clicks_one_rule as pc
    sp = _mod("operators.select_priority")
    rows_select = _mod("ui.outliner_tree_select")

    def shape_and_cube():
        cam, cube = pc._two()
        cmds.select("cameraShape1")
        return cam, cube

    def cube_and_camera():
        return pc._two()

    win = bpy.context.window_manager.windows[0]
    with bpy.context.temp_override(window=win, screen=win.screen):
        run_rows([
            ("Shift / Ctrl click keeps the picked nodes", "ui.cb_nodes.keep_through_click", shape_and_cube, {
                "view Shift+click": lambda s: pc._click(s[1], True, False),
                "view Ctrl+click": lambda s: pc._click(s[1], False, True),
                "priority pick Shift+click": lambda s: sp.apply(bpy.context, s[1], True, False),
                "Outliner Ctrl+click": lambda s: rows_select.select_row(bpy.context, pc._rows(), 2, 'TOGGLE'),
            }),
            ("A plain click replaces the picked nodes", "ui.cb_nodes.set_picked_nodes", shape_and_cube, {
                "view click": lambda s: pc._click(s[1]),
                "Outliner click": lambda _s: rows_select.select_row(bpy.context, pc._rows(), 2, 'REPLACE'),
            }),
            ("Outliner shape row", "command_line.cmds_misc.select_names", cube_and_camera, {
                "click": lambda _s: rows_select.select_row(bpy.context, pc._rows(), 1, 'REPLACE'),
                "Ctrl+click": lambda _s: rows_select.select_row(bpy.context, pc._rows(), 1, 'TOGGLE'),
                "Shift+click": lambda _s: _mod("ui.outliner_tree").press_row(bpy.context, pc._rows(), 1, shift=True),
            }),
            ("Wildcard names", "command_line.cmds_misc.match_nodes", cube_and_camera, {
                "ls": lambda _s: cmds.ls("camera*"),
                "select": lambda _s: cmds.select("camera*"),
            }),
        ])
    _clean()


# --- shrinkWrap1 Target Smooth Level, Axis Reference ----------------------------------------------------------------

def test_shrink_wrap_smooth_axis():
    """shrinkWrap1 Target Smooth Level and Axis Reference are written by their node inputs (shrink_wrap_nodes.set_)
    from the Channel Box row, the Attribute Editor field and setAttr (long and short name)."""
    import test_shrink_wrap_smooth_axis_one_rule as sa

    def make():
        ob, md, _tgt, _rest = sa._scene()
        return ob, md

    def entries(key, short, value):
        return {how: (lambda s, run=run: run(*s, value)) for how, run in sa._entries(key, short).items()}

    win = bpy.context.window_manager.windows[0]
    with bpy.context.temp_override(window=win, screen=win.screen):
        run_rows([
            ("shrinkWrap Target Smooth Level", "operators.shrink_wrap_nodes.set_", make,
             entries("targetSmoothLevel", "tsl", 1)),
            ("shrinkWrap Axis Reference", "operators.shrink_wrap_nodes.set_", make,
             entries("axisReference", "ar", 3)),
        ])


# --- cluster1 / softMod1 Envelope -2..2, softMod1 Falloff Radius -----------------------------------------------------

def test_envelope_range():
    """cluster1 / softMod1 Envelope is written by hook_envelope.set_ and softMod1 Falloff Radius by
    hook_envelope.radius_set, from the Channel Box row, the Attribute Editor field and setAttr."""
    import test_deformer_rows_more_one_rule as more
    import test_cluster_envelope_points_one_rule as points
    import test_envelope_range_one_rule as env

    def curve_cluster():
        return points._cluster("curve")[:2]

    def entries(node, key, short, value):
        return {how: (lambda s, run=run: run(*s, value)) for how, run in more._entries(node, key, short).items()}

    win = bpy.context.window_manager.windows[0]
    with bpy.context.temp_override(window=win, screen=win.screen):
        run_rows([
            ("cluster Envelope", "operators.hook_envelope.set_", env._cluster,
             entries("cluster1", "envelope", "en", 1.5)),
            ("cluster Envelope on a curve", "operators.hook_envelope.set_", curve_cluster,
             entries("cluster1", "envelope", "en", 1.5)),
            ("softMod Envelope", "operators.hook_envelope.set_", env._soft_mod,
             entries("softMod1", "envelope", "en", -0.5)),
            ("softMod Falloff Radius", "operators.hook_envelope.radius_set", env._soft_mod,
             entries("softMod1", "falloffRadius", "fr", -1.0)),
        ])


# --- ffd1 Local Influence S / T / U ----------------------------------------------------------------------------------

def test_ffd_local_influence_rows():
    """ffd1 Local Influence S / T / U are written by ffd_local.set_ from the Channel Box row, the Attribute Editor
    field and setAttr (long and short name); a new lattice takes Local Influence 2 2 2 by ffd_local.adopt from
    Deform > Lattice, its option box and the script command lattice, and a lattice made before does on file open."""
    import test_deformer_rows_more_one_rule as more
    import test_ffd_local_influence_one_rule as fl
    ffd_local = _mod("operators.ffd_local")
    ow = _mod("operators.option_windows")

    def make():
        ob, md = fl._scene()
        return ob, md

    def entries(key, short, value):
        return {how: (lambda s, run=run: run(*s, value)) for how, run in more._entries("ffd1", key, short).items()}

    def made_before():
        _ob, _md = fl._scene()
        lob = bpy.data.objects["ffd1Lattice"]
        for a in ffd_local.AXES:
            del lob[ffd_local.prop(a)]
        del lob.data[ffd_local.MARK]

    win = bpy.context.window_manager.windows[0]
    with bpy.context.temp_override(window=win, screen=win.screen):
        run_rows([
            ("ffd Local Influence S", "operators.ffd_local.set_", make, entries("localInfluenceS", "lis", 3)),
            ("ffd Local Influence T", "operators.ffd_local.set_", make, entries("localInfluenceT", "lit", 4)),
            ("ffd Local Influence U", "operators.ffd_local.set_", make, entries("localInfluenceU", "liu", 3)),
            ("New lattice Local Influence 2 2 2", "operators.ffd_local.adopt", fl._cube, {
                "Deform > Lattice": _menu("Deform/Lattice"),
                "Deform > Lattice option box": lambda _s: ow.run(ow.find_path("Deform/Lattice"), bpy.context, {}),
                "script lattice": lambda _s: cmds.lattice("pCube1", dv=(2, 5, 2), oc=True),
            }),
            ("Lattice made before: Local Influence 2 2 2", "operators.ffd_local.adopt", made_before, {
                "file open": lambda _s: ffd_local._on_load(),
            }),
        ])


# --- ls / select name wildcards: order, case, no match, joints -----------------------------------------------------

def test_wildcard_order():
    """ls and select with a name wildcard take its nodes from one matcher (cmds_misc.match_nodes: byte order of the
    short name, DAG and non-DAG nodes mixed, joints too); select's names go through cmds_misc.expand_names (a
    pattern that matches nothing fails the whole command), from the script commands and the Command Line."""
    import test_wildcard_order_one_rule as wo
    runner = _mod("command_line.runner")

    def scene():
        wo._scene()
        wo._joints()

    def fails(run):
        try:
            run()
        except ValueError:
            return
        raise AssertionError("no error")

    win = bpy.context.window_manager.windows[0]
    with bpy.context.temp_override(window=win, screen=win.screen):
        run_rows([
            ("Wildcard match and order", "command_line.cmds_misc.match_nodes", scene, {
                "ls": lambda _s: cmds.ls("p*"),
                "ls -long": lambda _s: cmds.ls("p*", long=True),
                "ls -type joint": lambda _s: cmds.ls("joint*", type="joint"),
                "select": lambda _s: cmds.select("p*"),
                "select joints": lambda _s: cmds.select("joint*"),
                "Command Line ls": lambda _s: runner.run('cmds.ls("p*")', remember=False),
                "Command Line select": lambda _s: runner.run('cmds.select("p*")', remember=False),
            }),
            ("select names with wildcards", "command_line.cmds_misc.expand_names", scene, {
                "select": lambda _s: cmds.select("pS*", "pC*"),
                "select -add": lambda _s: cmds.select("pC*", add=True),
                "select joints": lambda _s: cmds.select("joint*"),
                "select no match": lambda _s: fails(lambda: cmds.select("nonexistent*")),
                "Command Line select": lambda _s: runner.run('cmds.select("pS*")', remember=False),
            }),
        ])
    _clean()


# --- creation node attributes keyed (polyCube1 Width ...) ------------------------------------------------------------

def test_creation_node_keys():
    """A creation node's attribute (polyCube1 Width) is keyed by creation_keys.key from S, Key > Set Key, the script
    command setKeyframe (no names, the node, node.attribute), Key All Keyable, Key Selected, Breakdown All and Auto Key;
    which attributes S, Set Key, setKeyframe and Key All Keyable key with the node picked (beside its object or alone:
    select polyCube1) is creation_keys.channel_keys, from Maya's list per node type (creation_keys.keyable_names, also
    the script command listAttr -k);
    the shape follows the keyed values through creation_keys.sync_owner on a frame change and after a script key."""
    def opened():
        _clean()
        cb.reset_open()
        ob = bpy.data.objects[cmds.polyCube()[0]]
        _pick(ob)
        _ok(bpy.ops.allset.cb_node_toggle(node="node:polyCube1"))
        return ob

    def keyed():
        ob = opened()
        cmds.setKeyframe("polyCube1.width", t=1)
        cmds.setKeyframe("polyCube1.width", t=10, v=3)
        return ob

    def cylinder():
        _clean()
        cb.reset_open()
        ob = bpy.data.objects[cmds.polyCylinder()[0]]
        _pick(ob)
        _ok(bpy.ops.allset.cb_node_toggle(node="node:polyCylinder1"))
        return ob

    def alone():
        ob = opened()
        cmds.select("polyCube1")            # the creation node picked as the whole selection
        return ob

    def key_selected(_ob):
        cb.set_selected_channels(["ph:width"])
        _ok(bpy.ops.allset.cb_key_selected())

    def auto_key(_ob):
        bpy.context.scene.allset_auto_key = True
        try:
            assert cb.apply_entry("ph:width", "2", bpy.context) >= 1
        finally:
            bpy.context.scene.allset_auto_key = False

    win = bpy.context.window_manager.windows[0]
    with bpy.context.temp_override(window=win, screen=win.screen):
        run_rows([
            ("Creation node attribute key", "operators.creation_keys.key", opened, {
                "S": _key("Object Mode", 'S'),
                "Key > Set Key": _menu("Key/Set Key"),
                "script setKeyframe": lambda _ob: cmds.setKeyframe(),
                "script setKeyframe polyCube1": lambda _ob: cmds.setKeyframe("polyCube1"),
                "script setKeyframe polyCube1.width": lambda _ob: cmds.setKeyframe("polyCube1.width"),
                "Channel Box Key All Keyable": lambda _ob: _ok(bpy.ops.allset.cb_key_all()),
                "Channel Box Key Selected": key_selected,
                "Channel Box Breakdown All": lambda _ob: _ok(bpy.ops.allset.cb_breakdown_all()),
            }),
            ("Creation node attribute Auto Key", "operators.creation_keys.key", keyed, {
                "Channel Box typed value": auto_key,
            }),
            ("Creation node keyable attributes", "operators.creation_keys.channel_keys", opened, {
                "S": _key("Object Mode", 'S'),
                "Key > Set Key": _menu("Key/Set Key"),
                "script setKeyframe": lambda _ob: cmds.setKeyframe(),
                "script setKeyframe polyCube1": lambda _ob: cmds.setKeyframe("polyCube1"),
                "Channel Box Key All Keyable": lambda _ob: _ok(bpy.ops.allset.cb_key_all()),
            }),
            ("Creation node keyed shape", "operators.creation_keys.sync_owner", keyed, {
                "frame change": lambda _ob: bpy.context.scene.frame_set(10),
                "script setKeyframe at another time": lambda _ob: cmds.setKeyframe("polyCube1.width", t=20, v=2),
            }),
            ("Creation node keyable attributes per type", "operators.creation_keys.keyable_names", cylinder, {
                "S": _key("Object Mode", 'S'),
                "script setKeyframe polyCylinder1": lambda _ob: cmds.setKeyframe("polyCylinder1"),
                "script listAttr -k polyCylinder1": lambda _ob: cmds.listAttr("polyCylinder1", k=True),
                "Channel Box Key All Keyable": lambda _ob: _ok(bpy.ops.allset.cb_key_all()),
            }),
            ("Creation node picked alone key", "operators.creation_keys.channel_keys", alone, {
                "S": _key("Object Mode", 'S'),
                "Key > Set Key": _menu("Key/Set Key"),
                "script setKeyframe": lambda _ob: cmds.setKeyframe(),
            }),
        ])
    _clean()


# --- creation node keys and attributes, more node types (Disc, Gear ...) ---------------------------------------------

def test_creation_node_keys_more():
    """The Disc, Gear, Platonic, Soccer Ball and Super Shape nodes key through the same owners as polyCube1
    (creation_keys.channel_keys / key, from Maya's list per node type in creation_keys.keyable_names); the script
    command setKeyframe -attribute on a creation node names its attributes through creation_keys.attr_keys (an
    attribute the node lacks is skipped); a creation node attribute takes a value through channel_box.write_history
    from a typed Channel Box INPUTS row and from the script command setAttr polyCube1.width."""
    def made(kind, node):
        def setup():
            _clean()
            cb.reset_open()
            _ok(bpy.ops.allset.create(kind=kind))
            ob = bpy.context.view_layer.objects.active
            _pick(ob)
            _ok(bpy.ops.allset.cb_node_toggle(node="node:" + node))
            return ob
        return setup

    disc, gear, cube = made('DISC', "polyDisc1"), made('GEAR', "polyGear1"), made('CUBE', "polyCube1")

    def cube_alone():
        ob = cube()
        cmds.select("polyCube1")
        return ob

    def key_selected(_ob):
        cb.set_selected_channels(["ph:radius"])
        _ok(bpy.ops.allset.cb_key_selected())

    win = bpy.context.window_manager.windows[0]
    with bpy.context.temp_override(window=win, screen=win.screen):
        run_rows([
            ("Creation node keyable attributes (Disc)", "operators.creation_keys.channel_keys", disc, {
                "S": _key("Object Mode", 'S'),
                "Key > Set Key": _menu("Key/Set Key"),
                "script setKeyframe": lambda _ob: cmds.setKeyframe(),
                "script setKeyframe polyDisc1": lambda _ob: cmds.setKeyframe("polyDisc1"),
                "Channel Box Key All Keyable": lambda _ob: _ok(bpy.ops.allset.cb_key_all()),
            }),
            ("Creation node keyable attributes per type (Super Shape)", "operators.creation_keys.keyable_names",
             made('SUPER_ELLIPSE', "polySuperShape1"), {
                 "S": _key("Object Mode", 'S'),
                 "script setKeyframe polySuperShape1": lambda _ob: cmds.setKeyframe("polySuperShape1"),
                 "script listAttr -k polySuperShape1": lambda _ob: cmds.listAttr("polySuperShape1", k=True),
             }),
            ("Creation node attribute key (Gear)", "operators.creation_keys.key", gear, {
                "S": _key("Object Mode", 'S'),
                "Channel Box Key Selected": key_selected,
                "script setKeyframe polyGear1.radius": lambda _ob: cmds.setKeyframe("polyGear1.radius"),
            }),
            ("Creation node -attribute names", "operators.creation_keys.attr_keys", cube_alone, {
                "script setKeyframe -at width": lambda _ob: cmds.setKeyframe(at="width"),
                "script setKeyframe -at translateX": lambda _ob: cmds.setKeyframe(at="translateX"),
                "script setKeyframe -at w polyCube1": lambda _ob: cmds.setKeyframe("polyCube1", at="w"),
            }),
            ("Creation node attribute value", "ui.channel_box.write_history", cube, {
                "Channel Box typed value": lambda _ob: cb.apply_entry("ph:width", "3", bpy.context),
                "script setAttr polyCube1.width": lambda _ob: cmds.setAttr("polyCube1.width", 3),
                "script setAttr polyCube1.w": lambda _ob: cmds.setAttr("polyCube1.w", 3),
            }),
        ])
    _clean()


# --- constraint nodes in name wildcards; joint degrees of freedom --------------------------------------------------

def test_constraint_wildcard_joint_dof():
    """A name wildcard lists constraint nodes by their Channel Box name (cmds_misc._constraint_names, the matcher's
    source for them: ls, select, ls -type constraint, the Command Line); a joint's degrees of freedom are read by
    joint_frames.joint_dof (joint -q -dof, getAttr .jointType) and written by joint_frames.set_joint_dof (joint -e
    -dof, joint -dof when the joint is made)."""
    import test_constraint_wildcard_joint_dof_one_rule as cw
    runner = _mod("command_line.runner")

    def joints():
        cw._joints()

    win = bpy.context.window_manager.windows[0]
    with bpy.context.temp_override(window=win, screen=win.screen):
        run_rows([
            ("Constraint nodes in wildcards", "command_line.cmds_misc._constraint_names", cw._two_nodes, {
                "ls": lambda _s: cmds.ls("*Constraint*"),
                "ls -type constraint": lambda _s: cmds.ls("*Constraint*", type="constraint"),
                "select": lambda _s: cmds.select("*parentConstraint*"),
                "Command Line ls": lambda _s: runner.run('cmds.ls("pCube2_*")', remember=False),
                "Command Line select": lambda _s: runner.run('cmds.select("*Constraint*")', remember=False),
            }),
            ("Joint degrees of freedom read", "operators.joint_frames.joint_dof", joints, {
                "joint -q -dof": lambda _s: cmds.joint("joint1", q=True, dof=True),
                "getAttr jointType": lambda _s: cmds.getAttr("joint1.jointType"),
                "getAttr jointTypeY": lambda _s: cmds.getAttr("joint1.jointTypeY"),
                "Command Line joint -q -dof": lambda _s: runner.run('cmds.joint("joint1", q=True, dof=True)',
                                                                    remember=False),
            }),
            ("Joint degrees of freedom set", "operators.joint_frames.set_joint_dof", joints, {
                "joint -e -dof": lambda _s: cmds.joint("joint1", e=True, dof="xz"),
                "joint -dof when made": lambda _s: cmds.joint(p=(0, 0, 4), dof="z"),
                "Command Line joint -e -dof": lambda _s: runner.run('cmds.joint("joint1", e=True, dof="")',
                                                                    remember=False),
            }),
        ])
    _clean()


# --- creation node attribute value from every entry (polyCube1 Width) ----------------------------------------------

def test_creation_node_writer():
    """A creation node attribute (polyCube1 Width) is written by channel_box.write_history (the node rebuilt, write
    hooks, Auto Key) from the typed Channel Box row, the script command setAttr, the Channel Box virtual slider and row
    drag (on release), the Attribute Editor field drag (on release) and node attribute apply, and the In-View Editor
    row (typed and dragged)."""
    import test_creation_node_writer_one_rule as cw

    def keyed():
        return cw._cube(keyed=True, auto=True)

    def entry(name):
        def run(ob):
            try:
                cw.ENTRIES[name](ob)
            finally:
                cw.attribute_edit.clear()
        return run

    win = bpy.context.window_manager.windows[0]
    with bpy.context.temp_override(window=win, screen=win.screen):
        run_rows([
            ("Creation node attribute value, every entry", "ui.channel_box.write_history", keyed,
             {name: entry(name) for name in cw.ENTRIES}),
        ])
    cw._clean()


# --- a second constraint on the same object (menu, option box, script commands) -----------------------------------

def test_constraint_second_node_rows():
    """Whether a constraint may be added to an object that already has one (busy channels fail, the same type gives
    the node back, a parent after point / orient wins): constraint_nodes.may_add, from the Constrain menu items, their
    option boxes and the script commands parentConstraint / pointConstraint / orientConstraint."""
    import test_constraint_menu_command_one_rule as cm

    def parented():
        cm._scene()
        cmds.parentConstraint()
        return None

    def entries(kinds):
        return {f"{name} {kind}": (lambda r: lambda _s: r())(make(kind))
                for name, make in cm.ENTRIES.items() for kind in kinds}
    win = bpy.context.window_manager.windows[0]
    with bpy.context.temp_override(window=win, screen=win.screen):        # a New Scene row before leaves no window
        run_rows([
            ("May this constraint be added", "operators.constraint_nodes.may_add", parented,
             entries(("Parent", "Point", "Orient"))),
        ])
        cm._clean()


# --- a constraint over keys / drivers; Auto Key with the value the curve gives -------------------------------------

def test_driven_channel_constraint_and_same_value_auto_key_rows():
    """A constraint on channels a key or a driver sets never fails and wins (constraint_nodes.animated_keys decides
    the node's build), from the Constrain menu items, their option boxes and the script commands; Auto Key compares
    each new value with what its curve gives at the current frame (auto_key.changed_curves) from every entry, for
    transforms and creation node attributes."""
    import test_auto_key_one_rule as ak
    import test_constraint_menu_command_one_rule as cm
    import test_creation_node_writer_one_rule as cw
    import test_driven_channels_same_value_one_rule as dv

    def keyed():
        dv._scene("keys")
        return None

    def constraints():
        return {f"{name} {kind}": (lambda r: lambda _s: r())(make(kind))
                for name, make in cm.ENTRIES.items() for kind in ("Parent", "Point", "Orient")}

    def same(entry):
        return lambda ob: entry(ob, "tx", 0.0)

    def width(entry):
        def run(ob):
            try:
                entry(ob)
            finally:
                cw.attribute_edit.clear()
        return run

    # a Channel Box drag / slider, the Attribute Editor drag and apply and the typed Channel Box row that end on the
    # value already there write nothing, so Auto Key is not asked (and keys nothing: the result test checks it)
    still = (ak._cb_drag, ak._cb_slider)
    still_width = ("Channel Box row drag", "Channel Box virtual slider", "Attribute Editor field drag",
                   "Channel Box typed row", "Attribute Editor apply")
    win = bpy.context.window_manager.windows[0]
    with bpy.context.temp_override(window=win, screen=win.screen):
        run_rows([
            ("Constraint over keys or drivers", "operators.constraint_nodes.animated_keys", keyed, constraints()),
            ("Auto Key same value, transforms", "operators.auto_key.changed_curves", ak._cube,
             {e.__name__: same(e) for e in ak.TRANSLATE_ENTRIES if e not in still}),
            ("Auto Key same value, creation node", "operators.auto_key.changed_curves",
             lambda: cw._cube(keyed=True, auto=True),
             {name: width(e) for name, e in dv.SAME_WIDTH.items() if name not in still_width}),
        ])
        cw._clean()
        cm._clean()


# --- lattice -ldv: ffd1 Local Influence S / T / U at once ---------------------------------------------------------

def test_lattice_local_divisions_rows():
    """``lattice -ldv`` writes Local Influence S / T / U through ffd_local.set_lattice when it makes the lattice and
    with -edit (ffd_local.set_node, the ffd node's lattice); -query reads them through ffd_local.get like getAttr."""
    import test_ffd_local_influence_one_rule as fl

    def make():
        return fl._scene()

    win = bpy.context.window_manager.windows[0]
    with bpy.context.temp_override(window=win, screen=win.screen):
        run_rows([
            ("lattice -ldv: Local Influence S / T / U", "operators.ffd_local.set_lattice", fl._cube, {
                "script lattice -ldv": lambda _s: cmds.lattice("pCube1", dv=(2, 5, 2), oc=True, ldv=(4, 3, 2)),
            }),
            ("lattice -e -ldv: Local Influence S / T / U", "operators.ffd_local.set_lattice", make, {
                "script lattice -e -ldv": lambda _s: cmds.lattice("ffd1", e=True, ldv=(3, 3, 3)),
            }),
            ("Read Local Influence", "operators.ffd_local.get", make, {
                "script lattice -q -ldv": lambda _s: cmds.lattice("ffd1", q=True, ldv=True),
                "script getAttr": lambda _s: cmds.getAttr("ffd1.lit"),
            }),
        ])


# --- constraints on a joint (menu, option box) ----------------------------------------------------------------------

def test_constraint_joint_rows():
    """Constrain > Parent / Point / Orient / Scale on a joint, its target a control object or another joint: whether
    the node may be added (constraint_nodes.may_add) and its build over keyed channels
    (constraint_nodes.animated_keys), the same rule as on an object, from the menu items and their option boxes."""
    import test_constraint_joints_one_rule as cj

    def parented(target):
        def setup():
            cj._scene()
            assert cj._do("menu", "Parent", target) is None
            return None
        return setup

    def keyed(target):
        def setup():
            cj._scene()
            pb = cj._joint3()
            pb.keyframe_insert("location", frame=1)
            return None
        return setup

    def entries(target, kinds):
        return {f"{name} {kind} ({target} target)": (lambda n, k: lambda _s: cj._do(n, k, target))(name, kind)
                for name in cj.ENTRIES for kind in kinds}
    win = bpy.context.window_manager.windows[0]
    with bpy.context.temp_override(window=win, screen=win.screen):
        run_rows([row for target in cj.TARGETS for row in (
            (f"May this constraint be added, joint ({target} target)", "operators.constraint_nodes.may_add",
             parented(target), entries(target, ("Parent", "Point", "Orient", "Scale"))),
            (f"Constraint over keys, joint ({target} target)", "operators.constraint_nodes.animated_keys",
             keyed(target), entries(target, ("Parent", "Point", "Orient", "Scale"))),
        )])
        cj._clean()


# --- Select > All / Inverse / Deselect All -------------------------------------------------------------------------

def test_select_all_inverse_deselect_rows():
    """Select > All, Select > Inverse and Select > Deselect All in object mode have one owner each
    (operators/select_all.py): the Select menu, the keys, the marking menus and the Tool Settings buttons."""
    import test_select_all_inverse_one_rule as sa

    def scene():
        sa._scene()
        cmds.select("pCube1")

    def tool_button(value):
        return lambda _s: _ok(bpy.ops.allset.ts_option(option="select_all", value=value))

    win = bpy.context.window_manager.windows[0]
    with bpy.context.temp_override(window=win, screen=win.screen):
        run_rows([
            ("Select > All", "operators.select_all.select_all", scene, {
                **{name: (lambda e: lambda _s: e())(e) for name, e in sa.SELECT_ALL.items()},
                "Tool Settings Select All": tool_button('SELECT'),
            }),
            ("Select > Inverse", "operators.select_all.invert_selection", scene, {
                **{name: (lambda e: lambda _s: e())(e) for name, e in sa.INVERSE.items()},
                "Tool Settings Toggle All": tool_button('INVERT'),
            }),
            ("Select > Deselect All", "operators.select_all.deselect_all", scene, {
                **{name: (lambda e: lambda _s: e())(e) for name, e in sa.DESELECT.items()},
                "Alt+D in component mode": lambda _s: (sa._vertices_0_1(), sa._key("Mesh", 'D', alt=True)()),
                "Tool Settings Unselect All": tool_button('DESELECT'),
            }),
        ])
    _clean()


# --- Select > Inverse with hidden picks ---------------------------------------------------------------------------

def test_select_inverse_hidden_rows():
    """Select > Inverse with a hidden object picked (pCube1 hidden, pCube1 + pSphere1 picked) reaches the one owner
    (operators/select_all.invert_selection) from the Select menu, Ctrl+Shift+I and the marking menu."""
    import test_select_all_inverse_one_rule as sa
    import test_select_inverse_hidden_one_rule as sh

    def scene():
        sh._scene()
        cmds.select(["pCube1", "pSphere1"])

    win = bpy.context.window_manager.windows[0]
    with bpy.context.temp_override(window=win, screen=win.screen):
        run_rows([
            ("Select > Inverse, hidden picks", "operators.select_all.invert_selection", scene, {
                name: (lambda e: lambda _s: e())(e) for name, e in sa.INVERSE.items()}),
        ])
    _clean()


# --- points outside a lattice --------------------------------------------------------------------------------------

def test_lattice_outside_points_rows():
    """The points outside a lattice stay (operators/ffd_inside.py): on a mesh every way to make a lattice gives it the
    ``<ffd>Inside`` modifier (ffd_inside.add); on the CVs of a curve the lattice worked out in Python takes the same
    rule (ffd_inside.inside)."""
    import test_lattice_outside_points_one_rule as lo
    ow = _mod("operators.option_windows")

    def cube():
        _clean()
        ob = _cube()
        _pick(ob)
        return ob

    def curve():
        _clean()
        ob = lo._curve()
        _pick(ob)
        return ob

    def option_box(_s):
        res = ow.run(ow.find_path("Deform/Lattice"), bpy.context, {"divisions": (2, 5, 2), "center": False})
        assert not isinstance(res, str) and res & {'FINISHED'}, res

    def synced(ob_name):
        return lambda _s: bpy.context.view_layer.update() or _mod("operators.nonlinear_math").sync(
            bpy.data.objects[ob_name])

    win = bpy.context.window_manager.windows[0]
    with bpy.context.temp_override(window=win, screen=win.screen):
        _lattice_outside_rows(cube, curve, option_box, synced)
    _clean()


def _lattice_outside_rows(cube, curve, option_box, synced):
    run_rows([
        ("Lattice: points outside stay (mesh)", "operators.ffd_inside.add", cube, {
            "Deform > Lattice": _menu("Deform/Lattice"),
            "Deform > Lattice option box": option_box,
            "shelf Create Lattice": _shelf("Create Lattice"),
            "script lattice": lambda _s: cmds.lattice("pCube1"),
        }),
        ("Lattice: points outside stay (curve CVs)", "operators.ffd_inside.inside", curve, {
            "Deform > Lattice option box": lambda s: (option_box(s), synced("curve1")(s)),
            "script lattice": lambda s: (cmds.lattice("curve1"), synced("curve1")(s)),
        }),
    ])


# --- Reorder Deformers: a node's parts go with it; a new node acts after the others ----------------------------------

def test_reorder_deformer_parts_rows():
    """A lattice's ffd1Base / ffd1Inside, a wrap's wrap1Base and a cluster's cluster1Rest / cluster1Envelope stay with
    their node (operators/deformer_order.py): the INPUTS node list's arrows reorder whole nodes (apply_order), and
    every way to make a cluster, softMod, lattice or wrap puts the new node after the others with its parts
    (place_new)."""
    def clustered():
        _clean()
        ob = _cube()
        _pick(ob)
        _ok(bpy.ops.allset.cluster())
        _pick(ob)
        return ob

    def clustered_lattice():
        ob = clustered()
        _ok(bpy.ops.allset.deformer(kind='LATTICE'))
        return ob

    def clustered_and_sphere():
        ob = clustered()
        bpy.ops.mesh.primitive_uv_sphere_add(radius=1.5)
        sph = bpy.context.active_object
        sph.name = "pSphere1"
        _pick(ob, sph)
        return ob

    def arrow(ob):
        res = bpy.ops.allset.reorder_deformers(object=ob.name, first="cluster1", second="ffd1")
        assert res == {'FINISHED'}, res

    win = bpy.context.window_manager.windows[0]
    with bpy.context.temp_override(window=win, screen=win.screen):
        run_rows([
            ("Reorder Deformers: whole nodes", "operators.deformer_order.apply_order", clustered_lattice, {
                "INPUTS node list arrow": arrow,
            }),
            ("New deformer after the others, with its parts", "operators.deformer_order.place_new", clustered, {
                "Deform > Cluster": _menu("Deform/Cluster"),
                "shelf Create Cluster": _shelf("Create Cluster"),
                "script cluster": lambda _s: cmds.cluster("pCube1"),
                "Deform > Soft Modification": _menu("Deform/Soft Modification Tool"),
                "Deform > Lattice": _menu("Deform/Lattice"),
                "shelf Create Lattice": _shelf("Create Lattice"),
                "script lattice": lambda _s: cmds.lattice("pCube1"),
            }),
            ("New wrap after the others, with its Base", "operators.deformer_order.place_new",
             clustered_and_sphere, {
                 "Deform > Wrap": _menu("Deform/Wrap"),
             }),
            ("Proximity Wrap driver: its Base with the node", "operators.deformer_order.tidy",
             clustered_and_sphere, {
                 "Deform > Proximity Wrap": _menu("Deform/Proximity Wrap"),
             }),
        ])
    _clean()


# --- One joint Translate channel: keyed, cut and locked alone --------------------------------------------------------

def test_joint_translate_channel_rows():
    """Which bone location curve a joint's Translate X stands for has one owner (cb_nodes.joint_location_indices):
    Key Selected, Breakdown Selected, S, setKeyframe -at, Set Key on Animated, cutKey -at and Delete Selected key or
    cut only that curve, like an object's Translate X; its lock has one owner too (cb_nodes.joint_lock_index: Lock
    Selected and Unlock Selected)."""
    def joint():
        import test_joint_delete_one_rule as jd
        _clean()
        jd._clean()
        cmds.select(clear=True)
        cmds.joint(p=(0, 0, 0))
        cmds.joint(p=(2, 0, 0))
        jd._pick_joints(["joint2"])
        cb.set_selected_channels(["tx"])
        return bpy.context.view_layer.objects.active.pose.bones["joint2"]

    def keyed():
        pb = joint()
        cmds.setKeyframe(at="translate")
        return pb

    win = bpy.context.window_manager.windows[0]
    with bpy.context.temp_override(window=win, screen=win.screen):
        run_rows([
            ("Key one joint Translate channel", "ui.cb_nodes.joint_location_indices", joint, {
                "Channel Box Key Selected": lambda _s: _ok(bpy.ops.allset.cb_key_selected()),
                "Channel Box Breakdown Selected": lambda _s: _ok(bpy.ops.allset.cb_breakdown_selected()),
                "S": lambda _s: _mod("operators.time_keys").set_key(bpy.context),
                "script setKeyframe -at": lambda _s: cmds.setKeyframe(at="translateX"),
            }),
            ("Find one joint Translate channel's curve", "ui.cb_nodes.joint_location_indices", keyed, {
                "Key > Set Key on Animated": lambda _s: _mod("operators.time_keys").set_key(bpy.context,
                                                                                             animated_only=True),
                "script cutKey -at": lambda _s: cmds.cutKey("joint2", at="translateX", clear=True),
                "Channel Box Delete Selected": lambda _s: _ok(bpy.ops.allset.cb_delete_keys()),
                "script keyframe -q -at": lambda _s: cmds.keyframe("joint2", q=True, at="translateX", kc=True),
            }),
            ("Lock one joint Translate channel", "ui.cb_nodes.joint_lock_index", joint, {
                "Channel Box Lock Selected": lambda _s: _ok(bpy.ops.allset.cb_lock(lock=True)),
                "Channel Box Unlock Selected": lambda _s: _ok(bpy.ops.allset.cb_lock(lock=False)),
            }),
        ])
    _clean()


# --- Joint plugs in the script commands ----------------------------------------------------------------------------

def test_joint_script_plug_rows():
    """The script commands resolve a joint name or plug (joint2, joint2.tx) through one resolver
    (cmds_shim.channel_node: the joint's Channel Box node), like an object's: getAttr, getAttr -lock, setAttr,
    setAttr -lock, setKeyframe, keyframe and cutKey; a joint key's value in Translate terms has one owner too
    (cb_values.joint_value_at: keyframe -q -vc, getAttr -time)."""
    def joint():
        _clean()
        cmds.select(clear=True)
        cmds.joint(p=(0, 0, 0))
        cmds.joint(p=(2, 0, 0))
        if bpy.context.mode != 'OBJECT':
            bpy.ops.object.mode_set(mode='OBJECT')

    def keyed():
        joint()
        cmds.setKeyframe("joint2", at="translate")

    run_rows([
        ("Find a joint plug", "command_line.cmds_shim.channel_node", joint, {
            "script getAttr joint.tx": lambda _s: cmds.getAttr("joint2.tx"),
            "script getAttr -lock": lambda _s: cmds.getAttr("joint2.tx", lock=True),
            "script setAttr joint.tx": lambda _s: cmds.setAttr("joint2.tx", 3),
            "script setAttr -lock": lambda _s: cmds.setAttr("joint2.tx", lock=True),
            "script setKeyframe joint.tx": lambda _s: cmds.setKeyframe("joint2.tx"),
            "script setKeyframe -at": lambda _s: cmds.setKeyframe("joint2", at="translateX"),
            "script cutKey joint.tx": lambda _s: cmds.cutKey("joint2.tx"),
        }),
        ("A joint key's Translate value", "ui.cb_values.joint_value_at", keyed, {
            "script keyframe -q -vc": lambda _s: cmds.keyframe("joint2", q=True, at="translateX", vc=True),
            "script keyframe joint.tx -q -vc": lambda _s: cmds.keyframe("joint2.tx", q=True, vc=True),
            "script getAttr -time": lambda _s: cmds.getAttr("joint2.tx", time=1),
        }),
    ])
    _clean()


# --- Set Driven Key on a joint's Translate -------------------------------------------------------------------------

def test_driven_key_joint_translate_rows():
    """Which bone location component and numbers a joint's Translate X stands for in Set Driven Key has one owner
    (driven_key_channels.joint_translate_chan: the Channel Box Translate numbers): the window's Key with the joint as
    driver or as driven, and Go to Previous / Next with the joint as driver."""
    import test_driven_key_joint_one_rule as dj

    def loaded(driver_joint):
        def setup():
            ctrl, pb, _twin = dj._scene("chain along X")
            if driver_joint:
                drv, dk, drn, nk = pb, "tx", ctrl, "ty"
            else:
                drv, dk, drn, nk = ctrl, "tx", pb, "tx"
            bpy.ops.allset.sdk_window()
            dj._load(drv, dk, 'DRIVER')
            dj._load(drn, nk, 'DRIVEN')
            return pb
        return setup

    def keyed():
        pb = loaded(True)()
        _ok(bpy.ops.allset.sdk_key())
        dj._set(pb, "tx", dj._cb(pb, "tx") + 1.0)
        _ok(bpy.ops.allset.sdk_key())
        return pb

    win = bpy.context.window_manager.windows[0]
    with bpy.context.temp_override(window=win, screen=win.screen):
        run_rows([
            ("Set Driven Key on a joint Translate", "operators.driven_key_channels.joint_translate_chan",
             loaded(True), {
                "Set Driven Key window Key (joint driver)": lambda _s: _ok(bpy.ops.allset.sdk_key()),
            }),
            ("Set Driven Key on a driven joint Translate", "operators.driven_key_channels.joint_translate_chan",
             loaded(False), {
                "Set Driven Key window Key (joint driven)": lambda _s: _ok(bpy.ops.allset.sdk_key()),
            }),
            ("Go to a joint driver's driven key", "operators.driven_key_channels.joint_translate_chan", keyed, {
                "Set Driven Key window Go to Previous":
                    lambda _s: _ok(bpy.ops.allset.sdk_go(direction='PREVIOUS')),
            }),
        ])
        bpy.ops.allset.sdk_close()
    dj._clean()


# --- a joint's Rotate and Scale ------------------------------------------------------------------------------------

def test_joint_rotate_scale_rows():
    """A joint's Rotate / Scale numbers (the turn and stretch in the joint's own Maya axes) have one owner: reading
    (cb_nodes.joint_rotate / joint_scale) for the Channel Box, the Attribute Editor, getAttr and keyframe -q -vc;
    writing (cb_nodes.joint_rotation / joint_bone_scale) for a typed value, setAttr and a key's value; and the bone
    component a channel keys, locks and drives (cb_nodes.joint_axis_map) for Key Selected, setKeyframe, Lock, Set
    Driven Key and the Graph Editor's curve name."""
    import test_joint_rotate_scale_one_rule as jr
    dkc = _mod("operators.driven_key_channels")

    def joint():
        return jr._chain("Joint Tool chain along X")

    def keyed():
        pb = joint()
        cmds.setKeyframe(pb.name, at="rotate")
        cmds.setKeyframe(pb.name, at="scale")
        return pb

    def ae(key):
        return lambda pb: getattr(pb, f"allset_ae_{key}_text")

    def ae_set(key, text):
        return lambda pb: setattr(pb, f"allset_ae_{key}_text", text)

    def key_selected(key):
        def run(_pb):
            cb.set_selected_channels([key])
            _ok(bpy.ops.allset.cb_key_selected())
        return run

    def lock(key):
        def run(_pb):
            cb.set_selected_channels([key])
            _ok(bpy.ops.allset.cb_lock(lock=True))
        return run

    win = bpy.context.window_manager.windows[0]
    with bpy.context.temp_override(window=win, screen=win.screen):
        _joint_rotate_scale_rows(joint, keyed, ae, ae_set, key_selected, lock, dkc)
    _clean()


def _joint_rotate_scale_rows(joint, keyed, ae, ae_set, key_selected, lock, dkc):
    run_rows([
        ("A joint's Rotate value", "ui.cb_nodes.joint_rotate", joint, {
            "Channel Box value": lambda pb: cb.get_value(pb, "rx"),
            "Channel Box text": lambda _pb: bpy.context.scene.allset_cb.rx_text,
            "Attribute Editor Rotate": ae("rx"),
            "script getAttr joint.rotate": lambda pb: cmds.getAttr(pb.name + ".rotate"),
            "script getAttr joint.rx": lambda pb: cmds.getAttr(pb.name + ".rx"),
        }),
        ("A joint key's Rotate value", "ui.cb_nodes.joint_rotate", keyed, {
            "script keyframe -q -vc": lambda pb: cmds.keyframe(pb.name, q=True, at="rotateX", vc=True),
            "script getAttr -time": lambda pb: cmds.getAttr(pb.name + ".rx", time=1),
        }),
        ("Write a joint's Rotate", "ui.cb_nodes.joint_rotation", joint, {
            "Channel Box typed": lambda pb: cb.apply_entry("rx", "30", nodes=[pb]),
            "Attribute Editor typed": ae_set("rx", "30"),
            "script setAttr joint.rx": lambda pb: cmds.setAttr(pb.name + ".rx", 30),
            "script setAttr joint.rotate": lambda pb: cmds.setAttr(pb.name + ".rotate", 10, 20, 30),
        }),
        ("Write a joint key's Rotate", "ui.cb_nodes.joint_rotation", keyed, {
            "script setKeyframe -v": lambda pb: cmds.setKeyframe(pb.name, at="rotateX", t=10, v=60),
            "script keyframe -e -vc": lambda pb: cmds.keyframe(pb.name, e=True, at="rotateX", t=(1, 1), vc=45),
        }),
        ("A joint's Scale value", "ui.cb_nodes.joint_scale", joint, {
            "Channel Box value": lambda pb: cb.get_value(pb, "sx"),
            "Attribute Editor Scale": ae("sx"),
            "script getAttr joint.scale": lambda pb: cmds.getAttr(pb.name + ".scale"),
        }),
        ("Write a joint's Scale", "ui.cb_nodes.joint_bone_scale", joint, {
            "Channel Box typed": lambda pb: cb.apply_entry("sx", "2", nodes=[pb]),
            "Attribute Editor typed": ae_set("sx", "2"),
            "script setAttr joint.sx": lambda pb: cmds.setAttr(pb.name + ".sx", 2),
        }),
        ("The bone component of a joint's Rotate / Scale", "ui.cb_nodes.joint_axis_map", joint, {
            "Channel Box Key Selected": key_selected("rx"),
            "script setKeyframe -at rotateX": lambda pb: cmds.setKeyframe(pb.name, at="rotateX"),
            "Channel Box Lock Selected": lock("sx"),
            "Set Driven Key channel": lambda pb: dkc.chan(pb, "rx"),
        }),
        ("The Maya name of a joint's Rotate curve", "ui.cb_nodes.joint_axis_map", keyed, {
            "Graph Editor curve name": lambda pb: _mod("ui.graph_channels").attr_label(cb.fcurve(pb, "rx")),
        }),
    ])


def test_joint_channel_state_rows():
    """Whether a joint's Translate / Rotate channel is keyed or animated has one owner (cb_values.channel_fcurves:
    every bone curve the channel reads): the Channel Box row colour, the row state held while a move runs, the
    Attribute Editor row, Set Key on Animated, Auto Key and keyframe -q."""
    import test_joint_channel_state_one_rule as js

    def bent():
        pb = js._joint(js.BENT)
        key, path, _main, other = js._mixed(pb, "LOC")
        js._key_component(pb, path, other, (1,))
        return pb, key

    win = bpy.context.window_manager.windows[0]
    with bpy.context.temp_override(window=win, screen=win.screen):
        _joint_channel_state_rows(js, bent)
    js._clean()


def _joint_channel_state_rows(js, bent):
    run_rows([
        ("A joint channel's key state", "ui.cb_values.channel_fcurves", bent, {
            "Channel Box row": lambda s: cb.row_state(*s),
            "Channel Box row while moving": lambda s: js._held_state(*s),
            "Attribute Editor row": lambda s: cb.channel_state(*s),
            "Key > Set Key on Animated": lambda s: _mod("operators.time_keys").animated(*s),
            "Auto Key": lambda s: cb.auto_keys(*s),
            "script keyframe -q": lambda s: cmds.keyframe(s[0].name, q=True, at=js.ATTRS[s[1]], kc=True),
        }),
    ])


def test_joint_channel_edit_rows():
    """Editing a joint's Translate / Rotate channel by its plug takes every bone curve it reads
    (operators.key_nodes.plug_curves: keyframe -e -tc / -vc), and the channel is driven when any of them is
    (ui.cb_values.joint_drivers: the Channel Box and Attribute Editor rows, Break Connections,
    Select Connection)."""
    import test_joint_channel_edits_one_rule as je
    js = je.js

    def keyed():
        pb, key, *_rest = je._bent("LOC")
        return pb, key

    def driven():
        pb = js._joint(js.BENT)
        key, path, _main, other = js._mixed(pb, "LOC")
        pb.driver_add(path, other)
        return pb, key

    win = bpy.context.window_manager.windows[0]
    with bpy.context.temp_override(window=win, screen=win.screen):
        run_rows([
            ("A joint channel's plug edit", "operators.key_nodes.plug_curves", keyed, {
                "script keyframe -e -tc": lambda s: cmds.keyframe(s[0].name, e=True, at=js.ATTRS[s[1]], r=True,
                                                                  tc=1),
                "script keyframe -e -vc": lambda s: cmds.keyframe(s[0].name, e=True, at=js.ATTRS[s[1]], vc=1),
            }),
            ("Whether a joint channel is driven", "ui.cb_values.joint_drivers", driven, {
                "Channel Box row": lambda s: cb.row_state(*s),
                "Attribute Editor row": lambda s: cb.channel_state(*s),
                "Break Connections": lambda s: _mod("ui.cb_values").break_connection(*s),
                "Select Connection": lambda s: _mod("ui.cb_channels").connection(*s),
            }),
        ])
    js._clean()


def test_joint_rotate_order_rows():
    """A joint's Rotate Order is in its own Maya axes: writing it maps the Maya order to the bone's Euler mode
    (cb_nodes.joint_bone_rotation_mode) for the Channel Box menu, setAttr .rotateOrder / .ro, Reorder Rotation, new
    Joint Tool and script joints, and Mirror Joints; reading it maps back (cb_nodes.joint_rotate_order) for getAttr
    .rotateOrder / .ro and the Attribute Editor menu."""
    import test_joint_rotate_order_one_rule as ro

    def joint():
        return ro._joint("Joint Tool chain along X")

    def cb_menu(_pb):
        _ok(bpy.ops.allset.cb_rotate_order(order='ZXY'))

    def joint_tool(_pb):
        _ok(bpy.ops.object.mode_set(mode='OBJECT'))
        _ok(bpy.ops.allset.joint_tool(points=json.dumps([[0, 6, 0], [2, 6, 0]])))

    win = bpy.context.window_manager.windows[0]
    with bpy.context.temp_override(window=win, screen=win.screen):
        run_rows([
            ("Set a joint's Rotate Order", "ui.cb_nodes.joint_bone_rotation_mode", joint, {
                "Channel Box Rotate Order menu": cb_menu,
                "script setAttr .rotateOrder": lambda pb: cmds.setAttr(pb.name + ".rotateOrder", 2),
                "script setAttr .ro": lambda pb: cmds.setAttr(pb.name + ".ro", 2),
                "Modify > Reorder Rotation": lambda _pb: _ok(bpy.ops.allset.reorder_rotation(order='ZXY')),
                "Joint Tool new joints": joint_tool,
                "script joint": lambda _pb: (cmds.select(clear=True), cmds.joint(p=(0, 6, 0))),
                "Mirror Joints copy": lambda pb: _mod("operators.joints").copy_rotate(pb.id_data,
                                                                                      {pb.name: "joint3"}),
            }),
            ("Read a joint's Rotate Order", "ui.cb_nodes.joint_rotate_order", joint, {
                "script getAttr .rotateOrder": lambda pb: cmds.getAttr(pb.name + ".rotateOrder"),
                "script getAttr .ro": lambda pb: cmds.getAttr(pb.name + ".ro"),
                "Attribute Editor menu": ro._ae_text,
            }),
        ])
    _clean()


def test_joint_rest_edit_order_rows():
    """An edit of a joint's rest axes keeps its Maya rotate order and Rotate values: every entry that changes a
    joint's rest settles it through joint_common.end_rest_edit after Edit mode ends (Orient Joint, Mirror Joints,
    Insert / Remove / Disconnect / Connect Joint, Reroot Skeleton, the script joint command, the Joint Tool and the
    user's own Edit-mode session)."""
    import test_joint_rest_edit_order_one_rule as rest
    tool = _mod("operators.skeleton_menu").ALLSET_OT_insert_joint_tool

    def chain():
        return rest._chain(False)

    def entry(name):
        edit, names, _posed = rest.EDITS[name]
        return lambda arm: edit(arm, names)

    def joint_tool(arm):
        rest._pick(arm, ["joint4"])
        _ok(bpy.ops.allset.joint_tool(points=json.dumps([[8, 0, 0]])))

    win = bpy.context.window_manager.windows[0]
    with bpy.context.temp_override(window=win, screen=win.screen):
        run_rows([
            ("Keep a joint's Rotate Order through a rest edit", "operators.joint_common.end_rest_edit", chain, {
                "Skeleton > Orient Joint": entry("Orient Joint yzx"),
                "Skeleton > Orient Joint to World": entry("Orient Joint to World"),
                "Skeleton > Mirror Joints": entry("Mirror Joints"),
                "Skeleton > Insert Joint Tool": Static(tool._finish),
                "Skeleton > Remove Joint": entry("Remove Joint"),
                "Skeleton > Disconnect Joint": entry("Disconnect Joint"),
                "Skeleton > Connect Joint": entry("Connect Joint"),
                "Skeleton > Reroot Skeleton": entry("Reroot Skeleton"),
                "script joint": entry("script joint adds a child"),
                "Joint Tool": joint_tool,
                "Edit mode session (Tab, Move tool)": entry("Edit mode move"),
            }),
        ])
    _clean()


def test_mirror_joints_copy_rotate_rows():
    """Mirror Joints' copies keep the source Rotate and Rotate Order in every mode: from Pose mode now, from Edit mode
    (Tab, the Move tool on joints) when the session ends (joint_common.after_rest_edit), both through
    joints.set_copy_rotate."""
    import test_joint_rest_edit_order_one_rule as rest
    import test_mirror_joints_mode_one_rule as mm

    def chain():
        return rest._chain(True)

    win = bpy.context.window_manager.windows[0]
    with bpy.context.temp_override(window=win, screen=win.screen):
        run_rows([
            ("Mirror Joints copies the source Rotate", "operators.joints.set_copy_rotate", chain, {
                "Skeleton > Mirror Joints (Pose mode)": lambda arm: mm._mirror(arm, 'POSE', "BEHAVIOR"),
                "Skeleton > Mirror Joints (Edit mode)": lambda arm: mm._mirror(arm, 'EDIT', "BEHAVIOR"),
                "Skeleton > Mirror Joints Options (Edit mode)": lambda arm: mm._mirror(arm, 'EDIT', "ORIENTATION"),
            }),
        ])
    _clean()


def test_rig_fbx_joint_axes_rows():
    """A rig FBX joint whose Rotate keys are copied onto bone axes gets its file's axes as its Maya frame
    (joint_frames.fix_frames, the store Orient Joint and the Joint Tool use) and its Rotate Order from them
    (cb_nodes.joint_bone_rotation_mode), so every reader of the joint's axes gives the file's numbers."""
    import test_rig_fbx_import_axes_one_rule as fa

    def imported(path):
        _ok(bpy.ops.allset.file_import('EXEC_DEFAULT', filepath=path))

    win = bpy.context.window_manager.windows[0]
    with bpy.context.temp_override(window=win, screen=win.screen):
        run_rows([
            ("A rig FBX joint's axes from its file", "operators.joint_frames.fix_frames", fa.exported_rig, {
                "File > Import (rig FBX)": imported,
            }),
            ("A rig FBX joint's Rotate Order from its file", "ui.cb_nodes.joint_bone_rotation_mode",
             fa.exported_rig, {
                "File > Import (rig FBX)": imported,
            }),
        ])
    _clean()


def test_rig_fbx_export_rotate_order_rows():
    """The rig FBX export writes each joint's Rotate Order (cb_nodes.rotate_order, the one reading the Channel Box
    and getAttr .rotateOrder share) as its RotationOrder, its Lcl Rotation in that order."""
    import os
    import test_rig_fbx_export_order_one_rule as eo

    def rig():
        scene = eo._scene()
        eo._rig(scene)
        scene.frame_set(1)
        for ob in scene.objects:
            ob.select_set(True)
        os.makedirs(eo.OUT, exist_ok=True)
        return os.path.join(eo.OUT, "route.fbx")

    def export(op):
        def run(path):
            _ok(_op(op, 'EXEC_DEFAULT', export_type='FBX', filepath=path, animation=True))
        return run

    win = bpy.context.window_manager.windows[0]
    with bpy.context.temp_override(window=win, screen=win.screen):
        run_rows([
            ("A joint's Rotate Order in the rig FBX export", "ui.cb_nodes.rotate_order", rig, {
                "File > Export All (FBX)": export("allset.file_export_all"),
                "File > Export Selection (FBX)": export("allset.file_export_selection"),
            }),
        ])
    _clean()


def test_joint_orient_reroot_rows():
    """Orienting a joint's axes has one rule (joint_frames.orient_bones) for the Joint Tool's finish and Orient
    Joint; Reroot Skeleton's hierarchy turn and the rest that keeps the pose live in rig_maya.reroot."""
    import test_joint_orient_reroot_one_rule as jor

    def bent():
        return jor._script(jor.CHAINS["A"])

    def picked(arm):
        jor._pose_mode(arm, "joint1")

    def orient_menu(arm):
        picked(arm)
        _ok(bpy.ops.allset.menu_item(item="Skeleton/Orient Joint"))

    def orient_op(arm):
        picked(arm)
        _ok(bpy.ops.allset.orient_joint(auto_secondary=False))

    def tool(_arm):
        jor._tool(jor.CHAINS["B"])

    def line():
        return jor._line(True)

    def reroot_menu(arm):
        jor._reroot(arm, "joint3")

    def reroot_op(arm):
        jor._pose_mode(arm, "joint3")
        _ok(bpy.ops.allset.reroot_skeleton())

    win = bpy.context.window_manager.windows[0]
    with bpy.context.temp_override(window=win, screen=win.screen):
        run_rows([
            ("Orient a joint's axes", "operators.joint_frames.orient_bones", bent, {
                "Skeleton > Orient Joint": orient_menu,
                "Orient Joint (operator, options)": orient_op,
                "Joint Tool (finish)": tool,
            }),
            ("Reroot a skeleton", "operators.rig_maya.reroot", line, {
                "Skeleton > Reroot Skeleton": reroot_menu,
                "Reroot Skeleton (operator)": reroot_op,
            }),
        ])
    _clean()


def test_duplicate_extract_separate_rows():
    """Separate duplicated / extracted faces has one rule (duplicate_face._separate_copies: only the shells of the
    new faces become objects) for Edit Mesh > Duplicate and Extract from every entry."""
    import test_duplicate_extract_separate_one_rule as des

    def scene():
        return des._scene()

    def entry(run):
        return lambda _ob: run()

    old = des.option_windows.saved("duplicate_face")
    des.option_windows.store("duplicate_face", {"separate": True, "offset": 0.0})
    win = bpy.context.window_manager.windows[0]
    try:
        with bpy.context.temp_override(window=win, screen=win.screen):
            run_rows([
                ("Separate duplicated faces", "operators.duplicate_face._separate_copies", scene,
                 {name: entry(run) for name, run in des.DUPLICATE_ON.items()}),
                ("Separate extracted faces", "operators.duplicate_face._separate_copies", scene,
                 {name: entry(run) for name, run in des.EXTRACT_ON.items()}),
            ])
    finally:
        des.option_windows.store("duplicate_face", old)
        des._clean()


# --- the CVs of a whole curve under a lattice: inside or outside judged on every update -----------------------------

def test_lattice_curve_judged_rows():
    """Whether the CVs of a whole curve are inside a lattice's box is judged in one place
    (operators/ffd_inside.judge_curve) when the lattice is made, on every update after the CVs move and when a file
    is opened."""
    import os
    import tempfile

    import test_lattice_inside_curves_one_rule as lic

    def made():
        lic._fresh()
        mesh, nurbs, bezier = lic._scene()
        lic._pick(mesh, nurbs, bezier)
        return (mesh.name, nurbs.name, bezier.name)

    def with_lattice():
        names = made()
        _ok(bpy.ops.allset.menu_item(item="Deform/Lattice"))
        return names

    def slid(names):
        lic._slide(*(bpy.data.objects[n] for n in names))

    def reopened(_names):
        path = os.path.join(tempfile.mkdtemp(prefix="allset_ffd_"), "lattice_curves.blend")
        bpy.ops.wm.save_as_mainfile(filepath=path)
        bpy.ops.wm.open_mainfile(filepath=path)

    win = bpy.context.window_manager.windows[0]
    with bpy.context.temp_override(window=win, screen=win.screen):
        run_rows([
            ("Lattice: a whole curve's CVs judged (made)", "operators.ffd_inside.judge_curve", made, {
                "Deform > Lattice": _menu("Deform/Lattice"),
                "script lattice": lambda _s: cmds.lattice("pCube1", "curve1", "bezier1", divisions=(2, 5, 2)),
            }),
            ("Lattice: a whole curve's CVs judged (later)", "operators.ffd_inside.judge_curve", with_lattice, {
                "update after the CVs move": slid,
                "file opened": reopened,
            }),
        ])
    lic._fresh()


def test_joint_rest_edit_keys_rows():
    """A keyed joint keeps each channel's keys through an edit of its rest axes: every entry that changes a joint's
    rest moves its curves through joint_rest_curves.keep_curves (run by joint_common.end_rest_edit)."""
    import test_joint_rest_edit_keys_one_rule as rk

    def scene():
        return rk._scene()[0]

    def entry(name):
        edit, names, _posed = rk.EDITS[name]
        return lambda arm: edit(arm, names)

    win = bpy.context.window_manager.windows[0]
    with bpy.context.temp_override(window=win, screen=win.screen):
        run_rows([
            ("Keep a joint's keys on its channels through a rest edit", "operators.joint_rest_curves.keep_curves",
             scene, {
                 "Skeleton > Orient Joint": entry("Orient Joint yzx"),
                 "Skeleton > Insert Joint Tool": entry("Insert Joint Tool"),
                 "script joint": entry("script joint adds a child"),
                 "Edit mode session (Tab, Move tool)": entry("Edit mode move"),
                 "Skeleton > Mirror Joints": entry("Mirror Joints"),
             }),
        ])
    rk._clean()


# --- a lattice deforms in world space: its base kept when it is made, the objects' Base Hooks follow it -------------

def test_lattice_world_base_rows():
    """A lattice's base is kept in one place when the lattice is made (operators/ffd_inside.set_base); each object's
    ``<ffd>Base`` Hook takes it against where the object is in one place (operators/ffd_inside.follow), on every
    update after the object or the lattice moves and when a file is opened."""
    import os
    import tempfile

    import test_lattice_world_move_one_rule as lwm

    def made():
        lwm._fresh()
        cube = lwm._cube()
        lwm._pick(cube)
        return cube.name

    def with_lattice():
        name = made()
        _ok(bpy.ops.allset.menu_item(item="Deform/Lattice"))
        return name

    def moved(name):
        lwm._move(bpy.data.objects[name], 0.5)

    def lattice_moved(_name):
        lob = bpy.data.objects["ffd1Lattice"]
        lob.location.x += 0.1
        lwm._settle()

    def reopened(_name):
        path = os.path.join(tempfile.mkdtemp(prefix="allset_ffd_"), "lattice_world.blend")
        bpy.ops.wm.save_as_mainfile(filepath=path)
        bpy.ops.wm.open_mainfile(filepath=path)

    win = bpy.context.window_manager.windows[0]
    with bpy.context.temp_override(window=win, screen=win.screen):
        run_rows([
            ("Lattice: base kept (made)", "operators.ffd_inside.set_base", made, {
                "Deform > Lattice": _menu("Deform/Lattice"),
                "script lattice": lambda _s: cmds.lattice("pCube1", divisions=(2, 5, 2), objectCentered=True),
            }),
            ("Lattice: Base Hooks follow (later)", "operators.ffd_inside.follow", with_lattice, {
                "update after the object moves": moved,
                "update after the lattice moves": lattice_moved,
                "file opened": reopened,
            }),
        ])
    lwm._fresh()


def test_joint_keyed_edits_maya_rows():
    """Orient Joint on a chain with a rotated joint orients nothing (joints.orient); P / Shift+P keep a joint's posed
    place under a posed parent (joints._keep_posed_place), its Translate keys keyed again on its bone's components
    (joint_rest_curves._rekey_translate)."""
    import test_joint_keyed_edits_maya_one_rule as ke

    def rotated():
        return ke._scene("joint2")

    def at_5():
        arm = ke._scene("joint2")
        ke._frame(5)
        return arm

    def picked(names, run):
        def entry(arm):
            ke._pick(arm, names)
            run(arm)
        return entry

    unparent = {"Shift+P": picked(["joint3"], _key("Pose", "P", shift=True)),
                "Edit > Unparent": picked(["joint3"], _menu("Edit/Unparent"))}
    win = bpy.context.window_manager.windows[0]
    with bpy.context.temp_override(window=win, screen=win.screen):
        run_rows([
            ("Orient Joint with a rotated joint orients nothing", "operators.joints.orient", rotated, {
                "Skeleton > Orient Joint": lambda arm: _ok(ke._orient_menu(arm)),
                "Orient Joint Options > Orient": lambda arm: _ok(ke._orient_op(arm)),
            }),
            ("Parent / unparent joints keep their posed place", "operators.joints._keep_posed_place", at_5, {
                **unparent,
                "P": picked(["joint4", "joint2"], _key("Pose", "P")),
                "Edit > Parent": picked(["joint4", "joint2"], _menu("Edit/Parent")),
            }),
            ("Key a joint's Translate again when its axes end off its bone's",
             "operators.joint_rest_curves._rekey_translate", at_5, unparent),
        ])
    ke.jor._clean()
