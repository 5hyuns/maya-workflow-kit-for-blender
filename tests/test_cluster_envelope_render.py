"""A cluster on a curve, a NURBS surface or a lattice in an animation render, an Alembic and a USD export: every frame
has the shape the view shows at that frame, whichever frame the scene was at when the render or the export started.

The line runs from (-1, 0, 0) to (1, 0, 0). ``SCENES`` holds, for frames 1, 6 and 11, the line's angle in degrees and
its middle (x, y)."""

import math
import os
import tempfile
from importlib import import_module

import bpy
import numpy as np
from mathutils import Vector

import kit
import test_deformer_attrs_one_rule as da

cmds = import_module(kit.MODULE + ".command_line.cmds_shim")
pivot = import_module(kit.MODULE + ".operators.pivot")

FRAMES = (1, 6, 11)
KINDS = ("curve", "surface", "lattice")
WIDTH = 0.05


def _turn(handle, env):
    cmds.setAttr("cluster1.envelope", env)
    for frame, angle in ((1, 0.0), (11, 80.0)):
        handle.rotation_euler.z = math.radians(angle)
        handle.keyframe_insert("rotation_euler", frame=frame)


def _keyed(first, last):
    for frame, value in ((1, first), (11, last)):
        bpy.context.scene.frame_set(frame)
        cmds.setAttr("cluster1.envelope", value)
        cmds.setKeyframe("cluster1.envelope")


def _move(handle):
    cmds.setAttr("cluster1.envelope", 1.5)
    for frame, y in ((1, 0.0), (11, 1.0)):
        handle.location.y = y
        handle.keyframe_insert("location", frame=frame)


def _keyed_move(handle):
    handle.location.y = 1.0
    _keyed(0.0, 2.0)


def _keyed_turn(handle):
    handle.rotation_euler.z = math.radians(80.0)
    _keyed(0.25, 0.75)


def _pivot_turn(handle):
    pivot.match_pivot(handle, Vector((1.0, 0.0, 0.0)))
    _turn(handle, 0.5)


STILL = (0.0, 0.0)
SCENES = {
    "Envelope 0.5, turned 0 to 80": (lambda h: _turn(h, 0.5), [(0, STILL), (20, STILL), (40, STILL)]),
    "Envelope 1.5, moved 0 to 1": (_move, [(0, STILL), (0, (0, 0.75)), (0, (0, 1.5))]),
    "Envelope keyed 0 to 2, moved 1": (_keyed_move, [(0, STILL), (0, (0, 1)), (0, (0, 2))]),
    "Envelope keyed 0.25 to 0.75, turned 80": (_keyed_turn, [(20, STILL), (40, STILL), (60, STILL)]),
    "Envelope 0.5, pivot on an end, turned 0 to 80": (
        _pivot_turn, [(0, STILL), (20, (0.0603, -0.3420)), (40, (0.2340, -0.6428))]),
}


def _strip(name):
    me = bpy.data.meshes.new(name)
    me.from_pydata([(-1, -WIDTH, 0), (1, -WIDTH, 0), (1, WIDTH, 0), (-1, WIDTH, 0)], [], [(0, 1, 2, 3)])
    return bpy.data.objects.new(name, me)


def _scene(kind, make, start):
    """The clustered line; returns the object that shows it."""
    da._clean()
    for action in list(bpy.data.actions):
        bpy.data.actions.remove(action)
    scene = bpy.context.scene
    scene.frame_start, scene.frame_end, scene.frame_step = 1, 11, 5
    scene.frame_set(1)
    if kind == "lattice":
        lat = bpy.data.lattices.new("line")
        lat.points_u, lat.points_v, lat.points_w = 2, 1, 1
        lat.interpolation_type_u = 'KEY_LINEAR'
        for p, x in zip(lat.points, (-1.0, 1.0), strict=True):
            p.co_deform = (x, 0.0, 0.0)
        ob = bpy.data.objects.new("line", lat)
        shown = _strip("strip")
        shown.modifiers.new("Lattice", 'LATTICE').object = ob
        # the lattice's own box is 1 wide: scaled so that its two points are the strip's ends
        for p, x in zip(lat.points, (-0.5, 0.5), strict=True):
            p.co_deform = (x, 0.0, 0.0)
        ob.scale = (2.0, 2.0, 2.0)
        scene.collection.objects.link(shown)
    else:
        if kind == "curve":
            cu = bpy.data.curves.new("line", 'CURVE')
            cu.dimensions = '3D'
            cu.bevel_depth, cu.bevel_resolution = WIDTH, 0
            sp = cu.splines.new('POLY')
            sp.points.add(1)
            for p, x in zip(sp.points, (-1.0, 1.0), strict=True):
                p.co = (x, 0.0, 0.0, 1.0)
            ob = bpy.data.objects.new("line", cu)
            scene.collection.objects.link(ob)
        else:
            bpy.ops.surface.primitive_nurbs_surface_surface_add()
            ob = bpy.context.view_layer.objects.active
            sp = ob.data.splines[0]
            sp.order_u = sp.order_v = 2
            sp.use_endpoint_u = sp.use_endpoint_v = True
            n = sp.point_count_u
            for i, p in enumerate(sp.points):
                p.co = (-1.0 + 2.0 * (i % n) / (n - 1), WIDTH * (2.0 * (i // n) / (len(sp.points) // n - 1) - 1.0),
                        0.0, 1.0)
        shown = ob
    if kind == "lattice":
        scene.collection.objects.link(ob)
    da._pick(ob)
    assert bpy.ops.allset.cluster() == {'FINISHED'}
    bpy.context.view_layer.update()
    make(bpy.data.objects["cluster1Handle"])
    scene.frame_set(start)
    return shown


def _line(points, weights=None):
    """(angle, middle) of a long thin shape."""
    p = np.asarray(points, dtype=float)[:, :2]
    w = np.ones(len(p)) if weights is None else np.asarray(weights, dtype=float)
    c = (p * w[:, None]).sum(0) / w.sum()
    x, y = (p - c).T
    angle = 0.5 * math.atan2(2.0 * (w * x * y).sum(), (w * (x * x - y * y)).sum())
    return math.degrees(angle), tuple(c)


def _shown(ob):
    ev = ob.evaluated_get(bpy.context.evaluated_depsgraph_get())
    me = ev.to_mesh()
    out = _line([ev.matrix_world @ v.co for v in me.vertices])
    ev.to_mesh_clear()
    return out


def _check(got, want, what, angle=0.1, at=0.001):
    bad = [(g, w) for g, w in zip(got, want, strict=True)
           if abs(g[0] - w[0]) > angle or max(abs(a - b) for a, b in zip(g[1], w[1])) > at]
    assert not bad, (what, got)


def _view(ob, want, what):
    """The view at each frame, then back: also what the render or the export left behind."""
    now = bpy.context.scene.frame_current
    bpy.context.view_layer.update()
    _check([_shown(ob)], [want[FRAMES.index(now)]], (what, "the view at the frame the scene is at"))
    got = []
    for frame in FRAMES:
        bpy.context.scene.frame_set(frame)
        got.append(_shown(ob))
    bpy.context.scene.frame_set(now)
    _check(got, want, (what, "view"))


def _each(kinds=KINDS):
    for kind in kinds:
        for name, (make, want) in SCENES.items():
            for start in (11, 6):
                ob = _scene(kind, make, start)
                what = f"{kind}, {name}, started at {start}"
                _view(ob, want, what)
                yield ob, want, what
                _view(ob, want, what + ", after")


SIZE, ACROSS = 96, 6.0


def _camera():
    scene = bpy.context.scene
    cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
    scene.collection.objects.link(cam)
    cam.location.z = 10.0
    cam.data.type, cam.data.ortho_scale = 'ORTHO', ACROSS
    scene.camera = cam
    r = scene.render
    r.engine = 'CYCLES'
    scene.cycles.samples, scene.cycles.device, scene.cycles.use_denoising = 1, 'CPU', False
    r.resolution_x = r.resolution_y = SIZE
    r.resolution_percentage, r.film_transparent = 100, True
    r.image_settings.file_format, r.image_settings.color_mode = 'PNG', 'RGBA'


def _picture(path):
    im = bpy.data.images.load(path)
    alpha = np.array(im.pixels[:]).reshape(SIZE, SIZE, 4)[:, :, 3]
    bpy.data.images.remove(im)
    ys, xs = np.nonzero(alpha > 0.0)
    at = (np.stack([xs, ys], 1) + 0.5) / SIZE * ACROSS - ACROSS / 2.0
    return _line(at, alpha[ys, xs])


def test_an_animation_render():
    for _ob, want, what in _each():
        _camera()
        folder = tempfile.mkdtemp()
        bpy.context.scene.render.filepath = os.path.join(folder, "a_")
        bpy.ops.render.render(animation=True)
        got = [_picture(os.path.join(folder, f"a_{f:04d}.png")) for f in FRAMES]
        print("RENDER", what, [(round(a, 1), tuple(round(float(v), 2) for v in c)) for a, c in got], flush=True)
        _check(got, want, what, 1.0, 0.03)


def test_an_alembic_export():
    """(A NURBS surface comes back from Alembic as an Empty: Blender's importer.)"""
    for _ob, want, what in _each(("curve", "lattice")):
        path = os.path.join(tempfile.mkdtemp(), "a.abc")
        bpy.ops.wm.alembic_export(filepath=path, start=1, end=11, curves_as_mesh=True)
        now, before = bpy.context.scene.frame_current, set(bpy.data.objects)
        bpy.ops.wm.alembic_import(filepath=path, set_frame_range=False)
        new = [o for o in bpy.data.objects if o not in before]
        got = []
        for frame in FRAMES:
            bpy.context.scene.frame_set(frame)
            pts = []
            for o in new:
                if o.type == 'MESH':
                    ev = o.evaluated_get(bpy.context.evaluated_depsgraph_get())
                    pts += [ev.matrix_world @ v.co for v in ev.to_mesh().vertices]
                    ev.to_mesh_clear()
            got.append(_line(pts))
        print("ABC", what, [(round(a, 2), tuple(round(float(v), 3) for v in c)) for a, c in got],
              flush=True)
        for o in new:
            bpy.data.objects.remove(o)
        bpy.context.scene.frame_set(now)
        _check(got, want, what)


def test_a_usd_export():
    """(A curve goes to USD as its CVs without any modifier: Blender's exporter.)"""
    from pxr import Usd, UsdGeom
    for _ob, want, what in _each(("surface", "lattice")):
        path = os.path.join(tempfile.mkdtemp(), "a.usdc")
        bpy.ops.wm.usd_export(filepath=path, export_animation=True)
        stage = Usd.Stage.Open(path)
        got = []
        for frame in FRAMES:
            pts = []
            for prim in stage.Traverse():
                if prim.IsA(UsdGeom.PointBased):
                    m = UsdGeom.Xformable(prim).ComputeLocalToWorldTransform(frame)
                    pts += [tuple(m.Transform(p)) for p in UsdGeom.PointBased(prim).GetPointsAttr().Get(frame)]
            got.append(_line(pts))
        print("USD", what, [(round(a, 2), tuple(round(float(v), 3) for v in c)) for a, c in got], flush=True)
        _check(got, want, what)
