"""A command with its own options (Soften/Harden Edges, Duplicate, Playblast ...) opens its option box in the same
option window as the kit's other option boxes, like Maya: it stays open at a click elsewhere, shows the command's own
fields, and its command button runs the command with the window's values and closes it."""
import os
import sys
from importlib import import_module

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sim import MODULE, check, ev, run, setup, step, view3d, win  # noqa: E402

PATH = "Mesh Display/Soften/Harden Edges"
OP = "allset.soften_harden"
C = {}


def mod(name):
    return import_module(MODULE + '.' + name)


def main_context():
    area, region = view3d()
    return bpy.context.temp_override(window=win(), area=area, region=region)


def key():
    return mod('operators.op_option_windows').window_for(OP).key


def options():
    return mod('ui.option_editor').find(bpy.context, key())


def wait(n=6):
    for _i in range(n):
        step(lambda: None)


def option_context():
    window = options()
    area = window.screen.areas[0]
    region = next(r for r in area.regions if r.type == 'WINDOW')
    return bpy.context.temp_override(window=window, area=area, region=region)


@step
def s_setup():
    setup()
    ob = bpy.data.objects["Cube"]
    for o in bpy.context.view_layer.objects:
        o.select_set(o is ob)
    bpy.context.view_layer.objects.active = ob
    for e in ob.data.edges:
        e.use_edge_sharp = False
    with main_context():
        bpy.ops.allset.menu_option_box(item=PATH)


wait()


@step
def s_opened():
    check("Soften/Harden Edges' option box opens the option window", options() is not None and options() != win())
    holder = mod('ui.option_editor').owner(bpy.context.window_manager, key())
    check("the window holds the command's own fields", hasattr(holder, "angle") and hasattr(holder, "method"))
    C["drawn"] = []
    spec = mod('operators.op_option_windows').window_for(OP)
    original = spec.draw

    def spy(layout, h, context):
        C["drawn"].append(True)
        return original(layout, h, context)
    spec.draw = spy
    C["spec"], C["original"] = spec, original
    holder.angle = 0.0                              # Harden everything
    area, region = view3d()
    x, y = region.x + region.width // 3, region.y + region.height // 3
    ev('MOUSEMOVE', 'NOTHING', x=x, y=y)
    ev('LEFTMOUSE', 'PRESS', x=x, y=y)
    ev('LEFTMOUSE', 'RELEASE', x=x, y=y)
    options().screen.areas[0].tag_redraw()


wait(3)


@step
def s_stays():
    check("a click in the 3D View leaves it open", options() is not None)
    check("the window draws the command's own layout without errors", bool(C["drawn"]))
    C["spec"].draw = C["original"]
    msg = mod('ui.menu_item_ops').maya_warning('', OP, label="Soften/Harden Edges")
    check(f"its warning names the command ({msg})", msg.startswith("Soften/Harden Edges: select "))
    with option_context():
        C["empty"] = bpy.ops.allset.option_editor_action(action='APPLY')
    check(f"with nothing selected Apply warns and keeps the window ({C['empty']})",
          'CANCELLED' in C["empty"] and options() is not None)
    ob = bpy.data.objects["Cube"]
    ob.select_set(True)
    bpy.context.view_layer.objects.active = ob
    with option_context():
        C["res"] = bpy.ops.allset.option_editor_action(action='RUN')


wait(3)


@step
def s_ran():
    ob = bpy.data.objects["Cube"]
    check(f"its button runs the command with the window's angle ({C['res']})",
          'FINISHED' in C["res"] and all(e.use_edge_sharp for e in ob.data.edges))
    check("and closes the window", options() is None)


# Edit Mesh > Duplicate's option box is the kit window Duplicate Face Options (operators/option_windows_edit.py)
ALL = ("allset.shape_add_inbetween", "allset.shape_add_combination", "allset.orient_joint",
       "allset.mirror_joints", "allset.mirror", "allset.playblast", "allset.pose_interpolator_create",
       "allset.create_set", "allset.connect_joint", "allset.prune_small_weights", "allset.transfer_attributes")


def _open_all():
    ow = mod('operators.op_option_windows')
    C["errors"], C["drawn_all"] = {}, set()
    for op_id in ALL:
        spec = ow.window_for(op_id)
        original = spec.draw

        def spy(layout, holder, context, op_id=op_id, original=original):
            try:
                original(layout, holder, context)
                C["drawn_all"].add(op_id)
            except Exception as ex:          # noqa: BLE001 - recorded and checked below
                C["errors"][op_id] = repr(ex)
        spec.draw = spy
        with main_context():
            res = ow.open_for(bpy.context, op_id, {})
        C.setdefault("opened", {})[op_id] = res
    for w in bpy.context.window_manager.windows:
        for a in w.screen.areas:
            a.tag_redraw()


step(_open_all)
wait(4)


@step
def s_all_drawn():
    check(f"every command's option box opens the window ({C['opened']})",
          all(r is not None and 'FINISHED' in r for r in C["opened"].values()))
    check(f"each draws its own options without errors ({C['errors']})", not C["errors"])
    check(f"all of them were drawn ({sorted(set(ALL) - C['drawn_all'])})", C["drawn_all"] == set(ALL))
    title = mod('operators.op_option_windows').title
    check("Create Set's window is named like Maya's", title(bpy.types.ALLSET_OT_create_set) == "Create Set Options")
    check("Orient Joint's title is not doubled", title(bpy.types.ALLSET_OT_orient_joint) == "Orient Joint Options")


run()
