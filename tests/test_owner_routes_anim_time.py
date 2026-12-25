"""Owner rows (see tests/test_owner_routes.py) for the time: Next / Previous Key (operators/time_keys.jump_frame),
Next / Previous Frame (operators/time_keys.step_frame) and the keys of a Time Slider range (operators/key_nodes._in).
Every key, Playback menu item and playback button reaches the owner."""
from importlib import import_module

import bpy

import kit
import test_owner_routes as orr

hdr = import_module(kit.MODULE + ".ui.time_slider_header")


def _scene():
    orr._clean()
    ob = orr._cube("pCube1")
    for f in (5, 10, 15):
        ob.keyframe_insert("location", index=0, frame=f)
    orr._pick(ob)
    sc = bpy.context.scene
    sc.frame_start, sc.frame_end = 1, 24
    sc.frame_set(1)
    return ob


class _Row:
    """The operators a draw function puts in a layout (the playback buttons)."""
    def __init__(self):
        self.ops = []
        self.scale_x = 1.0
        self.ui_units_x = 0

    def row(self, **_kw):
        return self

    def prop(self, *_a, **_kw):
        return None

    def operator(self, idname, **_kw):
        from types import SimpleNamespace
        props = SimpleNamespace()
        self.ops.append((idname, props))
        return props


def _button(icon_index):
    """The playback button at ``icon_index`` of the Time Slider row, pressed."""
    def run(_state):
        from types import SimpleNamespace
        row = _Row()
        hdr.draw_transport(row, SimpleNamespace(scene=bpy.context.scene,
                                                screen=SimpleNamespace(is_animation_playing=False)), field=0)
        idname, props = row.ops[icon_index]
        orr._ok(orr._op(idname, **vars(props)))
    return run


def test_time_rows():
    orr.run_rows([
        ("Next / Previous Key", "operators.time_keys.jump_frame", _scene, {
            ".": orr._key("Frames", 'PERIOD'),
            ",": orr._key("Frames", 'COMMA'),
            "Playback > Next Key": orr._menu("Playback/Next Key"),
            "Playback > Prev Key": orr._menu("Playback/Prev Key"),
            "playback button previous key": _button(2),
            "playback button next key": _button(5),
        }),
        ("Next / Previous Frame", "operators.time_keys.step_frame", _scene, {
            "Alt+.": orr._key("Frames", 'PERIOD', alt=True),
            "Alt+,": orr._key("Frames", 'COMMA', alt=True),
            "Playback > Next Frame": orr._menu("Playback/Next Frame"),
            "Playback > Prev Frame": orr._menu("Playback/Prev Frame"),
            "playback button previous frame": _button(1),
            "playback button next frame": _button(6),
        }),
        ("Keys of the Time Slider range", "operators.key_nodes._in", _scene, {
            "Time Slider Delete": lambda _s: orr._ok(bpy.ops.allset.time_keys(action='DELETE')),
            "Time Slider Cut": lambda _s: orr._ok(bpy.ops.allset.time_keys(action='CUT')),
            "Time Slider Copy": lambda _s: orr._ok(bpy.ops.allset.time_keys(action='COPY')),
            "Time Slider Snap": lambda _s: orr._ok(bpy.ops.allset.time_keys(action='SNAP')),
            "Time Slider Tangents": lambda _s: orr._ok(bpy.ops.allset.time_keys(action='TANGENT', tangent='LINEAR')),
            "Time Slider Convert to Breakdown": lambda _s: orr._ok(bpy.ops.allset.time_keys(action='TO_BREAKDOWN')),
        }),
    ])
