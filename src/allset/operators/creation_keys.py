# SPDX-License-Identifier: GPL-3.0-or-later
"""Keys on the attributes of a polygon creation node (polyCube1 Width, Subdivisions Height ...), like Maya.

Maya's creation node attributes are keyable: with polyCube1 open in the Channel Box INPUTS (it joins the selection),
S and Key > Set Key key its keyable attributes with the object's (Axis X / Y / Z, Height Baseline, Width, Height,
Depth, Subdivisions Width / Height / Depth), Channels > Key All Keyable keys the rows the Channel Box shows (no Axis),
Key Selected keys the selected rows, and the script command setKeyframe polyCube1.width keys one attribute. With
the node picked alone (select polyCube1) S, Set Key and setKeyframe key the node's attributes and not the object's.
Which attributes are keyable is Maya's list per node type (``KEYABLE``: Create UVs and Round Cap are not). Playback
rebuilds the shape from the keyed values.

The node is an ID property on the mesh (``prim_history.KEY``); a key is a real F-curve on the mesh's own animation at
``["allset_history"]["attrs"]["<attribute>"]``, in the node's units (lengths in Maya units, angles in degrees), in a
group named after the node, so the Graph Editor shows the curve under polyCube1. The curve keeps the node's stored
attribute: Axis Y / Z rows show the scene axes (``prim_history.SCENE_VIEW``) and key the stored Y-up attribute
behind them. After every frame change (and after an animation edit) ``sync`` rebuilds each mesh whose keyed values
differ from the values it was built from (``node["built"]``).

Every entry keys through ``key`` (cb_values.keyframe: S, Set Key, Key Selected, Key All Keyable, Breakdown, Auto Key;
the script commands setKeyframe / keyframe / cutKey / getAttr -time through cb_values and the plug helpers here).
Only polygon nodes: a NURBS creation node is rebuilt into new curve data with edit-mode operators, which a frame
change cannot run, so its attributes are not keyed. A mesh edited after creation has no live node any more
(``prim_history.node_of``): its curves stay but rebuild nothing.
"""

import math

import bpy
from bpy.app.handlers import persistent

from .. import compat
from . import prim_history, prim_shapes

PREFIX = "ph:"      # ui/cb_keys.HISTORY_PREFIX


def _name(key):
    return key[len(PREFIX):]


def stored_name(name):
    """(stored attribute, sign) behind a Channel Box row name (Axis Y shows the stored axisZ, negated)."""
    return prim_history.SCENE_VIEW.get(name, (name, 1.0))


def row_name(stored):
    """The Channel Box row name of a stored attribute (inverse of ``stored_name``)."""
    for shown, (s, _sign) in prim_history.SCENE_VIEW.items():
        if s == stored:
            return shown
    return stored


def data_path(stored):
    return f'["{prim_history.KEY}"]["attrs"]["{stored}"]'


PATH_HEAD = f'["{prim_history.KEY}"]["attrs"]["'


def supported(node_type):
    return node_type in prim_shapes.POLY


_AXES = (("axisX", "axx"), ("axisY", "axy"), ("axisZ", "axz"), ("heightBaseline", "hbl"))

# Maya's keyable attributes of each polygon creation node (listAttr -k, in its order) with their short names (-sn),
# under the kit's stored attribute names. Create UVs, Round Cap and Round Cap Height Compensation are shown in the
# Channel Box but not keyable; Helix Direction is not keyable either.
KEYABLE = {t: _AXES + rest for t, rest in {
    "polyCube": (("width", "w"), ("height", "h"), ("depth", "d"), ("subdivisionsWidth", "sw"),
                 ("subdivisionsHeight", "sh"), ("subdivisionsDepth", "sd")),
    "polySphere": (("radius", "r"), ("subdivisionsAxis", "sa"), ("subdivisionsHeight", "sh")),
    "polyCylinder": (("radius", "r"), ("height", "h"), ("subdivisionsAxis", "sa"), ("subdivisionsHeight", "sh"),
                     ("subdivisionsCaps", "sc")),
    "polyCone": (("radius", "r"), ("height", "h"), ("subdivisionsAxis", "sa"), ("subdivisionsHeight", "sh"),
                 ("subdivisionsCap", "sc")),
    "polyTorus": (("radius", "r"), ("sectionRadius", "sr"), ("twist", "tw"), ("subdivisionsAxis", "sa"),
                  ("subdivisionsHeight", "sh")),
    "polyPlane": (("width", "w"), ("height", "h"), ("subdivisionsWidth", "sw"), ("subdivisionsHeight", "sh")),
    "polyPipe": (("radius", "r"), ("height", "h"), ("thickness", "t"), ("subdivisionsAxis", "sa"),
                 ("subdivisionsHeight", "sh"), ("subdivisionsCaps", "sc")),
    "polyHelix": (("coils", "c"), ("height", "h"), ("width", "w"), ("radius", "r"), ("subdivisionsAxis", "sa"),
                  ("subdivisionsCoil", "sco"), ("subdivisionsCaps", "sc")),
    "polyPrism": (("length", "l"), ("sideLength", "w"), ("numberOfSides", "ns"), ("subdivisionsHeight", "sh"),
                  ("subdivisionsCaps", "sc")),
    "polyPyramid": (("sideLength", "w"), ("numberOfSides", "ns"), ("subdivisionsHeight", "sh"),
                    ("subdivisionsCaps", "sc")),
    "polyPrimitiveMisc": (("radius", "r"), ("sideLength", "l")),        # Soccer Ball
}.items()}


def _long(*names):
    return tuple((n, n) for n in names)     # the modelingToolkit nodes: no short names (-sn = the long name)


# Disc, Platonic, Gear and Super Shape have no Axis; Super Shape's Shape is not keyable. Maya's Platonic also lists
# Height Baseline after Radius, which the kit's node does not have (left out by ``keyable_names``).
KEYABLE.update({
    "polyDisc": _long("sides", "subdivisionMode", "subdivisions", "radius", "heightBaseline"),
    "polyPlatonic": _long("primitive", "subdivisionMode", "subdivisions", "radius", "heightBaseline",
                          "sphericalInflation"),
    "polyGear": _long("sides", "radius", "internalRadius", "height", "heightDivisions", "heightBaseline",
                      "gearSpacing", "gearOffset", "gearTip", "gearMiddle", "twist", "taper"),
    "polySuperShape": _long("radius", "heightBaseline", "ellipse0", "ellipse1",
                            *[f"harmonics{i}" for i in range(8)], *[f"ultra{i}" for i in range(16)],
                            "ellipseMirror", "ultraMirror", "horizontalDivisions", "verticalDivisions",
                            "mergeVertices", "horizontalRevolutions", "verticalRevolutions", "verticalOffset",
                            "internalRadius", "xOffset", "zOffset"),
})


def keyable_names(node_type, shown_only=False, short=False):
    """The node's keyable attributes in Maya's listAttr -k order (``KEYABLE``; ``short``: their short names). A node
    type not in that table keys its number attributes (not Create UVs or another choice). ``shown_only``: the rows the
    Channel Box shows (Key All Keyable leaves Axis out)."""
    if not supported(node_type):
        return []
    have = {a[0] for a in prim_shapes.NODES[node_type]}
    if node_type in KEYABLE:
        pairs = [p for p in KEYABLE[node_type] if p[0] in have]
        if shown_only:
            from ..ui import creation_inputs
            rows = set(creation_inputs.cb_rows(node_type))
            pairs = [p for p in pairs if p[0] in rows]
        return [p[1] if short else p[0] for p in pairs]
    names = [a[0] for a in prim_shapes.NODES[node_type] if a[0] != "createUVs" and not isinstance(a[3], tuple)]
    if shown_only:
        from ..ui import creation_inputs
        rows = set(creation_inputs.cb_rows(node_type))
        names = [n for n in names if n in rows]
    return names


def is_keyable_name(ob, key):
    """The creation node row ``key`` is a keyable attribute of ``ob``'s live node."""
    _owner, node = prim_history.node_of(ob)
    return node is not None and _name(key) in keyable_names(node["type"])


def channel_keys(ob, shown_only=False):
    """Channel keys of the keyable attributes of ``ob``'s creation node (what S keys with the node picked; with
    ``shown_only`` what Key All Keyable keys), a row made not keyable left out."""
    if not isinstance(ob, bpy.types.Object):
        return []
    _owner, node = prim_history.node_of(ob)
    if node is None:
        return []
    from ..ui import cb_keys
    return [PREFIX + n for n in keyable_names(node["type"], shown_only) if cb_keys.is_keyable(ob, PREFIX + n)]


def node_object(name):
    """The object whose live creation node is called ``name`` (polyCube1), or None."""
    for ob in bpy.context.scene.objects:
        _owner, node = prim_history.node_of(ob)
        if node is not None and node.get("name") == name:
            return ob
    return None


def picked_alone(context=None):
    """The objects whose creation node is picked by name as the whole selection (select polyCube1 selects polyCube1
    only, like Maya), in pick order."""
    from ..ui import cb_nodes
    out = []
    for name in cb_nodes.nodes_alone(context):
        ob = node_object(name)
        if ob is not None and ob not in out:
            out.append(ob)
    return out


def lead_keys(context=None):
    """[(object, channel keys)]: with creation nodes picked alone (``picked_alone``) what S, Key > Set Key and the
    script command setKeyframe with no names key: each node's keyable attributes and nothing on its object, like
    Maya (select polyCube1; setKeyframe = polyCube1's 10, pCube1 none)."""
    return [(ob, channel_keys(ob)) for ob in picked_alone(context)]


def plug(text):
    """(object, channel key) of ``polyCube1.width`` (a stored attribute name, as getAttr reads it), None when the
    text names no creation node; an unknown attribute raises like setAttr."""
    if not isinstance(text, str):
        return None
    node_name, dot, attr = text.rsplit("|", 1)[-1].partition(".")
    if not dot or bpy.data.objects.get(node_name) is not None:
        return None
    ob = node_object(node_name)
    if ob is None:
        return None
    _owner, node = prim_history.node_of(ob)
    stored = attribute(node["type"], attr)
    if stored is None:
        raise ValueError(f"No attribute '{attr}' on {node_name}")
    return ob, PREFIX + row_name(stored)


def attribute(node_type, name):
    """The node's stored attribute a script names by its long or short name (``w`` -> ``width``), or None."""
    have = {a[0] for a in prim_shapes.NODES.get(node_type, ())}
    if name in have:
        return name
    return next((long for long, short in KEYABLE.get(node_type, ()) if short == name and long in have), None)


def attr_keys(ob, names):
    """Channel keys of the attributes ``names`` (long or short) of ``ob``'s creation node, for the script command
    setKeyframe -attribute: a name the node does not have is skipped without a message, like Maya (polyCube1
    picked alone: -at translateX keys nothing)."""
    _owner, node = prim_history.node_of(ob)
    if node is None:
        return []
    out = []
    for n in names:
        stored = attribute(node["type"], str(n))
        if stored is not None and PREFIX + row_name(stored) not in out:
            out.append(PREFIX + row_name(stored))
    return out


def set_attr(text, values):
    """The script command setAttr polyCube1.width 3 (long or short name, Maya units / degrees): the Channel Box row's
    own writer (``channel_box.write_history``: the node rebuilt, Auto Key). False when ``text`` names no creation
    node."""
    hit = plug(text)
    if hit is None:
        return False
    ob, key = hit
    if len(values) != 1:
        raise ValueError(f"setAttr {text}: expected 1 value(s), got {len(values)}")
    from ..ui import cb_keys, channel_box
    if cb_keys.is_locked(ob, key):
        raise RuntimeError(f"The attribute '{text}' is locked or connected and cannot be modified.")
    _owner, node = prim_history.node_of(ob)
    row = _name(key)
    stored, sign = stored_name(row)
    kind = prim_history.entry_kind(node["type"], stored)
    value = values[0]
    if kind == "BOOL":
        value = bool(value)
    elif kind in ("INT", "ENUM"):
        value = int(math.floor(float(value) + 0.5))
    else:
        value = sign * float(value) + 0.0       # the row shows the scene axes (Axis Y = -axisZ)
    channel_box.write_history(ob, {row: value})
    return True


# --- curves --------------------------------------------------------------------------------------------------------

def fcurve(ob, key):
    owner = prim_history.owner_of(ob)
    fcs = compat.id_fcurve_collection(owner) if owner is not None else None
    if fcs is None:
        return None
    return fcs.find(data_path(stored_name(_name(key))[0]))


def curve_owner(ob, key):
    return prim_history.owner_of(ob)


def node_curves(owner):
    return [fc for fc in compat.id_fcurves(owner) if fc.data_path.startswith(PATH_HEAD)]


def remove_curves(owner):
    """Delete History: the node's curves go with it (Maya deletes polyCube1 and its animation curves)."""
    fcs = compat.id_fcurve_collection(owner)
    for fc in node_curves(owner) if fcs is not None else ():
        fcs.remove(fc)


def _stored_of(fc):
    return fc.data_path[len(PATH_HEAD):-2]


def _cast(node_type, stored, value):
    """A curve value -> the attribute's value: integer and choice attributes round (half up), lengths and numbers
    stay."""
    if prim_history.entry_kind(node_type, stored) in ("INT", "BOOL", "ENUM"):
        return int(math.floor(value + 0.5))
    return float(value)


def key(ob, key, keytype='KEYFRAME', frame=None, value=None):
    """Key creation node row ``key`` of ``ob`` at the current frame (``frame``: at that time with the value now;
    ``value``: that stored value instead). True when a key was set. The one owner of these keys."""
    owner, node = prim_history.node_of(ob)
    if node is None or _name(key) not in keyable_names(node["type"]):
        return False
    stored = stored_name(_name(key))[0]
    group = owner[prim_history.KEY]
    attrs = group["attrs"]
    if stored not in attrs:
        attrs[stored] = prim_history.attrs(owner)[stored]
    if "built" not in group:
        group["built"] = dict(prim_history.attrs(owner))      # the values the shape stands for now
    from ..ui import cb_values
    path = data_path(stored)
    if not cb_values.insert_key(owner, path, -1, keytype, frame, group=node["name"]):
        return False
    if value is not None:
        fcs = compat.id_fcurve_collection(owner)
        fc = fcs.find(path) if fcs is not None else None
        at = bpy.context.scene.frame_current if frame is None else frame
        kp = next((k for k in fc.keyframe_points if abs(k.co.x - at) < 1e-4), None) if fc is not None else None
        if kp is not None:
            dy = float(value) - kp.co.y
            kp.co.y += dy
            kp.handle_left.y += dy
            kp.handle_right.y += dy
            fc.update()
    return True


def key_path(owner, path, keytype='KEYFRAME'):
    """``key`` for the curve at ``path`` on mesh ``owner`` (Auto Key finds the changed curves by path)."""
    ob = next((o for o in _users(owner) if prim_history.node_of(o)[1] is not None), None)
    if ob is None or not path.startswith(PATH_HEAD):
        return False
    return key(ob, PREFIX + row_name(path[len(PATH_HEAD):-2]), keytype)


def value_at(ob, key, time=None):
    """The stored value of row ``key`` at ``time`` (its curve there), or its value now."""
    fc = fcurve(ob, key)
    owner, node = prim_history.node_of(ob)
    stored = stored_name(_name(key))[0]
    if fc is not None and len(fc.keyframe_points) and time is not None:
        return _cast(node["type"], stored, fc.evaluate(float(time))) if node is not None else fc.evaluate(float(time))
    return prim_history.attrs(owner)[stored] if node is not None else None


# --- playback ----------------------------------------------------------------------------------------------------

def _users(owner):
    return [o for o in bpy.data.objects if o.data is owner]


def sync_owner(owner, frame):
    """Rebuild ``owner``'s shape from its keyed values at ``frame`` when they differ from the values it was built
    from. True when it was rebuilt."""
    curves = [fc for fc in node_curves(owner) if not fc.mute and len(fc.keyframe_points)]
    if not curves:
        return False
    obs = _users(owner)
    ob = next((o for o in obs if prim_history.node_of(o)[1] is not None), None)
    if ob is None:
        return False            # edited after creation: no live node, nothing to rebuild
    group = owner[prim_history.KEY]
    ntype = group["type"]
    values = {}
    for fc in curves:
        stored = _stored_of(fc)
        if any(a[0] == stored for a in prim_shapes.NODES[ntype]):
            values[stored] = prim_shapes.clamp(ntype, stored, _cast(ntype, stored, fc.evaluate(frame)))
    built = group.get("built")
    built = built.to_dict() if hasattr(built, "to_dict") else dict(prim_history.attrs(owner))
    from .. import update_summary
    if all(built.get(k) == v for k, v in values.items()):
        attrs = group["attrs"]
        for k, v in values.items():      # the animation system's own write may have truncated an integer
            if attrs.get(k) != v:
                update_summary.wrote()
                attrs[k] = v
        return False
    update_summary.wrote()          # the handlers after this one in a depsgraph round see the rebuilt mesh
    done = prim_history.rebuild(bpy.context, ob, values)
    if done is None:
        return False
    owner[prim_history.KEY]["built"] = dict(done)
    return True


def sync(scene):
    """Every keyed creation node of the file takes its values at the scene's current time."""
    frame = scene.frame_current + scene.frame_subframe
    n = 0
    for me in bpy.data.meshes:
        if me.animation_data is None or prim_history.KEY not in me:
            continue
        try:
            n += sync_owner(me, frame)
        except (ReferenceError, KeyError, TypeError, ValueError, RuntimeError):
            continue
    return n


_busy = []


@persistent
def _on_frame(scene, _depsgraph=None):
    if _busy:
        return
    _busy.append(True)
    try:
        sync(scene)
    finally:
        _busy.clear()


@persistent
def _on_depsgraph(scene, depsgraph=None):
    # a curve edited in the Graph Editor (or keys moved) at the same time: the shape follows
    if depsgraph is None or not depsgraph.id_type_updated('ACTION'):
        return
    _on_frame(scene)


def register_handlers():
    if _on_frame not in bpy.app.handlers.frame_change_post:
        bpy.app.handlers.frame_change_post.append(_on_frame)
    if _on_depsgraph not in bpy.app.handlers.depsgraph_update_post:
        bpy.app.handlers.depsgraph_update_post.append(_on_depsgraph)


def unregister_handlers():
    if _on_frame in bpy.app.handlers.frame_change_post:
        bpy.app.handlers.frame_change_post.remove(_on_frame)
    if _on_depsgraph in bpy.app.handlers.depsgraph_update_post:
        bpy.app.handlers.depsgraph_update_post.remove(_on_depsgraph)
