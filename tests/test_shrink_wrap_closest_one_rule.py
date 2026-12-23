"""ShrinkWrap's Closest If No Intersection like Maya, from the option box, the Channel Box and the Attribute Editor
(the point rule in one node, operators/shrink_wrap_nodes.py; every entry changes it through shrink_wrap_nodes.set_):
- off (as made): a point whose ray misses the target stays where it is.
- on: that point moves to the nearest point of the target's surface instead; a point whose ray meets the target
  goes where the ray meets it, as with the attribute off. The same for every projection that casts a ray (Toward
  Inner Object, Toward Center, Parallel To Axes, Vertex Normals; Reverse, Bidirectional).
- With Offset and Target Inflation a missed point lands where Closest would put it with the same values.
- A node made with it on, and one turned on later in the Channel Box or the Attribute Editor, give the same points;
  turning it off puts them back."""

import bpy
from mathutils import Vector

import test_shrink_wrap_one_rule as t
import test_shrink_wrap_projections_one_rule as tp

AT = (0.0, 0.0, 3.0)     # the unit sphere above the cube of side 3: most rays miss it
FACETS = 0.03            # the nearest point of a flat face against the round sphere's
CASES = ({}, {"reverse": True}, {"bidirectional": True}, {"reverse": True, "bidirectional": True},
         {"projection": "Toward Center"}, {"projection": "Parallel To Axes", "along_z": True},
         {"projection": "Parallel To Axes", "along_x": True}, {"projection": "Vertex Normals"},
         {"projection": "Vertex Normals", "reverse": True})


def _moved(a, b):
    return (a - b).length > 1e-4


def test_off_at_making():
    _ob, _sph, _rest, _got = tp._made({}, at=AT)
    md = bpy.data.objects["pCube1"].modifiers["shrinkWrap1"]
    assert t.sw_nodes.get(md, "Closest If No Intersection") is False
    a = t.deformers.attr(md, t.deformers.PREFIX + "closestIfNoIntersection")
    assert a is not None and a.kind == "BOOL" and a.get(md) is False


def test_a_missed_point_goes_to_the_nearest_point():
    """For every ray projection: with the attribute on, a point the ray moved goes to the same place, a point it
    missed goes to the nearest point of the sphere; at least one of each where the projection has both."""
    s = Vector(AT)
    for values in CASES:
        _ob, _sph, rest, off = tp._made(values, at=AT)
        _ob, _sph, rest, on = tp._made(dict(values, closest_if_no_intersection=True), at=AT)
        missed = 0
        for p, a, b in zip(rest, off, on):
            if _moved(a, p):
                assert (a - b).length < 1e-5, (values, tuple(p), tuple(a), tuple(b))
            else:
                missed += 1
                assert (b - t._closest(p, s, 1.0)).length < FACETS, (values, tuple(p), tuple(b))
        assert missed > 0, values


def _smooth_made(values):
    """``tp._made`` with the sphere smooth-shaded: a place reached right on an edge has one normal, not the normal
    of whichever face is taken."""
    ob, sph, rest = tp._scene(at=AT)
    t._pick(sph)
    bpy.ops.object.shade_smooth()
    t._pick(ob, sph)
    tp._box(values)
    return rest, t._world(ob)


def test_offset_and_inflation_match_closest():
    """A missed point with Offset and Target Inflation lands where Closest puts it with the same values."""
    for extra in ({"offset": 0.2}, {"target_inflation": 0.2}, {"offset": 0.2, "target_inflation": 0.2}):
        rest, off = _smooth_made(dict(extra))
        _rest, near = _smooth_made(dict(extra, projection="Closest"))
        _rest, on = _smooth_made(dict(extra, closest_if_no_intersection=True))
        missed = 0
        for p, a, c, b in zip(rest, off, near, on):
            if not _moved(a, p):
                missed += 1
                assert (b - c).length < 1e-4, (extra, tuple(p), tuple(b), tuple(c))
        assert missed > 0, extra


def test_turned_on_on_the_node_matches_the_option_box():
    for values, typed in (({}, []), ({"reverse": True}, [("reverse", "on")])):
        _ob, _sph, _rest, want = tp._made(dict(values, closest_if_no_intersection=True), at=AT)
        for how, entry in (("Channel Box", tp._by_channel_box), ("Attribute Editor", tp._by_ae)):
            ob, sph, _rest = tp._scene(at=AT)
            t._pick(ob, sph)
            assert bpy.ops.allset.menu_item(item="Deform/ShrinkWrap") == {'FINISHED'}
            md = ob.modifiers["shrinkWrap1"]
            for key, text in typed:
                entry(ob, md, key, text)
            before = t._world(ob)
            entry(ob, md, "closestIfNoIntersection", "on")
            assert t.sw_nodes.get(md, "Closest If No Intersection") is True, how
            got = t._world(ob)
            assert max((a - b).length for a, b in zip(want, got)) < 1e-5, (how, values)
            entry(ob, md, "closestIfNoIntersection", "off")
            assert max((a - b).length for a, b in zip(before, t._world(ob))) < 1e-5, (how, values, "back")


def test_add_surfaces_keeps_it():
    """Deform > ShrinkWrap > Add surfaces copies the attribute to the new node."""
    ob, sph, _rest = tp._scene(at=AT)
    t._pick(ob, sph)
    t._run_box({"closest_if_no_intersection": True})
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(4.0, 0.0, 0.0))
    other = bpy.context.active_object
    other.name = "pCube2"
    t._pick(other, sph)
    assert bpy.ops.allset.menu_item(item="Deform/ShrinkWrap#2/Add surfaces") == {'FINISHED'}
    md = next(m for m in other.modifiers if t.sw_nodes.is_node(m))
    assert t.sw_nodes.get(md, "Closest If No Intersection") is True
