"""#760: Shift+Alt+RMB zooms and Shift+Alt+MMB pans the Graph Editor, Dope Sheet and NLA along the axis the drag
starts in, like Maya; Alt+RMB / Alt+MMB without Shift stay as before. The axis rule, the modal fed with stand-in
events, and the keymap items."""

from importlib import import_module
from types import SimpleNamespace

import kit

view = import_module(kit.MODULE + ".operators.view")
nav2d = import_module(kit.MODULE + ".operators.view_nav_2d")

M, R = 'MIDDLEMOUSE', 'RIGHTMOUSE'
WINDOW = SimpleNamespace(type='WINDOW')


def test_the_drag_picks_its_axis_then_keeps_only_that_axis():
    st = [None, 0, 0]
    assert nav2d.axis_locked_step(st, 1, 1) == (0, 0), "too short to pick an axis: nothing moves"
    out = nav2d.axis_locked_step(st, 8, 2)
    assert st[0] == 'H' and out == (9, 0), (st, out)            # the way so far, sideways only
    assert nav2d.axis_locked_step(st, 3, -40) == (3, 0), "a later up / down move adds nothing"
    st = [None, 0, 0]
    out = nav2d.axis_locked_step(st, 2, -12)
    assert st[0] == 'V' and out == (0, -12), (st, out)
    assert nav2d.axis_locked_step(st, 50, 4) == (0, 4)


class _Op(SimpleNamespace):
    def __init__(self, first, lock):
        super().__init__(_held=frozenset({first}), _lmb_pans=True, _mmb_pans=True, _pan_on=True,
                         _mode='ZOOM' if first == R else view.nav2d_mode({first}), _last=(0, 0), _anchor=None,
                         _carry=[0.0, 0.0], _lock=[None, 0, 0] if lock else None, zooms=[], pans=[], ended=0)

    def _zoom(self, context, dx, dy):
        self.zooms.append((dx, dy))

    def _pan(self, context, dx, dy):
        self.pans.append((dx, dy))

    def _end(self, context):
        self.ended += 1
        return {'FINISHED'}


def _ev(type, value='PRESS', x=0, y=0):
    return SimpleNamespace(type=type, value=value, mouse_x=x, mouse_y=y, mouse_region_x=x, mouse_region_y=y)


def _walk(first, lock, moves):
    op = _Op(first, lock)
    for x, y in moves:
        view.ALLSET_OT_nav_2d.modal(op, None, _ev('MOUSEMOVE', 'NOTHING', x, y))
    view.ALLSET_OT_nav_2d.modal(op, None, _ev(first, 'RELEASE'))
    return op


def test_shift_alt_rmb_zooms_one_axis():
    op = _walk(R, True, [(10, 2), (20, 30)])
    assert op.zooms == [(10, 0), (10, 0)] and op.ended == 1, op.zooms
    op = _walk(R, True, [(1, -10), (40, -12)])
    assert op.zooms == [(0, -10), (0, -2)], op.zooms


def test_shift_alt_mmb_pans_one_axis():
    op = _walk(M, True, [(0, 9), (25, 20)])
    assert op.pans == [(0, 9), (0, 11)] and not op.zooms, op.pans


def test_without_shift_both_axes_move():
    op = _walk(M, False, [(10, 2), (20, 30)])
    assert op.pans == [(10, 2), (10, 28)], op.pans


class _Ctx(SimpleNamespace):
    pass


def test_shift_alt_rmb_is_handled_by_the_kit_in_the_graph_editor():
    """Alt+RMB alone passes on to Blender's zoom there; with Shift the kit's modal runs it."""
    area = SimpleNamespace(type='GRAPH_EDITOR')
    space = SimpleNamespace(type='GRAPH_EDITOR', ui_mode='FCURVES', mask=None)
    added = []
    ctx = _Ctx(area=area, region=WINDOW, space_data=space,
               window=SimpleNamespace(cursor_modal_set=lambda *_a: None),
               window_manager=SimpleNamespace(modal_handler_add=added.append))
    plain = SimpleNamespace(lock=False)
    assert view.ALLSET_OT_nav_2d.invoke(plain, ctx, _ev(R)) == {'PASS_THROUGH'}
    op = SimpleNamespace(lock=True)
    assert view.ALLSET_OT_nav_2d.invoke(op, ctx, _ev(R)) == {'RUNNING_MODAL'} and added == [op]
    assert op._mode == 'ZOOM' and op._lock == [None, 0, 0]


def _items(km_name, type):
    km = kit.maya_kc().keymaps[km_name]
    return [(k.idname, k.alt, k.shift, k.ctrl, getattr(k.properties, "lock", None))
            for k in km.keymap_items if k.type == type]


def test_keymap_items():
    for button in (R, M):
        items = _items("View2D", button)
        assert ("allset.nav_2d", True, True, False, True) in items, (button, items)
        assert ("allset.nav_2d", True, False, False, False) in items, (button, items)
    kit.disable()
    try:
        import bpy
        kcs = bpy.context.window_manager.keyconfigs
        left = [k.idname for km in kcs.addon.keymaps for k in km.keymap_items if k.idname == "allset.nav_2d"]
        assert not left, left
    finally:
        kit.enable()
