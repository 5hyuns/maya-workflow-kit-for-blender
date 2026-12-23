# SPDX-License-Identifier: GPL-3.0-or-later
"""Maya's shrinkWrap: one Geometry Nodes modifier named like the node (``shrinkWrap1``) on one shared node group, for
every Projection, with the node's attributes as its inputs (the Channel Box / Attribute Editor rows, keyable). A
change of Projection, Closest If No Intersection, Reverse, Bidirectional, Bounding Box Center or Along X / Y / Z on a
node moves its points right away, like Maya. Everything is worked out in world space; the weights are the vertex
group of the node's name (weight 1 on the deformed points), which Deform > Paint Weights > ShrinkWrap paints.

Like Maya:
- Toward Inner Object (no inner object), Toward Center, and Parallel To Axes with no axis on: each point moves to the
  first place where the segment from the point to the centre meets the target's surface; a point whose segment
  misses it stays (a point inside the target moves where its segment leaves it). The centre is the world origin;
  Toward Center with Bounding Box Center on: the centre of the target's bounding box.
- Vertex Normals: along minus the point's normal (across the object), from the point on.
- Parallel To Axes with axes on: one ray along the sum of the axes that are on (X and Y: (1, 1, 0) / sqrt 2). Axis
  Reference picks whose axes: Target Local (0, and 2, which has no name) the target's, Deformed Local (1) the
  deformed object's, Global (3) the world's. No other projection reads it.
- Reverse: the opposite way (from the point away from the centre with no end, along the normal, along minus the
  axes); Bidirectional: both ways, the nearer place (the same distance: the forward one). Toward the centre the
  forward way ends at the centre, unless Reverse and Bidirectional are both on: then it goes on through the centre.
- Closest: the nearest point of the target's surface.
- Closest If No Intersection (every projection but Closest): a point whose ray misses the target moves to the nearest
  point of its surface instead of staying (off: it stays).
- Offset: the point stays that far from the place it reached, along the target's shading normal there (a flat face:
  its face normal; smooth faces: the face corner normals blended across the face). A place on an edge or a corner of
  flat faces takes the normal of one of them, the same face every time.
- Target Smooth Level (0..7): the target is smoothed that many times first (Catmull-Clark, like Mesh > Smooth with
  Divisions that many: borders smooth, their corners kept), and the points are moved onto the smoothed target, each
  of its quads cut along the shorter diagonal.
- Target Inflation: the target is grown by that much along its normals before the points are moved onto it.
- Envelope (-2..2): how far each point goes from where it was toward the place it reached (0: stays, 1: there, 2:
  twice as far), together with its weight.

A Shrinkwrap modifier named like the node (made by earlier versions) stays a kit shrinkWrap with its own rows.
"""

import bpy

from .wire_deformer import _B

GROUP = ".Allset ShrinkWrap"      # leading dot: hidden in node menus
VERSION_PROP = "allset_shrink_wrap_version"
VERSION = 7
PROJECTIONS = ("Toward Inner Object", "Toward Center", "Parallel To Axes", "Vertex Normals", "Closest")
# Axis Reference by value: 2 has no name (it works like Target Local), Global is 3
AXIS_REFERENCES = ("Target Local", "Deformed Local", "", "Global")
SMOOTH_LEVELS = (0, 7)            # Target Smooth Level can hold 0..7
FAR = 1.0e6                       # a ray with no end

INPUTS = (("Target", 'NodeSocketObject', None), ("Projection", 'NodeSocketInt', 0),
          ("Closest If No Intersection", 'NodeSocketBool', False),
          ("Reverse", 'NodeSocketBool', False), ("Bidirectional", 'NodeSocketBool', False),
          ("Bounding Box Center", 'NodeSocketBool', False), ("Along X", 'NodeSocketBool', False),
          ("Along Y", 'NodeSocketBool', False), ("Along Z", 'NodeSocketBool', False),
          ("Offset", 'NodeSocketFloat', 0.0), ("Target Inflation", 'NodeSocketFloat', 0.0),
          ("Weight", 'NodeSocketFloat', 1.0), ("Envelope", 'NodeSocketFloat', 1.0),
          ("Target Smooth Level", 'NodeSocketInt', 0), ("Axis Reference", 'NodeSocketInt', 0))
INTS = {"Projection": (0, len(PROJECTIONS) - 1), "Target Smooth Level": SMOOTH_LEVELS,
        "Axis Reference": (0, len(AXIS_REFERENCES) - 1)}
ENVELOPE = (-2.0, 2.0)            # Maya's Envelope can hold -2..2
# the inputs that hold a Maya attribute (all but Target and Weight)
VALUES = tuple(name for name, _t, _d in INPUTS if name not in ("Target", "Weight"))


def build_group():
    ng = bpy.data.node_groups.new(GROUP, 'GeometryNodeTree')
    ng[VERSION_PROP] = VERSION
    ng.interface.new_socket("Geometry", in_out='INPUT', socket_type='NodeSocketGeometry')
    for name, stype, default in INPUTS:
        s = ng.interface.new_socket(name, in_out='INPUT', socket_type=stype)
        if default is not None:
            s.default_value = default
        if name in INTS:
            s.min_value, s.max_value = INTS[name]
        elif name == "Envelope":
            s.min_value, s.max_value = ENVELOPE
    ng.interface.new_socket("Geometry", in_out='OUTPUT', socket_type='NodeSocketGeometry')
    b = _B(ng)
    gin = b.node("NodeGroupInput")
    gout = b.node("NodeGroupOutput")
    I = gin.outputs                                             # noqa: E741

    # world matrices: the deformed object (and back), the target
    me = b.node("GeometryNodeObjectInfo", transform_space='ORIGINAL')
    b.link(b.node("GeometryNodeSelfObject").outputs[0], me.inputs["Object"])
    inv = b.node("FunctionNodeInvertMatrix")
    b.link(me.outputs["Transform"], inv.inputs[0])
    tgt = b.node("GeometryNodeObjectInfo", transform_space='ORIGINAL')
    b.link(I["Target"], tgt.inputs["Object"])
    mt = tgt.outputs["Transform"]

    # the target in world space, smoothed Target Smooth Level times, then grown by Target Inflation
    world = b.node("GeometryNodeSetPosition")
    b.link(tgt.outputs["Geometry"], world.inputs["Geometry"])
    b.link(_point(b, b.node("GeometryNodeInputPosition").outputs[0], mt), world.inputs["Position"])
    smooth = _smoothed(b, world.outputs[0], I["Target Smooth Level"])
    grow = b.node("GeometryNodeSetPosition")
    b.link(smooth, grow.inputs["Geometry"])
    b.link(b.vmath('SCALE', b.node("GeometryNodeInputNormal").outputs[0], scale=I["Target Inflation"]),
           grow.inputs["Offset"])
    surface = _split_quads(b, grow.outputs[0], I["Target Smooth Level"])

    # the deformed points and their normals in world space
    p = _point(b, b.node("GeometryNodeInputPosition").outputs[0], me.outputs["Transform"])
    tdir = b.node("FunctionNodeTransformDirection")
    b.link(b.node("GeometryNodeInputNormal").outputs[0], tdir.inputs[0])
    b.link(me.outputs["Transform"], tdir.inputs[1])
    normal = b.vmath('NORMALIZE', tdir.outputs[0])

    proj = I["Projection"]
    normals, closest = _eq(b, proj, 3), _eq(b, proj, 4)
    along = (I["Along X"], I["Along Y"], I["Along Z"])
    by_axes = b.math('MULTIPLY', _eq(b, proj, 2), b.math('MAXIMUM', b.math('MAXIMUM', along[0], along[1]), along[2]))
    forward = b.math('MAXIMUM', I["Bidirectional"], b.math('SUBTRACT', 1.0, I["Reverse"]))
    backward = b.math('MAXIMUM', I["Bidirectional"], I["Reverse"])

    # the centre: the world origin, or (Toward Center + Bounding Box Center) the target's bounding box centre
    box = b.node("GeometryNodeBoundBox")
    b.link(world.outputs[0], box.inputs[0])
    mid = b.vmath('SCALE', b.vmath('ADD', box.outputs["Min"], box.outputs["Max"]), scale=0.5)
    centre = b.vmath('SCALE', mid, scale=b.math('MULTIPLY', _eq(b, proj, 1), I["Bounding Box Center"]))

    # toward the centre (the segment) or along minus the normal; then the other way
    to_c = b.vmath('SUBTRACT', centre, p)
    seg = b.vmath('LENGTH', to_c, out="Value")
    way = _pick_v(b, normals, b.vmath('SCALE', normal, scale=-1.0), b.vmath('NORMALIZE', to_c))
    # Reverse and Bidirectional together: the way toward the centre goes on through it
    unlimited = b.math('MAXIMUM', normals, b.math('MULTIPLY', I["Reverse"], I["Bidirectional"]))
    reach = _pick_f(b, unlimited, FAR, b.math('ADD', b.math('MULTIPLY', seg, 1.000001), 1e-6))
    fwd = _cast(b, surface, p, way, reach, forward)
    # a segment ending right on the surface (the centre on it) can slip past it: that end is the place
    near = b.node("GeometryNodeProximity")
    b.link(surface, near.inputs[0])
    b.link(centre, _sample_input(near))
    on_end = b.math('MULTIPLY', b.math('LESS_THAN', near.outputs["Distance"], 1e-5),
                    b.math('MULTIPLY', forward, b.math('SUBTRACT', 1.0, normals)))
    fwd = (b.math('MAXIMUM', fwd[0], on_end), _pick_v(b, fwd[0], fwd[1], centre), fwd[2], _pick_f(b, fwd[0], fwd[3], seg))
    hit = _nearer(b, fwd, _cast(b, surface, p, b.vmath('SCALE', way, scale=-1.0), FAR, backward))

    # Parallel To Axes: one ray along the sum of the axes that are on (and back along minus it); Axis Reference:
    # the target's axes (0, 2), the deformed object's (1) or the world's (3)
    deformed_axes, global_axes = _eq(b, I["Axis Reference"], 1), _eq(b, I["Axis Reference"], 3)
    total = None
    for k, on in enumerate(along):
        v = b.node("FunctionNodeInputVector")
        v.vector = tuple(1.0 if i == k else 0.0 for i in range(3))
        dirs = []
        for m in (mt, me.outputs["Transform"]):
            d = b.node("FunctionNodeTransformDirection")
            b.link(v.outputs[0], d.inputs[0])
            b.link(m, d.inputs[1])
            dirs.append(b.vmath('NORMALIZE', d.outputs[0]))
        axis = _pick_v(b, global_axes, v.outputs[0], _pick_v(b, deformed_axes, dirs[1], dirs[0]))
        a = b.vmath('SCALE', axis, scale=on)
        total = a if total is None else b.vmath('ADD', total, a)
    sum_way = b.vmath('NORMALIZE', total)
    axes = _nearer(b, _cast(b, surface, p, sum_way, FAR, forward),
                   _cast(b, surface, p, b.vmath('SCALE', sum_way, scale=-1.0), FAR, backward))
    hit = _pick_hit(b, by_axes, axes, hit)

    # Closest, and (Closest If No Intersection) a point whose ray missed: the nearest point of the surface
    prox = b.node("GeometryNodeProximity", target_element='FACES')
    b.link(surface, prox.inputs[0])
    b.link(p, _sample_input(prox))
    sn = b.node("GeometryNodeSampleNearestSurface", data_type='FLOAT_VECTOR')
    b.link(surface, sn.inputs["Mesh"])
    b.link(_shading_normal(b), _value_input(sn))
    b.link(p, sn.inputs["Sample Position"])
    valid = prox.outputs.get("Is Valid") or b.math('LESS_THAN', prox.outputs["Distance"], FAR)
    spot = _nearest_place(b, surface, p, prox.outputs["Distance"])
    nearest = b.math('MAXIMUM', closest, b.math('MULTIPLY', I["Closest If No Intersection"],
                                                 b.math('SUBTRACT', 1.0, hit[0])))
    hit = _pick_hit(b, nearest, (valid, spot, _face_normal_at(b, surface, p, spot, _value_output(sn)),
                                 b.vmath('DISTANCE', spot, p, out="Value")), hit)

    # Offset along the surface normal at the place reached; the weights times Envelope; back into the object's space
    place = b.vmath('ADD', hit[1], b.vmath('SCALE', hit[2], scale=I["Offset"]))
    w = b.math('MULTIPLY', b.math('MULTIPLY', hit[0], I["Weight"]), I["Envelope"])
    end = b.vmath('ADD', p, b.vmath('SCALE', b.vmath('SUBTRACT', place, p), scale=w))
    sp = b.node("GeometryNodeSetPosition")
    b.link(I["Geometry"], sp.inputs["Geometry"])
    b.link(b.math('GREATER_THAN', b.math('ABSOLUTE', w), 0.0), sp.inputs["Selection"])
    b.link(_point(b, end, inv.outputs[0]), sp.inputs["Position"])
    b.link(sp.outputs["Geometry"], gout.inputs[0])
    return ng


def _point(b, vec, matrix):
    n = b.node("FunctionNodeTransformPoint")
    b.link(vec, n.inputs[0])
    b.link(matrix, n.inputs[1])
    return n.outputs[0]


def _smoothed(b, mesh, level):
    """``mesh`` smoothed ``level`` times: Catmull-Clark points (not the limit surface), mesh borders smooth with
    their corners kept, like Mesh > Smooth."""
    n = b.node("GeometryNodeSubdivisionSurface")
    b.link(mesh, n.inputs["Mesh"])
    b.link(level, n.inputs["Level"])
    limit = n.inputs.get("Limit Surface")
    if limit is not None:
        limit.default_value = False
    border = n.inputs.get("Boundary Smooth")
    if border is not None:
        border.default_value = "Keep Corners"
    return n.outputs[0]


def _split_quads(b, mesh, level):
    """The smoothed target's quads (a smoothed quad is seldom flat) cut along their shorter diagonal, like Maya; the
    target as it is when it isn't smoothed."""
    tri = b.node("GeometryNodeTriangulate")
    b.link(mesh, tri.inputs["Mesh"])
    quads = tri.inputs.get("Quad Method")
    if quads is not None:
        quads.default_value = "Shortest Diagonal"
    else:
        tri.quad_method = 'SHORTEST_DIAGONAL'
    sw = b.node("GeometryNodeSwitch", input_type='GEOMETRY')
    b.link(b.math('GREATER_THAN', level, 0.5), sw.inputs["Switch"])
    b.link(mesh, sw.inputs["False"])
    b.link(tri.outputs[0], sw.inputs["True"])
    return sw.outputs[0]


def _shading_normal(b):
    """The surface's face corner normals (a flat face: its face normal; smooth faces: the points' normals), blended
    across a face where sampled."""
    normal = b.node("GeometryNodeInputNormal")
    if hasattr(normal, "legacy_corner_normals"):
        normal.legacy_corner_normals = False
    n = b.node("GeometryNodeFieldOnDomain", domain='CORNER', data_type='FLOAT_VECTOR')
    b.link(normal.outputs[0], _value_input(n))
    return _value_output(n)


def _eq(b, value, k):
    n = b.node("ShaderNodeMath", operation='COMPARE')
    b.link(value, n.inputs[0])
    n.inputs[1].default_value = float(k)
    n.inputs[2].default_value = 0.25
    return n.outputs[0]


def _pick_f(b, t, a, other):
    """``a`` where ``t`` is 1, else ``other`` (floats)."""
    return b.math('ADD', other, b.math('MULTIPLY', b.math('SUBTRACT', a, other), t))


def _pick_v(b, t, a, other):
    return b.vmath('ADD', other, b.vmath('SCALE', b.vmath('SUBTRACT', a, other), scale=t))


def _pick_hit(b, t, a, other):
    return (_pick_f(b, t, a[0], other[0]), _pick_v(b, t, a[1], other[1]), _pick_v(b, t, a[2], other[2]),
            _pick_f(b, t, a[3], other[3]))


TIE = 1.0e-5                       # two hits closer than this in distance count as the same distance
JITTER = (1.0e-5, 2.0e-5, 3.0e-5)  # a second ray, turned a hair, for a ray that slips through an edge of the surface


def _cast(b, surface, src, way, length, on):
    """(hit 0 / 1, position, surface normal, distance) of a ray, counted only where ``on`` is 1. The normal is the
    surface's shading normal at that place."""
    rays = []
    for d in (way, b.vmath('NORMALIZE', b.vmath('ADD', way, JITTER))):
        ray = b.node("GeometryNodeRaycast", data_type='FLOAT_VECTOR')       # attribute mapping: interpolated
        b.link(surface, ray.inputs["Target Geometry"])
        b.link(_shading_normal(b), _value_input(ray, "Attribute"))
        b.link(src, ray.inputs["Source Position"])
        b.link(d, ray.inputs["Ray Direction"])
        b._in(ray.inputs["Ray Length"], length)
        rays.append((ray.outputs["Is Hit"], ray.outputs["Hit Position"],
                     b.vmath('NORMALIZE', _value_output(ray, "Attribute")), ray.outputs["Hit Distance"]))
    first, second = rays
    hit = _pick_hit(b, first[0], first, second)
    # a ray right on an edge: the normal of the same one of its faces every run
    normal = _face_normal_at(b, surface, src, hit[1], hit[2])
    return (b.math('MULTIPLY', b.math('MAXIMUM', first[0], second[0]), on), hit[1], normal, hit[3])


def _nearer(b, a, other):
    """The nearer of two hits (a hit over a miss; the same distance: ``a``)."""
    farther = b.math('GREATER_THAN', b.math('SUBTRACT', a[3], TIE), other[3])
    take_a = b.math('MULTIPLY', a[0], b.math('SUBTRACT', 1.0, b.math('MULTIPLY', other[0], farther)))
    got = _pick_hit(b, take_a, a, other)
    return (b.math('MAXIMUM', a[0], other[0]),) + got[1:]


AIM = (-0.8017837, -0.5345225, 0.2672612)  # (-3, -2, 1) / sqrt 14: the fixed side an edge or a corner is read on
AIM_SIZE = 1.0e-4                          # how far to that side, for each unit of distance and of distance from 0


def _nearest_place(b, surface, src, dist):
    """The nearest place of the surface to ``src``, the same every run where two faces are as near (a point as far
    from two faces of a cube inside it): the face is the one nearest to ``src`` moved a hair to the fixed side
    ``AIM``, and the place is the nearest one on that face."""
    size = b.math('ADD', b.math('MULTIPLY', b.math('ADD', dist, b.vmath('LENGTH', src, out="Value")), AIM_SIZE),
                  1.0e-7)
    shift = b.vmath('SCALE', AIM, scale=size)
    first = b.node("GeometryNodeProximity", target_element='FACES')
    b.link(surface, first.inputs[0])
    b.link(b.vmath('ADD', src, shift), _sample_input(first))
    back = b.node("GeometryNodeProximity", target_element='FACES')
    b.link(surface, back.inputs[0])
    # from the point most of the way toward that place: as near that face as can be, so its nearest place there
    b.link(b.vmath('ADD', src, b.vmath('SCALE', b.vmath('SUBTRACT', b.vmath('SUBTRACT', first.outputs["Position"],
                                                                         shift), src), scale=0.99)),
           _sample_input(back))
    return back.outputs["Position"]


def _face_normal_at(b, surface, src, place, fallback):
    """The shading normal at ``place`` (the nearest place of the surface to ``src``), the same every run: read with a
    ray from ``src`` aimed a hair to one fixed side of ``place``, so a place on an edge or a corner always takes the
    normal of the same face and a place inside a face its own face's. A point right on the surface takes
    ``fallback``."""
    to = b.vmath('SUBTRACT', place, src)
    dist = b.vmath('LENGTH', to, out="Value")
    k = b.vmath('NORMALIZE', to)
    side = b.vmath('SUBTRACT', AIM, b.vmath('SCALE', k, scale=b.vmath('DOT_PRODUCT', AIM, k, out="Value")))
    size = b.math('ADD', b.math('MULTIPLY', b.math('ADD', dist, b.vmath('LENGTH', place, out="Value")), AIM_SIZE),
                  1.0e-6)
    aim = b.vmath('SUBTRACT', b.vmath('ADD', place, b.vmath('SCALE', side, scale=size)), src)
    ray = b.node("GeometryNodeRaycast", data_type='FLOAT_VECTOR')
    b.link(surface, ray.inputs["Target Geometry"])
    b.link(_shading_normal(b), _value_input(ray, "Attribute"))
    b.link(src, ray.inputs["Source Position"])
    b.link(b.vmath('NORMALIZE', aim), ray.inputs["Ray Direction"])
    b._in(ray.inputs["Ray Length"], b.math('ADD', b.math('MULTIPLY', b.vmath('LENGTH', aim, out="Value"), 1.01), 1e-6))
    use = b.math('MULTIPLY', ray.outputs["Is Hit"], b.math('GREATER_THAN', dist, b.math('MULTIPLY', size, 2.0)))
    return _pick_v(b, use, b.vmath('NORMALIZE', _value_output(ray, "Attribute")), b.vmath('NORMALIZE', fallback))


def _sample_input(node):
    """The Geometry Proximity node's sample position input."""
    for name in ("Sample Position", "Source Position"):
        if name in node.inputs:
            return node.inputs[name]
    return node.inputs[2]


def _value_input(node, name="Value"):
    return next(s for s in node.inputs if s.name == name and s.enabled)


def _value_output(node, name="Value"):
    return next(s for s in node.outputs if s.name == name and s.enabled)


def group():
    ng = bpy.data.node_groups.get(GROUP)
    if ng is not None and ng.bl_idname == 'GeometryNodeTree' and ng.get(VERSION_PROP) == VERSION:
        return ng
    if ng is not None:
        ng.name = GROUP + ".old"
    return build_group()


def is_node(md):
    return md.type == 'NODES' and md.node_group is not None and md.node_group.name.startswith(GROUP)


def ident(md, name):
    item = md.node_group.interface.items_tree.get(name) if md.node_group is not None else None
    return item.identifier if item is not None else None


def get(md, name):
    from .. import compat
    key = ident(md, name)
    return compat.gn_input_get(md, key) if key is not None else None


def set_(md, name, value):
    """Change attribute ``name`` of the node ``md`` (every entry: option box, Channel Box, Attribute Editor, Add
    surfaces); the points follow right away."""
    from .. import compat
    key = ident(md, name)
    if key is None:
        return
    if name in INTS:
        lo, hi = INTS[name]
        value = max(lo, min(hi, int(round(value))))
    elif name != "Target":
        if name == "Envelope":
            value = max(ENVELOPE[0], min(ENVELOPE[1], float(value)))
        else:
            value = float(value) if name in ("Offset", "Target Inflation") else bool(value)
    compat.gn_input_set(md, key, value)
    md.id_data.update_tag()


def path(name):
    """The data path, on any of these nodes, of input ``name`` (what a key on it animates)."""
    from .. import compat
    ng = bpy.data.node_groups.get(GROUP)
    item = ng.interface.items_tree.get(name) if ng is not None else None
    return compat.gn_input_path(item.identifier) if item is not None else None


def add(ob, name, group_name, target, values=None):
    """The node ``name`` on ``ob`` wrapping onto ``target``; ``values``: {input name: value} (Projection an index into
    PROJECTIONS, lengths in Blender units); ``group_name``: its weights (vertex group)."""
    md = ob.modifiers.new(name, 'NODES')
    md.node_group = group()
    set_(md, "Target", target)
    for key, value in (values or {}).items():
        set_(md, key, value)
    if group_name:
        from .. import compat
        compat.gn_input_attribute(md, ident(md, "Weight"), group_name)
    return md


# --- one way to read / change a kit shrinkWrap (either modifier) ------------------------------------------------

def target(md):
    return get(md, "Target") if md.type == 'NODES' else md.target


def set_target(md, ob):
    if md.type == 'NODES':
        set_(md, "Target", ob)
    else:
        md.target = ob


def copy(model, ob, name, group_name):
    """A node ``name`` on ``ob`` with ``model``'s settings (Deform > ShrinkWrap > Add surfaces)."""
    if model.type == 'NODES':
        values = {k: get(model, k) for k in VALUES}
        return add(ob, name, group_name, target(model), {k: v for k, v in values.items() if v is not None})
    md = ob.modifiers.new(name, 'SHRINKWRAP')
    if group_name:
        md.vertex_group = group_name
    for key in ("target", "wrap_method", "wrap_mode", "use_positive_direction", "use_negative_direction",
                "use_project_x", "use_project_y", "use_project_z", "offset"):
        setattr(md, key, getattr(model, key))
    return md
