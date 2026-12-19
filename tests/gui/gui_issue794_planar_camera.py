"""#794 in a 3D View that looks through a scene camera: Planar Mapping > Project from: Camera maps along that camera
(also straight after it moved), and UV > Camera-based maps what the camera sees; after leaving the camera both use the
view's own direction."""

import math
import os
import sys
from importlib import import_module

import bmesh
import bpy
from mathutils import Euler, Matrix

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sim import MODULE, check, load_maya_layout, run, setup, step, view3d, win  # noqa: E402

C = {}
TURNS = (Euler((math.radians(65), 0, math.radians(38))), Euler((math.radians(75), 0, math.radians(-60))))


def in_view(fn):
    a, r = view3d()
    with bpy.context.temp_override(window=win(), area=a, region=r):
        return fn()


def rv3d():
    return view3d()[0].spaces.active.region_3d


def uvs():
    """vertex index -> UV (one per vertex: a projection has no seams)."""
    bm = bmesh.from_edit_mesh(C["ob"].data)
    layer = bm.loops.layers.uv.active
    return {lp.vert.index: tuple(lp[layer].uv) for f in bm.faces for lp in f.loops}


def points():
    return {v.index: C["ob"].matrix_world @ v.co for v in C["ob"].data.vertices}


def along(rotation):
    """U / V = right / up of ``rotation``, the longer side over 0-1, the shorter one centred."""
    m = rotation.to_matrix()
    flat = {i: (p.dot(m.col[0]), p.dot(m.col[1])) for i, p in points().items()}
    us, vs = zip(*flat.values())
    size = max(max(us) - min(us), max(vs) - min(vs))
    cu, cv = (max(us) + min(us)) / 2, (max(vs) + min(vs)) / 2
    return {i: ((u - cu) / size + 0.5, (v - cv) / size + 0.5) for i, (u, v) in flat.items()}


def same(a, b, tol=1e-3):
    return a.keys() == b.keys() and all(abs(p - q) < tol for k in a for p, q in zip(a[k], b[k]))


def aim(rotation):
    m = rotation.to_matrix().to_4x4()
    C["cam"].matrix_world = Matrix.Translation(m.to_3x3().col[2] * 12) @ m


def planar():
    basic = import_module(MODULE + ".operators.option_windows_basic")
    return in_view(lambda: basic._run_uv_planar(bpy.context, {"fit": "Bounding box", "project_from": "Camera"}))


@step
def s_setup():
    setup()
    load_maya_layout()


@step
def s_scene():
    in_view(lambda: bpy.ops.mesh.primitive_cube_add(size=2))
    C["ob"] = bpy.context.view_layer.objects.active
    C["ob"].scale = (2.0, 1.0, 0.5)
    cam = bpy.data.objects.new("shot", bpy.data.cameras.new("shot"))
    bpy.context.scene.collection.objects.link(cam)
    bpy.context.scene.camera = C["cam"] = cam
    aim(TURNS[0])
    rv3d().view_perspective = 'CAMERA'
    in_view(lambda: bpy.ops.object.mode_set(mode='EDIT'))
    in_view(lambda: bpy.ops.mesh.select_all(action='SELECT'))


@step
def s_through_camera():
    check("the view looks through the scene camera", rv3d().view_perspective == 'CAMERA')
    planar()
    check("Project from: Camera maps along the scene camera", same(uvs(), along(TURNS[0])))
    C["first"] = uvs()
    aim(TURNS[1])


@step
def s_moved_camera():
    planar()
    check("the camera moved: the projection follows it",
          same(uvs(), along(TURNS[1])) and not same(uvs(), C["first"]))
    in_view(lambda: bpy.ops.allset.menu_item(item="UV/Camera-based"))


@step
def s_camera_based():
    from bpy_extras.object_utils import world_to_camera_view
    sc = bpy.context.scene
    seen = {i: tuple(world_to_camera_view(sc, C["cam"], p))[:2] for i, p in points().items()}
    got = uvs()
    print("CAMERA-BASED", got, seen)
    check("UV > Camera-based maps what the camera sees, its frame = 0-1", same(got, seen, 5e-3))
    rv3d().view_perspective = 'ORTHO'
    rv3d().view_rotation = TURNS[0].to_quaternion()
    planar()
    check("out of the camera: along the view, at once", same(uvs(), along(TURNS[0])))


run()
