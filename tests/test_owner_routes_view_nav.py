"""Owner rows (see tests/test_owner_routes.py) for the 3D View tumble: every way to tumble (Alt+LMB, Alt+Shift+LMB,
the emulated 3-button Alt+LMB, the Tumble Tool, an Alt+LMB+MMB chord carrying on as a tumble) starts it through
operators.view_nav.start_tumble, and the view / camera turn of the tumble drag, the camera tumble and the ViewCube
drag all come from operators.view_nav.turntable."""

from importlib import import_module
from types import SimpleNamespace

import bpy

import kit
import test_owner_routes as orr

view_nav = import_module(kit.MODULE + ".operators.view_nav")
view_furniture = import_module(kit.MODULE + ".ui.view_furniture")
camera_tools = import_module(kit.MODULE + ".ui.camera_tools")
keystate = import_module(kit.MODULE + ".operators.keystate")


def _scene():
    return None


def _invoke(idname, button='LEFTMOUSE', alt=True, shift=False, **props):
    """Run the invoke of the operator ``idname`` for a press of ``button`` (a headless Blender has no window event
    to invoke an operator with)."""
    group, name = idname.split(".")
    cls = getattr(bpy.types, f"{group.upper()}_OT_{name}")
    event = SimpleNamespace(type=button, value='PRESS', alt=alt, shift=shift, ctrl=False, oskey=False,
                            mouse_x=100, mouse_y=100, mouse_region_x=50, mouse_region_y=50)
    with orr._view3d():
        res = cls.invoke(SimpleNamespace(**{"button": "NONE", **props}), bpy.context, event)
    assert res == {'FINISHED'}, (idname, res)


def _key(km_name, key, **mods):
    def run(_state):
        k = orr._kmi(km_name, key, **mods)
        _invoke(k.idname, key, alt=mods.get("alt", False), shift=mods.get("shift", False), **orr._props(k))
    return run


def _emulated(_state):
    inputs = bpy.context.preferences.inputs     # factory prefs of the test process, never saved
    old = (inputs.use_mouse_emulate_3_button, inputs.mouse_emulate_3_button_modifier, keystate.is_down)
    try:
        inputs.use_mouse_emulate_3_button = True
        inputs.mouse_emulate_3_button_modifier = 'ALT'
        keystate.is_down = lambda t: t in ("LEFT_ALT", "RIGHT_ALT")
        _invoke("allset.emulated_tumble", 'MIDDLEMOUSE', alt=False)     # the converted press carries no Alt
    finally:
        inputs.use_mouse_emulate_3_button, inputs.mouse_emulate_3_button_modifier, keystate.is_down = old


def _tumble_tool(_state):
    idname = next(t[4] for t in camera_tools._TOOLS if t[0] == camera_tools.TUMBLE_TOOL)
    _invoke(idname, alt=False)


def _chord(_state):
    with orr._view3d():
        view_nav.CHORD_STARTS['TUMBLE'](bpy.context)


def test_tumble_rows():
    orr.run_rows([
        ("Tumble the view", "operators.view_nav.start_tumble", _scene, {
            "Alt+LMB": _key("3D View", 'LEFTMOUSE', alt=True),
            "Alt+Shift+LMB": _key("3D View", 'LEFTMOUSE', alt=True, shift=True),
            "Emulate 3 Button Mouse Alt+LMB": _emulated,
            "Tumble Tool": _tumble_tool,
            "Alt+LMB+MMB, MMB let go": _chord},
         lambda *a, **k: None),
        ("Turn the view by a tumble drag", "operators.view_nav.turntable", _scene, {
            "Alt+LMB drag": orr.Static(view_nav.ALLSET_OT_tumble_drag._apply),
            "Alt+LMB drag through a camera": orr.Static(view_nav.CameraTumble.turn),
            "ViewCube drag": orr.Static(view_furniture.ALLSET_OT_view_cube_face.modal)}),
    ])
