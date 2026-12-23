# SPDX-License-Identifier: GPL-3.0-or-later
"""maya.cmds look-alike 3 (Issue #122): node types, attribute queries, units, sets, shading nodes, polygon
queries / extrude, camera.

Everything goes through the kit's own data so a script gives what the menus give:

- Maya nodes that aren't DAG objects (``_node``): materials (``operators/material.py``; Blender's materials,
  with the Maya type an older kit version recorded), a ``file`` texture = a Shader node group holding an Image Texture node (outputs
  ``outColor`` / ``outAlpha``; Blender has no free-standing shader node, a group can be shared by every
  material it is connected to like Maya's node), sets = kit sets (``operators/sets.py``), shading groups =
  ``<material>SG`` (``material.shading_group_name``), initialShadingGroup = the shapes without a material, creation nodes (``prim_history``),
  extrusions (``operators/extrude_record.py`` records + the per-mesh list ``HISTORY_PROP`` the commands keep), constraints
  (``cb_inputs.constraint_node_name``), bones = joints.
- ``currentUnit`` = the scene's unit settings / frame rate (Maya's working units are the scene's display units);
  ``ls`` / ``getAttr`` / ``setAttr`` / ``select`` / ``objExists`` learn these nodes in
  ``_extend_shim`` (the shim's versions handle DAG objects only).

Code: cmds_nodes (non-DAG nodes, nodeType / objectType), cmds_attributes (attributeQuery, node attribute values),
cmds_units (currentUnit), cmds_sets_shading (sets, shadingNode, texture connections), cmds_poly (polyExtrudeFacet,
polyEvaluate, listHistory); this module keeps exactWorldBoundingBox, camera and ``_extend_shim`` and re-exports the
commands for cmds_shim.
"""

import bpy

from . import cmds_shim as _shim
from .cmds_nodes import split_plug
from .cmds_nodes import (HISTORY_PROP, TEXTURE_PROP, FILE_NAME_PROP, DEFAULT_SETS, DEFAULT_NODES, CHAINS, Node,
                         _chain, _dag, _node, _materials, _material_type, _textures, _shading_groups,
                         _extrusion_nodes, nodeType, objectType, unique_node_name,
                         select_nodes, extra_selection, set_extra_selection)  # noqa: F401
from .cmds_attributes import (TRANSFORM_ATTRS, nice_name, attributeQuery, _MISSING, EXTRUDE_ATTRS,
                              _node_attr_value, _set_node_attr)  # noqa: F401
from .cmds_units import LINEAR, ANGLE, TIME, currentUnit  # noqa: F401
from .cmds_sets_shading import (_set_members, sets, new_file_texture, shadingNode, connect_texture,
                                shading_sources)  # noqa: F401
from .cmds_poly import compact_components, polyExtrudeFacet, polyEvaluate, listHistory  # noqa: F401

_Flags = _shim._Flags
_flatten = _shim._flatten


def exactWorldBoundingBox(*args, **kwargs):
    """World bounding box of the shapes' points (evaluated, with everything under the objects), Maya units, in the
    kit's axes like ``xform -q -bb`` (xmin ymin zmin xmax ymax zmax)."""
    f = _Flags("exactWorldBoundingBox", kwargs)
    f.get("calculateExactly", "ce", False)
    f.get("ignoreInvisible", "ii", False)
    f.done()
    obs = _shim._objects(args)
    context = bpy.context
    context.view_layer.update()
    dg = context.evaluated_depsgraph_get()
    pts = []
    for ob in obs:
        for o in [ob, *ob.children_recursive]:
            if o.mode == 'EDIT' and o.type == 'MESH':
                o.update_from_editmode()
            ev = o.evaluated_get(dg)
            if o.type == 'MESH' and len(ev.data.vertices):
                mw = ev.matrix_world
                pts += [mw @ v.co for v in ev.data.vertices]
            elif o.type != 'MESH':
                pts += _shim._corners(o)
    if not pts:
        return [0.0] * 6
    k = _shim.linear_factor()
    return [min(p[i] for p in pts) / k for i in range(3)] + [max(p[i] for p in pts) / k for i in range(3)]


def camera(*args, **kwargs):
    """``camera`` = Create > Camera (``create.KINDS['CAMERA']``: camera1 / cameraShape1, a 35 mm lens on 36 x 24 mm
    film, level like Maya's) with Fit Resolution Gate Horizontal, like Maya's ``camera`` command (the menu's camera
    starts with Fill); selected; returns [transform, shape]."""
    from ..operators import create, film_fit
    f = _Flags("camera", kwargs)
    focal = f.get("focalLength", "fl")
    near = f.get("nearClipPlane", "ncp")
    far = f.get("farClipPlane", "fcp")
    ortho = f.get("orthographic", "o")
    width = f.get("orthographicWidth", "ow")
    f.get("position", "p")
    f.done()
    if args:
        raise RuntimeError("camera: editing an existing camera is not supported")
    context = bpy.context
    ob = create.create(context, 'CAMERA')
    data = ob.data
    film_fit.set_fit(data, 'HORIZONTAL')
    k = _shim.linear_factor()
    if focal is not None:
        data.lens = float(focal)
    if near is not None:
        data.clip_start = float(near) * k
    if far is not None:
        data.clip_end = float(far) * k
    if ortho is not None:
        data.type = 'ORTHO' if ortho else 'PERSP'
    # the camera command's own Orthographic Width is 10 (the Create menu's camera: 30)
    data.ortho_scale = (10.0 if width is None else float(width)) * k
    _shim._view_layer()
    _shim._select_only([ob])
    return [ob.name, _shim.shape_of(ob)]


# --- non-DAG selection, ls / select / getAttr / setAttr / objExists for these nodes ----------------------------------

def _node_list():
    """Every non-DAG Maya node: (name, type)."""
    from ..operators import sets as kit_sets
    out = [(m.name, _material_type(m)) for m in _materials()]
    out += [(g.name, g[TEXTURE_PROP]) for g in _textures()]
    out += [(c.name, "objectSet") for c in kit_sets.all_sets()]
    out += list(DEFAULT_SETS.items()) + [(n, "shadingEngine") for n in _shading_groups()]
    out += list(DEFAULT_NODES.items())
    return out


# Maya material types of older kit materials (their recorded type) besides the surface shaders new materials stand for
_OLD_TYPES = {"surfaceShader", "rampShader", "layeredShader", "useBackground"}


def _material_types():
    from ..operators import material
    return set(material.SURFACE_TYPES) | _OLD_TYPES | {"material"}


_SET_SELECT_FLAGS = {"replace", "r", "add", "af", "addFirst", "toggle", "tgl", "deselect", "d"}


def _select_sets(colls, kwargs):
    """``select <set> ...`` with only sets named: Create > Sets' Select Set Members rule (``sets.select_members``):
    the members, hidden and Template ones too, components in Edit Mode, joints as joints."""
    from ..operators import sets as kit_sets
    on = {k for k, v in kwargs.items() if v}
    mode = 'TOGGLE' if on & {"toggle", "tgl"} else 'DESELECT' if on & {"deselect", "d"} else \
        'ADD' if on & {"add", "af", "addFirst"} else 'REPLACE'
    for i, coll in enumerate(colls):
        kit_sets.select_members(bpy.context, coll, 'ADD' if mode == 'REPLACE' and i else mode)
    set_extra_selection([])
    return None


def _picked_first():
    from ..ui import cb_nodes
    return cb_nodes.picked_first()


def _picked_order():
    from ..ui import cb_nodes
    return cb_nodes.picked_order()


_LIST_FLAGS = {"replace", "r", "add", "af", "addFirst", "toggle", "tgl", "deselect", "d"}


def _is_shape(name):
    return isinstance(name, str) and not any(c in name for c in "*?") and _shim._is_shape_name(name)


def _picked_shapes():
    """The shape names among the nodes picked beside the object selection."""
    return [n for n in extra_selection() if _is_shape(n)]


def _short(name):
    """The selection list name of ``name``: a DAG node's short name, a non-DAG node's own name."""
    hit = _dag(name)
    if hit is None:
        found = _node(name)
        if found is None:
            raise ValueError(f"No object matches name: {name}")
        return found.name
    kind, ob = hit
    return _shim.shape_of(ob) if kind == 'S' else ob.name


def _wild(name):
    """A wildcard name (``*`` / ``?``) of whole nodes (not components: pCube1.vtx[*])."""
    return isinstance(name, str) and any(c in name for c in "*?") and "." not in name


def _node_names():
    """Every non-DAG node name the kit has: materials, textures, sets, shading groups, creation, extrusion and
    deformer nodes."""
    from ..operators import prim_history
    from ..ui import cb_inputs
    from ..ui.ae_nodes import modifier_node
    out = [n for n, _t in _node_list()]
    for ob in bpy.context.scene.objects:
        node = prim_history.node_dict(prim_history.owner_of(ob))
        if node is not None:
            out.append(node.get("name"))
        if ob.type == 'MESH':
            out += [n for n, _t, _v in _extrusion_nodes(ob)]
        for md in cb_inputs._inputs(ob):
            if md.id_data == ob and cb_inputs.node_attrs(md):
                out.append(modifier_node(ob, md)[0])
    out += _constraint_names()
    return list(dict.fromkeys(n for n in out if n))


def _constraint_names():
    """Constraint node names (pCube2_parentConstraint1, uvPin1): one per Maya node, named like the Channel Box
    INPUTS and ``ls -type constraint`` name it (``cb_inputs.constraint_node_name``)."""
    from ..operators import constrain_multi
    from ..ui import cb_inputs
    out = []
    for ob in bpy.context.scene.objects:
        for target in [ob, *(ob.pose.bones if ob.pose is not None else ())]:
            for con in cb_inputs.constraints(target):
                if constrain_multi.is_head(con, target) and cb_inputs.maya_constraint_type(con) is not None:
                    out.append(cb_inputs.constraint_node_name(target, con))
    return out


def match_nodes(pattern):
    """Every node name a wildcard ``pattern`` matches: transforms, shapes, joints and non-DAG nodes, case-sensitive,
    in plain byte order of the short name like Maya (capitals before lowercase: pCube1, pSphere1, particle1, persp;
    DAG and non-DAG nodes mixed: ffd1, ffd1Lattice; the order nodes were made in doesn't count). ls and select both
    use it."""
    import fnmatch
    from .cmds_rig_common import joint_names
    names = []
    for ob in bpy.context.scene.objects:
        names += [ob.name, _shim.shape_of(ob)]
    names += joint_names() + _node_names()
    return sorted({n for n in names if n and fnmatch.fnmatchcase(n, pattern)})


def expand_names(names):
    """``select``'s names with each wildcard replaced by the nodes it matches (``match_nodes``): the arguments in
    their order, name order only within one argument (select "pS*" "pC*" = pSphere1, pSphereShape1, pCube1,
    pCubeShape1). A wildcard that matches nothing fails the whole command before the selection changes, like Maya:
    "No object matches name: <pattern>" (with -add too, and when the other names match)."""
    out = []
    for n in names:
        if _wild(n):
            hits = match_nodes(n)
            if not hits:
                raise ValueError(f"No object matches name: {n}")
            out += hits
        else:
            out.append(n)
    return list(dict.fromkeys(out))


def select_names(names, flags=()):
    """Maya's select of node names with the flags ``flags`` (add, tgl, d, af): transforms and shapes as separate
    entries of the selection list (``_select_list``); an Outliner shape row's click comes here too."""
    return _select_list(names, set(flags), _shim.ls(sl=True))


def _select_list(names, on, now):
    """``select`` once a shape is named or picked: Maya's selection list (``now``, ``ls -sl``) changed by the flags,
    transforms and shapes as separate entries (select cameraShape1 = [cameraShape1]; select -add cameraShape1 with
    camera1 = [camera1, cameraShape1]). A shape's object is selected in Blender, the transform stays out of the list
    (``cb_nodes.set_picked_nodes`` shapes)."""
    named = list(dict.fromkeys(_short(n) for n in names))
    rest = [n for n in now if n not in named]
    if on & {"deselect", "d"}:
        out = rest
    elif on & {"toggle", "tgl"}:
        out = rest + [n for n in named if n not in now]
    elif on & {"addFirst", "af"}:
        out = named + rest
    elif on & {"add"}:
        out = rest + named
    else:
        out = named
    objects, nodes, transforms, first = [], [], set(), None
    for n in out:
        ob = bpy.data.objects.get(n)
        if ob is not None:
            transforms.add(ob)
            first = False if first is None else first
        else:
            hit = _dag(n)
            ob = hit[1] if hit is not None else None
            nodes.append(n)
            first = True if first is None else first
        if ob is not None:
            if ob in objects:
                objects.remove(ob)
            objects.append(ob)
    lead = ([o for o in objects if o in transforms] or objects)[-1:]
    if lead:                                  # the last transform leads (Blender's active object)
        objects.remove(lead[0])
        objects.append(lead[0])
    from ..operators import dag
    dag.set_picked(bpy.context, objects)
    shapes = [o.name for o in objects if o not in transforms]
    set_extra_selection(nodes, first=bool(first) and bool(transforms), shapes=shapes, order=out)
    return None


def _extend_shim():
    """Teach the shim's ls / select / getAttr / setAttr / objExists the non-DAG nodes above (they stay the shim's
    for DAG objects)."""
    ls0, select0, get0, set0, exists0 = _shim.ls, _shim.select, _shim.getAttr, _shim.setAttr, _shim.objExists

    def ls(*args, **kwargs):
        kw = dict(kwargs)
        mats = kw.pop("materials", kw.pop("mat", False))
        texs = kw.pop("textures", kw.pop("tex", False))
        typ = kw.get("type", kw.get("typ"))
        names = list(_flatten(args))
        dag_names = [n for n in names if any(c in str(n) for c in "*?") or _dag(n) is not None]
        node_names = [n for n in names if n not in dag_names]
        node_names += [m for n in dag_names if _wild(n) for m in match_nodes(n)]     # ls "*Shape*": DG nodes too
        if not (mats or texs or kw.get("selection") or kw.get("sl")) and any(_wild(n) for n in names):
            return _ls_names(names, kw)
        if mats or texs:
            out = [n for n, t in _node_list() if (mats and t in _material_types()) or (texs and t == "file")]
            return [n for n in out if not names or n in node_names]
        types = [] if typ is None else list(typ) if isinstance(typ, (list, tuple)) else [typ]
        if names and not dag_names:
            out = []
        elif names:
            out = ls0(*dag_names, **kw)
        else:
            out = ls0(**kw)
        extra = []
        if kw.get("selection") or kw.get("sl"):
            order = _picked_order() if not names and not set(kw) - {"selection", "sl", "long", "l"} else None
            if order is not None:           # the selection list as select made it (pSphere1, pSphereShape1, pCube1)
                return [ls0(n, long=True)[0] if (kw.get("long") or kw.get("l")) and _dag(n) is not None else n
                        for n in order]
            extra = extra_selection() if not names else []
            if extra and (kw.get("long") or kw.get("l")):
                extra = [ls0(n, long=True)[0] if _is_shape(n) else n for n in extra]
            if extra and _picked_first():
                return extra + [n for n in out if n not in extra]
        elif types:
            extra = sorted(n for n, t in _node_list() if any(x in _chain(t) for x in types))
        for n in node_names:
            found = _node(n)
            if found is not None and (not types or any(x in _chain(found.type) for x in types)):
                extra.append(found.name)
        return out + [n for n in extra if n not in out]

    def _ls_names(names, kw):
        """ls with wildcards: each argument in its order, a wildcard's nodes in name order (``match_nodes``), the
        flags (-type, -long) on each node."""
        types = kw.get("type", kw.get("typ"))
        types = [] if types is None else list(types) if isinstance(types, (list, tuple)) else [types]
        out = []
        for n in names:
            for m in (match_nodes(n) if _wild(n) else [n]):
                if _dag(m) is not None:
                    got = ls0(m, **kw)
                else:
                    found = _node(m)
                    got = [found.name] if found is not None and (
                        not types or any(x in _chain(found.type) for x in types)) else []
                out += [x for x in got if x not in out]
        return out

    def select(*args, **kwargs):
        names = list(_flatten(args))
        if any(_wild(n) for n in names):
            names = expand_names(names)     # select "camera*" = the nodes ls "camera*" lists, like Maya
        found_sets = [_node(n) for n in names if not any(c in str(n) for c in "*?") and _dag(n) is None]
        if names and len(found_sets) == len(names) and all(f is not None and f.kind == 'SET' for f in found_sets) \
                and set(kwargs) <= _SET_SELECT_FLAGS:
            return _select_sets([f.data for f in found_sets], kwargs)
        dag, nodes = [], []
        for n in names:
            found = None if (any(c in str(n) for c in "*?") or _dag(n) is not None) else _node(n)
            if found is not None and found.kind == 'SET':
                dag += _set_members(found)          # Maya: select <set> = its members
            elif found is not None:
                nodes.append(found.name)
            else:
                dag.append(n)
        on = {k for k, v in kwargs.items() if v}
        if (names and set(kwargs) <= _LIST_FLAGS and not any(any(c in str(n) for c in "*?") for n in names)
                and (any(_is_shape(n) for n in names) or _picked_shapes())
                and not any(_dag(n) is None and getattr(_node(n), "kind", None) == 'SET' for n in names)):
            return _select_list(names, on, ls(sl=True))
        now = [n for n in extra_selection() if not _is_shape(n)]
        if names and not dag and nodes and not on - {"r", "replace"}:
            result = select0(clear=True)        # select ffd1: the node replaces the selection, like Maya
        else:
            result = select0(*dag, **kwargs) if (dag or not names) else None
        # the picked nodes by Maya's select flags; -addFirst puts them before the selected objects
        rest = [n for n in now if n not in nodes]
        if on & {"deselect", "d"}:
            nodes = rest
        elif on & {"toggle", "tgl"}:
            nodes = rest + [n for n in nodes if n not in now]
        elif on & {"add", "addFirst", "af"}:
            nodes = nodes + rest if on & {"addFirst", "af"} else rest + nodes
        set_extra_selection(nodes, first=bool(on & {"addFirst", "af"}))
        return result

    def getAttr(attr, **kwargs):
        text = str(attr)
        node, name = split_plug(text)
        if name and _dag(node) is None:
            found = _node(node)
            if found is not None and found.kind == 'DEFORMER':
                from . import cmds_node_attrs
                return cmds_node_attrs.get_attr(found, name, kwargs)
            if found is not None and found.kind == 'HISTORY':
                from ..operators import creation_keys
                name = creation_keys.attribute(found.type, name) or name      # a short name (polyCube1.w)
                if kwargs.get("time", kwargs.get("t")) is not None:
                    hit = creation_keys.plug(text)          # a creation node's attribute at a time: its curve there
                    if hit is not None:
                        return creation_keys.value_at(hit[0], hit[1], kwargs.get("time", kwargs.get("t")))
            if found is not None:
                value = _node_attr_value(found, name)
                if value is not _MISSING:
                    if kwargs.get("type") or kwargs.get("typ"):
                        return "float3" if isinstance(value, list) else "string" if isinstance(value, str) else \
                            "bool" if isinstance(value, bool) else "long" if isinstance(value, int) else "float"
                    return value
        return get0(attr, **kwargs)

    def setAttr(attr, *values, **kwargs):
        text = str(attr)
        node, name = split_plug(text)
        if name and _dag(node) is None:
            found = _node(node)
            if found is not None and found.kind == 'DEFORMER':
                from . import cmds_node_attrs
                return cmds_node_attrs.set_attr(found, name, values, kwargs)
            if found is not None and found.kind == 'HISTORY' and not kwargs:
                from ..operators import creation_keys
                if creation_keys.set_attr(text, list(_flatten(values))):     # the Channel Box row's writer
                    return None
            if found is not None:
                kw = {k: v for k, v in kwargs.items() if k not in ("type", "typ")}
                if not kw and _set_node_attr(found, name, values):
                    return None
        return set0(attr, *values, **kwargs)

    def objExists(name, **kwargs):
        if exists0(name, **kwargs):
            return True
        node, attr = split_plug(name)
        found = _node(node)
        if found is None:
            return False
        return not attr or _node_attr_value(found, attr) is not _MISSING

    for fn, old in ((ls, ls0), (select, select0), (getAttr, get0), (setAttr, set0), (objExists, exists0)):
        fn.__doc__ = old.__doc__
        fn.__name__ = old.__name__
        fn.__wrapped__ = old
        setattr(_shim, old.__name__, fn)


_extend_shim()
