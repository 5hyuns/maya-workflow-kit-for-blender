"""In a real UI: a cube in the scene, nothing selected -> Modify > Reset Transformations from a key of the command, a key of
the menu item, a click on the menu item, a marking menu gesture and a shelf button, and in an empty scene View > Center
View of Selection of the panel menus -> each leaves one warning in Blender's reports (the Help Line's banner and the
Script Editor's history), and none once a cube is selected. The reports are read in an Info editor."""

import os
import sys
from importlib import import_module

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sim import MODULE, check, ev, load_maya_layout, run, setup, step, view3d, win  # noqa: E402

PATH = "Modify/Reset Transformations"
TEXT = "Nothing selected"
FREEZE_ERROR = "This command requires at least 1 argument(s) to be specified or selected;  found 0."
C = {"kmi": None, "timers": 0}
KEY = 'F20'           # no modifier: Ctrl on a shelf button or Shift / Ctrl on a menu item means its option box


def mod(name):
    return import_module(MODULE + name)


def info_area():
    return next(a for a in win().screen.areas if a.type == 'INFO')


def info(op, **kw):
    area = info_area()
    region = next(r for r in area.regions if r.type == 'WINDOW')
    with bpy.context.temp_override(window=win(), area=area, region=region):
        try:
            return op(**kw)
        except RuntimeError:
            return {'CANCELLED'}


def take():
    """The texts of Blender's reports, which are then deleted; the lines Blender adds for a finished operator
    ("bpy.ops...") are left out."""
    wm = bpy.context.window_manager
    keep = wm.clipboard
    wm.clipboard = ""
    info(bpy.ops.info.select_all, action='SELECT')
    info(bpy.ops.info.report_copy)
    lines = [line for line in wm.clipboard.splitlines() if line and not line.startswith("bpy.")]
    wm.clipboard = keep
    info(bpy.ops.info.report_delete)
    return lines


@step
def s_setup():
    setup()
    load_maya_layout()


@step
def s_split():
    bpy.ops.allset.keymap_activate()
    area, region = view3d()
    with bpy.context.temp_override(window=win(), area=area, region=region):
        bpy.ops.screen.area_split(direction='HORIZONTAL', factor=0.25)


@step
def s_info():
    area = min((a for a in win().screen.areas if a.type == 'VIEW_3D' and a.width > 400), key=lambda a: a.height)
    area.type = 'INFO'
    C["km"] = bpy.context.window_manager.keyconfigs.addon.keymaps.new(name='3D View', space_type='VIEW_3D')
    store = mod(".ui.shelf_store")
    C["shelf"] = store.shelf_data.DEFAULT
    store.add_menu_item(bpy.context, PATH, C["shelf"])
    C["index"] = store.factory_count(C["shelf"]) + len(store.editable_buttons(C["shelf"])) - 1


def scene(selected):
    area, region = view3d()
    with bpy.context.temp_override(window=win(), area=area, region=region):
        for ob in list(bpy.data.objects):
            bpy.data.objects.remove(ob)
        if selected is not None:
            bpy.ops.allset.create(kind='CUBE')
            bpy.context.active_object.select_set(selected)
    take()


def bind(idname, **props):
    if C["kmi"] is not None:
        C["km"].keymap_items.remove(C["kmi"])
    C["kmi"] = C["km"].keymap_items.new(idname, KEY, 'PRESS', head=True)
    for name, value in props.items():
        setattr(C["kmi"].properties, name, value)


def centre():
    _area, region = view3d()
    return region.x + region.width // 2, region.y + region.height // 2


def case(name, selected, idname, props, text=TEXT):
    @step
    def s_scene():
        scene(selected)
        bind(idname, **(props() if callable(props) else props))
        x, y = centre()
        ev('MOUSEMOVE', 'NOTHING', x=x, y=y)

    @step
    def s_key():
        ev(KEY, 'PRESS')
        ev(KEY, 'RELEASE')

    wait_and_check(name, selected, text)


def wait_and_check(name, selected, text=TEXT):
    step(lambda: None)
    step(lambda: None)

    @step
    def s_check():
        got = take()
        check(f"{name}, {'a cube' if selected else 'nothing' if selected is not None else 'no object, nothing'} selected: the reports {got}",
              got == ([] if selected or text is None else [text]))


for sel in (False, True):
    case("a key of the command", sel, "allset.reset_transform", {})
    case("a key of the menu item", sel, "allset.menu_item", {"item": PATH, "hotkey": True})
    case("the menu item", sel, "allset.menu_item", {"item": PATH, "clicked": True})
    case("the shelf button", sel, "allset.shelf_button", lambda: {"shelf": C["shelf"], "index": C["index"]})
for idname, props in (("allset.freeze_transform", {}),
                      ("allset.menu_item", {"item": "Modify/Freeze Transformations", "hotkey": True}),
                      ("allset.menu_item", {"item": "Modify/Freeze Transformations", "clicked": True})):
    case(f"Freeze Transformations, {idname} {props}", False, idname, props, FREEZE_ERROR)
case("a key of Center Pivot says nothing,", False, "allset.center_pivot", {}, None)
case("the menu item Center Pivot says nothing,", False, "allset.menu_item", {"item": "Modify/Center Pivot"}, None)
case("the option box of Render Current Frame", False, "allset.menu_option_box", {"item": "Render/Render Current Frame"},
     'Renderer "EEVEE" does not provide render options.')


@step
def s_saved_values():
    """Parent's option box kept its values: the key of Parent runs it with them."""
    windows = mod(".operators.option_windows")
    windows.store("parent", windows._BY_KEY["parent"].defaults())


case("a key of Parent with saved option values", False, "allset.parent", {}, "Select the children, then the parent last")
step(lambda: mod(".operators.option_windows").store("parent", None))
for sel in (None, True):          # the row warns only when there is no object at all
    case("the panel menu row Center View of Selection", sel, "allset.panel_run", {"op": "allset.center_view_selection"},
         "Nothing to center on")


def over_the_outliner(name, key, mods, text):
    """A global hotkey with the mouse over the Outliner: the command's own item, not one bound here."""
    @step
    def s_scene():
        scene(False)
        area = next(a for a in win().screen.areas if a.type == 'OUTLINER')
        C["out"] = area.x + area.width // 2, area.y + area.height // 4
        ev('MOUSEMOVE', 'NOTHING', x=C["out"][0], y=C["out"][1])

    @step
    def s_key():
        ev(key, 'PRESS', **mods)
        ev(key, 'RELEASE', **mods)

    wait_and_check(name, False, text)


over_the_outliner("Ctrl+D over the Outliner", 'D', {"ctrl": True}, TEXT)
over_the_outliner("P over the Outliner", 'P', {}, "Select the children, then the parent last")


def session():
    return mod(".marking.draw").ACTIVE.get("session")


@step
def s_marking_open():
    scene(False)
    x, y = C["c"] = centre()
    ev('MOUSEMOVE', 'NOTHING', x=x, y=y)
    area, region = view3d()
    sys.modules["sim"]._down.add('RIGHTMOUSE')       # held: the menu below is opened as its key opens it
    with bpy.context.temp_override(window=win(), area=area, region=region):
        mod(".marking.modal").open_menu("SELECT_ALL", 'RIGHTMOUSE', (x - region.x, y - region.y))


@step
def s_marking_drag():
    s = session()
    item = s.layout.radial.get("SE") if s is not None else None
    check(f"the marking menu's south east is Freeze Transforms ({getattr(item, 'label', None)})",
          item is not None and item.label == "Freeze Transforms")
    if item is None:
        return
    box = item.rect
    x = C["c"][0] + int(s.center[0] - s.press[0] + (box[0] + box[2]) / 2)
    y = C["c"][1] + int(s.center[1] - s.press[1] + (box[1] + box[3]) / 2)
    ev('MOUSEMOVE', 'NOTHING', x=x, y=y)


@step
def s_marking_release():
    ev('RIGHTMOUSE', 'RELEASE')


wait_and_check("the marking menu's Freeze Transforms", False, FREEZE_ERROR)


@step
def s_error_shelf():
    """Mesh > Remesh with nothing selected is an Error: the shelf button, which runs a moment after its click, shows it."""
    store = mod(".ui.shelf_store")
    store.add_menu_item(bpy.context, "Mesh/Remesh", C["shelf"])
    scene(False)
    bind("allset.shelf_button", shelf=C["shelf"], index=C["index"] + 1)
    x, y = centre()
    ev('MOUSEMOVE', 'NOTHING', x=x, y=y)
    ev(KEY, 'PRESS')
    ev(KEY, 'RELEASE')


wait_and_check("the shelf button of Remesh", False, FREEZE_ERROR)


def option_box(key, text):
    """The command's option box in its own window, then Apply with nothing selected."""
    @step
    def s_option_box():
        mod(".preferences").get().option_boxes_floating = True
        scene(False)
        area, region = view3d()
        with bpy.context.temp_override(window=win(), area=area, region=region):
            getattr(bpy.ops.allset, "opt_" + key)('INVOKE_DEFAULT')

    for _i in range(6):
        step(lambda: None)

    @step
    def s_option_box_apply():
        take()
        window = mod(".ui.option_editor").find(bpy.context, key)
        check(f"the option box {key} is open", window is not None)
        if window is None:
            return
        area = window.screen.areas[0]
        region = next(r for r in area.regions if r.type == 'WINDOW')
        with bpy.context.temp_override(window=window, area=area, region=region):
            try:
                bpy.ops.allset.option_editor_action(action='APPLY')
                C["raised"] = ""
            except RuntimeError as ex:        # an Error, as this call is a Python one: a click shows it
                C["raised"] = str(ex).strip()

    if text.startswith("Error: "):
        step(lambda: check(f"Apply of {key} is an Error: {C['raised']}", C["raised"] == text))
    else:
        wait_and_check(f"Apply of the option box {key}", False, text)


option_box("reset", TEXT)
option_box("freeze", "Error: " + FREEZE_ERROR)
option_box("bind_skin_maya", "Error: Select objects to bind.")


class GUI_OT_count_timers(bpy.types.Operator):
    """Counts the window's TIMER events."""
    bl_idname = "gui.count_timers"
    bl_label = "Count Timers"

    def invoke(self, context, event):
        context.window_manager.modal_handler_add(self)
        return {'RUNNING_MODAL'}

    def modal(self, context, event):
        if event.type == 'TIMER':
            C["timers"] += 1
        return {'PASS_THROUGH'}


@step
def s_mode_off():
    """Maya mode goes off in the moment a warning waits to be shown."""
    mod(".operators.command_warnings").show([TEXT])
    mod(".switch").set_mode(False, layout=False)


for _i in range(4):
    step(lambda: None)


@step
def s_count():
    bpy.utils.register_class(GUI_OT_count_timers)
    with bpy.context.temp_override(window=win()):
        bpy.ops.gui.count_timers('INVOKE_DEFAULT')


for _i in range(10):
    step(lambda: None)
step(lambda: check(f"no timer of the warning stays: {C['timers']} timer events", C["timers"] == 0))

run()
