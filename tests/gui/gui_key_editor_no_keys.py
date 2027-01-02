"""Real keys and drags in the Graph Editor and the Dope Sheet with no key selected: Delete, Backspace, Ctrl+C and the
middle drags after W and R (Shift+middle too in the Graph Editor) say "No keys selected" and change nothing; Blender's
own command does not run after it. With a tangent handle alone selected, a key on a locked curve, Grease Pencil frames,
a middle click or a left drag nothing is said and Blender's own goes on; with a key selected Delete removes it.

The Help Line shows a report only of an operator that does not pass the event on: that is what is looked at."""

import os
import sys
from importlib import import_module

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sim import MODULE, check, ev, load_maya_layout, run, setup, step, view3d, win  # noqa: E402

GUI_TIMEOUT = 600
C = {"said": [], "ran": []}
EDITORS = ("FCURVES", "DOPESHEET")


def mod(name):
    return import_module(f"{MODULE}.operators.{name}")


def area():
    return next(a for a in win().screen.areas if a.as_pointer() == C["area"])


def watched(real, name):
    def invoke(self, context, event):
        C["now"] = False
        out = real(self, context, event)
        C["ran"].append((name, sorted(out)))
        if C["now"]:
            C["said"].append((name, sorted(out)))
        return out
    return invoke


def watch():
    """What each of the operators returned, and whether it said that nothing is picked."""
    edits = mod("graph_key_edits")
    say = edits.say_nothing_picked

    def said(op, context):
        C["now"] = say(op, context)
        return C["now"]
    edits.say_nothing_picked = said
    for name, classes in (("graph_driven_keys", ("graph_driven_delete", "graph_driven_copy")),
                          ("graph_move", ("graph_key_drag", "graph_move_snap", "graph_axis_drag", "dope_move_keys"))):
        for cls in classes:
            cls = getattr(mod(name), f"ALLSET_OT_{cls}", None)
            if cls is None:
                continue
            cls.invoke = watched(cls.invoke, cls.bl_idname)


def curve():
    return import_module(MODULE + ".compat").id_fcurves(bpy.data.objects["a"])[0]


def scene(ui_type, picked):
    """a, picked, with Translate X keys at 1 and 10; ``picked`` of them is selected."""
    def make():
        area().ui_type = 'VIEW_3D'
        for ob in list(bpy.data.objects):
            bpy.data.objects.remove(ob)
        ob = bpy.data.objects.new("a", bpy.data.meshes.new("a"))
        bpy.context.scene.collection.objects.link(ob)
        for t in (1, 10):
            ob.location.x = float(t)
            ob.keyframe_insert("location", index=0, frame=t)
        if picked == "frames":
            data = bpy.data.grease_pencils.new("a")
            gp = bpy.data.objects.new("g", data)
            bpy.context.scene.collection.objects.link(gp)
            layer = data.layers.new("L")
            for t in (1, 10):
                layer.frames.new(t).select = True
            ob = gp
        bpy.context.view_layer.update()
        ob.select_set(True)
        bpy.context.view_layer.objects.active = ob
        fc = curve()
        for i, kp in enumerate(fc.keyframe_points):
            kp.select_control_point = kp.select_left_handle = kp.select_right_handle = \
                i == 1 and picked in ("a key", "a locked key")
        fc.keyframe_points[1].select_right_handle = picked in ("a key", "a locked key", "a handle")
        fc.lock = picked == "a locked key"
        area().ui_type = ui_type
        space = area().spaces.active
        space.dopesheet.show_only_selected = True
        space.mode = 'GPENCIL' if picked == "frames" else 'FCURVES' if ui_type == 'FCURVES' else 'DOPESHEET'
        bpy.ops.ed.undo_push(message="scene")
    step(make)
    step(lambda: None)
    step(view_all)
    step(lambda: None)
    step(lambda: (C["said"].clear(), C["ran"].clear(), C.update(before=state())))


def view_all():
    r = next(r for r in area().regions if r.type == 'WINDOW')
    with bpy.context.temp_override(window=win(), area=area(), region=r):
        (bpy.ops.graph if area().ui_type == 'FCURVES' else bpy.ops.action).view_all()


def frames():
    gp = bpy.data.objects.get("g")
    return [f.frame_number for f in gp.data.layers[0].frames] if gp is not None else []


def state():
    return [(round(kp.co.x, 2), round(kp.co.y, 2)) for kp in curve().keyframe_points], frames()


def middle(dx=0, dy=0):
    r = next(r for r in area().regions if r.type == 'WINDOW')
    return {"x": r.x + r.width // 2 + dx, "y": r.y + r.height // 2 + dy}


def tap(key, **held):
    names = {"ctrl": 'LEFT_CTRL', "shift": 'LEFT_SHIFT'}
    step(lambda: ev('MOUSEMOVE', 'NOTHING', **middle()))

    def press():
        for name in held:
            ev(names[name], 'PRESS', **held)
        ev(key, 'PRESS', **held)
        ev(key, 'RELEASE', **held)
        for name in held:
            ev(names[name], 'RELEASE')
    step(press)
    step(lambda: None)
    step(lambda: None)


def drag(button='MIDDLEMOUSE', count=6, dx=60, dy=10, **held):
    step(lambda: ev('MOUSEMOVE', 'NOTHING', **middle()))
    if held:
        step(lambda: ev('LEFT_SHIFT', 'PRESS', **held))
    step(lambda: ev(button, 'PRESS', **middle(), **held))
    for i in range(1, count + 1):
        step(lambda i=i: ev('MOUSEMOVE', 'NOTHING', **middle(dx * i // count, dy * i // count), **held))
    step(lambda: ev(button, 'RELEASE', **middle(dx if count else 0, dy if count else 0), **held))
    if held:
        step(lambda: ev('LEFT_SHIFT', 'RELEASE'))
    for _i in range(3):
        step(lambda: None)


def cancel():
    """End a transform that a key started."""
    step(lambda: ev('ESC', 'PRESS') if win().modal_operators else None)
    step(lambda: ev('ESC', 'RELEASE'))


ACTIONS = {
    "Delete": lambda ui: tap('DEL'),
    "Backspace": lambda ui: tap('BACK_SPACE'),
    "Ctrl+C": lambda ui: tap('C', ctrl=True),
    "W, middle drag": lambda ui: (tap('W') if ui == 'FCURVES' else None, drag()),
    "R, middle drag": lambda ui: (tap('R') if ui == 'FCURVES' else None, drag()),
    "Shift+middle drag": lambda ui: drag(shift=True),
    "W": lambda ui: tap('W'),
    "R": lambda ui: tap('R'),
}


def actions(ui_type):
    """In the Dope Sheet W and R start the move and the scale themselves; Shift+middle is the Graph Editor's."""
    only = {'FCURVES': ("W", "R"), 'DOPESHEET': ("Shift+middle drag", "R, middle drag")}[ui_type]
    return {name: act for name, act in ACTIONS.items() if name not in only}


step(lambda: (setup(), load_maya_layout()))
step(lambda: (bpy.ops.allset.keymap_activate(), C.update(area=view3d()[0].as_pointer()), watch()))
for _ui in EDITORS:
    for _name, _act in actions(_ui).items():
        scene(_ui, None)
        _act(_ui)
        step(lambda ui=_ui, name=_name: check(
            f"{ui}, nothing selected, {name}: it says so ({C['said']}, {C['ran']})",
            len(C["said"]) == 1 and C["said"][0][1] == ['CANCELLED']))
        step(lambda ui=_ui, name=_name: check(
            f"{ui}, nothing selected, {name}: nothing changes ({state()}) and nothing runs on",
            state() == C["before"] and not [op.bl_idname for op in win().modal_operators
                                            if op.bl_idname.startswith("TRANSFORM")]))
        cancel()
    for _picked in ("a handle", "a locked key"):
        for _name, _act in actions(_ui).items():
            scene(_ui, _picked)
            _act(_ui)
            step(lambda ui=_ui, name=_name, picked=_picked: check(
                f"{ui}, {picked}, {name}: nothing is said ({C['said']}, {C['ran']})", not C["said"]))
            cancel()
    # a click and the left button's drag
    for _name, _act in (("a middle click", lambda: drag(count=0)), ("a left drag", lambda: drag('LEFTMOUSE'))):
        scene(_ui, None)
        _act()
        step(lambda ui=_ui, name=_name: check(f"{ui}, {name}: nothing is said ({C['said']})", not C["said"]))
        cancel()
    for _name in ("Delete", "Backspace"):
        scene(_ui, "a key")
        ACTIONS[_name](_ui)
        step(lambda ui=_ui, name=_name: check(
            f"{ui}, a key selected, {name} removes it ({state()}, {C['said']})",
            state()[0] == [(1.0, 1.0)] and not C["said"]))
# Grease Pencil frames: Blender's own
for _name in ("Delete", "Backspace", "Ctrl+C", "W, middle drag"):
    scene('DOPESHEET', "frames")
    ACTIONS[_name]('DOPESHEET')
    step(lambda name=_name: check(
        f"Grease Pencil frames, {name}: nothing is said ({C['said']}, {C['ran']}), the frames are {frames()}",
        not C["said"] and (name != "Delete" or frames() == [])))
    cancel()
run(.2)
