"""Display > Heads Up Display (#1050): the check boxes of the Display menu are Maya's (Grid, the Heads Up Display
items, five items of Polygons, no other); every item turns its own display on and off, the same from the menu row, a key
bound to the item, and the marking menus, shelf and hotbox; no two items share a switch; Object Details and Select
Details, whose lines the kit does not draw, are grey and change nothing; the option box of Poly Count changes nothing.
The option window itself: tests/gui/gui_issue1050_poly_count_options.py."""

import types
from importlib import import_module

import bpy

import kit

menu_item_draw = import_module(kit.MODULE + ".ui.menu_item_draw")
menu_map = import_module(kit.MODULE + ".ui.menu_map")
menu_sets = import_module(kit.MODULE + ".ui.menu_sets")
modal = import_module(kit.MODULE + ".marking.modal")
notices = import_module(kit.MODULE + ".ui.notices")
preferences = import_module(kit.MODULE + ".preferences")

HUD = "Display/Heads Up Display/"
STATS = "Statistics overlay"
SWITCHES = {
    "Camera Names": "maya_camera_names", "Current Frame": "maya_hud_current_frame",
    "Focal Length": "maya_hud_focal_length", "Scene Timecode": "maya_hud_scene_timecode",
    "View Axis": "maya_view_axis", "ViewCube": "maya_viewcube", "In-view Messages": "in_view_messages",
    "In-View Editors": "inview_editors", "Poly Count": STATS,
}
NO_SWITCH = {"Frame Rate"}          # opens Blender's Preferences, where its frame rate display is
GREY = {"Animation Details", "Cache", "Caps Lock", "Current Asset", "Evaluation", "HIK Details",
        "Material Loading Details", "Object Details", "Origin Axis", "Particle Count", "Select Details", "Symmetry",
        "Viewport Renderer", "XGen Info"}
PLAIN = {"XGen Info"}               # drawn without a check box
POLYGONS = "Display/Polygons/"
POLYGON_CHECKS = {"Culling Options/Keep Wire", "Culling Options/Keep Hard Edges", "Culling Options/Keep Vertices",
                  "Metadata/Visualize Metadata", "Limit to Selected"}
ENTRIES = {
    "menu row": lambda path: bpy.ops.allset.menu_item('EXEC_DEFAULT', item=path, clicked=True),
    "key": lambda path: bpy.ops.allset.menu_item('EXEC_DEFAULT', item=path, hotkey=True),
    "marking menu, shelf, hotbox": lambda path: modal.run_action(bpy.context, ("item", path)),
}


def _views():
    return [a for w in bpy.context.window_manager.windows for a in w.screen.areas if a.type == 'VIEW_3D']


def _state():
    prefs = preferences.get(bpy.context)
    out = {name: getattr(prefs, name) for name in SWITCHES.values() if name != STATS}
    out[STATS] = any(a.spaces.active.overlay.show_stats for a in _views())
    return out


def _changed(run):
    before = _state()
    run()
    after = _state()
    return [name for name in before if before[name] != after[name]]


def test_the_table_names_every_item():
    items = {p[len(HUD):] for p, _it in menu_sets.iter_items() if p.startswith(HUD)}
    assert items == set(SWITCHES) | NO_SWITCH | GREY, items ^ (set(SWITCHES) | NO_SWITCH | GREY)
    assert len(set(SWITCHES.values())) == len(SWITCHES) == 9
    mapped = {p[len(HUD):] for p in menu_map.MAP if p.startswith(HUD)}
    assert mapped == set(SWITCHES) | NO_SWITCH, mapped


def test_each_item_turns_its_own_switch_from_every_entry():
    assert _views(), "a 3D View is open"
    wrong = []
    for label, switch in SWITCHES.items():
        for entry, run in ENTRIES.items():
            for turn in ("first", "back"):
                got = _changed(lambda: run(HUD + label))
                if got != [switch]:
                    wrong.append((label, entry, turn, got))
    assert not wrong, wrong


class _Layout:
    """Keeps the icon each item is drawn with."""

    def __init__(self):
        self.icons, self.ops = {}, {}

    def operator(self, _idname, text="", icon='NONE', icon_value=0, **_kw):
        self.icons[text] = icon
        self.ops[text] = types.SimpleNamespace()
        return self.ops[text]

    def prop(self, _owner, _attr, text="", **_kw):
        self.icons[text] = 'CHECK'

    operator_menu_hold = operator


def _icons():
    layout = _Layout()
    for label in sorted(set(SWITCHES) | NO_SWITCH | GREY):
        draw = menu_item_draw._draw_boxed if HUD + label in menu_sets.OPTION_BOXES else menu_item_draw.draw_item
        draw(layout, HUD + label, label)
    return layout.icons


def test_items_show_a_check_box_that_follows_the_display():
    names = {True: 'CHECKBOX_HLT', False: 'CHECKBOX_DEHLT'}
    for _turn in ("first", "back"):
        state, icons = _state(), _icons()
        assert {label: icons[label] for label in SWITCHES} == {
            label: names[state[switch]] for label, switch in SWITCHES.items()}, (state, icons)
        assert {icons[label] for label in GREY - PLAIN} == {'CHECKBOX_DEHLT'}, icons     # never shown: off
        assert {icons[label] for label in PLAIN} == {'NONE'}, icons
        for label in SWITCHES:
            ENTRIES["menu row"](HUD + label)


def test_poly_count_shows_and_changes_the_same_view():
    """With several 3D Views the check box is the one of the view a click changes: the view the menu is opened over,
    the largest from any other editor."""
    window = bpy.context.window_manager.windows[0]
    screen = window.screen
    big = max((a for a in screen.areas if a.type == 'VIEW_3D'), key=lambda a: a.width * a.height)
    with bpy.context.temp_override(window=window, screen=screen, area=big):
        assert bpy.ops.screen.area_split(direction='VERTICAL', factor=0.3) == {'FINISHED'}
    views = [a for a in screen.areas if a.type == 'VIEW_3D']
    other = next(a for a in screen.areas if a.type != 'VIEW_3D')
    assert len(views) == 2, views

    def stats():
        return [a.spaces.active.overlay.show_stats for a in views]
    path = HUD + "Poly Count"
    for area in (*views, other):
        for on in ([True, False], [False, True]):
            for entry, run in ENTRIES.items():
                for view, value in zip(views, on):
                    view.spaces.active.overlay.show_stats = value
                with bpy.context.temp_override(window=window, screen=screen, area=area):
                    shown = menu_item_draw.switch_on(path)
                    run(path)
                changed = [k for k in range(2) if stats()[k] != on[k]]
                assert len(changed) == 1, (area.type, entry, on, stats())
                assert area is other or views[changed[0]] == area, (area.type, entry, changed)
                assert shown is on[changed[0]], (area.type, entry, on, shown, changed)
    for view in views:
        view.spaces.active.overlay.show_stats = False


def test_other_menus_draw_no_check_box_on_a_command():
    """A tool or an editor that is opened by a toggle command is no check item."""
    for path in ("Modify/Transformation Tools/Proportional Modification Tool", "Trax Editor/File/Visor...",
                 "Trax Editor/Modify/Attribute Editor...", "Display/Animation/Joint Labels",
                 "Display/Polygons/Face Normals"):
        assert path in menu_map.MAP and menu_item_draw.switch_on(path) is None, path


def _drawn(prefix):
    """{item below ``prefix``: the icon it is drawn with}; a check box Blender draws itself is 'CHECK'."""
    out = {}
    for path, it in menu_sets.iter_items():
        if path.startswith(prefix) and not menu_map.is_submenu(path, menu_sets.sub_items(path, it)):
            layout = _Layout()
            draw = menu_item_draw._draw_boxed if path in menu_sets.OPTION_BOXES else menu_item_draw.draw_item
            draw(layout, path, "item")
            out[path[len(prefix):]] = layout.icons.get("item")
    return out


def test_five_items_of_polygons_have_a_check_box():
    drawn = _drawn(POLYGONS)
    assert {"Backface Culling", "Crease Edges", "Texture Border Edges", "Face Centers", "Vertices", "Face Normals",
            "Soft/Hard Edges", "Component IDs/Vertices"} <= set(drawn), sorted(drawn)
    assert {label for label, icon in drawn.items() if icon not in ('NONE', None)} == POLYGON_CHECKS, drawn
    assert drawn["Limit to Selected"] == 'CHECK'
    assert {drawn[label] for label in POLYGON_CHECKS - {"Limit to Selected"}} == {'CHECKBOX_DEHLT'}, drawn


def test_plain_items_of_polygons_still_turn_on_and_off():
    space = max(_views(), key=lambda a: a.width * a.height).spaces.active
    wm = bpy.context.window_manager
    for label, owner, attr in (("Backface Culling", space.shading, "show_backface_culling"),
                               ("Crease Edges", space.overlay, "show_edge_crease"),
                               ("Face Centers", space.overlay, "show_face_center"),
                               ("Texture Border Edges", wm, "allset_texture_border_edges")):
        start = getattr(owner, attr)
        for want in (not start, start):
            layout = _Layout()
            menu_item_draw.draw_item(layout, POLYGONS + label, label)
            op = layout.ops[label]
            assert bpy.ops.allset.menu_set_value(target=op.target, value=op.value) == {'FINISHED'}
            assert getattr(owner, attr) is want, (label, want)


def test_grid_shows_a_check_box_that_follows_the_grid():
    path = "Display/Grid"
    area = max(_views(), key=lambda a: a.width * a.height)

    def shown():
        layout = _Layout()
        menu_item_draw._draw_boxed(layout, path, "Grid")
        return layout.icons["Grid"]
    with bpy.context.temp_override(area=area, region=next(r for r in area.regions if r.type == 'WINDOW')):
        assert shown() == 'CHECKBOX_HLT'
        for entry, run in ENTRIES.items():
            for want in ('CHECKBOX_DEHLT', 'CHECKBOX_HLT'):
                run(path)
                assert shown() == want, (entry, want)
        assert menu_sets.option_kind(path) == "window"        # Grid Options, as before


def test_frame_rate_shows_blenders_setting():
    view = bpy.context.preferences.view
    kept = view.show_playback_fps
    try:
        for on in (True, False):
            view.show_playback_fps = on
            assert menu_item_draw.switch_on(HUD + "Frame Rate") is on
    finally:
        view.show_playback_fps = kept


def test_grey_items_change_nothing_and_say_why():
    for label in sorted(GREY):
        for entry in ("menu row", "key"):
            assert _changed(lambda: ENTRIES[entry](HUD + label)) == [], (label, entry)
    for label in ("Object Details", "Select Details"):
        tip = notices.tooltip(HUD + label, mapped=False)
        assert "(greyed)" in tip and "does not draw these lines yet" in tip, tip


def test_the_option_box_of_poly_count_does_not_run_it():
    path = HUD + "Poly Count"
    assert path in menu_sets.OPTION_BOXES
    assert menu_sets.option_kind(path) == "generic"
    tip = menu_sets.ALLSET_OT_menu_option_box.description(bpy.context, types.SimpleNamespace(item=path))
    assert tip == "Poly Count Options", tip
    assert _changed(lambda: bpy.ops.allset.option_generic('EXEC_DEFAULT', item=path)) == []
