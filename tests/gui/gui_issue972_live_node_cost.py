"""#972: Edit Mesh > Duplicate with Separate duplicated faces off on a mesh of about 20k vertices, about 5k faces
copied: the window's redraw while the node's manipulator and In-View Editor show (copies selected), with nothing
selected, and before the Duplicate (printed with the kit functions that take the time). A redraw with nothing
changed costs about what it did before the Duplicate."""
import cProfile
import io
import os
import pstats
import sys
import time
from importlib import import_module

import bmesh
import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sim import MODULE, check, run, step, setup, win, load_maya_layout  # noqa: E402

GUI_TIMEOUT = 600
C = {'rows': [], 'prof': []}


def area3d():
    return max((a for a in win().screen.areas if a.type == 'VIEW_3D'), key=lambda a: a.width * a.height)


def region3d():
    return next(r for r in area3d().regions if r.type == 'WINDOW')


def frame_ms(label, n=10, profile=False):
    with bpy.context.temp_override(window=win(), area=area3d(), region=region3d()):
        bpy.ops.wm.redraw_timer(type='DRAW_WIN', iterations=3)
        pr = cProfile.Profile() if profile else None
        if pr:
            pr.enable()
        t = time.perf_counter()
        bpy.ops.wm.redraw_timer(type='DRAW_WIN', iterations=n)
        ms = (time.perf_counter() - t) / n * 1000.0
        if pr:
            pr.disable()
            s = io.StringIO()
            pstats.Stats(pr, stream=s).sort_stats('cumulative').print_stats(25)
            C['prof'].append(label + "\n" + s.getvalue())
    C['rows'].append((label, round(ms, 2)))
    return ms


def shown():
    """The node the manipulator / In-View Editor show in the 3D View, or None."""
    area = area3d()
    with bpy.context.temp_override(window=win(), area=area, region=region3d(), space_data=area.spaces.active):
        return import_module(MODULE + ".ui.in_view_target").record(bpy.context)[1]


def select(ob, test):
    bm = bmesh.from_edit_mesh(ob.data)
    for f in bm.faces:
        f.select_set(False)
    for f in bm.faces:
        if test(f):
            f.select_set(True)
    bm.select_flush_mode()
    bmesh.update_edit_mesh(ob.data)


@step
def s_setup():
    setup()
    load_maya_layout()


@step
def s_scene():
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    bpy.ops.mesh.primitive_grid_add(x_subdivisions=140, y_subdivisions=140, size=10.0)
    C['ob'] = bpy.context.active_object.name
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.context.scene.tool_settings.mesh_select_mode = (False, False, True)
    select(bpy.data.objects[C['ob']], lambda f: f.index % 4 == 0)
    with bpy.context.temp_override(window=win(), area=area3d(), region=region3d()):
        bpy.ops.view3d.view_all()


@step
def s_before():
    C['before'] = frame_ms("before")


@step
def s_duplicate():
    with bpy.context.temp_override(window=win(), area=area3d(), region=region3d()):
        assert bpy.ops.allset.duplicate_face('EXEC_DEFAULT', True, separate=False) == {'FINISHED'}


@step
def s_selected():
    ob = bpy.data.objects[C['ob']]
    C['copies'] = set(import_module(MODULE + ".operators.extrude").RECORDS[ob.name].sel[2])
    check("after Duplicate the node's manipulator shows", shown() is not None)
    C['selected'] = frame_ms("copies selected", profile=False)
    frame_ms("copies selected (profiled)", profile=True)


@step
def s_nothing():
    with bpy.context.temp_override(window=win(), area=area3d(), region=region3d()):
        bpy.ops.mesh.select_all(action='DESELECT')     # a selection change only (no geometry update)


@step
def s_nothing_measure():
    C['nothing'] = frame_ms("nothing selected")
    frame_ms("nothing selected (profiled)", profile=True)
    print("ISSUE972 ROWS", C['rows'])
    for p in C['prof']:
        print("ISSUE972 PROFILE " + p)
    base = C['before']
    check(f"redraw times {C['rows']}", C['selected'] < base * 1.5 + 5 and C['nothing'] < base * 1.5 + 5)
    check("nothing selected: no manipulator", shown() is None)
    select(bpy.data.objects[C['ob']], lambda f: f.index in C['copies'])


@step
def s_reselected():
    check("the copies selected again: the manipulator shows", shown() is not None)
    copies = C['copies']
    one, other = min(copies), next(i for i in range(len(copies) * 4) if i not in copies)
    select(bpy.data.objects[C['ob']], lambda f: (f.index in copies and f.index != one) or f.index == other)


@step
def s_swapped():
    check("as many faces selected, one of them not a copy: no manipulator", shown() is None)


run()
