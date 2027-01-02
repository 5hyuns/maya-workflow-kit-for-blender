"""#798: vertex keys (S on vertices) stay with their vertices when the mesh's vertices are renumbered: delete, Separate,
Combine, also after a save and reopen. Where that can't be told (a mesh whose vertices have no own numbers) they go off
and never move other vertices (new vertices: test_new_vertices_keys). Undo brings the keys back."""

import os
import tempfile
from importlib import import_module

import bmesh
import bpy

import kit

compat = import_module(kit.MODULE + ".compat")
guard = import_module(kit.MODULE + ".operators.point_key_guard")


def _grid(name="cloth", n=6):
    bpy.ops.mesh.primitive_grid_add(x_subdivisions=n, y_subdivisions=n, size=2)
    ob = bpy.context.active_object
    ob.name = ob.data.name = name
    return ob


def _fresh():
    if bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    bpy.data.orphans_purge(do_recursive=True)
    bpy.context.scene.frame_set(1)


def _pick(test):
    if bpy.context.mode != 'EDIT_MESH':
        bpy.ops.object.mode_set(mode='EDIT')
    bpy.context.tool_settings.mesh_select_mode = (True, False, False)
    bm = bmesh.from_edit_mesh(bpy.context.edit_object.data)
    for v in bm.verts:
        v.select_set(test(v))
    bm.select_flush_mode()
    bmesh.update_edit_mesh(bpy.context.edit_object.data)


def _keyed(test=lambda v: True):
    """A grid in Edit Mode, every vertex (or those of ``test``) keyed at frame 1 and 1 higher at 10; at frame 1."""
    _fresh()
    ob = _grid()
    _pick(test)
    assert bpy.ops.allset.set_key() == {'FINISHED'}
    bpy.context.scene.frame_set(10)
    bpy.ops.transform.translate(value=(0, 0, 1))
    assert bpy.ops.allset.set_key() == {'FINISHED'}
    bpy.context.scene.frame_set(1)
    return ob


def _longest(ob):
    if ob.mode == 'EDIT':
        return max(e.calc_length() for e in bmesh.from_edit_mesh(ob.data).edges)
    me = ob.data
    return max((me.vertices[a].co - me.vertices[b].co).length for a, b in (e.vertices for e in me.edges))


def _play():
    for f in (5, 10, 1):
        bpy.context.scene.frame_set(f)


def _whole(*obs):
    for ob in obs:
        assert _longest(ob) < 0.75, f"{ob.name}: longest edge {_longest(ob)}"


def _slopes(*obs):
    """Every keyed vertex still goes where its own keys put it: in ``_sloped`` up by 1 + its x at frame 10."""
    bpy.context.scene.frame_set(1)
    rest = [[v.co.copy() for v in ob.data.vertices] for ob in obs]
    assert all(abs(co.z) < 1e-4 for part in rest for co in part), "rest"
    bpy.context.scene.frame_set(10)
    ups = [(a.x, v.co.z) for ob, part in zip(obs, rest) for a, v in zip(part, ob.data.vertices)]
    bpy.context.scene.frame_set(1)
    return ups


def _sloped(test=lambda v: True):
    """Like ``_keyed``, but at frame 10 a vertex is 1 + its x higher, so a mixed up one shows."""
    _fresh()
    ob = _grid()
    _pick(test)
    assert bpy.ops.allset.set_key() == {'FINISHED'}
    bpy.context.scene.frame_set(10)
    bm = bmesh.from_edit_mesh(ob.data)
    for v in bm.verts:
        if v.select:
            v.co.z = 1 + v.co.x
    bmesh.update_edit_mesh(ob.data)
    assert bpy.ops.allset.set_key() == {'FINISHED'}
    bpy.context.scene.frame_set(1)
    return ob


def _right(ups, count):
    assert len(ups) == count, (len(ups), count)
    wrong = [(x, z) for x, z in ups if abs(z - 1 - x) > 1e-4]
    assert not wrong, f"{len(wrong)} of {count} vertices play other keys: {wrong[:4]}"


def _object_mode():
    if bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')


def _without_numbers(me):
    """As a version of the kit left it that gave the vertices no own numbers."""
    del me[guard.KEYED]
    me.attributes.remove(me.attributes[guard.IDS])


def _meshes():
    return [o for o in bpy.data.objects if o.type == 'MESH']


def test_keys_play_while_the_vertices_stay():
    ob = _keyed()
    bpy.context.scene.frame_set(10)
    assert abs(bmesh.from_edit_mesh(ob.data).verts[:][0].co.z - 1) < 1e-4
    _pick(lambda v: v.index < 3)
    bpy.ops.transform.translate(value=(0, 0, 0.1))
    _object_mode()
    bpy.context.view_layer.update()
    assert not any(fc.mute for fc in guard.vertex_curves(ob.data))
    bpy.context.scene.frame_set(1)
    assert abs(ob.data.vertices[20].co.z) < 1e-4


def test_delete_in_edit_mode_then_play():
    ob = _keyed()
    _pick(lambda v: v.index < 8)
    bpy.ops.mesh.delete(type='VERT')
    _play()
    _whole(ob)
    _object_mode()
    _play()
    _whole(ob)
    assert not any(fc.mute for fc in guard.vertex_curves(ob.data))
    bpy.context.scene.frame_set(10)
    assert all(abs(v.co.z - 1) < 1e-4 for v in ob.data.vertices)


def test_the_keys_stay_with_their_vertices():
    """Delete, dissolve, sort, Separate and Combine; in Edit Mode and after a save and reopen too."""
    ob = _sloped()
    _pick(lambda v: v.index in (0, 1, 9, 20, 33))
    bpy.ops.mesh.delete(type='VERT')
    bpy.context.view_layer.update()
    bpy.context.scene.frame_set(10)
    _right([(v.co.x, v.co.z) for v in bmesh.from_edit_mesh(ob.data).verts], 44)
    bpy.context.scene.frame_set(1)
    _pick(lambda v: v.index in (14, 25))
    bpy.ops.mesh.dissolve_verts()
    _object_mode()
    _right(_slopes(ob), 42)
    path = os.path.join(tempfile.mkdtemp(), "sloped.blend")
    bpy.ops.wm.save_as_mainfile(filepath=path)
    bpy.ops.wm.open_mainfile(filepath=path)
    ob = bpy.data.objects["cloth"]
    _right(_slopes(ob), 42)
    assert len(guard.all_curves(ob.data)) == 42 * 3, "the curves of the deleted vertices went with the undo steps"
    bpy.context.view_layer.objects.active = ob
    _pick(lambda v: v.index < 5)
    bpy.ops.mesh.delete(type='VERT')
    _object_mode()
    _right(_slopes(ob), 37)

    ob = _sloped()
    _pick(lambda v: v.co.x < -0.3)
    bpy.ops.mesh.separate(type='SELECTED')
    _object_mode()
    assert len(_meshes()) == 2
    _right(_slopes(*_meshes()), sum(len(o.data.vertices) for o in _meshes()))

    ob = _sloped()
    _object_mode()
    other = _grid("other", 4)
    ob.select_set(True)
    bpy.context.view_layer.objects.active = ob
    bpy.ops.object.join()
    bpy.context.view_layer.update()
    ups = _slopes(ob)
    _right(ups[:49], 49)
    assert all(abs(z) < 1e-4 for _x, z in ups[49:]), "the other mesh stays"


def test_some_vertices_keyed():
    """The rest of the mesh changes freely; extruded keyed vertices get keys too."""
    ob = _sloped(lambda v: v.index in (30, 31, 32))
    _pick(lambda v: v.index in (0, 1, 7, 8))
    bpy.ops.mesh.extrude_region_move()
    _pick(lambda v: v.index in (3, 4))
    bpy.ops.mesh.merge(type='CENTER')
    _pick(lambda v: v.index == 5)
    bpy.ops.mesh.delete(type='VERT')
    _object_mode()
    ups = _slopes(ob)
    up = [(x, z) for x, z in ups if abs(z) > 1e-4]
    _right(up, 3)
    _pick(lambda v: v.select)
    keyed = {i for i, own in enumerate(guard._read_ids(ob.data)) if own}
    assert len(keyed) == 3
    _pick(lambda v: v.index in keyed)
    bpy.ops.mesh.extrude_region_move()
    _object_mode()
    bpy.context.view_layer.update()
    assert not any(fc.mute for fc in guard.vertex_curves(ob.data)) and not guard.stale(ob.data)
    _right([(x, z) for x, z in _slopes(ob) if abs(z) > 1e-4], 6)


def test_a_file_of_the_last_version():
    """It noted the number of vertices only: opening the file gives the keyed vertices their own numbers."""
    ob = _sloped()
    _object_mode()
    _without_numbers(ob.data)
    path = os.path.join(tempfile.mkdtemp(), "last.blend")
    bpy.ops.wm.save_as_mainfile(filepath=path)
    bpy.ops.wm.open_mainfile(filepath=path)
    ob = bpy.data.objects["cloth"]
    bpy.context.view_layer.objects.active = ob
    _pick(lambda v: v.index < 8)
    bpy.ops.mesh.delete(type='VERT')
    _object_mode()
    _right(_slopes(ob), 41)


def test_merge():
    ob = _keyed()
    _pick(lambda v: v.index in (14, 15))
    bpy.ops.mesh.merge(type='CENTER')
    _object_mode()
    _play()
    _whole(ob)


def test_equal_number_of_other_vertices_stays_off():
    """Delete some, then add as many: the numbers match again, the vertices don't (a mesh without own numbers)."""
    ob = _keyed()
    _object_mode()
    _without_numbers(ob.data)
    n = len(ob.data.vertices)
    _pick(lambda v: v.index < 4)
    bpy.ops.mesh.delete(type='VERT')
    bpy.context.view_layer.update()
    bm = bmesh.from_edit_mesh(ob.data)
    for i in range(n - len(bm.verts)):
        bm.verts.new((i * 0.1, 0, 0))
    bmesh.update_edit_mesh(ob.data)
    assert guard.vertex_count(ob.data) == n
    _object_mode()
    bpy.context.view_layer.update()
    assert guard.vertex_curves(ob.data) and all(fc.mute for fc in guard.vertex_curves(ob.data))
    _play()
    _whole(ob)


def test_separate_and_combine():
    _keyed()
    _pick(lambda v: v.co.x < -0.3)
    bpy.ops.mesh.separate(type='SELECTED')
    _object_mode()
    _play()
    assert len(_meshes()) == 2
    _whole(*_meshes())

    ob = _keyed()
    _object_mode()
    other = _grid("other", 4)
    for lead in (ob, other):
        ob.select_set(True)
        other.select_set(True)
        bpy.context.view_layer.objects.active = lead
        if lead is ob:
            bpy.ops.object.join()
            break
    _play()
    _whole(*_meshes())


def test_a_copy_keeps_its_own_keys():
    """Two meshes playing one action: cutting one leaves the other's keys on."""
    ob = _keyed()
    _object_mode()
    twin = bpy.data.objects.new("twin", ob.data.copy())
    bpy.context.scene.collection.objects.link(twin)
    twin.data.animation_data.action = ob.data.animation_data.action
    twin.data.animation_data.action_slot = ob.data.animation_data.action_slot
    _pick(lambda v: v.index < 8)
    bpy.ops.mesh.delete(type='VERT')
    _object_mode()
    _play()
    _whole(ob, twin)
    bpy.context.scene.frame_set(10)
    assert abs(twin.data.vertices[0].co.z - 1) < 1e-4, "the uncut mesh still plays"


def test_save_and_reopen():
    ob = _keyed()
    _pick(lambda v: v.index < 8)
    bpy.ops.mesh.delete(type='VERT')
    _object_mode()
    path = os.path.join(tempfile.mkdtemp(), "keyed.blend")
    bpy.ops.wm.save_as_mainfile(filepath=path)
    bpy.ops.wm.open_mainfile(filepath=path)
    ob = bpy.data.objects["cloth"]
    _play()
    _whole(ob)


def _old_file(change, keyed=lambda v: True):
    """A file from before the kit noted the number of vertices: keyed, then changed, saved and reopened."""
    ob = _keyed(keyed)
    guard.unregister_handlers()
    try:
        change()
        _object_mode()
        for name in (guard.COUNT, guard.KEYED):
            del ob.data[name]
        ob.data.attributes.remove(ob.data.attributes[guard.IDS])
        path = os.path.join(tempfile.mkdtemp(), "old.blend")
        bpy.ops.wm.save_as_mainfile(filepath=path)
    finally:
        guard.register_handlers()
    bpy.ops.wm.open_mainfile(filepath=path)
    return bpy.data.objects["cloth"]


def _cut(test):
    def change():
        _pick(test)
        bpy.ops.mesh.delete(type='VERT')
    return change


def test_an_old_file_with_keys_on_some_vertices():
    ob = _old_file(_cut(lambda v: v.index < 8), keyed=lambda v: v.index in range(10, 20))      # every number exists
    _whole(ob)
    guard._on_undo()
    assert all(fc.mute for fc in guard.vertex_curves(ob.data)), "an undo after opening doesn't bring them back"
    _play()
    _whole(ob)


def test_an_old_file_whose_keys_fit_still_plays():
    def move():             # moved and not keyed: goes back to the key, as before
        _pick(lambda v: v.index < 3)
        bpy.ops.transform.translate(value=(0, 0, 0.1))
    for change in (lambda: None, move):
        ob = _old_file(change)
        assert guard.vertex_curves(ob.data) and not any(fc.mute for fc in guard.vertex_curves(ob.data))
        bpy.context.scene.frame_set(10)
        assert abs(ob.data.vertices[0].co.z - 1) < 1e-4


def test_an_old_file_with_keys_of_missing_vertices():
    ob = _old_file(_cut(lambda v: v.index < 8))
    _whole(ob)                              # as it was saved, nothing moved by opening it
    assert guard.stale(ob.data) and all(fc.mute for fc in guard.vertex_curves(ob.data))
    _play()
    _whole(ob)
    ob.select_set(True)
    bpy.context.view_layer.objects.active = ob
    _pick(lambda v: v.index < 2)
    assert bpy.ops.allset.set_key() == {'FINISHED'}
    assert len(guard.vertex_curves(ob.data)) == 6 and not guard.stale(ob.data)


def test_keys_made_by_blender_are_watched_too():
    _fresh()
    ob = _grid()
    for i in range(len(ob.data.vertices)):
        ob.data.keyframe_insert(f"vertices[{i}].co", frame=1)
    ob.data.update_tag()
    bpy.context.view_layer.update()
    assert ob.data[guard.COUNT] == len(ob.data.vertices)
    _pick(lambda v: v.index < 8)
    bpy.ops.mesh.delete(type='VERT')
    _object_mode()
    _play()
    _whole(ob)


def test_undo_brings_the_keys_back():
    for cut in (lambda: bpy.ops.mesh.delete(type='VERT'), lambda: bpy.ops.mesh.merge(type='CENTER')):
        _undo(cut)


def _undo(cut):
    _sloped()
    bpy.ops.ed.undo_push(message="keyed")
    _pick(lambda v: v.index < 8)
    bpy.ops.ed.undo_push(message="picked")
    cut()
    bpy.context.view_layer.update()
    bpy.ops.ed.undo_push(message="cut")
    _pick(lambda v: v.index in (20, 21))
    bpy.ops.mesh.delete(type='VERT')
    bpy.context.view_layer.update()
    bpy.ops.ed.undo_push(message="cut again")
    ob = bpy.data.objects["cloth"]
    assert any(fc.mute for fc in guard.all_curves(ob.data))
    for back in (2, 1):
        for _ in range(2):
            bpy.ops.ed.undo()
        bpy.context.view_layer.update()
        ob = bpy.data.objects["cloth"]
        assert len(guard.vertex_curves(ob.data)) == 147, len(guard.vertex_curves(ob.data))
        bpy.context.scene.frame_set(10)
        _right([(v.co.x, v.co.z) for v in bmesh.from_edit_mesh(ob.data).verts], 49)
        bpy.context.scene.frame_set(1)
        if back == 2:
            for _ in range(2):
                bpy.ops.ed.redo()
            bpy.context.view_layer.update()
            _play()
    ob = bpy.data.objects["cloth"]
    assert guard.vertex_count(ob.data) == ob.data[guard.COUNT]
    assert guard.vertex_curves(ob.data) and not any(fc.mute for fc in guard.vertex_curves(ob.data))
    for _ in range(2):
        bpy.ops.ed.redo()               # picked, cut
    bpy.context.view_layer.update()
    bm = bmesh.from_edit_mesh(bpy.data.objects["cloth"].data)
    assert len(bm.verts) < 49, "cut again"
    shape = [v.co.copy() for v in bm.verts]
    _play()
    bm = bmesh.from_edit_mesh(bpy.data.objects["cloth"].data)
    assert all((v.co - co).length < 1e-4 for v, co in zip(bm.verts, shape)), "playing moved other vertices"


def _undone_mesh_only(numbers):
    """Delete, then an undo that gives back the mesh with its notes and leaves the Action as the delete made it."""
    ob = _sloped()
    if not numbers:
        _object_mode()
        _without_numbers(ob.data)
    _pick(lambda v: v.index < 8)
    guard.give_notes(ob.data)
    notes = {name: guard._plain(ob.data[name]) for name in (*guard.NOTES, guard.SEAL) if name in ob.data}
    bpy.ops.ed.undo_push(message="picked")
    bpy.ops.mesh.delete(type='VERT')
    bpy.context.view_layer.update()
    bpy.ops.ed.undo_push(message="cut")
    guard.unregister_handlers()
    try:
        bpy.ops.ed.undo()
        me = bpy.data.objects["cloth"].data
        for name in (*guard.NOTES, guard.SEAL):
            if name in me:
                del me[name]
        for name, value in notes.items():
            me[name] = value
    finally:
        guard.register_handlers()
    assert me[guard.COUNT] == guard.vertex_count(me) == 49
    guard._on_undo()
    bpy.context.view_layer.update()
    curves = guard.vertex_curves(me)
    assert len(curves) == 147 and not any(fc.mute for fc in curves), (numbers, len(curves))
    _object_mode()
    _right(_slopes(bpy.data.objects["cloth"]), 49)


def test_undo_that_leaves_the_action():
    """The number of vertices the mesh notes fits again, its curves are still those of the cut mesh."""
    _undone_mesh_only(True)
    _undone_mesh_only(False)


def test_undoing_set_key_in_edit_mode():
    """Whatever curves that undo leaves still stay with their vertices."""
    _sloped(lambda v: v.index in (30, 31))
    bpy.ops.ed.undo_push(message="keyed")
    _pick(lambda v: v.index in (40, 41))
    bpy.ops.ed.undo_push(message="picked")
    assert bpy.ops.allset.set_key() == {'FINISHED'}
    bpy.ops.ed.undo_push(message="keyed two more")
    bpy.ops.ed.undo()
    bpy.context.view_layer.update()
    ob = bpy.data.objects["cloth"]
    curves = len(guard.vertex_curves(ob.data))
    _pick(lambda v: v.index < 3)
    bpy.ops.mesh.delete(type='VERT')
    bpy.context.view_layer.update()
    curves_now = guard.vertex_curves(ob.data)
    assert len(curves_now) == curves and not any(fc.mute for fc in curves_now), (curves, len(curves_now))
    numbers = {guard.vertex_number(fc) for fc in curves_now}
    assert {27, 28} <= numbers <= {27, 28, 37, 38}, numbers
    _object_mode()
    _right([(x, z) for x, z in _slopes(ob) if abs(z) > 1e-4], 2)


def test_keying_again_starts_anew():
    """After the keys went off: the curves of the old numbers go."""
    ob = _keyed()
    _object_mode()
    _without_numbers(ob.data)
    _pick(lambda v: v.index < 8)
    bpy.ops.mesh.extrude_region_move()
    bpy.context.view_layer.update()
    assert guard.stale(ob.data)
    _pick(lambda v: v.index < 2)
    assert bpy.ops.allset.set_key() == {'FINISHED'}
    curves = guard.vertex_curves(ob.data)
    assert sorted({fc.data_path for fc in curves}) == ["vertices[0].co", "vertices[1].co"]
    assert not any(fc.mute for fc in curves) and not guard.stale(ob.data)
    _play()
    _whole(ob)


def test_handlers_go_with_maya_mode():
    kit.disable()
    for name in ("depsgraph_update_post", "undo_post", "redo_post", "load_post"):
        assert not any(getattr(h, "__module__", "").endswith("point_key_guard")
                       for h in getattr(bpy.app.handlers, name)), name
    kit.enable()


def _switch(on):
    import_module(kit.MODULE + ".switch").set_mode(on, layout=False)


def _in_blender(change):
    """``change()`` while the kit is switched to Blender, then Maya mode on."""
    _switch(False)
    try:
        change()
        bpy.context.view_layer.update()
    finally:
        _switch(True)


def test_cut_in_blender_mode():
    for change, count in ((_cut(lambda v: v.index < 8), 41), (_cut(lambda v: v.index in (0, 9, 20, 48)), 45)):
        for in_edit in (True, False):
            ob = _sloped()
            _in_blender(change if in_edit else lambda: (change(), _object_mode()))
            assert not any(fc.mute for fc in guard.vertex_curves(ob.data))
            _object_mode()
            _right(_slopes(ob), count)


def test_merged_in_blender_mode_right_after_keying():
    ob = _sloped()
    guard._dirty.add(ob.data.session_uid)       # its motion isn't stored yet

    def merge():
        _pick(lambda v: v.index in (14, 15))
        bpy.ops.mesh.merge(type='CENTER')
    _in_blender(merge)
    _object_mode()
    _right(_slopes(ob), 48)


def test_as_many_vertices_as_before_in_blender_mode():
    """One goes and one comes: extruded from a keyed one it is keyed, new and loose it isn't."""
    def swap(new):
        def change():
            _cut(lambda v: v.index == 3)()
            _object_mode()
            _pick(lambda v: v.index == 47)
            if new:
                bm = bmesh.from_edit_mesh(bpy.context.edit_object.data)
                bm.verts.new((3, 3, 0))
                bmesh.update_edit_mesh(bpy.context.edit_object.data)
            else:
                bpy.ops.mesh.extrude_region_move(TRANSFORM_OT_translate={"value": (0, 0.3, 0)})
            _object_mode()
        return change
    for saved in (False, True):                 # or saved there and opened in Maya mode
        for new in (False, True):
            _sloped()
            if saved:
                _switch(False)
                try:
                    swap(new)()
                    path = os.path.join(tempfile.mkdtemp(), "swapped.blend")
                    bpy.ops.wm.save_as_mainfile(filepath=path)
                finally:
                    bpy.ops.wm.read_homefile(use_empty=True)
                    _switch(True)
                bpy.ops.wm.open_mainfile(filepath=path)
            else:
                _in_blender(swap(new))
            ups = _slopes(bpy.data.objects["cloth"])
            assert len(ups) == 49 and [z for x, z in ups if x > 2] == ([0.0] if new else []), (saved, new)
            _right([(x, z) for x, z in ups if x < 2], 48 if new else 49)


def test_set_key_undone_in_blender_mode():
    """That undo leaves the curves: they play on, as in Maya mode."""
    _sloped(lambda v: v.index in (30, 31))
    bpy.ops.ed.undo_push(message="keyed")
    _pick(lambda v: v.index in (40, 41))
    bpy.ops.ed.undo_push(message="picked")
    assert bpy.ops.allset.set_key() == {'FINISHED'}
    bpy.ops.ed.undo_push(message="keyed two more")
    was = len(guard.vertex_curves(bpy.data.objects["cloth"].data))
    _in_blender(bpy.ops.ed.undo)
    curves = guard.vertex_curves(bpy.data.objects["cloth"].data)
    assert len(curves) == was and not any(fc.mute for fc in curves), (was, len(curves))


def test_keys_made_and_cut_in_blender_mode():
    """Without own numbers it can't be told whose keys they are: they go off, undo brings them back."""
    for cut, count in ((lambda v: v.index < 8, 41), (lambda v: v.index == 48, 48)):
        _fresh()
        ob = _grid()
        _switch(False)
        try:
            for frame, up in ((1, 0.0), (10, 1.0)):
                for i, v in enumerate(ob.data.vertices):
                    v.co.z = up
                    ob.data.keyframe_insert(f"vertices[{i}].co", frame=frame)
            bpy.context.scene.frame_set(1)
            _pick(cut)
            bpy.ops.ed.undo_push(message="picked")
            bpy.ops.mesh.delete(type='VERT')
            bpy.context.view_layer.update()
            bpy.ops.ed.undo_push(message="cut")
        finally:
            _switch(True)
        ob = bpy.data.objects["cloth"]
        assert guard.vertex_count(ob.data) == count and all(fc.mute for fc in guard.vertex_curves(ob.data))
        bpy.ops.ed.undo()
        bpy.context.view_layer.update()
        ob = bpy.data.objects["cloth"]
        curves = guard.vertex_curves(ob.data)
        assert guard.vertex_count(ob.data) == 49 and len(curves) == 147 and not any(fc.mute for fc in curves)
        bpy.context.scene.frame_set(10)
        assert all(abs(v.co.z - 1) < 1e-4 for v in bmesh.from_edit_mesh(ob.data).verts)
        bpy.context.scene.frame_set(1)


def _all_of(me):
    curves = compat.id_fcurves(me) if me.animation_data else []
    return (sorted((k, str(guard._plain(v))) for k, v in me.items()), sorted(a.name for a in me.attributes),
            [tuple(v.co) for v in me.vertices],
            [(fc.data_path, fc.array_index, fc.mute, [tuple(kp.co) for kp in fc.keyframe_points]) for fc in curves])


def test_other_meshes_stay_as_they_are():
    ob = _keyed()
    _object_mode()
    plain, by_blender = _grid("plain"), _grid("by_blender")
    plain.keyframe_insert("location", frame=1)
    _switch(False)
    try:
        for i in range(3):
            by_blender.data.keyframe_insert(f"vertices[{i}].co", frame=1)
        bpy.context.view_layer.update()
        was = [_all_of(o.data) for o in (ob, plain, by_blender)]
        import_module(kit.MODULE + ".operators.point_key_guard").maya_mode_on()
        assert [_all_of(o.data) for o in (ob, plain, by_blender)] == was
    finally:
        _switch(True)
