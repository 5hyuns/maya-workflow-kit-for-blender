"""ShrinkWrap projections and Proximity Wrap drivers like Maya, from every entry (the point rule in one node,
operators/shrink_wrap_nodes.py; the proximityWrap driver in operators/deformers.proximity_add_driver):
- Toward Inner Object (no inner object) and Toward Center: the centre is the world origin, not the deformed object's
  pivot or its bounding box; Toward Center with Bounding Box Center on: the centre of the target's bounding box.
- Vertex Normals: along minus the point's normal (the average of its faces' normals); Reverse: along the normal;
  Bidirectional: the nearer place.
- Toward the centre, Reverse alone moves a point only where the ray away from the centre meets the target;
  Bidirectional gives the nearer place.
- Offset: from the place reached, along the target's surface normal; Target Inflation: the target grown by that much;
  both together.
- Parallel To Axes: +axis for each axis on; Reverse: -axis; Bidirectional: both; a point inside the target moves to
  where the ray leaves it.
- A change of Projection / Along / Reverse / Bidirectional / Bounding Box Center on an existing node (Channel Box,
  Attribute Editor) moves its points the same as a new node made with those values.
- Proximity Wrap: the Attribute Editor's Manage Drivers > Add Selected as Driver gives the node its driver; the
  points move by the driver's transform right away and follow it; Remove Selected as Driver takes it off. Deform >
  Proximity Wrap with the driver picked last gives the same points."""

import math
import types
from importlib import import_module

import bpy
from mathutils import Vector

import kit
import test_shrink_wrap_one_rule as t

ae_nodes = import_module(kit.MODULE + ".ui.ae_nodes")
ae_rows = import_module(kit.MODULE + ".ui.ae_rows")
ae_menus = import_module(kit.MODULE + ".ui.ae_menus")
cb = import_module(kit.MODULE + ".ui.channel_box")
cb_inputs = import_module(kit.MODULE + ".ui.cb_inputs")
deformers = import_module(kit.MODULE + ".operators.deformers")
sw_nodes = import_module(kit.MODULE + ".operators.shrink_wrap_nodes")
units = import_module(kit.MODULE + ".operators.units")
ow = t.ow

ORIGIN = Vector()
NORMAL_TOL = 0.015       # a flat face's normal against the sphere's


def _hit_sphere(p, d, s, r, length=None):
    """The first place along the ray p + t d (t > 0, up to ``length``) on the sphere (centre s, radius r), else
    None; (place, t)."""
    d = d.normalized()
    f = p - s
    b, k = f.dot(d), f.dot(f) - r * r
    disc = b * b - k
    if disc < 0.0:
        return None
    q = math.sqrt(disc)
    for tt in (-b - q, -b + q):
        if tt > 1e-7 and (length is None or tt <= length + 1e-7):
            return p + d * tt, tt
    return None


def _nearest(p, rays, s, r):
    """The nearest place over ``rays`` [(direction, length or None)], else p."""
    hits = [h for h in (_hit_sphere(p, d, s, r, n) for d, n in rays) if h is not None]
    return min(hits, key=lambda h: h[1])[0] if hits else p


def _toward(p, c, s, r, reverse=False, bidirectional=False):
    d = c - p
    if d.length < 1e-12:
        return p
    rays = []
    if bidirectional or not reverse:
        rays.append((d, d.length))
    if bidirectional or reverse:
        rays.append((-d, None))
    return _nearest(p, rays, s, r)


def _box(values):
    """Deform > ShrinkWrap option box with these values (the start values for the others)."""
    t._run_box(values)


def _scene(cube=3.0, radius=1.0, at=(0.0, 0.0, 0.0), cube_at=(0.0, 0.0, 0.0)):
    t._fresh()
    ob, sph = t._cube(cube), t._sphere(radius)
    ob.location, sph.location = cube_at, at
    bpy.context.view_layer.update()
    return ob, sph, t._world(ob)


def _made(values, spin=0.0, **scene):
    ob, sph, rest = _scene(**scene)
    sph.rotation_euler.z = spin
    t._pick(ob, sph)
    _box(values)
    return ob, sph, rest, t._world(ob)


def _moved(got, rest):
    return sum((a - b).length > 1e-4 for a, b in zip(got, rest))


def test_centre_is_the_world_origin():
    """The cube and the sphere both at x 3: points move toward the world origin (only those whose segment meets the
    sphere), not toward the cube's pivot; Toward Center the same; with Bounding Box Center on Toward Center goes
    toward the sphere's centre, Toward Inner Object stays toward the origin."""
    s = Vector((3.0, 0.0, 0.0))
    first = None
    for values in ({}, {"projection": "Toward Center"}, {"bounding_box_center": True},
                   {"projection": "Parallel To Axes"}):
        ob, _sph, rest, got = _made(values, at=s, cube_at=s)
        t._check(got, [t._toward_center(p, ORIGIN, s, 1.0) for p in rest], values)
        assert 0 < _moved(got, rest) < len(rest) // 2, (values, _moved(got, rest))
        first = first or got
        assert max((a - b).length for a, b in zip(first, got)) < 1e-6, values
    # (the sphere turned a little: no segment runs exactly along one of its edges)
    _ob, _sph, rest, got = _made({"projection": "Toward Center", "bounding_box_center": True}, at=s, cube_at=s,
                                 spin=math.radians(1.0))
    t._check(got, [t._toward_center(p, s, s, 1.0) for p in rest], "bounding box centre")
    assert _moved(got, rest) == len(rest)


def test_centre_is_not_the_pivot_or_the_bounding_box():
    """The cube's pivot raised (its points where they were) and the cube's points raised (its pivot at the origin):
    the centre stays the world origin."""
    ob, sph, _rest = _scene()
    for v in ob.data.vertices:
        v.co.z -= 0.4
    ob.location.z = 0.4                                   # the same points, the pivot at (0, 0, 0.4)
    rest = t._world(ob)
    t._pick(ob, sph)
    _box({})
    t._check(t._world(ob), [t._toward_center(p, ORIGIN, ORIGIN, 1.0) for p in rest], "pivot")
    ob, sph, _rest = _scene()
    for v in ob.data.vertices:
        v.co.z += 0.6                                     # the bounding box centre (0, 0, 0.6)
    rest = t._world(ob)
    t._pick(ob, sph)
    _box({})
    t._check(t._world(ob), [t._toward_center(p, ORIGIN, ORIGIN, 1.0) for p in rest], "bounding box")


def test_bounding_box_center_is_the_targets_box():
    """The sphere's points moved +0.5 X (its pivot at the origin): Bounding Box Center goes toward (0.5, 0, 0)."""
    t._fresh()
    ob, sph = t._cube(3.0), t._sphere()
    for v in sph.data.vertices:
        v.co.x += 0.5
    s = Vector((0.5, 0.0, 0.0))
    rest = t._world(ob)
    t._pick(ob, sph)
    _box({"projection": "Toward Center", "bounding_box_center": True})
    t._check(t._world(ob), [t._toward_center(p, s, s, 1.0) for p in rest], "box centre")


def _face_normals(ob):
    """Each point's normal: the average of the normals of its faces."""
    sums = [Vector() for _v in ob.data.vertices]
    for f in ob.data.polygons:
        for i in f.vertices:
            sums[i] += f.normal
    return [(ob.matrix_world.to_3x3() @ n).normalized() for n in sums]


def test_vertex_normals():
    """A unit cube inside a sphere of radius 2: along minus the normal, across the cube, to the far side; Reverse
    along the normal; Bidirectional the nearer place (here the normal side), Reverse on or off."""
    for reverse, bidirectional in ((False, False), (True, False), (False, True), (True, True)):
        ob, sph, rest, got = _made({"projection": "Vertex Normals", "reverse": reverse, "bidirectional": bidirectional},
                                   cube=1.0, radius=2.0)
        rays = []
        for p, n in zip(rest, _face_normals(ob)):
            dirs = [n] if reverse and not bidirectional else [-n] if not bidirectional else [-n, n]
            rays.append(_nearest(p, [(d, None) for d in dirs], ORIGIN, 2.0))
        t._check(got, rays, (reverse, bidirectional), 2 * t.FACETS)
        assert _moved(got, rest) == len(rest)
        corner = next(i for i, p in enumerate(rest) if (p - Vector((-0.5, -0.5, 0.5))).length < 1e-6)
        assert (got[corner].z < 0.0) == (not reverse and not bidirectional), (reverse, bidirectional, got[corner])


def test_reverse_and_bidirectional_toward_the_centre():
    """A cube of side 3 around a unit sphere at the origin: Reverse alone moves nothing (the ray away from the centre
    misses the sphere); Bidirectional, alone or with Reverse, gives the same points as neither."""
    for projection in ("Toward Inner Object", "Toward Center"):
        _ob, _sph, rest, plain = _made({"projection": projection})
        _ob, _sph, _rest, rev = _made({"projection": projection, "reverse": True})
        assert _moved(rev, rest) == 0, projection
        for values in ({"bidirectional": True}, {"bidirectional": True, "reverse": True}):
            _ob, _sph, _rest, got = _made(dict(values, projection=projection))
            assert max((a - b).length for a, b in zip(plain, got)) < 1e-5, (projection, values)
    # the sphere outside the segment but behind the point: Reverse finds it
    s = Vector((0.0, 0.0, 3.0))
    _ob, _sph, rest, got = _made({"reverse": True}, at=s)
    t._check(got, [_toward(p, ORIGIN, s, 1.0, reverse=True) for p in rest], "reverse behind")
    assert _moved(got, rest) > 0


def test_offset_and_target_inflation():
    """The sphere at (0.3, 0, 0.2) so its normals differ from the segments: Offset = from the place reached along
    the sphere's normal there; Target Inflation = the sphere grown by that much; both together."""
    s = Vector((0.3, 0.0, 0.2))
    u = units.maya_unit(bpy.context.scene)
    for offset, inflation in ((0.2, 0.0), (0.0, 0.2), (0.2, 0.2)):
        _ob, _sph, rest, got = _made({"offset": offset, "target_inflation": inflation}, at=s)
        want = []
        for p in rest:
            q = t._toward_center(p, ORIGIN, s, 1.0 + inflation * u)
            want.append(q if (q - p).length < 1e-9 else q + (q - s).normalized() * offset * u)
        t._check(got, want, (offset, inflation), NORMAL_TOL)


def _axes(p, s, r, axes, reverse=False, bidirectional=False):
    rays = []
    for a in axes:
        if bidirectional or not reverse:
            rays.append((a, None))
        if bidirectional or reverse:
            rays.append((-a, None))
    return _nearest(p, rays, s, r)


def test_parallel_to_axes():
    """A cube of side 3 around a unit sphere, Along Z: +Z only (the bottom centre points go up onto the sphere),
    Reverse -Z only, Bidirectional both; the sphere at z 0.6: the top centre point (inside it) goes up to where +Z
    leaves it. Along X: the -X side's points go +X."""
    z, x = Vector((0.0, 0.0, 1.0)), Vector((1.0, 0.0, 0.0))
    for at, axis, flags, side in (((0.0, 0.0, 0.0), "along_z", {}, "bottom"),
                                  ((0.0, 0.0, 0.0), "along_z", {"reverse": True}, "top"),
                                  ((0.0, 0.0, 0.0), "along_z", {"bidirectional": True}, "both"),
                                  ((0.0, 0.0, 0.6), "along_z", {}, "top inside"),
                                  ((0.0, 0.0, 0.0), "along_x", {}, "-x")):
        s = Vector(at)
        _ob, _sph, rest, got = _made(dict(flags, projection="Parallel To Axes", **{axis: True}), at=at)
        a = z if axis == "along_z" else x
        want = [_axes(p, s, 1.0, [a], **flags) for p in rest]
        t._check(got, want, (at, axis, flags))
        moved = [i for i, (g, p) in enumerate(zip(got, rest)) if (g - p).length > 1e-4]
        assert moved, (at, axis, flags)
        if side == "bottom":
            assert all(rest[i].z < -1.4 for i in moved)
        elif side == "top":
            assert all(rest[i].z > 1.4 for i in moved)
        elif side == "both":
            assert {rest[i].z > 0 for i in moved} == {True, False}
        elif side == "top inside":
            top = next(i for i, p in enumerate(rest) if (p - Vector((0.0, 0.0, 1.5))).length < 1e-6)
            assert (got[top] - Vector((0.0, 0.0, 1.6))).length < t.FACETS, tuple(got[top])
        else:
            assert all(rest[i].x < -1.4 for i in moved)


# --- a change on an existing node ------------------------------------------------------------------------------

def _row_index(ob, key):
    return next(i for i, (_k, a) in enumerate(ae_rows.tab_inputs(ob)) if a.key == key)


def _show(ob, md):
    wm = bpy.context.window_manager
    wm.allset_ae_tab = ae_nodes.modifier_tab_key(ob, md)
    wm.allset_ae_kind = wm.allset_ae_tab.split(":", 1)[0]


def _by_channel_box(ob, md, key, text):
    t._pick(ob)
    row = types.SimpleNamespace(kind="INPUT", name=deformers.PREFIX + key, mod_type=md.type,
                                nth=cb_inputs._nth_of_type(ob, md))
    assert cb.apply_row_entry(row, text) == 1, (key, text)


def _by_ae(ob, md, key, text):
    t._pick(ob)
    _show(ob, md)
    i = _row_index(ob, key)
    a = ae_rows.tab_inputs(ob)[i][1]
    if a.kind == "BOOL":
        setattr(ob, ae_rows.INPUT_ON.format(i), text == "on")
    else:
        setattr(ob, ae_rows.INPUT_TEXT.format(i), text)


CHANGES = (  # (option box values, [(row, typed text)], sphere at)
    ({"projection": "Parallel To Axes", "along_z": True}, [("projection", "Parallel To Axes"), ("alongZ", "on")],
     (0.0, 0.0, 0.6)),
    ({"projection": "Vertex Normals"}, [("projection", "Vertex Normals")], (0.0, 0.0, 0.0)),
    ({"projection": "Closest"}, [("projection", "Closest")], (0.0, 0.0, 0.0)),
    ({"projection": "Toward Center", "bounding_box_center": True},
     [("projection", "Toward Center"), ("boundingBoxCenter", "on")], (3.0, 0.0, 0.0)),
    ({"reverse": True}, [("reverse", "on")], (0.0, 0.0, 3.0)),
    ({"bidirectional": True}, [("bidirectional", "on")], (0.0, 0.0, 3.0)),
)


def test_a_change_on_the_node_moves_the_points_like_a_new_node():
    for values, typed, at in CHANGES:
        _ob, _sph, _rest, want = _made(values, at=at)
        for how, entry in (("Channel Box", _by_channel_box), ("Attribute Editor", _by_ae)):
            ob, sph, rest = _scene(at=at)
            t._pick(ob, sph)
            assert bpy.ops.allset.menu_item(item="Deform/ShrinkWrap") == {'FINISHED'}
            before = t._world(ob)
            md = ob.modifiers["shrinkWrap1"]
            for key, text in typed:
                entry(ob, md, key, text)
            got = t._world(ob)
            assert max((a - b).length for a, b in zip(want, got)) < 1e-5, (how, values)
            entry(ob, md, "projection", "Toward Inner Object")
            for key, text in typed:
                if key != "projection":
                    entry(ob, md, key, "off")
            assert max((a - b).length for a, b in zip(before, t._world(ob))) < 1e-5, (how, values, "back")


def test_channel_box_rows():
    _ob, _sph, _rest, _got = _made({})
    ob = bpy.data.objects["pCube1"]
    md = ob.modifiers["shrinkWrap1"]
    keys = [a.key for a in deformers.attrs(md)]
    assert keys == ["envelope", "targetSmoothLevel", "projection", "closestIfNoIntersection", "reverse",
                    "bidirectional", "boundingBoxCenter", "axisReference", "alongX", "alongY", "alongZ", "offset", "targetInflation"], keys
    a = deformers.attr(md, deformers.PREFIX + "projection")
    assert a.kind == "ENUM" and list(a.choices) == t.PROJECTIONS
    assert cb_inputs.row_choices(md, deformers.PREFIX + "projection") == tuple(t.PROJECTIONS)


# --- Proximity Wrap drivers ----------------------------------------------------------------------------------------

class _MenuLayout:
    def __init__(self):
        self.ops = []

    def operator(self, idname, text="", **_k):
        props = types.SimpleNamespace()
        self.ops.append((idname, text, props))
        return props

    def separator(self, **_k):
        pass


def _menu_item(md, text):
    """Manage Drivers > ``text`` as the Attribute Editor's proximityWrap tab draws it, run."""
    lay = _MenuLayout()
    ae_menus.ALLSET_MT_ae_proximity_drivers.draw(types.SimpleNamespace(layout=lay),
                                                 types.SimpleNamespace(allset_proximity_wrap=md))
    assert [e[1] for e in lay.ops] == ["Add Selected as Driver", "Remove Selected as Driver"], lay.ops
    idname, _text, props = next(e for e in lay.ops if e[1] == text)
    mod, name = idname.split(".")
    return getattr(getattr(bpy.ops, mod), name)(**vars(props))


def _driverless():
    """pCube1 (side 1) with a Proximity Wrap made on it alone, then pSphere1 (radius 1.5) at x 0.2."""
    t._fresh()
    ob = t._cube(1.0)
    rest = t._world(ob)
    t._pick(ob)
    assert bpy.ops.allset.menu_item(item="Deform/Proximity Wrap") == {'FINISHED'}
    md = ob.modifiers["proximityWrap1"]
    assert md.target is None and "proximityWrap1" in ob.vertex_groups
    assert max((a - b).length for a, b in zip(t._world(ob), rest)) < 1e-6
    sph = t._sphere(1.5)
    sph.location.x = 0.2
    return ob, md, sph, rest


def _shifted(got, rest, by, what):
    for i, (a, b) in enumerate(zip(got, rest)):
        assert (a - (b + by)).length < 1e-4, (what, i, tuple(a), tuple(b + by))


def test_manage_drivers_add_and_remove():
    ob, md, sph, rest = _driverless()
    t._pick(ob, sph)                             # the wrapped object is skipped, like Maya
    assert _menu_item(md, "Add Selected as Driver") == {'FINISHED'}
    assert md.target == sph and md.is_bound
    _shifted(t._world(ob), rest, Vector((0.2, 0.0, 0.0)), "added")
    sph.location.z += 1.0
    _shifted(t._world(ob), rest, Vector((0.2, 0.0, 1.0)), "driver moved")
    t._pick(sph)
    assert _menu_item(md, "Remove Selected as Driver") == {'FINISHED'}
    assert md.target is None
    _shifted(t._world(ob), rest, Vector(), "removed")
    t._pick(ob)
    assert _menu_item(md, "Add Selected as Driver") == {'CANCELLED'}       # only the wrapped object picked


def test_menu_with_the_driver_picked_last_gives_the_same_points():
    ob, md, sph, rest = _driverless()
    t._pick(sph)
    assert _menu_item(md, "Add Selected as Driver") == {'FINISHED'}
    by_ae = t._world(ob)
    for run in (lambda: bpy.ops.allset.menu_item(item="Deform/Proximity Wrap"),
                lambda: t._no_message(ow.run(ow.find_path("Deform/Proximity Wrap"), bpy.context, {}))):
        t._fresh()
        ob = t._cube(1.0)
        sph = t._sphere(1.5)
        sph.location.x = 0.2
        t._pick(ob, sph)
        run()
        assert ob.modifiers["proximityWrap1"].target == sph
        got = t._world(ob)
        assert max((a - b).length for a, b in zip(by_ae, got)) < 1e-5
        _shifted(got, rest, Vector((0.2, 0.0, 0.0)), "made")


def test_ae_tab_has_manage_drivers():
    ob, md, _sph, _rest = _driverless()
    t._pick(ob)
    _show(ob, md)
    log = []

    class _Lay:
        def panel(self, *a, **k):
            return self, self

        def __getattr__(self, name):
            def call(*a, **k):
                log.append((name, a, k))
                return self
            return call

    ae_rows.draw_history(_Lay(), bpy.context, ob, md)
    assert any(name == "menu" and a and a[0] == "ALLSET_MT_ae_proximity_drivers" and k.get("text") == "Manage Drivers"
               for name, a, k in log), log
