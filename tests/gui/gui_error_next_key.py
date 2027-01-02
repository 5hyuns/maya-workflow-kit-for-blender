"""In a real UI: Bind Skin and Freeze Transformations with nothing selected, from a key of the command, a key of the menu
item, a click on the menu item, a marking menu gesture, a shelf button, a panel menu row, G and the option window
-> the Error is in Blender's reports with the command's text, once, and the next key and the next mouse button work
without a move of the mouse or an ESC. In English and with reports in Japanese. A script that runs the command still gets the
Error raised. Several reports of one command keep their order and their kinds: Blend Shape on two meshes that don't
match reports two Errors, and an operator an Error, a Warning and another Error. The reports are read in an Info editor."""

import os
import sys
from importlib import import_module

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sim import MODULE, check, ev, load_maya_layout, run, setup, step, view3d, win  # noqa: E402

COMMANDS = {
    "Skin/Bind Skin": ("bind_skin", "bind_skin_maya", "Select objects to bind."),
    "Modify/Freeze Transformations": (
        "freeze_transform", "freeze",
        "This command requires at least 1 argument(s) to be specified or selected;  found 0."),
}
LANGUAGES = {"en_US": "Error: ", "ja_JP": "エラー: "}
KEY, NEXT, BUTTON = 'F20', 'F19', 'BUTTON5MOUSE'
C = {"kmi": None, "count": 0, "shelf": {}, "kinds": []}


def mod(name):
    return import_module(MODULE + name)


def info(op, **kw):
    area = next(a for a in win().screen.areas if a.type == 'INFO')
    region = next(r for r in area.regions if r.type == 'WINDOW')
    with bpy.context.temp_override(window=win(), area=area, region=region):
        try:
            return op(**kw)
        except RuntimeError:
            return {'CANCELLED'}


def take():
    """The texts of Blender's reports, which are then deleted, without the lines of finished operators."""
    wm = bpy.context.window_manager
    wm.clipboard = ""
    info(bpy.ops.info.select_all, action='SELECT')
    info(bpy.ops.info.report_copy)
    lines = [line for line in wm.clipboard.splitlines() if line and not line.startswith("bpy.")]
    info(bpy.ops.info.report_delete)
    return lines


def note_kinds():
    """Note the kind of each report the kit's small operator makes, on its way to Blender."""
    cls = mod(".operators.command_warnings").ALLSET_OT_command_warnings
    own = bpy.types.Operator.__getattribute__

    def noted(op, name):
        value = own(op, name)
        if name != "report":
            return value
        return lambda kind, text: (C["kinds"].append((*kind, text)), value(kind, text))
    cls.__getattribute__ = noted


class GUI_OT_next(bpy.types.Operator):
    """Counts the keys and mouse buttons that arrive"""
    bl_idname = "gui.next"
    bl_label = "Next"
    bl_options = {'INTERNAL'}

    def execute(self, context):
        C["count"] += 1
        return {'FINISHED'}


def centre():
    _area, region = view3d()
    return region.x + region.width // 2, region.y + region.height // 2


def view():
    area, region = view3d()
    return bpy.context.temp_override(window=win(), area=area, region=region)


def scene():
    with view():
        for ob in list(bpy.data.objects):
            bpy.data.objects.remove(ob)
        bpy.ops.allset.create(kind='CUBE')
        bpy.context.active_object.select_set(False)
    take()
    C["count"] = 0


@step
def s_setup():
    setup()
    load_maya_layout()
    bpy.utils.register_class(GUI_OT_next)


@step
def s_split():
    bpy.ops.allset.keymap_activate()
    with view():
        bpy.ops.screen.area_split(direction='HORIZONTAL', factor=0.25)


@step
def s_info():
    area = min((a for a in win().screen.areas if a.type == 'VIEW_3D' and a.width > 400), key=lambda a: a.height)
    area.type = 'INFO'
    keymaps = bpy.context.window_manager.keyconfigs.addon.keymaps
    C["km"] = keymaps.new(name='3D View', space_type='VIEW_3D')
    for km in (C["km"], keymaps.new(name='Property Editor', space_type='PROPERTIES')):       # an option window
        km.keymap_items.new("gui.next", NEXT, 'PRESS', head=True)
        km.keymap_items.new("gui.next", BUTTON, 'PRESS', head=True)
    mod(".preferences").get().option_boxes_floating = True
    store = mod(".ui.shelf_store")
    shelf = C["name"] = store.shelf_data.DEFAULT
    for path in COMMANDS:
        store.add_menu_item(bpy.context, path, shelf)
        C["shelf"][path] = store.factory_count(shelf) + len(store.editable_buttons(shelf)) - 1


def language(name):
    prefs = bpy.context.preferences.view
    prefs.language, prefs.use_translate_reports = name, True


def by_key(idname, **props):
    def start():
        if C["kmi"] is not None:
            C["km"].keymap_items.remove(C["kmi"])
        C["kmi"] = C["km"].keymap_items.new(idname, KEY, 'PRESS', head=True)
        for name, value in props.items():
            setattr(C["kmi"].properties, name, value() if callable(value) else value)

    def press():
        ev(KEY, 'PRESS')
        ev(KEY, 'RELEASE')
    return start, press


def by_g(path):
    start, press = by_key("allset.repeat_last")

    def press_g():
        repeat = mod(".operators.repeat_maya")
        repeat.HISTORY[:] = [{"label": path, "action": ("item", path), "path": path, "mark": repeat._mark(bpy.context)}]
        press()
    return start, press_g


def by_marking(path):
    """The row of a marking menu, released on it."""
    def release():
        s = mod(".marking.draw").ACTIVE["session"]
        item = s.layout.radial["SE"]
        item.action = ("item", path)
        x, y = centre()
        box = item.rect
        ev('MOUSEMOVE', 'NOTHING', x=x + int(s.center[0] - s.press[0] + (box[0] + box[2]) / 2),
           y=y + int(s.center[1] - s.press[1] + (box[1] + box[3]) / 2))
        ev('RIGHTMOUSE', 'RELEASE')

    def open_menu():
        x, y = centre()
        _area, region = view3d()
        sys.modules["sim"]._down.add('RIGHTMOUSE')       # held: the menu below is opened as its key opens it
        with view():
            mod(".marking.modal").open_menu("SELECT_ALL", 'RIGHTMOUSE', (x - region.x, y - region.y))
    return open_menu, release


def by_option_window(key):
    """Enter in the command's option window, which runs the command."""
    def start():
        with view():
            getattr(bpy.ops.allset, "opt_" + key)('INVOKE_DEFAULT')

    def press():
        window = mod(".ui.option_editor").find(bpy.context, key)
        check(f"{key}: the option window is open", window is not None)
        area = window.screen.areas[0]
        region = next(r for r in area.regions if r.type == 'WINDOW')
        x, y = region.x + region.width // 2, region.y + 8
        C["at"] = x, y
        window.event_simulate(type='MOUSEMOVE', value='NOTHING', x=x, y=y)
        window.event_simulate(type='RET', value='PRESS', x=x, y=y)
        window.event_simulate(type='RET', value='RELEASE', x=x, y=y)
    return start, press


def wait(n):
    for _i in range(n):
        step(lambda: None)


def case(name, start, press, text, window=None):
    @step
    def s_start():
        scene()
        x, y = centre()
        ev('MOUSEMOVE', 'NOTHING', x=x, y=y)
        start()

    wait(6 if window else 1)
    step(press)
    wait(2)

    @step
    def s_next():
        found = mod(".ui.option_editor").find(bpy.context, window) if window else None
        for key in (NEXT, BUTTON):
            if found is None:
                ev(key, 'PRESS')
                ev(key, 'RELEASE')
            else:                         # the option window is still open: the hands are there
                for value in ('PRESS', 'RELEASE'):
                    found.event_simulate(type=key, value=value, x=C["at"][0], y=C["at"][1])

    wait(1)

    @step
    def s_check():
        got = take()
        check(f"{name}: the reports {got}", got == [text])
        check(f"{name}: the next key and button work ({C['count']} of 2)", C["count"] == 2)
        found = mod(".ui.option_editor").find(bpy.context, window) if window else None
        if found is not None:
            with bpy.context.temp_override(window=found):
                bpy.ops.wm.window_close()
        x, y = centre()                 # a box that did open is gone before the next entry
        for value in ('PRESS', 'RELEASE'):
            ev('ESC', value, x=x, y=y)

    wait(1)


for lang, head in LANGUAGES.items():
    step(lambda lang=lang: language(lang))
    wait(2)
    for path, (op, box, text) in COMMANDS.items():
        name = f"{lang} {path}"
        case(f"{name}, key", *by_key("allset." + op), text)
        case(f"{name}, key of the menu item", *by_key("allset.menu_item", item=path, hotkey=True), text)
        case(f"{name}, menu", *by_key("allset.menu_item", item=path, clicked=True), text)
        case(f"{name}, shelf", *by_key("allset.shelf_button", shelf=lambda: C["name"],
                                       index=lambda path=path: C["shelf"][path]), text)
        case(f"{name}, panel menu", *by_key("allset.panel_run", op="allset." + op), text)
        case(f"{name}, G", *by_g(path), text)
        case(f"{name}, marking menu", *by_marking(path), text)
        case(f"{name}, option window", *by_option_window(box), text, box)

        @step
        def s_script(name=name, op=op, text=text, head=head):
            scene()
            with view():
                try:
                    getattr(bpy.ops.allset, op)()
                    got = None
                except RuntimeError as ex:
                    got = str(ex).strip()
            check(f"{name}, a script: raised {got!r}", got == head + text)


def order_case(name, start, press, texts, prepare, by_kind=None):
    @step
    def s_start():
        scene()
        prepare()
        take()
        C["count"], C["kinds"] = 0, []
        x, y = centre()
        ev('MOUSEMOVE', 'NOTHING', x=x, y=y)
        start()

    wait(1)
    step(press)
    wait(2)
    step(lambda: (ev(NEXT, 'PRESS'), ev(NEXT, 'RELEASE')))
    wait(1)

    @step
    def s_check():
        if by_kind is not None:
            check(f"{name}: their kinds {C['kinds']}", C["kinds"] == by_kind)
        got = take()
        check(f"{name}: the reports in order {got}", got == texts)
        check(f"{name}: the next key works", C["count"] == 1)


def meshes():
    """A sphere, then a cube: different vertex counts."""
    with view():
        for kind, name in (('SPHERE', "ball"), ('CUBE', "box")):
            bpy.ops.allset.create(kind=kind)
            bpy.context.active_object.name = name
        for ob in bpy.data.objects:
            ob.select_set(ob.name in ("ball", "box"))
        bpy.context.view_layer.objects.active = bpy.data.objects["box"]


step(lambda: language("en_US"))
wait(2)
BLEND = ["Target pSphereShape1 does not match with base pCubeShape2.", "No deformable objects selected."]
order_case("Blend Shape, key", *by_key("allset.blend_shape"), BLEND, meshes)
order_case("Blend Shape, menu", *by_key("allset.menu_item", item="Deform/Blend Shape", clicked=True), BLEND, meshes)


@step
def s_three():
    """An operator of the kit's kind: none of the kit's commands reports a Warning after an Error."""
    class GUI_OT_three(bpy.types.Operator):
        bl_idname = "gui.three"
        bl_label = "Three"

        def execute(self, context):
            self.report({'ERROR'}, "first")
            self.report({'WARNING'}, "second")
            self.report({'ERROR'}, "third")
            return {'CANCELLED'}
    GUI_OT_three.__getattribute__ = mod(".operators.command_warnings")._with_report
    bpy.utils.register_class(GUI_OT_three)
    note_kinds()


order_case("Error, Warning, Error", *by_key("gui.three"), ["first", "second", "third"], lambda: None,
           [('ERROR', "first"), ('WARNING', "second"), ('ERROR', "third")])


@step
def s_long():
    scene()
    C["long"] = "a" * 1500 + " end"
    mod(".operators.command_warnings").show([C["long"]], 'ERROR')


wait(1)


@step
def s_long_check():
    got = take()
    check(f"an Error of 1504 characters is whole ({[len(t) for t in got]})", got == [C["long"]])


run()
