"""The key selection after a command that makes keys, like Maya: Set Key, Auto Key, setKeyframe, Bake Simulation, a motion
path, ... leave the keys that were selected selected and no new one; Paste of the Key menu and of the key editors and
the key tools select the new keys and no other; Bake Channel and Merge Layers leave none selected. After a copy a paste
in the Graph Editor and the Dope Sheet therefore goes where it goes without the command."""
from importlib import import_module
from types import SimpleNamespace

import bpy
from mathutils import Vector

import hard_scenes as hs
import kit
import test_graph_joint_rotate_parity_one_rule as gj
import test_keys_one_rule as kr
import test_node_key_two_objects_one_rule as nk
import test_paste_back_one_rule as pb
import test_step223_ik_fk as IK

B = "b"


def _module(name):
    return import_module(f"{kit.MODULE}.operators.{name}")


def _b():
    return bpy.data.objects[B]


def _run(op, **kw):
    assert op('EXEC_DEFAULT', **kw) == {'FINISHED'}, op


def _colour():
    me = _b().data
    me.color_attributes.active_color = me.color_attributes.new("colorSet1", 'FLOAT_COLOR', 'CORNER')


def _rigid():
    bpy.context.view_layer.objects.active = _b()
    with bpy.context.temp_override(object=_b(), active_object=_b(), selected_objects=[_b()]):
        bpy.ops.rigidbody.object_add()


def _path():
    curve = bpy.data.curves.new("path", 'CURVE')
    curve.dimensions = '3D'
    spline = curve.splines.new('NURBS')
    spline.points.add(3)
    for i, point in enumerate(spline.points):
        point.co = (i * 2.0, float(i % 2), 0.0, 1.0)
    spline.order_u, spline.use_endpoint_u = 4, True
    bpy.context.scene.collection.objects.link(bpy.data.objects.new("path", curve))


def _on_path():
    _path()
    _attach()


def _attach():
    _module("motion_path_228").attach(bpy.context, [_b()], bpy.data.objects["path"], start=1.0, end=30.0)


def _set_path_key():
    bpy.context.scene.frame_set(20)
    _run(bpy.ops.allset.motion_path_key)


def _trail():
    move = _module("motion_trail_edit").KeyMove(bpy.context, [((B, ""), 5)])
    move.apply(Vector((0.5, 0.5, 0.0)))


def _add_key():
    """A middle click of the Add Key tool in the Graph Editor."""
    tool = _module("graph_menu_198").ALLSET_OT_add_key_tool
    with kr.Editor('FCURVES') as _editor:
        area = bpy.context.area
        region = next(r for r in area.regions if r.type == 'WINDOW')
        event = SimpleNamespace(type='MIDDLEMOUSE', value='PRESS', mouse_x=region.x + region.width // 2,
                                mouse_y=region.y + region.height // 2)
        stand_in = SimpleNamespace(_lookup=lambda: (bpy.context.window, area, region))
        assert tool.modal(stand_in, bpy.context, event) == {'RUNNING_MODAL'}


def _layer():
    _run(bpy.ops.allset.anim_layer_create, from_selected=True)


def _keyed_layer():
    _layer()
    pb._set_key(at=10)()


def _rotation(mode):
    curves = _module("graph_curves_203")
    return lambda: curves.change_rotation_interp(_b(), "", mode)


def _key_sync():
    """Within the selected keys' time range every curve gets a key where another has one."""
    pb.select_keys({B: "tx"})
    _module("graph_curves_203").key_sync(list(pb.compat.id_fcurves(_b())))


def _key_between():
    _b().keyframe_insert("location", index=0, frame=5)


def _duplicate(**kw):
    def run():
        pb._pick("a")
        _run(bpy.ops.allset.duplicate_special, **kw)
        pb._pick(B)
    return run


def _at(frame, run):
    def both():
        bpy.context.scene.frame_set(frame)
        run()
    return both


def _menu(path):
    return lambda: pb.jp._ok(bpy.ops.allset.menu_item(item=path))


def _rows(op, keys=("tx", "ry"), **kw):
    """Channel Box command ``op`` with the rows ``keys`` picked."""
    return lambda: pb.jp._ok(hs.picked_rows(op, keys, **kw))


def _set_keyframe(**kw):
    return lambda: gj.cmds.setKeyframe(B, **kw)


def _auto_script_value():
    scene = bpy.context.scene
    scene.allset_auto_key = True
    try:
        gj.cmds.setAttr(f"{B}.tx", 7.0)
    finally:
        scene.allset_auto_key = False


def _in_editor(ui_type, run):
    def inside():
        with kr.Editor(ui_type):
            run()
    return inside


def _insert_tool():
    """The Insert Key tool's click at frame 5 on the curves of the selected keys."""
    keys = _module("graph_keys")
    with kr.Editor('FCURVES'):
        assert keys.insert_on(keys.insert_curves(list(bpy.context.visible_fcurves)), 5)


def _copied_from_a(copy):
    """The keys of a's Translate X and Y copied, b picked again."""
    def run():
        pb._pick("a")
        pb.select_keys({"a": "tx ty"})
        bpy.context.scene.frame_set(1)
        copy()
        pb._pick(B)
    return run


KEY_COPY = _menu("Key/Copy Keys")


def _segments():
    scope = _module("key_scope")
    scope.delete_scope(bpy.context, scope.KeyScope(time_range="Start/End", start=3.0, end=6.0), method="Segments")



# command -> (what the scene needs, before the copy; the command)
COMMANDS = {
    "Bake Simulation": (None, lambda: _run(bpy.ops.allset.bake_simulation)),
    "Set Keyframe for Vertex Color": (_colour, lambda: _run(bpy.ops.allset.color_keyframe)),
    "Attach to Motion Path": (_path, _attach),
    "Set Motion Path Key": (_on_path, _set_path_key),
    "Set Active Key": (_rigid, lambda: _run(bpy.ops.allset.fx_rigid_key, passive=False)),
    "Set Passive Key": (_rigid, lambda: _run(bpy.ops.allset.fx_rigid_key, passive=True)),
    "a key made on a motion trail": (None, _trail),
    "Add Key tool": (None, _add_key),
    "Zero Key Layer": (_keyed_layer, lambda: _run(bpy.ops.allset.anim_layer_zero_key)),
    "Merge Layers": (_keyed_layer, lambda: _run(bpy.ops.allset.anim_layer_merge)),
    "Duplicate Layer": (_keyed_layer, lambda: _run(bpy.ops.allset.anim_layer_duplicate)),
    "Delete Keys, Segments": (None, _segments),
    "Synchronized Euler": (None, _rotation("EULER")),
    "Key Sync Filter": (_key_between, _key_sync),
    "Duplicate Special": (None, _duplicate()),
    "Duplicate Special, Input Graph": (None, _duplicate(input_graph=True)),
    "Duplicate Special, Input Connections": (None, _duplicate(input_connections=True)),
}


# commands that leave the selection as it was: (what the scene needs, the command)
KEEP = {
    **{name: row for name, row in COMMANDS.items() if name not in ("Add Key tool", "Merge Layers")},
    "S": (None, _at(20, _menu("Key/Set Key"))),
    "S on the keys": (None, _at(10, _menu("Key/Set Key"))),
    "Shift+W": (None, _at(20, lambda: _run(bpy.ops.allset.set_key, channels='TRANSLATE'))),
    "Shift+E on the keys": (None, _at(10, lambda: _run(bpy.ops.allset.set_key, channels='ROTATE'))),
    "Shift+R": (None, _at(20, lambda: _run(bpy.ops.allset.set_key, channels='SCALE'))),
    "Set Breakdown Key": (None, _at(20, _menu("Key/Set Breakdown Key"))),
    "Set Key on Animated": (None, _at(20, _menu("Key/Set Key on Animated"))),
    "Insert Key": (None, _at(5, _menu("Key/Insert Key"))),
    "Hold Current Keys": (None, _at(5, _menu("Key/Hold Current Keys"))),
    "setKeyframe": (None, _at(20, _set_keyframe())),
    "setKeyframe -time on the keys": (None, _set_keyframe(attribute="translateX", time=10, value=3.0)),
    "Auto Key": (None, lambda: pb._auto_key()()),
    "Auto Key on the keys": (None, lambda: pb._auto_key(10)()),
    "Auto Key of a script value": (None, _at(20, _auto_script_value)),
    "Key Selected": (None, _at(20, _rows("cb_key_selected"))),
    "Breakdown Selected": (None, _at(20, _rows("cb_breakdown_selected"))),
    "Key All Keyable": (None, _at(20, _rows("cb_key_all"))),
    "Breakdown All": (None, _at(20, _rows("cb_breakdown_all"))),
    "Time Slider Paste": (_copied_from_a(KEY_COPY), _at(20, lambda: pb.jp.PASTES["Time Slider Paste"](None))),
    "Channel Box Paste Selected": (_copied_from_a(KEY_COPY), _at(20, _rows("cb_clipboard", ("tx",), action="PASTE"))),
}
# those among them that go by the rule of the others
LIKE_THE_OTHERS = ("Set Keyframe for Vertex Color", "a key made on a motion trail", "Zero Key Layer", "Duplicate Layer",
                    "Delete Keys, Segments", "Synchronized Euler", "Duplicate Special",
                    "Duplicate Special, Input Graph", "Duplicate Special, Input Connections", "Set Key on Animated",
                    "Auto Key of a script value", "Key Selected", "Breakdown Selected", "Key All Keyable",
                    "Breakdown All", "Set Passive Key")
ALL_OF_A = {f"b.{attr}": (20.0, 29.0) for attr in pb.ALL.split()}       # what Key > Copy Keys takes
# command -> (what the scene needs, the command, the new keys selected after it: {channel: times})
NEW = {
    "Insert Key tool": (None, _insert_tool, {"b.tx": (5.0,)}),
    "Add Key tool": (None, _add_key, None),                 # one key, where the mouse is
    "Key > Paste Keys": (_copied_from_a(KEY_COPY), _at(20, _menu("Key/Paste Keys")),
                         ALL_OF_A),
    "Graph Editor Paste, copied outside": (_copied_from_a(KEY_COPY),
                                           _at(20, lambda: pb.run_key_edit("PASTE", 'FCURVES')),
                                           ALL_OF_A),
    "Dope Sheet Paste, copied outside": (_copied_from_a(KEY_COPY),
                                         _at(20, lambda: pb.run_key_edit("PASTE", 'DOPESHEET')),
                                         ALL_OF_A),
    **{f"{name} Paste": (_copied_from_a(lambda ui_type=ui_type: pb.run_key_edit("COPY", ui_type)),
                         _at(20, lambda ui_type=ui_type: pb.run_key_edit("PASTE", ui_type)), {"b.tx": (20.0, 29.0)})
       for name, ui_type in pb.EDITORS.items()},
}
EMPTIED = {
    **{f"{name} Bake Channel": (None, _in_editor(ui_type, lambda: _run(bpy.ops.allset.bake_channel)))
       for name, ui_type in pb.EDITORS.items()},
    "Merge Layers": (_keyed_layer, lambda: _run(bpy.ops.allset.anim_layer_merge)),
}


def selected():
    """{"b.tx": the times of its selected keys} of every curve of the scene's objects and their data, those of the
    animation layers too."""
    names = {where: attr for attr, where in pb.CHANNELS.items()}
    out = {}
    for ob in bpy.context.scene.objects:
        for idb in (ob, ob.data, getattr(ob.data, "shape_keys", None)):
            if idb is None or idb.animation_data is None:
                continue
            curves = [fc for tr in idb.animation_data.nla_tracks for st in tr.strips
                      for fc in pb.compat.action_fcurves(st.action)] or pb.compat.id_fcurves(idb)
            for fc in curves:
                times = tuple(round(kp.co.x, 3) for kp in fc.keyframe_points if kp.select_control_point)
                if times:
                    out[f"{ob.name}.{names.get((fc.data_path, fc.array_index), fc.data_path)}"] = times
    return out


def handles():
    """How many tangent handles are selected."""
    return sum(kp.select_left_handle + kp.select_right_handle for ob in bpy.context.scene.objects
               for fc in pb.compat.id_fcurves(ob) for kp in fc.keyframe_points)


def _scene(needs, clicked):
    pb.channel_scene()
    pb._pick(B)
    if needs:
        needs()
    pb._pick(B)
    pb.select_keys({B: clicked}, (10,))


def _undone_and_redone(name, before, after, bad):
    if name not in ("Add Key tool", "Key > Paste Keys"):        # they have their own step
        bpy.ops.ed.undo_push(message=name)
    for run, want in ((bpy.ops.ed.undo, before), (bpy.ops.ed.redo, after)):
        run()
        if selected() != want:
            bad[name, run.idname_py(), str(before)] = selected()


def test_the_keys_selected_before_are_the_ones_after():
    bad = {}
    for name, (needs, command) in KEEP.items():
        for clicked in ("", "tx", "tx ry sx"):
            if name == "Key Sync Filter" and not clicked:
                continue                    # it asks for selected keys
            _scene(needs, clicked)
            if name == "Key Sync Filter":   # the command selects its own
                pb.select_keys({B: "tx"})
            bpy.ops.ed.undo_push(message="clicked")
            before, held = selected(), handles()
            command()
            if selected() != before or handles() != held:
                bad[name, clicked] = selected(), before, handles(), held
            _undone_and_redone(name, before, before, bad)
    assert set(LIKE_THE_OTHERS) <= set(KEEP)
    assert not bad, "\n".join(f"{row}: {got}" for row, got in bad.items())


def test_the_new_keys_are_the_selected_ones():
    bad = {}
    for name, (needs, command, want) in NEW.items():
        _scene(needs, "tx")
        bpy.ops.ed.undo_push(message="clicked")
        before, keys = selected(), pb._all_keys()
        command()
        got = selected()
        if want is None:
            new = {time for time in pb._all_keys()[B, "location", 0] if time not in keys[B, "location", 0]}
            want = {"b.tx": tuple(new)}
            assert len(new) == 1, new
        if got != want:
            bad[name] = got, want
        _undone_and_redone(name, before, got, bad)
    assert not bad, bad


def test_no_key_is_selected_after_it():
    bad = {}
    for name, (needs, command) in EMPTIED.items():
        _scene(needs, "tx")
        if name != "Merge Layers":
            pb.select_keys({B: "tx"})       # the range that is baked
        bpy.ops.ed.undo_push(message="clicked")
        before, keys = selected(), pb._all_keys()
        assert before, name
        command()
        if selected() or pb._all_keys() == keys:
            bad[name] = selected()
        _undone_and_redone(name, before, {}, bad)
    assert not bad, bad


def test_a_paste_that_moves_keys_keeps_them_selected():
    """Paste Selected at 5 moves b's key at 10 by the length of what is pasted, 9 frames."""
    _scene(_copied_from_a(KEY_COPY), "tx ry")
    _at(5, _rows("cb_clipboard", ("tx",), action="PASTE"))()
    assert selected() == {"b.tx": (19.0,), "b.ry": (10.0,)}, selected()


def _select_first_key():
    """The first key of the first curve of the scene selected, no other; False without curves."""
    done = False
    for _name, fc in _module("key_scope")._scene_curves(bpy.context):
        for i, kp in enumerate(fc.keyframe_points):
            kp.select_control_point = kp.select_left_handle = kp.select_right_handle = not done and i == 0
        done = done or len(fc.keyframe_points) > 0
    return done


# entry -> its call: Set Key on every channel
SET_KEY = {"S": lambda: bpy.ops.allset.set_key('EXEC_DEFAULT', True),
           "Key > Set Key": lambda: bpy.ops.allset.menu_item('EXEC_DEFAULT', True, item="Key/Set Key"),
           "Key All Keyable": lambda: bpy.ops.allset.cb_key_all('EXEC_DEFAULT', True)}


def test_set_key_in_the_hard_scenes():
    """The selection stays, on a new time and on the keys; the steps are the entry's own."""
    bad = {}
    for scene in hs.SCENES:
        for entry, run in SET_KEY.items():
            for frame in (20, 1):
                hs.build(scene)
                for at in (1, 10):
                    bpy.context.scene.frame_set(at)
                    bpy.ops.allset.set_key()
                if not _select_first_key():
                    bad[scene.__name__, entry] = "no keys"
                    continue
                before, count = selected(), sum(len(keys) for keys in hs.curves().values())
                bpy.context.scene.frame_set(frame)
                with hs.Steps() as steps:
                    run()
                new = sum(len(keys) for keys in hs.curves().values()) - count
                if selected() != before or (new > 0) != (frame == 20) and entry != "Key All Keyable":
                    bad[scene.__name__, entry, frame] = selected(), before, new
                if steps.names != ["Key All Keyable" if entry == "Key All Keyable" else "Set Key"]:
                    bad[scene.__name__, entry, frame, "step"] = steps.names
    assert not bad, bad


def test_set_key_on_points():
    """Component mode: S keys the vertices; the key selected on one of them stays the only one."""
    gj._clean()
    hs.pick(pb.pn._cube("mesh"))
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_all(action='SELECT')
    for frame in (1, 10):
        _at(frame, lambda: _run(bpy.ops.allset.set_key))()
    assert _select_first_key()
    before = selected()
    for frame in (20, 10):
        _at(frame, lambda: _run(bpy.ops.allset.set_key))()
        assert selected() == before, (frame, selected())
    bpy.ops.object.mode_set(mode='OBJECT')


def test_set_ik_fk_key():
    """Key > IK/FK Keys > Set IK/FK Key keys the joints and the handle: the selection stays."""
    _arm, handle, _con = IK._arm()
    IK._select(handle)
    for frame in (1, 10):
        _at(frame, _menu("Key/IK/FK Keys/Set IK/FK Key"))()
    assert _select_first_key()
    before = selected()
    _at(20, _menu("Key/IK/FK Keys/Set IK/FK Key"))()
    assert selected() == before, selected()


def test_the_selection_is_read_once_for_a_command():
    """The scene's curves are gone through before and after a command, not once for each channel."""
    scope, count = _module("key_scope"), [0]
    real = scope._scene_curves

    def counted(*args):
        count[0] += 1
        return real(*args)

    for name in ("S", "Auto Key", "setKeyframe", "Key All Keyable", "Channel Box Paste Selected", "Bake Simulation",
                 "Time Slider Paste", "Hold Current Keys"):
        needs, command = KEEP[name]
        _scene(needs, "tx")
        pb._pick("ab")
        scope._scene_curves, count[0] = counted, 0
        try:
            command()
        finally:
            scope._scene_curves = real
        assert count[0] <= 2, (name, count[0])


def test_paste_after_a_command_that_makes_keys():
    bad = {}
    for name, (needs, command) in COMMANDS.items():
        for ui_type in pb.EDITORS.values():
            for clicked in (None, "tx"):
                for then_s in (False, True):
                    row = name, ui_type, clicked, then_s
                    try:
                        pb.channel_scene()
                        pb._pick(B)
                        if needs:
                            needs()
                        pb._pick("a")
                        pb.select_keys({"a": pb.ALL})
                        bpy.context.scene.frame_set(1)
                        pb.run_key_edit("COPY", ui_type)
                        pb._pick(B)
                        pb.select_keys({B: clicked} if clicked else {}, (10,))
                        command()
                        if then_s:
                            pb._set_key()()
                        bpy.context.scene.frame_set(60)
                        before = pb._all_keys()
                        pb.run_key_edit("PASTE", ui_type)
                        got = pb._touched(before)
                    except Exception as err:        # a row's own error, with the row's name
                        got = repr(err)[:200]
                    if name == "Key Sync Filter" and not clicked:
                        continue        # it asks for selected keys
                    if got != ({"b.tx"} if clicked and name != "Merge Layers" else set(pb.own(B, pb.ALL))):
                        bad[row] = got
    assert not bad, "\n".join(f"{row}: {got}" for row, got in bad.items())


# --- a key that goes on the curves of a node that is not picked ----------------------------------------------------
# scene -> the picked node and the entries of KEY_ENTRIES that key it there

def _two(slots):
    """pCube1 and pCube2 with one Action, on one slot or on a slot each; pCube1 picked."""
    gj._clean()
    a, b = (hs.cube(name) for name in ("pCube1", "pCube2"))
    for ob in (a, b)[:slots]:
        for frame in (1, 10):
            ob.keyframe_insert("location", frame=frame)
    if slots == 1:
        b.animation_data_create()
        b.animation_data.action = a.animation_data.action
        b.animation_data.action_slot = a.animation_data.action_slot
    else:
        a_action = a.animation_data.action
        b.animation_data.action = a_action
        b.animation_data.action_slot = a_action.slots.new('OBJECT', "pCube2")
        for frame in (1, 10):
            b.keyframe_insert("location", frame=frame)
    hs.pick(a)
    return "tx"


def _two_in_a_layer():
    """pCube1 and pCube2 in AnimLayer1; pCube1 picked."""
    gj._clean()
    cubes = [hs.cube(name) for name in ("pCube1", "pCube2")]
    for frame in (1, 10):
        for ob in cubes:
            ob.keyframe_insert("location", frame=frame)
    hs.pick(*cubes)
    _run(bpy.ops.allset.anim_layer_create, from_selected=True)
    for frame in (1, 10):
        _at(frame, lambda: _run(bpy.ops.allset.set_key))()
    hs.pick(cubes[0])
    return "tx"


def _one_mesh():
    """pCube1 and pCube2 with one mesh and its blend shape weight keyed; pCube1 picked."""
    gj._clean()
    a = hs.cube("pCube1")
    a.shape_key_add(name="Basis")
    a.shape_key_add(name="smile")
    b = bpy.data.objects.new("pCube2", a.data)
    bpy.context.scene.collection.objects.link(b)
    for frame in (1, 10):
        a.data.shape_keys.keyframe_insert('key_blocks["smile"].value', frame=frame)
    hs.pick(a)
    return "bw:smile"


def _one_lattice(handle=False):
    """One ffd1 on pCube1 and pCube2, its Envelope keyed on both; pCube1 (``handle``: ffd1Lattice) picked."""
    cubes, lat, key = nk._scene()
    for ob in cubes:
        for frame in (1, 10):
            ob.keyframe_insert(nk.PATH, frame=frame)
    if handle:
        hs.pick(lat)
        nk.cb.set_open(lat, nk.cb.mod_node(cubes[0].modifiers["ffd1"]))
        key = next(k for k in ("in:LATTICE:0:" + nk.NAME,) if nk.cb.has_channel(lat, k))
    return key


OTHER_NODES = {
    "one Action, one slot": lambda: _two(1),
    "one Action, two slots": lambda: _two(2),
    "an animation layer": _two_in_a_layer,
    "one mesh": _one_mesh,
    "one lattice": _one_lattice,
    "one lattice, its handle picked": lambda: _one_lattice(True),
}


def _auto_typed(key):
    scene = bpy.context.scene
    scene.allset_auto_key = True
    try:
        node = nk.cb.targets(bpy.context)[0]
        nk.cb.set_value(node, key, 0.25)
        _module("auto_key").key_channels(node, [key])
    finally:
        scene.allset_auto_key = False


KEY_ENTRIES = {
    "S": lambda key: _run(bpy.ops.allset.set_key),
    "Key Selected": lambda key: pb.jp._ok(hs.picked_rows("cb_key_selected", [key])),
    "Key All Keyable": lambda key: _run(bpy.ops.allset.cb_key_all),
    "setKeyframe": lambda key: gj.cmds.setKeyframe(),
    "Auto Key": _auto_typed,
}


def _picks():
    """{curve: (times of its selected keys, how many keys)} of every curve of the scene, whichever node plays it."""
    return {name: (tuple(round(kp.co.x) for kp in fc.keyframe_points if kp.select_control_point),
                   len(fc.keyframe_points)) for name, fc in _module("key_scope")._scene_curves(bpy.context)}


def test_a_key_on_a_curve_of_a_node_that_is_not_picked():
    """The curves of the other nodes the key goes on keep their selection as well: the same Action, the same data, the
    same deformer node; so do the curves of a node that gets no key."""
    bad, keyed = {}, {}
    for scene, build in OTHER_NODES.items():
        for entry, command in KEY_ENTRIES.items():
            key = build()
            for _name, fc in _module("key_scope")._scene_curves(bpy.context):
                for i, kp in enumerate(fc.keyframe_points):
                    kp.select_control_point = kp.select_left_handle = kp.select_right_handle = i == 1
            before = _picks()
            bpy.context.scene.frame_set(20)
            command(key)
            after = _picks()
            made = {name for name in after if after[name][1] > before.get(name, ((), 0))[1]}
            keyed.setdefault(scene, set()).update(name[0] for name in made)
            if not made:
                bad[scene, entry] = "no key made"
            for name, (times, _count) in after.items():
                if times != before.get(name, ((), 0))[0]:
                    bad[scene, entry, name] = times
    assert not bad, "\n".join(f"{k}: {v}" for k, v in bad.items())
    # on both cubes of the lattice, whichever node is picked
    for scene in ("one lattice", "one lattice, its handle picked"):
        assert len(keyed[scene]) >= 2, (scene, keyed[scene])


# --- curves of IDs that are no object ------------------------------------------------------------------------------

def _ids():
    """{kind: (ID, path)} with keys at 1 and 10 on a world, a scene, a node group and nodes of a light, a world and a
    material; the light and the cube are picked."""
    scene = bpy.context.scene
    world = scene.world = bpy.data.worlds.new("w")
    light, mat = bpy.data.lights.new("L", 'POINT'), bpy.data.materials.new("m")
    for idb in (world, light, mat):
        if idb.node_tree is None:
            idb.use_nodes = True
    lamp, cube = bpy.data.objects.new("L", light), hs.cube("a")
    scene.collection.objects.link(lamp)
    cube.data.materials.append(mat)
    group = bpy.data.node_groups.new("g", 'ShaderNodeTree')
    group.nodes.new("ShaderNodeValue")
    mat.node_tree.nodes.new("ShaderNodeGroup").node_tree = group
    strength = light.node_tree.nodes.new("ShaderNodeValue")
    value = 'nodes["Value"].outputs[0].default_value'
    out = {"World": (world, "color"), "World node": (world.node_tree, 'nodes["Background"].inputs[1].default_value'),
           "Scene": (scene, "gravity"), "node group": (group, value),
           "light node": (light.node_tree, f'nodes["{strength.name}"].outputs[0].default_value'),
           "material node": (mat.node_tree, 'nodes["Principled BSDF"].inputs[2].default_value'),
           "object": (cube, "location")}
    for idb, path in out.values():
        for frame in (1, 10):
            idb.keyframe_insert(path, frame=frame)
    hs.pick(cube, lamp)
    return out


def _key_frames(idb):
    """Of the ID's first curve: [(frame, is the key selected)]."""
    return [(round(kp.co.x), kp.select_control_point) for kp in pb.compat.id_fcurves(idb)[0].keyframe_points]


def _pick_keys_of(idb):
    for _name, fc in _module("key_scope")._scene_curves(bpy.context):
        on = fc.id_data == idb or fc in list(pb.compat.id_fcurves(idb))
        for kp in fc.keyframe_points:
            kp.select_control_point = kp.select_left_handle = kp.select_right_handle = on


KINDS = ("World", "World node", "Scene", "node group", "light node", "material node", "object")


def test_every_curve_has_a_name_of_its_own():
    gj._clean()
    _ids()
    names = [name for name, _fc in _module("key_scope")._scene_curves(bpy.context)]
    assert len(names) == len(set(names)) >= len(KINDS), names


def test_a_paste_on_a_curve_of_no_object_selects_the_new_keys():
    """Both keys copied and pasted at 50, then dragged by 5: the old ones stay where they are."""
    bad = {}
    for kind in KINDS:
        for editor, ui_type in pb.EDITORS.items():
            gj._clean()
            idb, _path = _ids()[kind]
            _pick_keys_of(idb)
            bpy.context.scene.frame_set(1)
            pb.run_key_edit("COPY", ui_type)
            bpy.context.scene.frame_set(50)
            pb.run_key_edit("PASTE", ui_type)
            pasted = _key_frames(idb)
            with kr.Editor(ui_type):
                if ui_type == 'FCURVES':
                    bpy.ops.transform.translate(value=(5, 0, 0))
                else:
                    bpy.ops.transform.transform(mode='TIME_TRANSLATE', value=(5, 0, 0, 0))
            frames = [frame for frame, _on in _key_frames(idb)]
            if pasted != [(1, False), (10, False), (50, True), (59, True)] or frames != [1, 10, 55, 64]:
                bad[kind, editor] = pasted, frames
    assert not bad, bad


def test_the_key_tools_on_a_curve_of_no_object():
    """The Insert Key and the Add Key tool leave only their own key selected."""
    bad = {}
    for kind in KINDS:
        for tool, run in (("Insert Key tool", _insert_tool), ("Add Key tool", _add_key)):
            gj._clean()
            idb, _path = _ids()[kind]
            _pick_keys_of(idb)
            run()
            keys = _key_frames(idb)
            if len(keys) != 3 or [on for frame, on in keys if frame in (1, 10)] != [False, False] or \
                    [on for frame, on in keys if frame not in (1, 10)] != [True]:
                bad[kind, tool] = keys
    assert not bad, bad


def _driven():
    """(a driven-key curve with keys at 1 and 10, another one that has keys at 0 and 4)."""
    base = import_module("test_issue635_driven_key_edit")
    drv, cube = base._rig(((1, 0.0), (10, 40.0)))
    drv["spread"] = 0.0
    base._sdk_key(drv, "cp:spread", 0, cube, "sx", 1.0)
    base._sdk_key(drv, "cp:spread", 4, cube, "sx", 2.0)
    return base, base.sdk.sdk_fcurve(cube, "ry"), base.sdk.sdk_fcurve(cube, "sx")


def test_a_driven_key_curve_goes_by_the_same_rule():
    base, ry, sx = _driven()
    edits, ctx = base.graph_key_edits, base._ctx()

    def keys(fc):
        return [(round(kp.co.x), kp.select_control_point) for kp in fc.keyframe_points]
    base._select(sx)
    base._select(ry, 0, 1)
    assert edits.copy_selected(ctx) == 2
    bpy.context.scene.frame_set(50)
    assert edits.paste_editor(ctx) == 2
    assert keys(ry) == [(1, False), (10, False), (50, True), (59, True)], keys(ry)
    move = base.graph_move.KeySet(ctx)
    move.apply(5.0, 0.0, False, time_axis=True)
    move.finish()
    assert keys(ry) == [(1, False), (10, False), (55, True), (64, True)], keys(ry)
    # the Insert Key tool
    base._select(ry, 0, 1)
    base._select(sx, 0)
    assert _module("graph_keys").insert_on([ry], 5)
    assert keys(ry) == [(1, False), (5, True), (10, False), (55, False), (64, False)], keys(ry)
    assert keys(sx) == [(0, False), (4, False)], keys(sx)
    # Set Key leaves the selection as it is
    base._select(ry, 2)
    bpy.context.scene.frame_set(20)
    _run(bpy.ops.allset.set_key)
    assert [on for _frame, on in keys(ry)] == [False, False, True, False, False], keys(ry)


def test_a_paste_of_driven_and_time_keys_selects_both():
    base, ry, _sx = _driven()
    cube = bpy.context.view_layer.objects.active
    for frame in (1, 10):
        cube.keyframe_insert("location", index=0, frame=frame)
    space = _module("graph_key_edits")
    with kr.Editor('FCURVES'):
        if not base.gd.editable(bpy.context):
            raise kit.Skip("the driven keys are not drawn in background mode")
        for fc in (ry, pb.compat.id_fcurves(cube)[0]):
            for kp in fc.keyframe_points:
                kp.select_control_point = True
        assert space.copy_selected(bpy.context) == 4
        bpy.context.scene.frame_set(50)
        assert space.paste_editor(bpy.context)
    for fc in (ry, pb.compat.id_fcurves(cube)[0]):
        got = [(round(kp.co.x), kp.select_control_point) for kp in fc.keyframe_points]
        assert got == [(1, False), (10, False), (50, True), (59, True)], (fc.data_path, got)


def test_a_key_on_a_layer_weight():
    """Key Layer Weight keeps the selection too: its own keys show in the key editors."""
    _scene(_keyed_layer, "tx")
    before = selected()

    def weights():
        return [(round(kp.co.x), kp.select_control_point) for tr in _b().animation_data.nla_tracks for st in tr.strips
                for fc in st.fcurves for kp in fc.keyframe_points if fc.data_path == "influence"]
    for frame in (20, 30, 20):
        bpy.context.scene.frame_set(frame)
        _run(bpy.ops.allset.anim_layer_key_weight, current=True)
    assert selected() == before != {}, selected()
    assert weights() == [(20, False), (30, False)], weights()
