"""A Text Editor docked beside the 3D View takes no hotkey away (#1048): over the Shelf, the Channel Box, the Time Slider,
the Outliner and the bars every key does what it does without it, and so does the Content Browser. Ctrl+Z in the docked
Text Editor takes the typed text back."""

import os
import sys
from importlib import import_module

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sim import MODULE, check, dock_region, ev, load_maya_layout, run, setup, step, view3d, win  # noqa: E402

GUI_TIMEOUT = 900
C = {}
WATCHERS = {'ALLSET_OT_joint_outliner_select', 'ALLSET_OT_pose_empty_click', 'ALLSET_OT_cb_wheel'}
# name: (key, character, modifiers)
KEYS = {"Z": ('Z', "z", {}), "Ctrl+Z": ('Z', None, {"ctrl": True}), "S": ('S', "s", {}), "P": ('P', "p", {}),
        "Ctrl+G": ('G', None, {"ctrl": True}), "Ctrl+D": ('D', None, {"ctrl": True}), "H": ('H', "h", {}),
        "Ctrl+H": ('H', None, {"ctrl": True}), "W": ('W', "w", {}), "3": ('THREE', "3", {}), "F3": ('F3', None, {}),
        "F8": ('F8', None, {}), "Delete": ('DEL', None, {}), ".": ('PERIOD', ".", {}), ",": ('COMMA', ",", {}),
        "Shift+W": ('W', "W", {"shift": True}), "Shift+E": ('E', "E", {"shift": True})}
EVERY = set(KEYS)
STEPS = {".", ","}          # previous / next key: over the parts that belong to the animation keymap
PLACES = {"Shelf": EVERY, "Channel Box": EVERY, "Time Slider": EVERY, "Outliner": EVERY - STEPS,
          "Menu bar": EVERY - STEPS, "Help Line": EVERY - STEPS, "3D View": EVERY}


def mod(name):
    return import_module(MODULE + "." + name)


def middle(area, x=.5):
    r = next(r for r in area.regions if r.type == 'WINDOW')
    return r.x + int(r.width * x), r.y + r.height // 2


def area_of(kind, test=lambda a: True):
    return next(a for a in win().screen.areas if a.type == kind and test(a))


def docked():
    return min((a for a in win().screen.areas if a.type in {'TEXT_EDITOR', 'FILE_BROWSER'}), key=lambda a: a.x)


def point(place):
    if place == "3D View":
        r = view3d()[1]
        return r.x + r.width // 3, r.y + r.height // 3
    if place == "Channel Box":
        r = dock_region()
        return r.x + r.width // 2, r.y + r.height // 2
    if place == "Outliner":
        x, _y = middle(area_of('OUTLINER'), .93)
        r = next(r for r in area_of('OUTLINER').regions if r.type == 'WINDOW')
        return x, r.y + 60
    return {"Shelf": lambda: middle(area_of('IMAGE_EDITOR', lambda a: a.height > 40), .93),
            "Time Slider": lambda: middle(area_of('DOPESHEET_EDITOR'), .93),
            "Menu bar": lambda: (int(win().width * .75), win().height - 8),
            "Help Line": lambda: (win().width // 2, 6),
            "Content Browser": lambda: middle(docked())}[place]()


def go(x, y):
    ev('MOUSEMOVE', 'NOTHING', x=int(x) - 2, y=int(y))
    ev('MOUSEMOVE', 'NOTHING', x=int(x), y=int(y))


def press(name):
    type_, char, mods = KEYS[name]
    ev(type_, 'PRESS', **mods, **({"unicode": char} if char else {}))
    ev(type_, 'RELEASE', **mods)


def wait(n=2):
    for _i in range(n):
        @step
        def s_redraw():
            for a in win().screen.areas:
                a.tag_redraw()


def scene():
    area, region = view3d()
    with bpy.context.temp_override(window=win(), area=area, region=region):
        if bpy.context.mode != 'OBJECT':
            bpy.ops.object.mode_set(mode='OBJECT')
        for data in (bpy.data.objects, bpy.data.actions):
            for item in list(data):
                data.remove(item)
        for name, x in (("box2", .05), ("box1", 0.0)):
            bpy.ops.mesh.primitive_cube_add(size=.02, location=(x, 0, 0))
            bpy.context.object.name = name
        for frame in (1, 10):
            bpy.data.objects["box1"].keyframe_insert("rotation_euler", frame=frame)
        bpy.context.scene.frame_set(5)
        bpy.data.objects["box2"].select_set(True)
        bpy.ops.wm.tool_set_by_id(name="builtin.select_box")
        mod("preferences").get(bpy.context).menu_set = 'modelingMenuSet'
        bpy.ops.ed.undo_push(message="scene")
        bpy.data.objects["box2"].location.z = .5
        bpy.ops.ed.undo_push(message="moved")


def keys_of(ob):
    data = ob.animation_data
    if data is None or data.action is None:
        return 0
    return sum(len(fc.keyframe_points) for layer in data.action.layers for strip in layer.strips
               for bag in strip.channelbags for fc in bag.fcurves)


def state():
    tool = win().workspace.tools.from_space_view3d_mode('OBJECT')
    lead = win().view_layer.objects.active
    return (sorted((o.name, o.hide_viewport, o.hide_get(), round(o.location.z, 3), o.parent and o.parent.name,
                    len(o.modifiers), keys_of(o)) for o in bpy.data.objects), lead and lead.mode, tool and tool.idname,
            bpy.context.scene.frame_current, mod("preferences").get(bpy.context).menu_set)


def places(tag, wanted):
    for place, want in wanted.items():
        ran = set()
        for name in KEYS:
            @step
            def s_ready(place=place):
                scene()
                go(*point(place))

            @step
            def s_press(name=name):
                C["state"] = state()
                press(name)

            @step
            def s_wait():
                pass

            @step
            def s_look(name=name, ran=ran):
                if state() != C["state"]:
                    ran.add(name)
                if {o.bl_idname for o in win().modal_operators if o} - WATCHERS:
                    ev('ESC', 'PRESS')
                    ev('ESC', 'RELEASE')

            @step
            def s_wait_2():
                pass

        @step
        def s_result(place=place, want=want, ran=ran):
            check(f"{tag}, over the {place}: missing {sorted(want - ran)}, more {sorted(ran - want)}", ran == want)


@step
def s_setup():
    setup()
    load_maya_layout()


wait(3)


@step
def s_dock():
    scene()
    area, region = view3d()
    with bpy.context.temp_override(window=win(), area=area, region=region):
        bpy.ops.screen.area_split(direction='VERTICAL', factor=.35)


wait(3)


@step
def s_text():
    area = min((a for a in win().screen.areas if a.type == 'VIEW_3D' and a.width > 200), key=lambda a: a.width)
    area.type = 'TEXT_EDITOR'
    area.spaces.active.text = bpy.data.texts.new("docked")


wait(3)


@step
def s_over_text():
    go(*middle(docked()))


for _char in "abc":
    @step
    def s_type(char=_char):
        ev(char.upper(), 'PRESS', unicode=char)
        ev(char.upper(), 'RELEASE')


@step
def s_undo():
    body = bpy.data.texts["docked"].as_string()
    check(f"typed into the docked Text Editor: {body!r}", body == "abc")
    C["state"] = state()
    press("Ctrl+Z")


wait(2)


@step
def s_undone():
    text = bpy.data.texts.get("docked")
    body = text and text.as_string()
    check(f"Ctrl+Z in the docked Text Editor takes the last letter back: {body!r}", body == "ab")
    check("and leaves the scene", state() == C["state"])


places("Text Editor docked", PLACES)


@step
def s_assets():
    docked().ui_type = 'ASSETS'


wait(4)
# H and Delete (in Blender 5.3 Ctrl+H too) are the Content Browser's own; tool keys and Set Key stay out of it
BROWSER = EVERY - STEPS - {"S", "H", "W", "Delete"} - ({"Ctrl+H"} if bpy.app.version >= (5, 3, 0) else set())
places("Content Browser docked", {"Content Browser": BROWSER, "Shelf": EVERY})

run(interval=0.07)
