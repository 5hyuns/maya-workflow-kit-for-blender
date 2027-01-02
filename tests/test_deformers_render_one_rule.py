"""Shapes the kit works out from other objects at every frame: Bend, Twist and the other nonlinears on a NURBS surface,
a lattice or some CVs, Wire and Sculpt on a curve, a Lattice whose object moves, a Cluster on a moving curve, and the
Interp Type of an Orient / Parent constraint with two targets. An animation render, an Alembic and a USD export have
the shape the view shows at each frame, whichever frame the scene was at when they started, and the view keeps its
own. The deformed object's own keys (its place, its bevel, a shape key) count in the same frame. A keyed channel
changed by hand and not keyed yet keeps its value (``BY_HAND``).

``WANT`` holds one point of each object at frames 1, 6 and 11."""

import math
import os
import tempfile
from importlib import import_module

import bpy
from mathutils import Matrix, Vector

import kit
import test_deformer_attrs_one_rule as da

compat = import_module(kit.MODULE + ".compat")
cmds = import_module(kit.MODULE + ".command_line.cmds_shim")
constrain_multi = import_module(kit.MODULE + ".operators.constrain_multi")
constrain_interp = import_module(kit.MODULE + ".operators.constrain_interp")

FRAMES = (1, 6, 11)


# --- objects -------------------------------------------------------------------------------------------------

def _link(ob):
    bpy.context.scene.collection.objects.link(ob)
    bpy.context.view_layer.update()
    return ob


def _curve(name):
    cu = bpy.data.curves.new(name, 'CURVE')
    cu.dimensions, cu.bevel_depth, cu.bevel_resolution = '3D', 0.02, 0
    sp = cu.splines.new('NURBS')
    sp.points.add(3)
    for p, co in zip(sp.points, ((-1, 0, 0), (-.3, .1, 0), (.3, -.1, 0), (1, 0, 0)), strict=True):
        p.co = (*co, 1)
    sp.order_u, sp.use_endpoint_u = 3, True
    return _link(bpy.data.objects.new(name, cu))


def _surface(name):
    bpy.ops.surface.primitive_nurbs_surface_surface_add()
    ob = bpy.context.view_layer.objects.active
    ob.name = name
    return ob


def _mesh(name, size=1.0):
    me = bpy.data.meshes.new(name)
    n = 5
    me.from_pydata([((i / 2 - 1) * size, (j / 2 - 1) * size, 0.0) for j in range(n) for i in range(n)], [],
                   [(j * n + i, j * n + i + 1, (j + 1) * n + i + 1, (j + 1) * n + i)
                    for j in range(n - 1) for i in range(n - 1)])
    return _link(bpy.data.objects.new(name, me))


def _lattice(name):
    """A lattice; mesh ``name`` shows it."""
    lat = bpy.data.lattices.new(name + "Cage")
    lat.points_u = lat.points_v = lat.points_w = 3
    ob = _link(bpy.data.objects.new(name + "Cage", lat))
    ob.scale = (2.2, 2.2, 2.2)
    _mesh(name).modifiers.new("Cage", 'LATTICE').object = ob
    bpy.context.view_layer.update()
    return ob


def _place(name, at):
    ob = bpy.data.objects.new(name, None)
    ob.location = at
    return _link(ob)


# --- animation -----------------------------------------------------------------------------------------------

def _move(ob, by, turn=0.0):
    at = ob.location.copy()
    ob.rotation_mode = 'XYZ'
    z = ob.rotation_euler.z
    for frame, k in ((1, 0.0), (11, 1.0)):
        ob.location, ob.rotation_euler.z = at + Vector(by) * k, z + turn * k
        ob.keyframe_insert("location", frame=frame)
        ob.keyframe_insert("rotation_euler", frame=frame)


def _keyed(attr, first, last):
    for frame, value in ((1, first), (11, last)):
        bpy.context.scene.frame_set(frame)
        cmds.setAttr(attr, value)
        cmds.setKeyframe(attr)
    bpy.context.scene.frame_set(1)


def _made(run):
    """(deformer node, the objects it came with)"""
    objects = set(bpy.data.objects)
    nodes = {(o, m.name) for o in objects for m in o.modifiers}
    run()
    new = [m.name for o in objects for m in o.modifiers if (o, m.name) not in nodes]
    return min(new, key=len), [o for o in bpy.data.objects if o not in objects]


def _nonlinear(ob, comp, kind):
    node, new = _made(lambda: cmds.nonLinear(ob.name + comp, type=kind))
    new[0].rotation_euler.x = 0.9
    bpy.context.view_layer.update()
    return node, new[0]


# --- the scene ----------------------------------------------------------------------------------------------

def _twist_surface():
    node, _h = _nonlinear(_surface("twistSurface"), "", "twist")
    _keyed(node + ".endAngle", 0.0, 70.0)


def _bend_surface():
    node, h = _nonlinear(_surface("bendSurface"), "", "bend")
    cmds.setAttr(node + ".curvature", 70.0)
    _move(h, (.5, .3, .4), .6)


def _squash_surface():
    ob = _surface("squashSurface")
    node, h = _nonlinear(ob, "", "squash")
    cmds.setAttr(node + ".factor", 0.6)
    _move(h, (.5, .3, .4), .6)
    _move(ob, (0, 1, 0), .4)


def _flare_lattice():
    node, _h = _nonlinear(_lattice("flareLattice"), "", "flare")
    _keyed(node + ".endFlareX", 0.2, 1.8)


def _bend_lattice():
    ob = _lattice("bendLattice")
    node, _h = _nonlinear(ob, "", "bend")
    _keyed(node + ".curvature", 0.0, 70.0)
    _move(ob, (.3, 0, 0), .4)


def _sine_cvs():
    ob = _curve("sineCVs")
    node, _h = _nonlinear(ob, ".cv[1:2]", "sine")
    _keyed(node + ".amplitude", 0.0, 0.9)
    for frame, value in ((1, .02), (11, .2)):                # its own bevel
        ob.data.bevel_depth = value
        ob.data.keyframe_insert("bevel_depth", frame=frame)


def _twist_cvs():
    ob = _curve("twistCVs")
    _node, h = _nonlinear(ob, ".cv[1:2]", "twist")
    cmds.setAttr(_node + ".endAngle", 70.0)
    _move(h, (.5, .3, .4), .6)
    own = ob.shape_key_add(name="own", from_mix=False)       # a shape key of its own
    own.data[0].co.z += 1.0
    for frame, value in ((1, 0.0), (11, 1.0)):
        own.value = value
        own.keyframe_insert("value", frame=frame)


def _wire(name, comp):
    _curve(name)
    drive = _curve(name + "Drive")
    drive.data.bevel_depth = 0.0
    node, _new = _made(lambda: cmds.wire(name + comp, w=drive.name, dropoffDistance=(0, 2.0)))
    return node, drive


def _wire_curve():
    _node, drive = _wire("wireCurve", "")
    _move(drive, (0, .5, .3))


def _wire_cvs():
    _node, drive = _wire("wireCVs", ".cv[1:2]")
    p = drive.data.splines[0].points[1]
    for frame, y in ((1, .1), (11, .9)):
        p.co.y = y
        p.keyframe_insert("co", frame=frame)


def _sculpt_cvs():
    _curve("sculptCVs")
    _node, new = _made(lambda: cmds.sculpt("sculptCVs.cv[1:2]", maxDisplacement=0.5, dropoffDistance=2.0,
                                           objectCentered=True))
    _move(next(o for o in new if "rigin" not in o.name), (.4, .3, 0))


def _bent_ffd(ob, comp):
    _node, new = _made(lambda: cmds.lattice(ob.name + comp, dv=(3, 3, 2), oc=True))
    lat = next(o for o in new if o.type == 'LATTICE')
    for p in lat.data.points[9:]:
        p.co_deform.x += 0.6
    return _node, lat


def _ffd_moving(name, make, comp=""):
    ob = make(name)
    _bent_ffd(ob, comp)
    _move(ob, (.3, .2, .1), .3)


def _ffd_influence():
    node, lat = _bent_ffd(_mesh("ffdInfluence"), "")
    lat.data.points[4].co_deform.x += 0.6
    for frame, value in ((1, 2), (6, 3), (11, 2)):
        bpy.context.scene.frame_set(frame)
        cmds.setAttr(node + ".localInfluenceS", value)
        cmds.setKeyframe(node + ".localInfluenceS")


def _cluster_moving():
    ob = _curve("clusterCurve")
    da._pick(ob)
    _node, new = _made(bpy.ops.allset.cluster)
    cmds.setAttr(_node + ".envelope", 0.5)
    _move(new[0], (0, .5, .3), 1.2)
    _move(ob, (.5, .2, .1), .4)


def _interp(name, command, mode):
    a, b, ob = _place(name + "A", (0, 1, 0)), _place(name + "B", (1, 0, 0)), _mesh(name, 0.5)
    b.rotation_euler = (.3, .8, .2)
    bpy.context.view_layer.update()
    command(a.name, b.name, name)
    group = next(iter(constrain_multi._groups(ob)))
    constrain_interp.set_mode(bpy.context, ob, group, mode)
    _move(a, (.5, .3, .4), 1.8)


MAKE = {
    "twistSurface": _twist_surface,
    "bendSurface": _bend_surface,
    "squashSurface": _squash_surface,
    "flareLattice": _flare_lattice,
    "bendLattice": _bend_lattice,
    "sineCVs": _sine_cvs,
    "twistCVs": _twist_cvs,
    "wireCurve": _wire_curve,
    "wireCVs": _wire_cvs,
    "sculptCVs": _sculpt_cvs,
    "ffdMesh": lambda: _ffd_moving("ffdMesh", _mesh),
    "ffdSurface": lambda: _ffd_moving("ffdSurface", _surface),
    "ffdCVs": lambda: _ffd_moving("ffdCVs", _curve, ".cv[1:2]"),
    "ffdInfluence": _ffd_influence,
    "clusterCurve": _cluster_moving,
    "orientAverage": lambda: _interp("orientAverage", cmds.orientConstraint, constrain_interp.AVERAGE),
    "parentLongest": lambda: _interp("parentLongest", cmds.parentConstraint, constrain_interp.LONGEST),
}
WANT = {
    "twistSurface": ((-0.167, -0.167, 0.892), (-0.105, -0.136, 0.931), (-0.025, -0.117, 0.954)),
    "bendSurface": ((0.038, -0.231, 0.943), (0.064, -0.32, 1.063), (-0.165, -0.169, 0.894)),
    "squashSurface": ((-0.112, -0.387, 0.976), (-0.023, 0.31, 0.782), (-0.144, 0.968, 0.58)),
    "flareLattice": ((0.27, -0.5, 0.0), (0.5, -0.5, 0.0), (0.73, -0.5, 0.0)),
    "bendLattice": ((0.5, -0.5, 0.0), (0.702, -0.449, -0.041), (0.819, -0.376, -0.099)),
    "sineCVs": ((-0.228, 0.043, 0.02), (-0.271, 0.043, 0.11), (-0.313, 0.043, 0.2)),
    "twistCVs": ((-0.217, 0.066, 0.05), (-0.288, 0.082, 0.137), (-0.264, 0.051, 0.154)),
    "wireCurve": ((-0.228, 0.043, 0.02), (-0.228, 0.293, 0.17), (-0.228, 0.543, 0.32)),
    "wireCVs": ((-0.228, 0.043, 0.02), (-0.234, 0.236, 0.02), (-0.239, 0.43, 0.02)),
    "sculptCVs": ((-0.712, 0.204, 0.02), (0.078, 0.894, 0.02), (0.573, 1.162, 0.02)),
    "ffdMesh": ((0.8, -0.5, 0.0), (0.719, -0.32, 0.05), (0.925, -0.13, 0.1)),
    "ffdSurface": ((1.439, -0.167, 0.892), (0.014, -0.09, 0.942), (0.199, -0.008, 0.992)),
    "ffdCVs": ((0.012, 0.043, 0.02), (-0.082, 0.109, 0.07), (0.069, 0.174, 0.12)),
    "ffdInfluence": ((0.8, -0.5, 0.0), (0.8, -0.5, 0.0), (0.8, -0.5, 0.0)),
    "clusterCurve": ((-0.228, 0.043, 0.02), (-0.102, 0.126, 0.12), (0.06, 0.216, 0.22)),
    "orientAverage": ((0.232, -0.235, -0.125), (0.309, -0.098, -0.141), (0.311, 0.059, -0.157)),
    "parentLongest": ((0.18, 0.383, 0.096), (0.323, 0.638, 0.274), (0.4, 0.642, 0.249)),
}


def build(start):
    """Every object of ``MAKE`` in one scene, at frame ``start``."""
    da._clean()
    for action in list(bpy.data.actions):
        bpy.data.actions.remove(action)
    scene = bpy.context.scene
    scene.frame_set(1)
    for name, make in MAKE.items():
        make()
        assert name in bpy.data.objects, name
        scene.frame_set(1)
    scene.frame_start, scene.frame_end, scene.frame_step = 1, 11, 5
    scene.camera = _link(bpy.data.objects.new("cam", bpy.data.cameras.new("cam")))
    r = scene.render
    r.resolution_x = r.resolution_y = 16
    r.filepath = os.path.join(tempfile.mkdtemp(), "a_")
    scene.frame_set(start)


def shapes(depsgraph):
    """{object: the points it is drawn with (world)}"""
    out = {}
    for i in depsgraph.object_instances:
        if i.object.type == 'MESH' and i.object.name in MAKE:
            out.setdefault(i.object.name, []).extend(i.matrix_world @ v.co for v in i.object.data.vertices)
    return out


def view():
    return shapes(bpy.context.evaluated_depsgraph_get())


def differ(got, want, tol=1e-3):
    """{object: how far its points are off}, only those that are."""
    out = {}
    for name in MAKE:
        a, b = got.get(name, ()), want[name]
        d = max((p - q).length for p, q in zip(a, b)) if len(a) == len(b) else math.inf
        if not d <= tol:
            out[name] = round(d, 4)
    return out


def view_frames():
    scene = bpy.context.scene
    now, out = scene.frame_current, {}
    for frame in FRAMES:
        scene.frame_set(frame)
        out[frame] = view()
    scene.frame_set(now)
    return out


class ReadEngine(bpy.types.RenderEngine):
    """Keeps the points of every frame it is given to render."""
    bl_idname = "ALLSET_TEST_POINTS"
    bl_label = "Points"
    got = {}
    pause, stop_at, at = 0.0, None, None

    def render(self, depsgraph):
        import time
        frame = ReadEngine.at = depsgraph.scene.frame_current
        time.sleep(self.pause)
        ReadEngine.got[frame] = shapes(depsgraph)
        if frame == self.stop_at:
            self.report({'ERROR'}, "stopped")


def _point(points):
    return tuple(round(c, 3) + 0.0 for c in points[len(points) // 3])


def _started():
    for start in (6, 11, 1):
        build(start)
        want = view_frames()
        assert not differ(view(), want[start]), (start, "before")
        yield start, want
        assert not differ(view(), want[start]), (start, "the view keeps its frame")
        got = view_frames()
        for frame in FRAMES:
            assert not differ(got[frame], want[frame]), (start, frame, "the view, after")


def test_the_view():
    build(1)
    got = view_frames()
    table = {name: tuple(_point(got[f][name]) for f in FRAMES) for name in MAKE}
    for name, row in table.items():
        print(f'    "{name}": {row},', flush=True)
    for name, row in WANT.items():
        far = [(Vector(a) - Vector(b)).length for a, b in zip(table[name], row, strict=True)]
        assert max(far) < 0.002, (name, table[name], row)
    assert set(WANT) == set(MAKE)


def test_a_lattice_moves_nothing_while_it_is_not_bent():
    """The object goes out of the lattice's box: every point keeps its place on it."""
    for make, comp in ((_mesh, ""), (_surface, ""), (_curve, ""), (_curve, ".cv[1:2]")):
        da._clean()
        bpy.context.scene.frame_set(1)
        MAKE["plain"] = None
        try:
            ob = make("plain")
            before = view()["plain"]
            cmds.lattice("plain" + comp, dv=(3, 3, 2), oc=True)
            _move(ob, (1.5, .3, .4), .6)
            got = view_frames()
        finally:
            del MAKE["plain"]
        for frame, k in zip(FRAMES, (0.0, 0.5, 1.0), strict=True):
            m = Matrix.Translation(Vector((1.5, .3, .4)) * k) @ Matrix.Rotation(.6 * k, 4, 'Z')
            far = max((m @ p - q).length for p, q in zip(before, got[frame]["plain"], strict=True))
            assert far < 1e-4, (make.__name__, comp, frame, far)


def test_an_animation_render():
    bpy.utils.register_class(ReadEngine)
    engine = bpy.context.scene.render.engine
    try:
        for start, want in _started():
            for stop in (None, 6):
                bpy.context.scene.render.engine = ReadEngine.bl_idname
                ReadEngine.got, ReadEngine.stop_at = {}, stop
                try:
                    bpy.ops.render.render(animation=True)
                except RuntimeError as ex:
                    assert stop and "stopped" in str(ex), ex
                frames = [f for f in FRAMES if stop is None or f <= stop]
                off = {f: differ(ReadEngine.got[f], want[f]) for f in frames}
                assert not any(off.values()), (start, stop, off)
                assert not differ(view(), want[start]), (start, stop, "the view keeps its frame")
    finally:
        bpy.context.scene.render.engine = engine
        ReadEngine.stop_at = None
        bpy.utils.unregister_class(ReadEngine)


def _bounds(points):
    return [f(p[i] for p in points) for i in range(3) for f in (min, max)]


def _same(got, want, names, what):
    """(An export can order the points otherwise: the box around them.)"""
    off = {}
    for name in names:
        d = max(abs(a - b) for a, b in zip(_bounds(got[name]), _bounds(want[name]), strict=True))
        if d > 1e-3:
            off[name] = round(d, 4)
    assert not off, (what, off)


def _alembic():
    path = os.path.join(tempfile.mkdtemp(), "a.abc")
    bpy.ops.wm.alembic_export(filepath=path, start=1, end=11, curves_as_mesh=True)
    return path


def _in_alembic(path):
    """{frame: {object: its points in the file}}"""
    start, out = bpy.context.scene.frame_current, {}
    before = set(bpy.data.objects)
    bpy.ops.wm.alembic_import(filepath=path, set_frame_range=False)
    new = [o for o in bpy.data.objects if o not in before]
    for frame in FRAMES:
        bpy.context.scene.frame_set(frame)
        depsgraph, got = bpy.context.evaluated_depsgraph_get(), out.setdefault(frame, {})
        for ob in new:
            if ob.type == 'MESH':
                ev = ob.evaluated_get(depsgraph)
                got[ob.name.split(".")[0]] = [ev.matrix_world @ v.co for v in ev.data.vertices]
    for ob in new:
        bpy.data.objects.remove(ob)
    bpy.context.scene.frame_set(start)
    return out


def _usd():
    path = os.path.join(tempfile.mkdtemp(), "a.usdc")
    bpy.ops.wm.usd_export(filepath=path, export_animation=True)
    return path


def _in_usd(path):
    from pxr import Usd, UsdGeom
    stage, out = Usd.Stage.Open(path), {}
    for frame in FRAMES:
        got = out.setdefault(frame, {})
        for prim in stage.Traverse():
            if prim.IsA(UsdGeom.PointBased):
                m = UsdGeom.Xformable(prim).ComputeLocalToWorldTransform(frame)
                name = next((p for p in str(prim.GetPath()).split("/") if p in MAKE), None)
                if name is not None:
                    pts = UsdGeom.PointBased(prim).GetPointsAttr().Get(frame)
                    got[name] = [tuple(m.Transform(p)) for p in pts]
    return out


# a NURBS surface comes back from Alembic as an Empty (Blender's importer), a curve goes to USD as its CVs without any
# modifier (Blender's exporter)
EXPORTS = {"alembic": (_alembic, _in_alembic, "Surface"), "usd": (_usd, _in_usd, ("CVs", "Curve"))}


def _an_export(kind):
    write, read, but = EXPORTS[kind]
    names = [n for n in MAKE if not n.endswith(but)]
    for start, want in _started():
        path = write()
        assert not differ(view(), want[start]), (start, "the view keeps its frame")
        got = read(path)
        for frame in FRAMES:
            _same(got[frame], want[frame], names, (start, frame))


def test_an_alembic_export():
    _an_export("alembic")


def test_a_usd_export():
    _an_export("usd")


# --- a keyed channel changed by hand, not keyed yet ----------------------------------------------------------

BY_HAND = {                     # object: (channel, value)
    "squashSurface": ("location.x", 5.0),
    "bendLatticeCage": ("location.x", 5.0),
    "ffdMesh": ("location.x", 5.0),
    "ffdSurface": ("rotation_euler.z", 1.5),
    "ffdCVs": ("location.z", -2.0),
    "clusterCurve": ("location.x", 5.0),
    "sineCVs": ("data.bevel_depth", 0.35),
    "twistCVs": ('data.shape_keys.key_blocks["own"].value', 0.9),
    "ffdInfluence": ('["note"]', 7.0),
    "wireCurve": ("display_type", 'WIRE'),
    "rig": ('pose.bones["one"].location.x', 5.0),
}


def _set(name, value=None):
    path = BY_HAND[name][0]
    ob = bpy.data.objects[name]
    if path.startswith("["):
        ob["note"] = value
        return
    at, _dot, attr = path.rpartition(".")
    setattr(ob.path_resolve(at) if at else ob, attr, value)


def by_hand():
    """Every channel of ``BY_HAND`` gets its value; the view shows it. """
    ob, wire = bpy.data.objects["ffdInfluence"], bpy.data.objects["wireCurve"]
    rig = _link(bpy.data.objects.new("rig", bpy.data.armatures.new("rig")))
    bpy.context.view_layer.objects.active = rig
    bpy.ops.object.mode_set(mode='EDIT')
    rig.data.edit_bones.new("one").tail = (0, 0, 1)
    bpy.ops.object.mode_set(mode='OBJECT')
    for frame, value, shown in ((1, 0.0, 'TEXTURED'), (11, 1.0, 'SOLID')):
        ob["note"], wire.display_type = value, shown
        rig.pose.bones["one"].location.x = value
        ob.keyframe_insert('["note"]', frame=frame)
        wire.keyframe_insert("display_type", frame=frame)
        rig.pose.bones["one"].keyframe_insert("location", frame=frame)
    scene = bpy.context.scene
    scene.frame_set(scene.frame_current)
    for name, (_path, value) in BY_HAND.items():
        _set(name, value)
    for ob in bpy.data.objects:
        ob.update_tag()
    bpy.context.view_layer.update()


def lost():
    """{object: the value it has now}, those that lost the one set by hand."""
    out = {}
    for name, (path, value) in BY_HAND.items():
        have = bpy.data.objects[name].path_resolve(path)
        if have != value and not (isinstance(have, float) and abs(have - value) < 1e-5):
            out[name] = have
    return out


def _hand_scene(start):
    """The shapes at each frame before the hand; the scene has the values set by hand."""
    build(start)
    want = view_frames()
    by_hand()
    assert not lost(), lost()
    return want, view()


def _kept(shown, what):
    assert not lost(), (what, lost())
    assert not differ(view(), shown), (what, "the view", differ(view(), shown))


def test_a_value_set_by_hand_stays_after_an_export():
    """The file has the shapes of the keys, the scene keeps the values."""
    for kind, (write, read, but) in EXPORTS.items():
        for start in (6, 1):
            want, shown = _hand_scene(start)
            for again in range(2):
                path = write()
                _kept(shown, (kind, start, again))
            got = read(path)
            for frame in FRAMES:
                _same(got[frame], want[frame], [n for n in MAKE if not n.endswith(but)], (kind, start, frame))


def test_a_value_set_by_hand_stays_after_a_render():
    bpy.utils.register_class(ReadEngine)
    engine = bpy.context.scene.render.engine
    try:
        for animation, stop in ((False, None), (True, None), (True, 6)):
            want, shown = _hand_scene(6)
            bpy.context.scene.render.engine = ReadEngine.bl_idname
            ReadEngine.got, ReadEngine.stop_at = {}, stop
            try:
                bpy.ops.render.render(animation=animation)
            except RuntimeError as ex:
                assert stop and "stopped" in str(ex), ex
            gone = set(lost()) - {"wireCurve", "ffdInfluence", "rig"}      # Blender itself reads the keys of all
            assert not gone, (animation, stop, lost())
            for frame, shapes_ in ReadEngine.got.items():
                off = differ(shapes_, want[frame])
                assert not off, (animation, stop, frame, off)
    finally:
        bpy.context.scene.render.engine = engine
        ReadEngine.stop_at = None
        bpy.utils.unregister_class(ReadEngine)


def _location(name="ffdMesh"):
    return round(bpy.data.objects[name].location.x, 3)


def test_a_file_saved_right_after_an_export_has_the_value():
    _hand_scene(6)
    _alembic()
    path = os.path.join(tempfile.mkdtemp(), "a.blend")
    bpy.ops.wm.save_as_mainfile(filepath=path, copy=True)
    with bpy.data.libraries.load(path) as (_have, get):
        get.objects = ["ffdMesh"]
    ob = get.objects[0]
    assert abs(ob.location.x - 5.0) < 1e-5, ob.location.x
    bpy.data.objects.remove(ob)


def test_an_export_makes_no_key():
    auto_key = import_module(kit.MODULE + ".operators.auto_key")
    scene = bpy.context.scene
    before = scene.tool_settings.use_keyframe_insert_auto
    _hand_scene(6)
    try:
        scene.tool_settings.use_keyframe_insert_auto = True
        bpy.context.view_layer.update()
        auto_key._flush()
        keys = {a.name: [len(f.keyframe_points) for f in compat.action_fcurves(a)] for a in bpy.data.actions}
        _alembic()
        auto_key._flush()
        now = {a.name: [len(f.keyframe_points) for f in compat.action_fcurves(a)] for a in bpy.data.actions}
        assert now == keys and not lost(), lost()
    finally:
        scene.tool_settings.use_keyframe_insert_auto = before


def test_another_frame_has_the_keys():
    """The value set by hand goes when the user goes to another frame, as without an export."""
    _hand_scene(6)
    _alembic()
    scene = bpy.context.scene
    scene.frame_set(7)
    scene.frame_set(6)
    assert _location() == 0.15, _location()
    bpy.data.objects["ffdMesh"].location.x = 5.0
    bpy.context.view_layer.update()
    _usd()
    bpy.data.objects["ffdMesh"].location.x = 4.0                    # by hand again
    bpy.context.view_layer.update()
    assert _location() == 4.0, _location()
    _alembic()
    assert _location() == 4.0, _location()
    bpy.ops.object.select_all(action='DESELECT')
    da._clean()                                                     # an export that writes nothing
    ob = _mesh("ffdMesh")
    _move(ob, (1, 0, 0))
    ob.modifiers.new("Cage", 'LATTICE')
    ob.location.x = 5.0
    bpy.context.view_layer.update()
    _alembic()
    ob.location.x = 7.0
    bpy.context.view_layer.update()
    assert _location() == 7.0, _location()


def test_an_object_in_two_scenes():
    want, shown = _hand_scene(6)
    other = bpy.data.scenes.new("other")
    try:
        for name in MAKE:
            other.collection.objects.link(bpy.data.objects[name])
        other.frame_set(3)
        _set("ffdMesh", 5.0)
        for name, (_path, value) in BY_HAND.items():
            _set(name, value)
        bpy.context.view_layer.update()
        _alembic()
        _kept(shown, "two scenes")
        got = view_frames()
        for frame in FRAMES:
            assert not differ(got[frame], want[frame]), (frame, differ(got[frame], want[frame]))
    finally:
        bpy.data.scenes.remove(other)


# --- nothing changed by hand: layers, tracks, drivers, Stepped Preview ---------------------------------------

def _some():
    return [bpy.data.objects[n] for n in ("ffdMesh", "clusterCurve")]


def _layer(keys=True):
    scene = bpy.context.scene
    da._pick(*_some())
    bpy.ops.allset.anim_layer_create(from_selected=True)
    if keys:
        for frame, value in ((1, 0.0), (11, 1.0)):
            scene.frame_set(frame)
            for ob in _some():
                ob.location.z = value
                cmds.setKeyframe(ob.name + ".ty")


def _track():
    for ob in _some():
        ob.animation_data.nla_tracks.new()


def _influence():
    for ob in _some():
        ob.animation_data.action_influence = 0.5


def _driver():
    bpy.data.objects["sineCVs"].data.driver_add("bevel_depth").driver.expression = "frame * 0.03"
    keys = bpy.data.objects["twistCVs"].data.shape_keys
    keys.driver_add('key_blocks["own"].value').driver.expression = "1 - frame * 0.05"


def _driver_on_one_axis():
    """Translate X from a driver, Translate Y and Z keyed."""
    for ob in _some():
        ob.driver_add("location", 0).driver.expression = "frame * 0.1"


# open: {Blender version: {row: why}}
OPEN = {(5, 2): {"driver on one axis": "Blender now and then gives handlers the other axes of another frame, also "
                                       "without the kit"}}


def _overshoot():
    act = bpy.data.objects["twistCVs"].data.shape_keys
    for fc in compat.id_fcurves(act):
        if "own" in fc.data_path:
            for p in fc.keyframe_points:
                p.co.y *= 1.5
                p.interpolation = 'BACK'


UNTOUCHED = {
    "layer": _layer,
    "empty layer": lambda: _layer(False),
    "empty track": _track,
    "influence": _influence,
    "driver": _driver,
    "shape key past its range": _overshoot,
    "stepped preview": lambda: setattr(bpy.context.scene, "allset_stepped_preview", True),
}


def settled():
    """The view after one more update: the deformers follow the values Stepped Preview shows from then on."""
    for ob in bpy.data.objects:
        ob.update_tag()
    bpy.context.view_layer.update()
    return view()


def test_an_export_of_animation_nobody_touched():
    """Every object has each frame's own shape in the file (Stepped Preview is only for the view); the view stays."""
    _exported(UNTOUCHED)


def test_an_export_with_a_driver_on_one_axis():
    name = "driver on one axis"
    why = OPEN.get(tuple(bpy.app.version[:2]), {}).get(name)
    if why:
        raise kit.Skip(f"open: {name}: {why}")
    _exported({name: _driver_on_one_axis})


def _exported(changes):
    for name, change in changes.items():
        for kind, (write, read, but) in EXPORTS.items():
            build(6)
            want = view_frames()
            change()
            bpy.context.scene.frame_set(6)
            shown = settled()
            try:
                if name != "stepped preview":
                    want = view_frames()
                path = write()
                assert not differ(view(), shown), (name, kind, "the view", differ(view(), shown))
            finally:
                bpy.context.scene.allset_stepped_preview = False
            got = read(path)
            for frame in FRAMES:
                _same(got[frame], want[frame], [n for n in MAKE if not n.endswith(but)], (name, kind, frame))


def test_a_value_set_by_hand_on_a_layer_stays():
    for name in ("layer", "empty track", "influence", "stepped preview"):
        for write, _read, _but in EXPORTS.values():
            build(6)
            UNTOUCHED[name]()
            bpy.context.scene.frame_set(6)
            for ob in _some():
                ob.location.x = 5.0
            shown = settled()
            try:
                write()
                assert all(abs(ob.location.x - 5.0) < 1e-5 for ob in _some()), (name, [o.location.x for o in _some()])
                assert not differ(view(), shown), (name, differ(view(), shown))
            finally:
                bpy.context.scene.allset_stepped_preview = False
