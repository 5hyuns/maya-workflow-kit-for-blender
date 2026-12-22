"""Deleting keys follows one rule from every entry, like Maya: the Graph Editor and Dope Sheet Delete key and their
Edit > Delete remove the selected keys and the keys next to them take their auto / spline tangents again right away,
the same as the Time Slider, Key > Delete and the script command cutKey; a curve that lost its last key goes; in a
Dope Sheet the keys of folded rows go too."""
from importlib import import_module

import bpy

import kit

cmds = import_module(kit.MODULE + ".command_line.cmds_shim")
time_keys = import_module(kit.MODULE + ".operators.time_keys")
key_scope = import_module(kit.MODULE + ".operators.key_scope")
key_nodes = import_module(kit.MODULE + ".operators.key_nodes")


class Editor:
    """A Graph Editor (or Dope Sheet) in the first area for the duration of a with block."""

    def __init__(self, ui_type='FCURVES'):
        self.ui_type = ui_type

    def __enter__(self):
        self.area = bpy.context.window_manager.windows[0].screen.areas[0]
        self.old = self.area.ui_type
        self.area.ui_type = self.ui_type
        region = next(r for r in self.area.regions if r.type == 'WINDOW')
        self.ctx = bpy.context.temp_override(area=self.area, region=region)
        self.ctx.__enter__()

    def __exit__(self, *exc):
        self.ctx.__exit__(*exc)
        self.area.ui_type = self.old


def _clean():
    if bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    for a in list(bpy.data.actions):
        bpy.data.actions.remove(a)
    bpy.context.scene.allset_auto_key = False
    bpy.context.scene.frame_set(1)


def _cube(quaternion=False):
    bpy.ops.mesh.primitive_cube_add()
    ob = bpy.context.object
    ob.name = "pCube1"
    if quaternion:
        ob.rotation_mode = 'QUATERNION'
    for o in bpy.context.view_layer.objects:
        o.select_set(o == ob)
    bpy.context.view_layer.objects.active = ob
    return ob


def _curves(ob):
    return sorted(key_nodes.node_fcurves(ob), key=lambda fc: (fc.data_path, fc.array_index))


def _state(ob):
    """Every curve's keys: time, value, handle types and handles."""
    return {(fc.data_path, fc.array_index): [
        (round(kp.co.x, 3), round(kp.co.y, 4), kp.handle_left_type, kp.handle_right_type,
         tuple(round(c, 4) for c in kp.handle_left), tuple(round(c, 4) for c in kp.handle_right))
        for kp in fc.keyframe_points] for fc in _curves(ob)}


def _pick(ob, times):
    for fc in _curves(ob):
        for kp in fc.keyframe_points:
            kp.select_control_point = kp.select_left_handle = kp.select_right_handle = round(kp.co.x) in times


# --- the key editors: Delete key and Edit > Delete --------------------------------------------------------------

def _four_keys():
    """Translate X keys 0 / 10 / 3 / 8 at frames 1 / 10 / 20 / 30 (auto tangents), none selected."""
    _clean()
    ob = _cube()
    for f, v in ((1, 0.0), (10, 10.0), (20, 3.0), (30, 8.0)):
        cmds.setKeyframe("pCube1", at="tx", t=f, v=v)
    _pick(ob, ())
    return ob


def _delete_key(ui_type):
    """The Delete key in the editor: the kit's keymap item, else (it passes through) Blender's own delete."""
    def run(_ob):
        with Editor(ui_type):
            res = bpy.ops.allset.graph_driven_delete('INVOKE_DEFAULT')
            if 'PASS_THROUGH' in res:
                (bpy.ops.graph.delete if ui_type == 'FCURVES' else bpy.ops.action.delete)(confirm=False)
    run.__name__ = f"delete key {ui_type}"
    return run


def _edit_delete(ui_type):
    """Edit > Delete in the editor's menu bar."""
    ed = "Graph Editor" if ui_type == 'FCURVES' else "Dope Sheet"

    def run(_ob):
        with Editor(ui_type):
            assert bpy.ops.allset.menu_item(item=f"{ed}/Edit/Delete") == {'FINISHED'}
    run.__name__ = f"edit delete {ui_type}"
    return run


def _time_slider(_ob):
    time_keys.delete_keys(bpy.context, 10, 10)


def _key_menu(_ob):
    key_scope.delete_scope(bpy.context, key_scope.KeyScope(time_range="Start/End", start=10, end=10))


def _cut_key(_ob):
    cmds.cutKey("pCube1", t=(10, 10))


EDITOR_ENTRIES = [_delete_key('FCURVES'), _edit_delete('FCURVES'), _delete_key('DOPESHEET'),
                  _edit_delete('DOPESHEET')]


def test_every_delete_entry_gives_the_neighbours_the_same_tangents():
    got = {}
    for entry in EDITOR_ENTRIES + [_time_slider, _key_menu, _cut_key]:
        ob = _four_keys()
        _pick(ob, (10,))
        entry(ob)
        got[entry.__name__] = _state(ob)
        keys = got[entry.__name__][("location", 0)]
        assert [k[0] for k in keys] == [1, 20, 30], (entry.__name__, keys)
    first = got["_time_slider"]
    for name, state in got.items():
        assert state == first, (name, state, first)


def test_the_editors_delete_a_curve_that_lost_its_last_key():
    for entry in EDITOR_ENTRIES:
        ob = _four_keys()
        _pick(ob, (1, 10, 20, 30))
        entry(ob)
        assert not _curves(ob), entry.__name__


def test_dope_sheet_delete_takes_the_keys_of_folded_rows():
    for entry in (_delete_key('DOPESHEET'), _edit_delete('DOPESHEET')):
        ob = _four_keys()
        cmds.setKeyframe("pCube1", at="ty", t=10, v=1.0)
        for fc in _curves(ob):
            if fc.group is not None:
                fc.group.show_expanded = False
                fc.group.show_expanded_graph = False
        _pick(ob, (10,))
        entry(ob)
        st = _state(ob)
        assert [k[0] for k in st[("location", 0)]] == [1, 20, 30], (entry.__name__, st)
        assert ("location", 1) not in st, (entry.__name__, st)
