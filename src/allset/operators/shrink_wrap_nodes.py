# SPDX-License-Identifier: GPL-3.0-or-later
"""Maya's shrinkWrap with Projection Toward Inner Object (no inner object), Toward Center, or Parallel To Axes with no
axis on: these three give the same points in Maya. Each deformed point p moves to the first place where the segment
from p to the centre meets the target's surface; a point whose segment misses the surface stays where it is
(Closest If No Intersection off). A point inside the target moves too when its segment leaves the target. The centre
is the deformed object's pivot (its origin), which also stays put when the target moves.

Blender's Shrinkwrap modifier has no projection toward a point, so for these projections the kit shrinkWrap is a
Geometry Nodes modifier named like the node (``shrinkWrap1``) on one shared node group; Vertex Normals, Closest and
Parallel To Axes with an axis on stay Blender's Shrinkwrap modifier (operators/deformers.py). The weights are the
vertex group of the node's name (weight 1 on the deformed points), which Deform > Paint Weights > ShrinkWrap paints.
Offset keeps the point that far from the target's surface along the surface normal, like Blender's Shrinkwrap.
Bidirectional, Reverse and Along X / Y / Z are kept as the node's values for the Channel Box and the Attribute
Editor; they don't change these projections' points.
"""

import bpy

from .wire_deformer import _B

GROUP = ".Allset ShrinkWrap"      # leading dot: hidden in node menus
VERSION_PROP = "allset_shrink_wrap_version"
VERSION = 1
# projections whose points this node computes
TOWARD_CENTER = ("Toward Inner Object", "Toward Center", "Parallel To Axes")

INPUTS = (("Target", 'NodeSocketObject', None), ("Offset", 'NodeSocketFloat', 0.0),
          ("Weight", 'NodeSocketFloat', 1.0), ("Bidirectional", 'NodeSocketBool', False),
          ("Reverse", 'NodeSocketBool', False), ("Along X", 'NodeSocketBool', False),
          ("Along Y", 'NodeSocketBool', False), ("Along Z", 'NodeSocketBool', False))


def wants_node(projection, along=(False, False, False)):
    """The Maya projection is one this node computes (Parallel To Axes only with no axis on)."""
    if projection == "Parallel To Axes":
        return not any(along)
    return projection in TOWARD_CENTER


def build_group():
    ng = bpy.data.node_groups.new(GROUP, 'GeometryNodeTree')
    ng[VERSION_PROP] = VERSION
    ng.interface.new_socket("Geometry", in_out='INPUT', socket_type='NodeSocketGeometry')
    for name, stype, default in INPUTS:
        s = ng.interface.new_socket(name, in_out='INPUT', socket_type=stype)
        if default is not None:
            s.default_value = default
    ng.interface.new_socket("Geometry", in_out='OUTPUT', socket_type='NodeSocketGeometry')
    b = _B(ng)
    gin = b.node("NodeGroupInput")
    gout = b.node("NodeGroupOutput")
    I = gin.outputs                                             # noqa: E741
    info = b.node("GeometryNodeObjectInfo", transform_space='RELATIVE')     # the target in the object's space
    b.link(I["Target"], info.inputs["Object"])
    p = b.node("GeometryNodeInputPosition").outputs[0]
    to_center = b.vmath('SCALE', p, scale=-1.0)                 # the centre = the object's origin (its pivot)
    length = b.vmath('LENGTH', to_center, out="Value")
    ray = b.node("GeometryNodeRaycast")
    b.link(info.outputs["Geometry"], ray.inputs["Target Geometry"])
    b.link(p, ray.inputs["Source Position"])
    b.link(b.vmath('NORMALIZE', to_center), ray.inputs["Ray Direction"])
    # the whole segment, its end (the centre) included
    b.link(b.math('ADD', b.math('MULTIPLY', length, 1.000001), 1e-6), ray.inputs["Ray Length"])
    is_hit = ray.outputs["Is Hit"]
    hit = b.vmath('ADD', ray.outputs["Hit Position"], b.vmath('SCALE', ray.outputs["Hit Normal"], scale=I["Offset"]))
    hit = b.vmath('SCALE', hit, scale=is_hit)           # a miss that ends on the surface: the centre (0, 0, 0)
    # a segment ending right on the surface (a vertex at the centre) can slip past it: the centre is that place
    near = b.node("GeometryNodeProximity")
    b.link(info.outputs["Geometry"], near.inputs[0])
    b.link(_zero(b), _sample_input(near))
    on_end = b.math('LESS_THAN', near.outputs["Distance"], 1e-5)
    w = b.math('MULTIPLY', b.math('MAXIMUM', is_hit, on_end), I["Weight"])
    sp = b.node("GeometryNodeSetPosition")
    b.link(I["Geometry"], sp.inputs["Geometry"])
    b.link(b.vmath('SCALE', b.vmath('SUBTRACT', hit, p), scale=w), sp.inputs["Offset"])
    b.link(sp.outputs["Geometry"], gout.inputs[0])
    return ng


def _zero(b):
    n = b.node("FunctionNodeInputVector")
    n.vector = (0.0, 0.0, 0.0)
    return n.outputs[0]


def _sample_input(node):
    """The Geometry Proximity node's sample position input."""
    for name in ("Sample Position", "Source Position"):
        if name in node.inputs:
            return node.inputs[name]
    return node.inputs[2]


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
    from .. import compat
    key = ident(md, name)
    if key is not None:
        compat.gn_input_set(md, key, value)
        md.id_data.update_tag()


def path(name):
    """The data path, on any of these nodes, of input ``name`` (what a key on it animates)."""
    from .. import compat
    ng = bpy.data.node_groups.get(GROUP)
    item = ng.interface.items_tree.get(name) if ng is not None else None
    return compat.gn_input_path(item.identifier) if item is not None else None


def add(ob, name, group_name, target, offset=0.0, flags=None):
    """The node ``name`` on ``ob`` wrapping onto ``target``; ``group_name``: its weights (vertex group)."""
    md = ob.modifiers.new(name, 'NODES')
    md.node_group = group()
    set_(md, "Target", target)
    set_(md, "Offset", float(offset))
    for key, value in (flags or {}).items():
        set_(md, key, bool(value))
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


FLAGS = ("Bidirectional", "Reverse", "Along X", "Along Y", "Along Z")


def copy(model, ob, name, group_name):
    """A node ``name`` on ``ob`` with ``model``'s settings (Deform > ShrinkWrap > Add surfaces)."""
    if model.type == 'NODES':
        return add(ob, name, group_name, target(model), get(model, "Offset") or 0.0,
                   {k: get(model, k) for k in FLAGS})
    md = ob.modifiers.new(name, 'SHRINKWRAP')
    if group_name:
        md.vertex_group = group_name
    for key in ("target", "wrap_method", "wrap_mode", "use_positive_direction", "use_negative_direction",
                "use_project_x", "use_project_y", "use_project_z", "offset"):
        setattr(md, key, getattr(model, key))
    return md
