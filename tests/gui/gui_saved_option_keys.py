"""In a real UI: Ctrl+E, Ctrl+B, Ctrl+G and S run with the values saved in the command's option window."""

import os
import sys
from importlib import import_module

import bmesh
import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sim import check, ev, run, setup, step, tap  # noqa: E402

MODULE = "bl_ext.user_default.allset"
ow = import_module(MODULE + ".operators.option_windows")
ex = import_module(MODULE + ".operators.extrude")
C = {}


def save(key, **values):
    window = next(w for w in ow.WINDOWS if w.key == key)
    ow.store(key, {**window.defaults(), **values} if values else None)


def press(key, **mods):
    ev('MOUSEMOVE', 'NOTHING', x=C["x"], y=C["y"])
    ev(key, 'PRESS', **mods)
    ev(key, 'RELEASE', **mods)


def pick(kind):
    ob = bpy.data.objects["Cube"]
    bm = bmesh.from_edit_mesh(ob.data)
    for seq in (bm.verts, bm.edges, bm.faces):
        for el in seq:
            el.select_set(False)
    seq = getattr(bm, kind)
    seq.ensure_lookup_table()
    seq[0].select_set(True)
    bm.select_flush_mode()
    bmesh.update_edit_mesh(ob.data)


def params():
    rec = ex.active(bpy.context)[1]
    return rec.params if rec is not None else {}


@step
def s_setup():
    C["x"], C["y"] = setup()
    ob = bpy.data.objects["Cube"]
    for o in bpy.context.view_layer.objects:
        o.select_set(o is ob)
    bpy.context.view_layer.objects.active = ob
    ev('MOUSEMOVE', 'NOTHING', x=C["x"], y=C["y"])
    tap('F11')


@step
def s_extrude():
    pick("faces")
    save("extrude", divisions=3)
    press('E', ctrl=True)


@step
def s_extruded():
    check(f"Ctrl+E uses the saved Divisions ({params().get('divisions')})", params().get("divisions") == 3)
    save("extrude")
    tap('F10')


@step
def s_bevel():
    pick("edges")
    save("bevel", segments=3)
    press('B', ctrl=True)


@step
def s_bevelled():
    check(f"Ctrl+B uses the saved Segments ({params().get('segments')})", params().get("segments") == 3)
    save("bevel")
    tap('F8')


@step
def s_group():
    parent = bpy.data.objects.new("parent", None)
    child = bpy.data.objects.new("child", None)
    for o in (parent, child):
        bpy.context.collection.objects.link(o)
    child.parent = parent
    for o in bpy.context.view_layer.objects:
        o.select_set(o is child)
    bpy.context.view_layer.objects.active = child
    save("group", group_under="World")
    press('G', ctrl=True)


@step
def s_grouped():
    child, parent = bpy.data.objects["child"], bpy.data.objects["parent"]
    group = child.parent
    check(f"Ctrl+G uses the saved Group Under ({group.name if group else None})",
          group not in (None, parent) and group.parent is None)
    save("group")
    for o in bpy.context.view_layer.objects:
        o.select_set(o is group)
    bpy.context.view_layer.objects.active = group
    save("set_key", hierarchy="Below")
    press('S')


@step
def s_keyed():
    ad = bpy.data.objects["child"].animation_data
    check("S uses the saved Hierarchy: Below", bool(ad and ad.action))
    save("set_key")


run()
