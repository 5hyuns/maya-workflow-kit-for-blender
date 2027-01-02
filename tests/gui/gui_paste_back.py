"""Real Ctrl+C / Ctrl+V, and Edit > Cut, in a Dope Sheet that shows every node's keys (Only Show Selected off): the
selected keys go back onto the node they came from and onto no other, with that node or another one picked; with
another node picked after the copy they go onto it alone; with nothing picked nothing is pasted.

In both editors, with that filter on and off: S between Ctrl+C and Ctrl+V changes nothing of where the keys go; after a
click on a key of the Graph Editor, or a box round some, also when they are dragged then, they go onto those curves
alone. A box after the click and S, round the column S made or round every key of the node, counts instead of the
click. Grease Pencil frames are pasted, in their own mode without any key."""

import os
import sys
from importlib import import_module

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sim import MODULE, check, ev, graph_value, load_maya_layout, run, setup, step, view3d, win  # noqa: E402

GUI_TIMEOUT = 600
C = {}


def area():
    return next(a for a in win().screen.areas if a.as_pointer() == C["area"])


def ctrl(key):
    r = next(r for r in area().regions if r.type == 'WINDOW')
    ev('MOUSEMOVE', 'NOTHING', x=r.x + r.width // 2, y=r.y + r.height // 2)
    ev('LEFT_CTRL', 'PRESS', ctrl=True)
    ev(key, 'PRESS', ctrl=True)
    ev(key, 'RELEASE', ctrl=True)
    ev('LEFT_CTRL', 'RELEASE')


def cut():
    r = next(r for r in area().regions if r.type == 'WINDOW')
    with bpy.context.temp_override(window=win(), area=area(), region=r):
        bpy.ops.allset.key_edit(action="CUT")


def curves(name):
    return import_module(MODULE + ".compat").id_fcurves(bpy.data.objects[name])


def pick(names):
    layer = bpy.context.view_layer
    layer.update()
    for name in "abc":
        bpy.data.objects[name].select_set(name in names)
    layer.objects.active = bpy.data.objects[names[-1] if names else "c"]


def scene(picked, keysof):
    """a, b, c with Translate X keys 1, 2, 3 at the frames 1 and 10; the keys of ``keysof`` are selected."""
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    for i, name in enumerate("abc"):
        ob = bpy.data.objects.new(name, bpy.data.meshes.new(name))
        bpy.context.scene.collection.objects.link(ob)
        ob.location.x = i + 1.0
        for t in (1, 10):
            ob.keyframe_insert("location", index=0, frame=t)
        for fc in curves(name):
            fc.select = name in keysof
            for kp in fc.keyframe_points:
                kp.select_control_point = kp.select_left_handle = kp.select_right_handle = name in keysof
    pick(picked)
    area().ui_type = 'DOPESHEET'
    area().spaces.active.dopesheet.show_only_selected = False
    bpy.context.scene.frame_set(1)
    bpy.ops.ed.undo_push(message="scene")


def pasted():
    return {name: [round(kp.co.y) for fc in curves(name) for kp in fc.keyframe_points if kp.co.x > 15]
            for name in "abc"}


step(lambda: (setup(), load_maya_layout()))
step(lambda: (bpy.ops.allset.keymap_activate(), C.update(area=view3d()[0].as_pointer())))
OWN = {"a": [1, 1], "b": [2, 2], "c": [3, 3]}
for _picked, _keysof, _later, _want in (
        ("", "a", None, {}), ("", "abc", None, {}), ("a", "abc", None, OWN), ("c", "a", None, {"a": [1, 1]}),
        ("ab", "a", None, {"a": [1, 1]}), ("a", "a", "c", {"c": [1, 1]})):
    for _key in ('C', 'Cut'):
        step(lambda p=_picked, k=_keysof: scene(p, k))
        step(lambda: None)
        step(lambda: None)
        step(lambda key=_key: cut() if key == 'Cut' else ctrl(key))
        step(lambda: None)
        step(lambda later=_later: (pick(later) if later else None, bpy.context.scene.frame_set(20)))
        step(lambda: None)
        step(lambda: ctrl('V'))
        step(lambda: None)
        step(lambda p=_picked, k=_keysof, later=_later, want=_want, key=_key: check(
            f"{key} of {k}'s keys with {p or 'nothing'} picked, pasted with {later or 'the same'} ({pasted()})",
            pasted() == {name: want.get(name, []) for name in "abc"}))

def moves(ui_type, only, picked, copied):
    """a, b, c with keys of Translate X, Y, Z (0, 10, 20; b 30 more, c 60 more) at the frames 1 and 10; the keys of the
    channels ``copied`` of a are selected."""
    area().ui_type = 'VIEW_3D'
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    for i, name in enumerate("abc"):
        ob = bpy.data.objects.new(name, bpy.data.meshes.new(name))
        bpy.context.scene.collection.objects.link(ob)
        ob.location = (30.0 * i, 30.0 * i + 10.0, 30.0 * i + 20.0)
        for t in (1, 10):
            ob.keyframe_insert("location", frame=t)
        for fc in curves(name):
            fc.select = name == "a" and "xyz"[fc.array_index] in copied
            for kp in fc.keyframe_points:
                kp.select_control_point = kp.select_left_handle = kp.select_right_handle = fc.select
    pick(picked)
    bpy.context.scene.frame_set(1)
    area().ui_type = ui_type
    area().spaces.active.dopesheet.show_only_selected = only
    bpy.ops.ed.undo_push(message="scene")


def view_all():
    if area().ui_type == 'FCURVES':
        with bpy.context.temp_override(area=area(), region=next(r for r in area().regions if r.type == 'WINDOW')):
            bpy.ops.graph.view_all()


def set_key():
    r = next(r for r in area().regions if r.type == 'WINDOW')
    ev('MOUSEMOVE', 'NOTHING', x=r.x + r.width // 2, y=r.y + r.height // 2)
    ev('S', 'PRESS')
    ev('S', 'RELEASE')


def mouse(value, *events):
    """Mouse events over the key with ``value`` at frame 10."""
    r = next(r for r in area().regions if r.type == 'WINDOW')
    x, y = r.view2d.view_to_region(10, graph_value(curves("a")[0], value), clip=False)
    for kind, act in events:
        ev(kind, act, x=r.x + int(x), y=r.y + int(y))


def drag(start, end, count=6):
    """The left button pressed at ``start`` = (frame, value), moved to ``end`` and released, a move a step."""
    way = {}

    def point(i):
        a, b = way["a"], way["b"]
        return {"x": int(a[0] + (b[0] - a[0]) * i / count), "y": int(a[1] + (b[1] - a[1]) * i / count)}

    def begin():
        r = next(r for r in area().regions if r.type == 'WINDOW')
        for name, (frame, value) in (("a", start), ("b", end)):
            x, y = r.view2d.view_to_region(frame, graph_value(curves("a")[0], value), clip=False)
            way[name] = r.x + x, r.y + y
        ev('MOUSEMOVE', 'NOTHING', **point(0))
    step(begin)
    step(lambda: None)
    step(lambda: ev('LEFTMOUSE', 'PRESS', **point(0)))
    step(lambda: None)
    for i in range(1, count + 1):
        step(lambda i=i: ev('MOUSEMOVE', 'NOTHING', **point(i)))
    step(lambda: ev('LEFTMOUSE', 'RELEASE', **point(count)))
    for _i in range(4):
        step(lambda: None)


def key_state(name):
    return [(round(kp.co.x, 1), round(kp.co.y, 1)) for fc in curves(name) for kp in fc.keyframe_points]


def selected():
    """The values of the selected keys of the picked nodes."""
    return [round(kp.co.y, 1) for name in "abc" if bpy.data.objects[name].select_get() for fc in curves(name)
            for kp in fc.keyframe_points
            if kp.select_control_point]


def took():
    """{node: the Translate axes with a key at frame 40}."""
    out = {}
    for name in "abc":
        axes = "".join(sorted("xyz"[fc.array_index] for fc in curves(name) if fc.data_path == "location"
                              and any(kp.co.x == 40 for kp in fc.keyframe_points)))
        if axes:
            out[name] = axes
    return out


def between(what, ui_type, only):
    """S in the 3D view at frame 20, a click on a key's value in the Graph Editor, or nothing."""
    if what == "S":
        step(lambda: (bpy.context.scene.frame_set(20), setattr(area(), "ui_type", 'VIEW_3D')))
        step(lambda: None)
        step(set_key)
        step(lambda: None)
        step(lambda: check("S sets a key at frame 20",
                           any(kp.co.x == 20 for fc in curves("a") + curves("b") for kp in fc.keyframe_points)))
        step(lambda: setattr(area(), "ui_type", ui_type))
        step(lambda: setattr(area().spaces.active.dopesheet, "show_only_selected", only))
    elif what in ("drag", "box and drag"):          # b's Translate Y key, or its Y and Z keys, at frame 10
        step(view_all)
        for _i in range(3):
            step(lambda: None)
        step(lambda: C.update(keys=key_state("b")))
        if what == "box and drag":
            drag((7.5, 36.0), (12.0, 54.0))
            step(lambda: check(f"the box selects two keys ({selected()})", selected() == [40.0, 50.0]))
        drag((10.0, 40.0), (12.0, 44.0))
        step(lambda: check(f"the drag moves b's keys ({key_state('b')})", key_state("b") != C["keys"]))
    elif what is not None:
        step(view_all)
        for _i in range(3):
            step(lambda: None)
        step(lambda: mouse(what, ('MOUSEMOVE', 'NOTHING'), ('LEFTMOUSE', 'PRESS')))
        step(lambda: mouse(what, ('LEFTMOUSE', 'RELEASE')))
        step(lambda: None)
        step(lambda: check(f"the click selects the key of value {what} alone ({selected()})", selected() == [what]))
    step(lambda: None)
    step(lambda: None)


for _ui in ('FCURVES', 'DOPESHEET'):
    for _only in (True, False):
        for _picked, _copied, _later, _what, _want in (
                ("a", "x", None, "S", {"a": "x"}), ("ab", "x", None, "S", {"a": "x"}),
                ("ab", "xyz", None, "S", {"a": "xyz"}), ("a", "xy", "b", "S", {"b": "xy"}),
                ("a", "xyz", "b", None, {"b": "xyz"}), ("a", "xyz", "b", 40.0, {"b": "y"}),
                ("ab", "xyz", None, 40.0, {"b": "y"}), ("ab", "x", None, 40.0, {"b": "y"}),
                ("a", "xyz", None, 10.0, {"a": "y"}), ("a", "xy", "b", "drag", {"b": "y"}),
                ("a", "xyz", "b", "drag", {"b": "y"}), ("ab", "xyz", None, "box and drag", {"b": "yz"})):
            if _ui == 'DOPESHEET' and _what not in (None, "S"):
                continue
            step(lambda u=_ui, o=_only, p=_picked, c=_copied: moves(u, o, p, c))
            step(lambda: None)
            step(lambda: None)
            step(lambda: ctrl('C'))
            step(lambda: None)
            step(lambda later=_later: pick(later) if later else None)
            step(lambda: None)
            between(_what, _ui, _only)
            step(lambda: bpy.context.scene.frame_set(40))
            step(lambda: None)
            step(lambda: ctrl('V'))
            step(lambda: None)
            step(lambda u=_ui, o=_only, p=_picked, c=_copied, later=_later, w=_what, want=_want: check(
                f"{u}, only picked shown {o}: a's {c} copied with {p} picked, then {later or 'the same'} picked, "
                f"{w or 'nothing'} in between ({took()})", took() == want))

# a key clicked in the Graph Editor, then S: the paste goes onto the clicked curve, whichever editor pastes
for _ui in ('FCURVES', 'DOPESHEET'):
    for _only in (True, False):
        for _later, _click, _want in (("b", 40.0, {"b": "y"}), (None, 10.0, {"a": "y"})):
            step(lambda o=_only: moves('FCURVES', o, "a", "xyz"))
            step(lambda: None)
            step(lambda: None)
            step(lambda: ctrl('C'))
            step(lambda: None)
            step(lambda later=_later: pick(later) if later else None)
            step(lambda: None)
            between(_click, 'FCURVES', _only)
            between("S", _ui, _only)
            step(lambda: bpy.context.scene.frame_set(40))
            step(lambda: None)
            step(lambda: ctrl('V'))
            step(lambda: None)
            step(lambda u=_ui, o=_only, later=_later, want=_want: check(
                f"{u}, only picked shown {o}: a's keys copied, {later or 'a'} picked, its Translate Y key clicked, S, "
                f"pasted ({took()})", took() == want))


def picks(name):
    """(the times of the selected keys of the node's Translate X, Y, Z, those of its other curves)."""
    times = {True: [], False: []}
    for fc in curves(name):
        times[fc.data_path == "location"].append([round(kp.co.x) for kp in fc.keyframe_points
                                                  if kp.select_control_point])
    return times[True], times[False]


def boxed(node, what, start, end, times):
    """a's keys copied, ``node`` picked, its Translate Y key clicked, S, then the box from ``start`` to ``end``,
    paste."""
    step(lambda: moves('FCURVES', True, "a", "xyz"))
    step(lambda: None)
    step(lambda: None)
    step(lambda: ctrl('C'))
    step(lambda: None)
    step(lambda: pick(node))
    step(lambda: None)
    between({"a": 10.0, "b": 40.0}[node], 'FCURVES', True)
    between("S", 'FCURVES', True)
    step(view_all)
    for _i in range(3):
        step(lambda: None)
    drag(start, end)
    step(lambda: check(f"the box takes {what} of {node} ({picks(node)})",
                       picks(node) == ([times] * 3, [[20]] * 7)))
    step(lambda: bpy.context.scene.frame_set(40))
    step(lambda: None)
    step(lambda: ctrl('V'))
    step(lambda: None)
    step(lambda: check(f"{node}'s Translate Y key clicked, S, then {what} in a box, pasted ({took()})",
                       took() == {node: "xyz"}))


# a box in the Graph Editor after the click and S, round the curves S keyed; with a picked no other node has
# selected keys, before and after the box
for _node, _low, _high in (("a", -0.7, 20.8), ("b", -2.0, 52.0)):
    boxed(_node, "the column S made", (18.0, _low), (21.0, _high), [20])
    boxed(_node, "every key", (0.0, _low), (21.0, _high), [1, 10, 20])


def turned():
    """a gets Rotate keys at the frames 1 and 10 too, selected."""
    for t in (1, 10):
        bpy.data.objects["a"].keyframe_insert("rotation_euler", frame=t)
    bpy.ops.ed.undo_push(message="turned")


def shift_w():
    r = next(r for r in area().regions if r.type == 'WINDOW')
    ev('MOUSEMOVE', 'NOTHING', x=r.x + r.width // 2, y=r.y + r.height // 2)
    ev('LEFT_SHIFT', 'PRESS', shift=True)
    ev('W', 'PRESS', shift=True)
    ev('W', 'RELEASE', shift=True)
    ev('LEFT_SHIFT', 'RELEASE')


# Translate and Rotate keys of a copied, b picked, Shift+W at frame 20, then its Translate keys at frame 10 in a box
step(lambda: moves('FCURVES', True, "a", "xyz"))
step(turned)
step(lambda: None)
step(lambda: ctrl('C'))
step(lambda: None)
step(lambda: pick("b"))
step(lambda: (bpy.context.scene.frame_set(20), setattr(area(), "ui_type", 'VIEW_3D')))
step(lambda: None)
step(shift_w)
step(lambda: None)
step(lambda: setattr(area(), "ui_type", 'FCURVES'))
step(view_all)
for _i in range(3):
    step(lambda: None)
step(lambda: check(f"Shift+W keys b's Translate at 20 and selects none of its keys ({picks('b')})",
                   picks("b") == ([[]] * 3, []) and all(len(fc.keyframe_points) == 3 for fc in curves("b"))))
drag((7.5, 29.3), (12.0, 50.8))
step(lambda: check(f"the box takes b's Translate keys at 10 ({picks('b')})", picks("b") == ([[10]] * 3, [])))
step(lambda: bpy.context.scene.frame_set(40))
step(lambda: None)
step(lambda: ctrl('V'))
step(lambda: None)
step(lambda: check(f"Shift+W, then the Translate keys at 10 in a box, pasted onto them alone ({took()}, "
                   f"{len(curves('b'))} curves)", took() == {"b": "xyz"} and len(curves("b")) == 3))


def blender_insert():
    """Blender's own Insert Keyframe on every curve the Graph Editor shows, which selects the new keys."""
    region = next(r for r in area().regions if r.type == 'WINDOW')
    with bpy.context.temp_override(window=bpy.context.window_manager.windows[0], area=area(), region=region):
        bpy.ops.graph.keyframe_insert('EXEC_DEFAULT', True, type='ALL')


# a's Translate X and Y copied, b picked, Blender's own Insert Keyframe at 20: its keys are no choice of the user's
step(lambda: moves('FCURVES', True, "a", "xy"))
step(lambda: None)
step(lambda: ctrl('C'))
step(lambda: None)
step(lambda: pick("b"))
step(lambda: bpy.context.scene.frame_set(20))
step(lambda: None)
step(blender_insert)
step(lambda: None)
step(lambda: None)
step(lambda: check(f"Blender's insert selects its keys ({picks('b')})", picks("b")[0] == [[20]] * 3))
step(lambda: bpy.context.scene.frame_set(40))
step(lambda: None)
step(lambda: ctrl('V'))
step(lambda: None)
step(lambda: check(f"Blender's own Insert Keyframe, then the paste onto the channels copied ({took()})",
                   took() == {"b": "xy"}))


def frames():
    return sorted(frame.frame_number for frame in bpy.data.objects["g"].data.layers[0].frames)


def grease_pencil(mode, only, keys):
    """a and the Grease Pencil object g picked, with Translate X keys and g's frames 1 and 10, the frames selected."""
    scene("a", "a" if keys else "")
    data = bpy.data.grease_pencils.new("g")
    ob = bpy.data.objects.new("g", data)
    bpy.context.scene.collection.objects.link(ob)
    layer = data.layers.new("lines")
    for t in (1, 10):
        ob.keyframe_insert("location", index=0, frame=t)
        layer.frames.new(t).select = True
    for fc in curves("g"):
        for kp in fc.keyframe_points:
            kp.select_control_point = kp.select_left_handle = kp.select_right_handle = keys
    bpy.context.view_layer.update()
    ob.select_set(True)
    bpy.context.view_layer.objects.active = ob
    area().spaces.active.mode = mode
    area().spaces.active.dopesheet.show_only_selected = only
    bpy.ops.ed.undo_push(message="frames")


for _mode in ('DOPESHEET', 'GPENCIL'):
    for _only in (True, False):
        for _keys in (True, False):
            step(lambda m=_mode, o=_only, k=_keys: grease_pencil(m, o, k))
            step(lambda: None)
            step(lambda: None)
            step(lambda: ctrl('C'))
            step(lambda: None)
            step(lambda: bpy.context.scene.frame_set(40))
            step(lambda: None)
            step(lambda: ctrl('V'))
            step(lambda: None)
            step(lambda m=_mode, o=_only, k=_keys: check(
                f"{m}, only picked shown {o}, keys selected {k}: the frames are pasted ({frames()}) and "
                f"{'the keys' if k and m == 'DOPESHEET' else 'no key'} ({pasted()})",
                frames() == [1, 10, 40, 49]
                and pasted() == {"a": [1, 1] if k and m == 'DOPESHEET' else [], "b": [], "c": []}
                and len(curves("g")[0].keyframe_points) == (4 if k and m == 'DOPESHEET' else 2)))
            step(lambda: setattr(area().spaces.active, "mode", 'DOPESHEET'))
            step(lambda m=_mode, o=_only, k=_keys: grease_pencil(m, o, k))
            step(lambda: None)
            step(cut)
            step(lambda: None)
            step(lambda m=_mode, k=_keys: check(
                f"{m}, keys selected {k}: Cut leaves the frames ({frames()})", frames() == [1, 10]))
            step(lambda: bpy.context.scene.frame_set(40))
            step(lambda: ctrl('V'))
            step(lambda: None)
            step(lambda m=_mode, o=_only, k=_keys: check(
                f"{m}, only picked shown {o}, keys selected {k}: the cut frames are pasted ({frames()})",
                frames() == [1, 10, 40, 49]))
            step(lambda: setattr(area().spaces.active, "mode", 'DOPESHEET'))

run(.2)
