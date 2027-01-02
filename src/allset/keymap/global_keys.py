# SPDX-License-Identifier: GPL-3.0-or-later
"""Maya's global hotkeys outside the 3D View: one table and one rule (#1048).

A Maya global hotkey works wherever the mouse is; the hotkeys of the editor under the mouse come first. Blender asks
the keymaps of the region under the mouse, so a kit key of the 3D View's keymaps has nothing to answer it anywhere
else. ``TWINS`` holds the items that are the same Maya hotkey in another keymap: ``add`` puts them in the keymap data
(the patches call it at the place that decides which item of a keymap comes first), and the Hotkey Editor moves the
ones marked ``follows`` with the hotkey's own item when the user gives it another key (``linked``).

``EVERYWHERE`` lists the hotkeys that also run over the parts of the window without a hotkey of their own (the Tool Box,
the Outliner, the Channel Box / Attribute Editor, the Time Slider, the Shelf, the menu and status bars) and over an
editor that leaves the key free. Their items (``places``: ``allset.global_key``, ``operators/global_key.py``) are made
from the key the hotkey has now, the user's included (``sync``), so they are no keys of their own: the Hotkey Editor
lists and changes the hotkey's own item only.

A new place of a global hotkey goes into this table, not into a patch.
"""

from collections import namedtuple

from .maya_patches_base import UV_KM, _add
from .patch import make_event

# keymap, operator, properties, first (in front of the keymap's own items), shadows (see ``maya_patches_base.ADDED``),
# follows (the item takes the key the user gives the hotkey)
Twin = namedtuple("Twin", "keymap op props first shadows follows")
# the Maya command, its own item (keymap, operator, properties), its events, its twins
Row = namedtuple("Row", "command home events twins")

IMAGE = "Image"           # the UV Editor's own keymap works in Edit Mode only: over it in Object Mode the key gets here
# Editors / modes whose own Ctrl+G, P or Shift+P run before the Screen copies of Group / Parent / Unparent (they keep
# them).
GROUP_SHADOWS = ("Object Mode", "Outliner", "Pose", "Armature", "Node Editor", "Dopesheet", "NLA Editor",
                 "Text Generic", "Sequencer", "Animation Channels", "Grease Pencil Edit Mode", "Clip",
                 "Mask Editing", "Mesh")


def _component(command, event, home, mode):
    """A component key over the UV Editor picks the UV Editor's component. Its own keymap runs first there, before
    Blender's select-mode keys (a key the user gives it, 1 / 2 / 3); Screen's F12 render runs where the items pass."""
    props = {"mode": mode, "editor_only": True}
    shadows = ("Screen", UV_KM, IMAGE)
    return Row(command, home, (event,), (Twin(UV_KM, "allset.uv_component", props, True, shadows, True),
                                         Twin(IMAGE, "allset.uv_component", props, False, shadows, True)))


def _uv_hold(command, key, name, uv_name, shadows=()):
    """X / V / J over the UV Editor snap UVs while held (grid / UV points / step), like Maya (#611)."""
    return Row(command, ("3D View", "allset.hold", {"name": name}), (make_event(key),),
               (Twin(UV_KM, "allset.hold", {"name": uv_name}, False, shadows, True),))


def _everywhere(command, op, event):
    """Ctrl+G, P and Shift+P with the mouse where no editor binds the key itself (#681)."""
    return Row(command, ("Object Mode", op, {}), (event,), (Twin("Screen", op, {}, False, GROUP_SHADOWS, False),))


def _manip_size(command, factor, *events):
    """The UV manipulator has the size of the 3D one: the same keys over the UV Editor (#675). The numpad keys keep
    Blender's zoom there: the Image keymap also serves the Image Editor that shows renders."""
    return Row(command, ("3D View", "allset.manip_size", {"factor": factor}), events,
               (Twin(IMAGE, "allset.manip_size", {"factor": factor}, False, (), False),))


_MASK = "Object Non-modal"
TWINS = (
    # #730: F8 over the UV Editor, in front of the editor's own keys like a Maya hotkey: a key the user gives it wins
    Row("SelectToggleMode", (_MASK, "allset.toggle_sel_mode", {}), (make_event("F8"),),
        tuple(Twin(km, "allset.toggle_sel_mode", {"editor_only": True}, True, (UV_KM, IMAGE), True)
              for km in (UV_KM, IMAGE))),
    # #698 #699 #700: with the mouse over the UV Editor they do what its marking menu does, from Object Mode too
    _component("SelectVertexMask", make_event("F9"), (_MASK, "allset.component_mode", {"type": "VERT"}), 'VERTEX'),
    _component("SelectEdgeMask", make_event("F10"), (_MASK, "allset.component_mode", {"type": "EDGE"}), 'EDGE'),
    _component("SelectFacetMask", make_event("F11"), (_MASK, "allset.component_mode", {"type": "FACE"}), 'FACE'),
    _component("SelectUVMask", make_event("F12"), ("Object Mode", "allset.uv_component", {"mode": 'UV'}), 'UV'),
    _component("SelectMeshUVShell", make_event("F12", alt=True),
               ("Object Mode", "allset.uv_component", {"mode": 'SHELL'}), 'SHELL'),
    _uv_hold("SnapToGridPress", "X", "grid", "uv_grid"),
    _uv_hold("SnapToPointPress", "V", "point", "uv_point"),
    # the Image Editor's J (render slots) outside edit mode
    _uv_hold("MoveRotateScaleToolToggleSnapMode", "J", "step", "uv_step", shadows=(IMAGE,)),
    _everywhere("Group", "allset.group", make_event("G", ctrl=True)),
    _everywhere("Parent", "allset.parent", make_event("P")),
    _everywhere("Unparent", "allset.unparent", make_event("P", shift=True)),
    _manip_size("IncreaseManipulatorSize", 2.0, make_event("EQUAL"), make_event("EQUAL", shift=True)),
    _manip_size("DecreaseManipulatorSize", 0.5, make_event("MINUS")),
)
_ROWS = {row.command: row for row in TWINS}


def add(kd, *commands):
    """The twins of ``commands`` in the keymap data."""
    for command in commands:
        row = _ROWS[command]
        for event in row.events:
            for twin in row.twins:
                _add(kd, twin.keymap, twin.op, dict(event), dict(twin.props), first=twin.first, shadows=twin.shadows)


def _visibility(command, action):
    props = {"action": action}
    return command, ("Object Mode", "allset.visibility", props), (("Outliner", "allset.visibility", props),)


def _menu_command(command, op, item, places):
    """An Edit menu command: its key in Edit Mode runs the menu item on the components."""
    return command, ("Object Mode", op, {}), (("Mesh", "allset.component_command", {"item": item}),
                                              *((km, op, {}) for km in places))


# The hotkeys that work wherever the mouse is: (Maya command, own item, the items the patches add for it elsewhere:
# they take the user's key too).
EVERYWHERE = (
    ("SelectToggleMode", (_MASK, "allset.toggle_sel_mode", {}), ()),
    ("SelectMultiComponentMask", (_MASK, "allset.component_mode", {"type": "MULTI"}), ()),
    ("SelectVertexMask", (_MASK, "allset.component_mode", {"type": "VERT"}), ()),
    ("SelectEdgeMask", (_MASK, "allset.component_mode", {"type": "EDGE"}), ()),
    ("SelectFacetMask", (_MASK, "allset.component_mode", {"type": "FACE"}), ()),
    _menu_command("Duplicate", "allset.duplicate", "Edit/Duplicate", ("Outliner",)),
    _visibility("ToggleVisibilityAndKeepSelection", 'TOGGLE'),
    _visibility("HideSelectedObjects", 'HIDE'),
    _visibility("HideUnselectedObjects", 'HIDE_UNSELECTED'),
    _visibility("ShowSelectedObjects", 'SHOW_SELECTED'),
    _visibility("ShowLastHidden", 'SHOW_LAST'),
    _menu_command("Group", "allset.group", "Edit/Group", ("Outliner", "Screen")),
    _menu_command("Parent", "allset.parent", "Edit/Parent", ("Outliner", "Screen")),
    _menu_command("Unparent", "allset.unparent", "Edit/Unparent", ("Outliner", "Screen")),
    ("SetKey", ("Object Mode", "allset.set_key", {}), (("Screen", "allset.set_key", {"global_key": True}),)),
    *((command, ("Screen", "allset.menu_set", {"set": name}), ()) for command, name in (
        ("ShowModelingUI", "modelingMenuSet"), ("ShowRiggingUI", "riggingMenuSet"),
        ("ShowAnimationUI", "animationMenuSet"), ("ShowDynamicsUI", "dynamicsMenuSet"),
        ("ShowRenderingUI", "renderingMenuSet"))),
    # the tool is picked; its options marking menu (key held + left button) opens over a view only
    *((command, ("Object Mode", "allset.tap_hold", {"binding": name}), ()) for command, name in (
        ("SelectToolOptionsMarkingMenu", "tool_select"), ("TranslateToolWithSnapMarkingMenu", "tool_move"),
        ("RotateToolWithSnapMarkingMenu", "tool_rotate"), ("ScaleToolWithSnapMarkingMenu", "tool_scale"))),
    *((command, ("Object Mode", "allset.smooth_preview", {"level": level}), ()) for command, level in (
        ("LowQualityDisplay", 1), ("MediumQualityDisplay", 2), ("HighQualityDisplay", 3))),
    # held keys: pressed over a part of the window they act as over the view, until the release
    *((command, ("3D View", "allset.hold", {"name": name}), ()) for command, name in (
        ("SnapToGridPress", "grid"), ("SnapToCurvePress", "curve"), ("SnapToPointPress", "point"))),
    ("EnterEditModePress", ("Object Mode", "allset.hold", {"name": "pivot"}), ()),
    # view keys: over a part that is no panel they act on the view with the focus (operators/focus_view.py)
    ("SelectAllMarkingMenu", ("3D View", "allset.tap_hold", {"binding": "select_all"}), ()),
    *((command, ("3D View", "allset.display_mode", {"mode": mode}), ()) for command, mode in (
        ("DisplayWireframe", "WIREFRAME"), ("DisplayShaded", "SHADED"), ("DisplayShadedAndTextured", "TEXTURED"),
        ("DisplayLight", "LIGHTS"))),
    ("ShowHotbox", ("3D View", "allset.hotbox", {}),
     tuple((km, "allset.hotbox", {}) for km in ("Outliner", "Graph Editor", "Dopesheet", "Node Editor", IMAGE))),
)
# Delete is no command of the Hotkey Editor: its item runs what the key runs over the 3D View.
DELETE = "Delete"
VIEW_KEYS = frozenset({"SelectAllMarkingMenu", "DisplayWireframe", "DisplayShaded", "DisplayShadedAndTextured",
                       "DisplayLight"})
# These act over the parts of the window without hotkeys only: the graph editors, the node editors and the UV Editor
# have tools and a Delete of their own, also where they let the key through.
PARTS_ONLY = VIEW_KEYS | frozenset({DELETE, "SnapToGridPress", "SnapToCurvePress", "SnapToPointPress", "EnterEditModePress",
                        "ShowHotbox", "SelectToolOptionsMarkingMenu", "TranslateToolWithSnapMarkingMenu",
                        "RotateToolWithSnapMarkingMenu", "ScaleToolWithSnapMarkingMenu"})

OWNER = "global_keys"                 # the ``keymap.set_overlay`` owner of the items ``sync`` makes
OPERATOR = "allset.global_key"
# (keymap, space type) that run before "Window" over a part of the window that has no hotkeys in Maya, but where
# Blender or the kit has keys: the hotkey goes in front of them. It passes on where the same keymap serves an editor
# with hotkeys of its own (``operators/global_key.acts``).
FRONT = (("Outliner", 'OUTLINER'), ("View2D Buttons List", 'EMPTY'), ("Dopesheet", 'DOPESHEET_EDITOR'),
         ("Image", 'IMAGE_EDITOR'), ("User Interface", 'EMPTY'))
# In front of the graph editors' own keys: a hotkey with a key of the user's. Like in Maya it comes before the hotkey the
# editor has on that key (Object/Component on A: not Frame All); with Maya's own keys the editor's comes first (H, Ctrl+D).
FRONT_MOVED = (("Graph Editor", 'GRAPH_EDITOR'),)          # the Dope Sheet has the Time Slider's keymap
_MODIFIERS = ("ctrl", "alt", "shift", "oskey")


def linked():
    """[(own item, [(keymap, operator, properties)])]: the items that take the key the user gives a hotkey."""
    out = {}
    for command, home, places in ([(r.command, r.home, [(t.keymap, t.op, t.props) for t in r.twins if t.follows])
                                   for r in TWINS] + list(EVERYWHERE)):
        entry = out.setdefault(command, (home, []))
        entry[1].extend(p for p in places if p not in entry[1])
    return [entry for entry in out.values() if entry[1]]


def places(events, panel_keys=(), moved=()):
    """The overlay items (``keymap.set_overlay``) of the ``EVERYWHERE`` hotkeys: ``events`` = {command: the event it
    has now}, ``panel_keys`` = the events of the Outliner's own hotkeys (they come first over it), ``moved`` = the
    commands with a key of the user's."""
    from .hotkey_rows import same_event
    from .maya_patches import NUMPAD_DIGITS
    out = []
    for command, home, others in EVERYWHERE:
        event = events.get(command)
        if event is None or event["type"] == 'NONE':
            continue
        everywhere = "Screen" in (home[0], *(km for km, _op, _props in others))      # it has an item behind the editors
        mods = {m: True for m in _MODIFIERS if event.get(m)}
        for km, space in (*FRONT, *(FRONT_MOVED if command in moved else ()), *(() if everywhere else (("Window", 'EMPTY'),))):
            if km == "User Interface" and command != "SetKey" and command not in moved:
                continue                # over a button of the bars: Blender's S (key the button's value) is the one key
            if km == "View2D Buttons List" and everywhere and command not in moved:
                continue                # nothing else has the kit's key there: the item behind the editors answers
            if command not in moved and any(name == km for name, _op, _props in others):
                continue                # its item there has the kit's key to itself
            if km == "Outliner" and command in VIEW_KEYS:
                continue                # a panel of its own: a view key pressed over it changes no view
            if km == "Outliner" and any(same_event(dict(event, value='PRESS'), e) for e in panel_keys):
                continue
            # the numpad digits are the top row's keys
            for kind in (event["type"], *([NUMPAD_DIGITS[event["type"]]] if event["type"] in NUMPAD_DIGITS and not mods
                                          else ())):
                out.append((km, space, OPERATOR, kind, 'PRESS', mods,
                            {"command": command, "front": "" if km == "Window" else km}))
    out.append(("Window", 'EMPTY', OPERATOR, 'DEL', 'PRESS', {}, {"command": DELETE, "front": ""}))
    return out


_made = {"key": None, "moved": ()}    # what the items were last made from


def has_users_key(command):
    return command in _made["moved"]


def _live(context):
    """({command: the event its own item has now}, the events of the Outliner's own hotkeys, the commands with a key
    of the user's)."""
    from . import hotkey_rows
    from ..ui import hotkey_editor as he
    rows = [he.row_for(command, home) for command, home, _places in EVERYWHERE]
    events = {row["command"]: he.live_event(context, row) for row in rows if row is not None}
    if not any(events.values()):          # Blender hasn't merged the Maya keys into the user keyconfig yet
        events = {row["command"]: dict(row["event"]) for row in rows if row is not None}
    panel = [he.live_event(context, r) for r in he.rows()
             if r["context"] == "outlinerPanel" and r["editable"] and r["check"]]
    moved = [row["command"] for row in rows if row is not None and events[row["command"]] is not None
             and hotkey_rows.event_key(events[row["command"]]) != hotkey_rows.event_key(row["event"])]
    return events, [e for e in panel if e is not None], moved


def sync(context):
    """Make the items again when the user's keys changed (Hotkey Editor, Preferences > Keymap)."""
    from .. import keymap
    now = _live(context)
    key = repr(now)
    if key == _made["key"] and keymap.overlay_items(OWNER):
        return False
    _made["key"], _made["moved"] = key, tuple(now[2])
    keymap.set_overlay(OWNER, places(*now))
    return True


def clear():
    from .. import keymap
    from ..operators import focus_view
    focus_view.forget()
    _made["key"], _made["moved"] = None, ()
    keymap.set_overlay(OWNER, [])
