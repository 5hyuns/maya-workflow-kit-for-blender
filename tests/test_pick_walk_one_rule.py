"""Pick walk keys in Object Mode, like Maya: the arrow keys walk up / down / left / right (Down = the first made
child, Left / Right wrap around the siblings), and Ctrl+Page Up / Ctrl+Page Down walk in / out, which on objects has
nothing to walk to: the selection clears; with nothing selected they select the first top-level node (pressed
again it clears, again it selects it), in an empty scene nothing. Every key goes through ``pickwalk.walk``."""

import bpy

import kit


def _scene():
    """group1 with pCube1, pSphere1, pCone1 made in that order."""
    if bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    group = bpy.data.objects.new("group1", None)
    bpy.context.scene.collection.objects.link(group)
    for name in ("pCube1", "pSphere1", "pCone1"):
        ob = bpy.data.objects.new(name, None)
        bpy.context.scene.collection.objects.link(ob)
        ob.parent = group
    bpy.context.view_layer.update()


def _pick(name):
    for ob in bpy.context.view_layer.objects:
        ob.select_set(ob.name == name)
    bpy.context.view_layer.objects.active = bpy.data.objects[name]


def _key(key, ctrl=False):
    km = kit.maya_kc().keymaps["Object Mode"]
    for k in km.keymap_items:
        if (k.active and k.type == key and k.value in ('PRESS', 'CLICK') and bool(k.ctrl) == ctrl
                and not k.shift and not k.alt and not k.oskey):
            assert k.idname == "allset.pick_walk", (key, ctrl, k.idname)
            return bpy.ops.allset.pick_walk('EXEC_DEFAULT', direction=k.properties.direction)
    raise AssertionError(f"no Object Mode key {key}")


def _walk(start, key, ctrl=False):
    _scene()
    _pick(start)
    _key(key, ctrl)
    active = bpy.context.view_layer.objects.active
    return sorted(o.name for o in bpy.context.selected_objects), active.name if active else None


CASES = [
    ("group1", 'DOWN_ARROW', False, (["pCube1"], "pCube1")),
    ("group1", 'UP_ARROW', False, (["group1"], "group1")),
    ("pCube1", 'UP_ARROW', False, (["group1"], "group1")),
    ("pCube1", 'LEFT_ARROW', False, (["pCone1"], "pCone1")),
    ("pCube1", 'RIGHT_ARROW', False, (["pSphere1"], "pSphere1")),
    ("pSphere1", 'LEFT_ARROW', False, (["pCube1"], "pCube1")),
    ("pSphere1", 'RIGHT_ARROW', False, (["pCone1"], "pCone1")),
    ("group1", 'PAGE_UP', True, ([], None)),
    ("group1", 'PAGE_DOWN', True, ([], None)),
    ("pCube1", 'PAGE_UP', True, ([], None)),
    ("pCube1", 'PAGE_DOWN', True, ([], None)),
]


def test_pick_walk_keys():
    bad = []
    for start, key, ctrl, want in CASES:
        got = _walk(start, key, ctrl)
        if got != want:
            bad.append((start, key, ctrl, got, want))
    assert not bad, bad


def _none_picked():
    for ob in bpy.context.view_layer.objects:
        ob.select_set(False)
    bpy.context.view_layer.objects.active = None


def _selected():
    return sorted(o.name for o in bpy.context.selected_objects)


def test_walk_in_out_with_nothing_selected():
    """group1 > pCube1 ... and a later top-level pTorus1: walk in / out selects group1, then clears, then group1."""
    bad = []
    for key in ('PAGE_UP', 'PAGE_DOWN'):
        _scene()
        top = bpy.data.objects.new("pTorus1", None)
        bpy.context.scene.collection.objects.link(top)
        _none_picked()
        got = []
        for _press in range(3):
            _key(key, ctrl=True)
            got.append(_selected())
        if got != [["group1"], [], ["group1"]]:
            bad.append((key, got))
        if bpy.context.view_layer.objects.active is None or bpy.context.view_layer.objects.active.name != "group1":
            bad.append((key, "active", bpy.context.view_layer.objects.active))
    assert not bad, bad


def test_walk_in_out_in_an_empty_scene_selects_nothing():
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    for key in ('PAGE_UP', 'PAGE_DOWN'):
        _key(key, ctrl=True)
        assert _selected() == [], key
