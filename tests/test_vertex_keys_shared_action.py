"""#798: vertex keys whose Action others play too, files another version changed, and random edits with undo and redo.

The object's own keys are in the same Action as its vertex keys, in another slot: that is no sharing. A second mesh on
the same slot is: the changed mesh lets go of the slot, the other one plays on, and undo gives it back. Nothing makes an
Action on the way. ``rise`` on every vertex says how far its keys take it up from frame 1 to 10."""

import os
import random
import tempfile
from importlib import import_module

import bmesh
import bpy

import kit

guard = import_module(kit.MODULE + ".operators.point_key_guard")
switch = import_module(kit.MODULE + ".switch")


def _rise(co):
    return 2 + co.x + 0.37 * co.y


def _mode(mode):
    if bpy.context.object is not None and bpy.context.object.mode != mode:
        bpy.ops.object.mode_set(mode=mode)


def _verts(me):
    return bmesh.from_edit_mesh(me).verts if me.is_editmode else me.vertices


def _pick(test):
    _mode('EDIT')
    bpy.context.tool_settings.mesh_select_mode = (True, False, False)
    me = bpy.context.edit_object.data
    bm = bmesh.from_edit_mesh(me)
    for v in bm.verts:
        v.select_set(bool(test(v)))
    bm.select_flush_mode()
    bmesh.update_edit_mesh(me)


_at = [0, 0]        # the undo step the scene is at and the last one, counted from its "start"


def _step(name):
    bpy.context.view_layer.update()
    bpy.ops.ed.undo_push(message=name)
    _at[:] = [0, 0] if name == "start" else [_at[0] + 1, _at[0] + 1]


def _go(back, steps):
    """Up to ``steps`` undos or redos, not past the scene's start."""
    for _ in range(min(steps, _at[0] if back else _at[1] - _at[0])):
        (bpy.ops.ed.undo if back else bpy.ops.ed.redo)()
        _at[0] += -1 if back else 1
        yield _at[0]


def _me(name="cloth"):
    return bpy.data.objects[name].data


def _scene(object_keys=False, twin=None, keyed=lambda v: True):
    """A grid of 36 keyed vertices. ``object_keys``: the object has keys too; ``twin``: another mesh plays the Action,
    on the "same" slot or on "another" one."""
    _mode('OBJECT')
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    bpy.data.orphans_purge(do_recursive=True)
    scene = bpy.context.scene
    scene.frame_set(1)
    bpy.ops.mesh.primitive_grid_add(x_subdivisions=5, y_subdivisions=5, size=2)
    ob = bpy.context.active_object
    ob.name = ob.data.name = "cloth"
    rise = ob.data.attributes.new("rise", 'FLOAT', 'POINT')
    for v in ob.data.vertices:
        rise.data[v.index].value = _rise(v.co) if keyed(v) else 0.0
    _pick(keyed)
    assert bpy.ops.allset.set_key() == {'FINISHED'}
    scene.frame_set(10)
    bm = bmesh.from_edit_mesh(ob.data)
    for v in bm.verts:
        if v.select:
            v.co.z = _rise(v.co)
    bmesh.update_edit_mesh(ob.data)
    assert bpy.ops.allset.set_key() == {'FINISHED'}
    _mode('OBJECT')
    if object_keys:
        ob.location.x = 3
        assert bpy.ops.allset.set_key() == {'FINISHED'}
        scene.frame_set(1)
        ob.location.x = 0
        assert bpy.ops.allset.set_key() == {'FINISHED'}
        assert ob.animation_data.action == ob.data.animation_data.action
    scene.frame_set(1)
    if twin:
        other = ob.copy()
        other.data = ob.data.copy()
        other.name = other.data.name = "twin"
        bpy.context.scene.collection.objects.link(other)
        if twin == "another":
            action = ob.data.animation_data.action
            source = ob.data.animation_data.action_slot
            slot = action.slots.new('MESH', "twin")
            strip = action.layers[0].strips[0]
            curves = strip.channelbag(slot, ensure=True).fcurves
            for fc in strip.channelbag(source).fcurves:
                if fc.data_path.startswith("vertices"):
                    guard.point_key_motion.copy_curve(fc, curves, fc.data_path)
            other.data.animation_data.action_slot = slot
        other.select_set(False)
        bpy.context.view_layer.objects.active = ob
        ob.select_set(True)
    _mode('EDIT')
    _step("start")
    return ob


def _wrong(me, place=True):
    """What is wrong with the keys of ``me``: a vertex whose keys take it elsewhere, or don't hold it where it is."""
    if me.is_editmode:
        bm = bmesh.from_edit_mesh(me)
        layer = bm.verts.layers.float["rise"]
        want = [v[layer] for v in bm.verts]
    else:
        want = [d.value for d in me.attributes["rise"].data]
    curves, out = {}, []
    for fc in guard.vertex_curves(me):
        if not fc.mute:
            axes = curves.setdefault(guard.vertex_number(fc), {})
            if fc.array_index in axes:
                out.append(("two curves", fc.data_path))
            axes[fc.array_index] = fc
    frame = bpy.context.scene.frame_current
    for v, rise in zip(_verts(me), want):
        mine = curves.pop(v.index, {})
        up = mine[2].evaluate(10) - mine[2].evaluate(1) if 2 in mine else 0.0
        if abs(up - rise) > 2e-3:
            out.append((v.index, "goes up", up, "not", rise))
        if place and any(abs(fc.evaluate(frame) - v.co[k]) > 2e-3 for k, fc in mine.items()):
            out.append((v.index, "isn't where its keys are"))
    return out + [("left over", n) for n in curves]


def _delete(numbers=(0, 7, 8)):
    _pick(lambda v: v.index in numbers)
    _step("pick")
    bpy.ops.mesh.delete(type='VERT')
    _step("delete")


def _in(maya, change):
    if not maya:
        switch.set_mode(False, layout=False)
    try:
        change()
    finally:
        if not maya:
            switch.set_mode(True, layout=False)
    bpy.context.view_layer.update()


def _back_and_forth(check, steps=3):
    """``check(tag)`` after every one of ``steps`` undos and redos, twice."""
    for turn in range(2):
        for back in (True, False):
            for n in _go(back, steps):
                bpy.context.view_layer.update()
                check((turn, "undo" if back else "redo", n))


def _object_moves(name="cloth"):
    scene = bpy.context.scene
    scene.frame_set(10)
    x = bpy.data.objects[name].location.x
    scene.frame_set(1)
    return abs(x - 3) < 1e-4


def test_the_object_has_keys_too():
    for maya in (True, False):
        for in_object in (False, True):
            _scene(object_keys=True)
            actions = len(bpy.data.actions)

            def change():
                _delete()
                if in_object:
                    _mode('OBJECT')
                    _step("object")

            def check(tag):
                assert not _wrong(_me()), (maya, in_object, tag, _wrong(_me())[:3])
                assert len(bpy.data.actions) == actions, (maya, in_object, tag, "an Action was made")
            _in(maya, change)
            assert len(_verts(_me())) == 33
            check("cut")
            _back_and_forth(check, 2 + in_object)
            assert _object_moves(), (maya, in_object)


def test_two_meshes_on_two_slots():
    for maya in (True, False):
        _scene(twin="another")
        actions = len(bpy.data.actions)

        def check(tag):
            for name in ("cloth", "twin"):
                assert not _wrong(_me(name)), (maya, name, tag, _wrong(_me(name))[:3])
            assert len(bpy.data.actions) == actions
        _in(maya, _delete)
        check("cut")
        _back_and_forth(check, 2)


def test_two_meshes_on_one_slot():
    """The cut mesh plays nothing, so no vertex moves to another's place; whole again it plays."""
    for maya in (True, False):
        _scene(twin="same")
        actions = len(bpy.data.actions)

        def check(tag):
            whole = len(_verts(_me())) == 36
            assert not _wrong(_me("twin")), (maya, tag, _wrong(_me("twin"))[:3])
            if whole:
                assert not _wrong(_me()), (maya, tag, _wrong(_me())[:3])
            else:
                assert guard.stale(_me()) and not guard.vertex_curves(_me()), (maya, tag)
                flat = [v.co.copy() for v in _verts(_me())]
                for frame in (5, 10, 1):
                    bpy.context.scene.frame_set(frame)
                    assert all((v.co - co).length < 1e-6 for v, co in zip(_verts(_me()), flat)), (maya, tag, frame)
            assert len(bpy.data.actions) == actions
        _in(maya, _delete)
        check("cut")
        _back_and_forth(check, 2)
        assert len(_verts(_me())) == 33
        _pick(lambda v: v.index < 2)
        assert bpy.ops.allset.set_key() == {'FINISHED'}
        assert len(guard.vertex_curves(_me())) == 6 and not guard.stale(_me()), "keyed anew"
        assert not _wrong(_me("twin")), "with keys of its own"


def _by_another_version(change):
    """``change()`` as a version does it that knows the notes of the mesh only."""
    give, close = guard.give_notes, guard._close
    guard.give_notes = guard._close = lambda me: None
    try:
        change()
    finally:
        guard.give_notes, guard._close = give, close


def _swap():
    _delete((4,))
    _pick(lambda v: v.index == 20)
    bpy.ops.mesh.extrude_region_move(TRANSFORM_OT_translate={"value": (0, 0.3, 0)})
    _step("extrude")


def test_a_file_another_version_changed():
    folder = tempfile.mkdtemp()
    for n, (change, half) in enumerate((c, h) for c in (_delete, _swap) for h in (False, True)):
        _scene(keyed=(lambda v: v.index % 2 == 0) if half else (lambda v: True))
        path = os.path.join(folder, f"changed{n}.blend")

        def work():
            change()
            _mode('OBJECT')
            bpy.ops.wm.save_as_mainfile(filepath=path)
        _by_another_version(work)
        assert not _wrong(_me()), n
        bpy.ops.wm.open_mainfile(filepath=path)
        assert not _wrong(_me()), (n, _wrong(_me())[:3])
        bpy.context.view_layer.objects.active = bpy.data.objects["cloth"]
        _mode('EDIT')
        _step("start")
        _delete((1, 2))
        for op in (None, bpy.ops.ed.undo, bpy.ops.ed.redo):
            if op is not None:
                op()
            bpy.context.view_layer.update()
            assert not _wrong(_me()), (n, op, _wrong(_me())[:3])


def _edge(r):
    _mode('EDIT')
    bm = bmesh.from_edit_mesh(_me())
    ends = {v.index for v in r.choice(list(bm.edges)).verts}
    _pick(lambda v: v.index in ends)


def _edit(r):
    kind = r.choice(("delete", "merge", "extrude", "loose"))
    if kind == "delete":
        numbers = r.sample(range(len(_verts(_me()))), 3)
        _pick(lambda v: v.index in numbers)
        bpy.ops.mesh.delete(type='VERT')
    elif kind == "merge":
        _edge(r)
        bpy.ops.mesh.merge(type='CENTER')
    elif kind == "extrude":
        _edge(r)
        bpy.ops.mesh.extrude_region_move(TRANSFORM_OT_translate={"value": (0.1, -0.3, 0)})
    else:
        _mode('EDIT')
        bmesh.from_edit_mesh(_me()).verts.new((3, 3, 0))
        bmesh.update_edit_mesh(_me())
    _step(kind)
    if r.random() < 0.4:
        _mode('OBJECT')
        _step("object")
        kind += ", object mode"
    return kind


def _random(seed, switching, **scene):
    """Edits, undos and redos in a random order; with ``switching`` Maya mode goes off and on between them. There a
    vertex extruded in Blender mode is only looked at for where its keys take it: its keys hold it where it was."""
    r = random.Random(seed)
    _scene(**scene)
    actions = len(bpy.data.actions)
    on, log = True, []
    try:
        for _ in range(14):
            c = r.random()
            if c < 0.45 or not log:
                log.append(_edit(r))
            elif c < 0.88 or not switching:
                log.append(("undo" if c < 0.7 else "redo") + str(len(list(_go(c < 0.7, r.randint(1, 4))))))
            else:
                on = not on
                switch.set_mode(on, layout=False)
                log.append("Maya mode" if on else "Blender mode")
            bpy.context.view_layer.update()
            if on:
                assert not _wrong(_me(), not switching), (seed, log, _wrong(_me(), not switching)[:3])
                assert len(bpy.data.actions) == actions, (seed, log)
    finally:
        if not on:
            switch.set_mode(True, layout=False)


def test_random_edits():
    for seed in range(12):
        _random(seed, False)
        _random(seed, True)


def test_random_edits_with_keys_on_the_object():
    for seed in range(12):
        _random(seed, False, object_keys=True)
        _random(seed, True, object_keys=True)


def test_random_edits_with_two_meshes():
    for seed in range(6):
        _random(seed, True, twin="another")
        assert not _wrong(_me("twin")), seed


def _keys(name):
    """Every vertex curve of a mesh with its keys, and the Maya tangents noted for them."""
    me = _me(name)
    return {(fc.data_path, fc.array_index, fc.mute): [tuple(round(x, 5) for x in (*kp.co, *kp.handle_left,
            *kp.handle_right)) for kp in fc.keyframe_points] for fc in guard.vertex_curves(me)}


def _work_on(*names):
    """These objects are in component mode, the first one active."""
    if {ob.name for ob in bpy.context.objects_in_mode if ob.mode == 'EDIT'} == set(names):
        return
    _mode('OBJECT')
    _step("object mode")
    for ob in bpy.data.objects:
        ob.select_set(ob.name in names)
    bpy.context.view_layer.objects.active = bpy.data.objects[names[0]]
    _mode('EDIT')
    _step("component mode")


def _pick_in(names, test):
    _work_on(*names)
    bpy.context.tool_settings.mesh_select_mode = (True, False, False)
    for name in names:
        bm = bmesh.from_edit_mesh(_me(name))
        for v in bm.verts:
            v.select_set(bool(test(v)))
        bm.select_flush_mode()
        bmesh.update_edit_mesh(_me(name))


def _cut(names, numbers=(0, 7, 8)):
    _pick_in(names, lambda v: v.index in numbers)
    _step("pick")
    bpy.ops.mesh.delete(type='VERT')
    _step("delete")


def _key(name):
    """Set Key on four vertices; the ones of a mesh whose keys are off rise by nothing from then on."""
    if guard.stale(_me(name)):
        _work_on(name)
        bm = bmesh.from_edit_mesh(_me(name))
        layer = bm.verts.layers.float["rise"]
        for v in bm.verts:
            v[layer] = 0.0
    _pick_in((name,), lambda v: v.index < 4)
    _step("pick")
    assert bpy.ops.allset.set_key() == {'FINISHED'}
    _step("Set Key")


def _flat(name):
    """No vertex of a mesh whose keys are off moves."""
    scene = bpy.context.scene
    was = [v.co.copy() for v in _verts(_me(name))]
    for frame in (5, 10, 1):
        scene.frame_set(frame)
    return all((v.co - co).length < 1e-6 for v, co in zip(_verts(_me(name)), was))


def _all_undone(tag):
    list(_go(True, 99))
    bpy.context.view_layer.update()
    for name in ("cloth", "twin"):
        assert len(_verts(_me(name))) == 36 and not _wrong(_me(name)), (tag, "undone", name, _wrong(_me(name))[:3])


def _paste():
    """The other mesh's first key of vertex 0, copied, onto vertex 0 of the cut mesh."""
    key_scope = import_module(kit.MODULE + ".operators.key_scope")
    _mode('OBJECT')

    def pick(name):
        for ob in bpy.data.objects:
            ob.select_set(ob.name == name)
        bpy.context.view_layer.objects.active = bpy.data.objects[name]
        bpy.context.view_layer.update()
    pick("twin")
    fc = next(fc for fc in guard.vertex_curves(_me("twin")) if guard.vertex_number(fc) == 0 and fc.array_index == 2)
    assert key_scope.copy_picked(bpy.context, [(fc, [fc.keyframe_points[0]])]) == 1
    pick("cloth")
    assert key_scope.paste_scope(bpy.context) == 1


def test_new_keys_never_go_into_the_other_mesh():
    """The cut mesh is keyed again, the way the Command Line says, also when its object is keyed in the same Action."""
    cmds = import_module(kit.MODULE + ".command_line.cmds_shim")
    ways = (("Set Key", lambda: bpy.ops.allset.set_key(), 4), ("setKeyframe", lambda: cmds.setKeyframe(), 0),
            ("Paste", _paste, 1))
    for object_keys in (False, True):
        for way, key, keyed in ways:
            for in_object in (False, True):
                tag = (object_keys, way, in_object)
                _scene(object_keys=object_keys, twin="same")
                _cut(("cloth",))
                if in_object:
                    _mode('OBJECT')
                    _step("object")
                assert guard.stale(_me()), tag
                before = _keys("twin")
                _pick_in(("cloth",), lambda v: v.index < 4)
                _step("pick")
                key()
                _step(way)
                assert _keys("twin") == before, (tag, "the other mesh's keys changed")
                assert not _wrong(_me("twin")), tag
                if not keyed:           # the script command keys the object, not its vertices
                    assert guard.stale(_me()) and not guard.vertex_curves(_me()), tag
                    _all_undone(tag)
                    continue
                assert _me().animation_data.action != _me("twin").animation_data.action, tag
                assert not guard.stale(_me()) and len({guard.vertex_number(fc) for fc in
                                                       guard.vertex_curves(_me())}) == keyed, tag
                for back in (True, False, True):
                    for n in _go(back, 99):
                        bpy.context.view_layer.update()
                        assert _keys("twin") == before, (tag, back, n)
                    if not back:
                        assert not guard.stale(_me()) and guard.vertex_curves(_me()), (tag, "redone")
                _all_undone(tag)


def test_keys_pasted_onto_vertices_without_keys():
    """Half of the vertices have keys, the other half get theirs by a paste: after a cut every vertex left keeps its own
    motion, through undo and redo."""
    key_scope = import_module(kit.MODULE + ".operators.key_scope")
    scene = bpy.context.scene
    _scene(keyed=lambda v: v.index < 18, twin="another")
    twin = _me("twin")
    _pick_in(("twin",), lambda v: v.index >= 18)
    for frame, up in ((1, 0.0), (10, 1.0)):
        scene.frame_set(frame)
        bm = bmesh.from_edit_mesh(twin)
        for v in bm.verts:
            if v.index >= 18:
                v.co.z = up * _rise(v.co)
        bmesh.update_edit_mesh(twin)
        assert bpy.ops.allset.set_key() == {'FINISHED'}
    scene.frame_set(1)
    _mode('OBJECT')
    more = [fc for fc in guard.vertex_curves(twin) if guard.vertex_number(fc) >= 18]
    assert len(more) == 54, len(more)
    assert key_scope.copy_picked(bpy.context, [(fc, list(fc.keyframe_points)) for fc in more]) == 108
    for ob in bpy.data.objects:
        ob.select_set(ob.name == "cloth")
    bpy.context.view_layer.objects.active = bpy.data.objects["cloth"]
    bpy.context.view_layer.update()
    _step("start")
    assert key_scope.paste_scope(bpy.context) == 108
    for v in _me().vertices:
        _me().attributes["rise"].data[v.index].value = _rise(v.co)
    _step("paste")
    assert not _wrong(_me()), _wrong(_me())[:3]
    _mode('EDIT')
    _step("component mode")
    _delete()

    def check(tag):
        assert not _wrong(_me()), (tag, _wrong(_me())[:3])
    check("cut")
    _back_and_forth(check, 2)


def test_both_meshes_cut_in_one_step():
    """The same cut on both: they still share the keys; an undo and a redo of it too."""
    for maya in (True, False):
        for in_object in (False, True):
            for numbers in ((0, 7, 8), (35,)):
                _scene(twin="same")

                def change():
                    _cut(("cloth", "twin"), numbers)
                    if in_object:
                        _mode('OBJECT')
                        _step("object")

                def check(tag):
                    for name in ("cloth", "twin"):
                        assert not _wrong(_me(name)), (maya, in_object, tag, name, _wrong(_me(name))[:3])
                _in(maya, change)
                assert len(_verts(_me())) == len(_verts(_me("twin"))) == 36 - len(numbers)
                check("cut")
                _back_and_forth(check, 2 + in_object)
                _all_undone((maya, in_object))


def _reopen():
    _mode('OBJECT')
    path = os.path.join(tempfile.mkdtemp(), "saved.blend")
    bpy.ops.wm.save_as_mainfile(filepath=path)
    bpy.ops.wm.open_mainfile(filepath=path)


def test_undone_in_blender_mode():
    """The undo that makes the mesh whole again isn't watched: the keys are on when Maya mode comes on, or when a file
    saved so is opened."""
    for in_object in (False, True):
        for reopen in (False, True):
            tag = (in_object, reopen)
            _scene(twin="same")
            _cut(("cloth",))
            if in_object:
                _mode('OBJECT')
                _step("object")
            assert guard.stale(_me()), tag

            def undo():
                list(_go(True, 2 + in_object))
                bpy.context.view_layer.update()
                if reopen:
                    _reopen()
            _in(False, undo)
            for name in ("cloth", "twin"):
                assert len(_verts(_me(name))) == 36 and not _wrong(_me(name)), (tag, name, _wrong(_me(name))[:3])


def test_a_cut_mesh_stays_off_in_a_saved_file():
    _scene(object_keys=True, twin="same")
    _cut(("cloth",))
    _reopen()
    assert guard.stale(_me()) and _flat("cloth") and not _wrong(_me("twin"))
    bpy.context.view_layer.objects.active = bpy.data.objects["cloth"]
    before = _keys("twin")
    _step("start")
    _key("cloth")
    assert _keys("twin") == before and not _wrong(_me()) and len(guard.vertex_curves(_me())) == 12
    _reopen()
    assert not _wrong(_me()) and len(guard.vertex_curves(_me())) == 12 and not _wrong(_me("twin"))


def test_the_command_line_says_it_once():
    line = import_module(kit.MODULE + ".command_line")
    said, show = [], line.show_result
    line.show_result = lambda text, error=False: said.append(text)
    try:
        _scene(twin="same")
        _cut(("cloth", "twin"))
        assert not said, "both still play"
        _scene(twin="same")
        _cut(("cloth",))
        assert said == ["Vertex keys are off: vertices of cloth changed. Key them again or undo."], said
        _key("cloth")
        list(_go(True, 99))
        list(_go(False, 99))
        assert len([text for text in said if text.startswith("Vertex keys")]) == 1, said
    finally:
        line.show_result = show


def _random_twins(seed, switching, object_keys):
    """Either mesh or both cut, merged, extruded or keyed, undone and redone in a random order. A mesh's keys are on
    their vertices or off (and then nothing moves); a step that is reached again finds them on when they were on; keying
    a mesh whose keys are off leaves the other's keys alone; at the start everything is right."""
    r = random.Random(seed)
    bpy.context.preferences.edit.undo_steps = 256       # every step can be undone
    _scene(object_keys=object_keys, twin="same")
    on, log, was = True, [], {}

    def check():
        for name in ("cloth", "twin"):
            me = _me(name)
            wrong = _wrong(me, not switching)
            plays = not wrong
            if wrong:
                live = [fc for fc in guard.vertex_curves(me) if not fc.mute]
                assert not live and _flat(name), (seed, log, name, wrong[:3])
            assert plays or not was.get((_at[0], name)), (seed, log, name, "was on at this step")
            was[_at[0], name] = plays

    try:
        check()
        for _ in range(12):
            c = r.random()
            names = r.choice((("cloth",), ("twin",), ("cloth", "twin")))
            if c < 0.4 or not log:
                first = _at[0] + 1
                numbers = r.sample(range(min(len(_verts(_me(n))) for n in names)), 3)
                kind = r.choice(("delete", "merge", "extrude"))
                if kind == "delete":
                    _cut(names, numbers)
                else:
                    _pick_in(names, lambda v: v.index in numbers[:1])
                    if kind == "merge":
                        for n in names:
                            bm = bmesh.from_edit_mesh(_me(n))
                            bm.verts.ensure_lookup_table()
                            v = bm.verts[numbers[0]]
                            if v.link_edges:
                                v.link_edges[0].other_vert(v).select_set(True)
                    _step("pick")
                    if kind == "merge":
                        bpy.ops.mesh.merge(type='CENTER')
                    else:
                        bpy.ops.mesh.extrude_region_move(TRANSFORM_OT_translate={"value": (0.1, -0.3, 0)})
                    _step(kind)
                log.append((kind, names, numbers))
            elif c < 0.6 and on:
                first = _at[0] + 1
                other = {"cloth": "twin", "twin": "cloth"}[names[0]]
                off, before = guard.stale(_me(names[0])), _keys(other)
                _key(names[0])
                assert not off or _keys(other) == before, (seed, log, names[0], "keyed the other mesh")
                log.append(("Set Key", names[0], off))
            elif c < 0.88 or not switching:
                first = None
                back = r.random() < 0.65
                for _n in _go(back, r.randint(1, 5)):
                    bpy.context.view_layer.update()
                    log.append(("undo" if back else "redo", _at[0]))
                    if on:
                        check()
            else:
                first = None
                on = not on
                switch.set_mode(on, layout=False)
                log.append("Maya mode" if on else "Blender mode")
            bpy.context.view_layer.update()
            if first is not None:
                for key in [key for key in was if key[0] >= first]:
                    del was[key]
            if on:
                check()
    finally:
        if not on:
            switch.set_mode(True, layout=False)
    _all_undone((seed, log))


def test_random_edits_with_two_meshes_on_one_slot():
    for seed in range(10):
        for switching in (False, True):
            _random_twins(seed, switching, seed % 2 == 0)
