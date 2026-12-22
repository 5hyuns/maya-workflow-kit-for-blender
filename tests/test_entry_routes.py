"""Every way into a Maya command runs it the same way: a marking menu, hotbox or factory shelf entry with the action
of a Maya menu item runs that menu item (``marking.modal.menu_item_of`` -> ``allset.menu_item``), every command and
tool item of the menu bar is drawn as ``allset.menu_item``, and the key shown beside a menu item runs that item's
command. A deliberate difference goes in an allow list below, with its reason."""

import json
from importlib import import_module
from types import SimpleNamespace

import bpy

import kit

menu_map = import_module(kit.MODULE + ".ui.menu_map")
menus = import_module(kit.MODULE + ".marking.menus")
modal = import_module(kit.MODULE + ".marking.modal")
shelf_data = import_module(kit.MODULE + ".ui.shelf_data")
shelf_map = import_module(kit.MODULE + ".ui.shelf_map")
shelf_run = import_module(kit.MODULE + ".ui.shelf_run")
menu_item_draw = import_module(kit.MODULE + ".ui.menu_item_draw")
menu_hotkeys = import_module(kit.MODULE + ".ui.menu_hotkeys")

# marking menu entries that run a menu item's action on purpose without being that item: entry -> reason
ALLOW_MARKING = {}
# menu items whose Maya key runs something else on purpose: path -> reason
ALLOW_KEYS = {
    "Help/Maya Help": "F1 opens the manual page of the item under the pointer; the menu item opens the manual",
}


def _area_of(menu_name):
    """The editor a marking menu opens in (its entries mean that editor's menu items)."""
    if menu_name.startswith(("UV_", "SHIFT_UV")):
        return 'IMAGE_EDITOR'
    if menu_name.startswith("KEY_"):
        return 'GRAPH_EDITOR'
    if menu_name.startswith("NODE_"):
        return 'NODE_EDITOR'
    return 'VIEW_3D'


def _raw_entries():
    for name, menu in menus.MENUS.items():
        for path, _label, action in menus.label_walk(menu, name):
            if action is None or isinstance(action, menus.Sub) or modal._is_item(action):
                continue
            if modal._action_key(action) is not None:
                yield name, path, action


def test_marking_entries_with_a_menu_action_run_the_menu_item():
    found, missing = 0, []
    for name, path, action in _raw_entries():
        item = modal.menu_item_of(action, _area_of(name))
        paths = modal._ITEMS.get(modal._action_key(action))
        if not paths:
            continue                                        # no menu item runs it: nothing to share
        if item is None and path not in ALLOW_MARKING:
            missing.append((path, paths))
        found += item is not None
    print("marking entries that run a menu item:", found)
    assert found >= 50, found
    assert not missing, missing


def test_blender_pies_style_draws_the_same_menu_item():
    """The "Blender Pies" marking menu style draws an entry as the menu item the engine runs."""
    marking = import_module(kit.MODULE + ".marking")
    checked, bad = 0, []
    for name, path, action in _raw_entries():
        if _area_of(name) != 'VIEW_3D':
            continue                       # drawn in the 3D View here: the editors' own menus are checked above
        item = modal.menu_item_of(action, 'VIEW_3D')
        if item is None:
            continue
        spec = marking._entry_spec(action)
        checked += 1
        if spec != ("op", "allset.menu_item", {"item": item}):
            bad.append((path, spec))
    assert checked >= 40, checked
    assert not bad, bad[:10]


def test_marking_editor_entries_pick_their_editor_menu():
    rotate = next(a for n, p, a in _raw_entries() if p == "SHIFT_UV/Rotate UVs/Rotate Counterclockwise")
    assert modal.menu_item_of(rotate, 'IMAGE_EDITOR') == "UV Editor/Modify/Rotate"
    delete = next(a for n, p, a in _raw_entries() if p == "KEY_TANGENT/Keys/Delete Keys")
    assert modal.menu_item_of(delete, 'GRAPH_EDITOR') == "Graph Editor/Edit/Delete"
    assert modal.menu_item_of(delete, 'DOPESHEET_EDITOR') == "Dope Sheet/Edit/Delete"
    uv = next(a for n, p, a in _raw_entries() if p == "RMB_MESH/UV/UV")
    assert modal.menu_item_of(uv, 'VIEW_3D') == "Select/Components/UV"


def _factory_buttons():
    for tab in shelf_data.SHELVES:
        for button in tab[2]:
            hit = shelf_map.lookup(tab[0], button[0], button[1] if len(button) > 1 else None)
            if hit is not None and hit[0] is not None:
                yield tab[0], button[0], hit[0]


def test_factory_shelf_buttons_with_a_menu_action_run_the_menu_item():
    found, missing = 0, []
    for shelf, label, action in _factory_buttons():
        if modal._is_item(action) or modal._action_key(action) is None:
            continue
        modal.menu_item_of(action)
        if not modal._ITEMS.get(modal._action_key(action)):
            continue
        path = shelf_run.menu_path_of(shelf, label, action)
        if path is None:
            missing.append((shelf, label, action))
        found += path is not None
    print("factory buttons that run a menu item:", found)
    assert found >= 50, found
    assert not missing, missing


class _Rec:
    def __init__(self):
        self.ops = []

    def operator(self, idname, **_k):
        props = SimpleNamespace()
        self.ops.append((idname, props))
        return props

    def __getattr__(self, name):
        return lambda *a, **k: None


def test_menu_bar_draws_every_command_as_the_menu_item():
    bypass = []
    for path in menu_map.MAP:
        s = menu_map.spec(path)
        if s is None or s[0] not in ("op", "v3d", "tool"):
            continue
        rec = _Rec()
        menu_item_draw.draw_item(rec, path, path.rsplit("/", 1)[-1])
        drawn = [op for op, _p in rec.ops]
        if drawn and drawn[0] not in ("allset.menu_item", "allset.menu_unavailable") \
                and not (s[0] == "op" and path in menu_map.GREY_ON_POLL):
            bypass.append((path, drawn[0]))
    assert not bypass, bypass


# --- keys --------------------------------------------------------------------------------------------------------

_KEY_NAMES = {"Del": 'DEL', "Delete": 'DEL', "Backspace": 'BACK_SPACE', "Insert": 'INSERT', "Home": 'HOME',
              "End": 'END', "Page Up": 'PAGE_UP', "Page Down": 'PAGE_DOWN', "Up": 'UP_ARROW', "Down": 'DOWN_ARROW',
              "Left": 'LEFT_ARROW', "Right": 'RIGHT_ARROW', "Enter": 'RET', "Return": 'RET', "Tab": 'TAB',
              "Space": 'SPACE', "Esc": 'ESC', "`": 'ACCENT_GRAVE', "-": 'MINUS', "=": 'EQUAL', "[": 'LEFT_BRACKET',
              "]": 'RIGHT_BRACKET', ";": 'SEMI_COLON', "'": 'QUOTE', ",": 'COMMA', ".": 'PERIOD', "/": 'SLASH',
              "\\": 'BACK_SLASH'}
_DIGITS = dict(zip("0123456789", ('ZERO', 'ONE', 'TWO', 'THREE', 'FOUR', 'FIVE', 'SIX', 'SEVEN', 'EIGHT', 'NINE')))


def _event(text):
    *mods, key = text.split("+") if text != "+" else ("+",)
    if key == "" and text.endswith("++"):
        key = "+"
    if len(key) == 1 and key.isalpha():
        kind = key.upper()
    elif key in _DIGITS:
        kind = _DIGITS[key]
    elif key.startswith("F") and key[1:].isdigit():
        kind = key
    else:
        kind = _KEY_NAMES.get(key)
    if kind is None:
        return None
    return kind, "Ctrl" in mods, "Shift" in mods, "Alt" in mods


def _key_items():
    out = {}
    for km in bpy.context.window_manager.keyconfigs.addon.keymaps:
        for kmi in km.keymap_items:
            if kmi.active and kmi.value in ('PRESS', 'CLICK'):
                out.setdefault((kmi.type, kmi.ctrl, kmi.shift, kmi.alt), []).append((km.name, kmi))
    return out


def _props(kmi):
    out = {}
    for p in kmi.properties.bl_rna.properties:
        if p.identifier != "rna_type" and kmi.properties.is_property_set(p.identifier):
            v = getattr(kmi.properties, p.identifier)
            out[p.identifier] = tuple(v) if hasattr(v, "__len__") and not isinstance(v, str) else v
    return out


def _runs(kmi, path, s):
    """True when the key item runs the menu item ``path`` (spec ``s``): the item itself, or the same command."""
    if kmi.idname == "allset.menu_item":
        return getattr(kmi.properties, "item", "") == path
    kind, target, props = s
    if kind == "tool":                  # a key that picks the same tool
        if kmi.idname == "allset.menu_tool":
            return getattr(kmi.properties, "tool", "") == target
        if kmi.idname == "wm.tool_set_by_id":
            return getattr(kmi.properties, "name", "") == target
    if kmi.idname != target:
        return False
    got = _props(kmi)
    return all(got.get(k, v) == (tuple(v) if isinstance(v, list) else v) for k, v in props.items())


def test_menu_keys_run_the_menu_item_command():
    items = _key_items()
    checked, wrong, unparsed = 0, [], []
    for path, text in menu_hotkeys.HOTKEYS.items():
        s = menu_map.spec(path)
        if s is None or s[0] not in ("op", "v3d", "tool") or path in ALLOW_KEYS:
            continue
        ev = _event(text)
        if ev is None:
            unparsed.append((path, text))
            continue
        cands = items.get(ev, [])
        checked += 1
        if not any(_runs(kmi, path, s) for _km, kmi in cands):
            wrong.append((path, text, s[1], json.dumps(s[2], default=str),
                          sorted({f"{km}:{kmi.idname}" for km, kmi in cands})[:4]))
    print("menu keys checked:", checked, "unparsed:", unparsed)
    for w in wrong:
        print("KEY DIFFERS", w)
    assert checked >= 30, checked
    assert not wrong, len(wrong)
