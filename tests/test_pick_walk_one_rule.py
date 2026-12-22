"""Pick walk keys in Object Mode, like Maya: the arrow keys walk up / down / left / right (Down = the first made
child, Left / Right wrap around the siblings), and Ctrl+Page Up / Ctrl+Page Down walk in / out, which on objects has
nothing to walk to: the selection clears. Every key goes through ``pickwalk.walk``."""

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
