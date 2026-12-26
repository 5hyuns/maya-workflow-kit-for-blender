# SPDX-License-Identifier: GPL-3.0-or-later
"""One channel of one node: whether it has it, its value, writing and keying it, its animation curves and driver,
and the key state drawn beside the value.
Entry points: has_channel, get_value, channel_value, set_value, keyframe, fcurve, driver, channel_state, row_state, channel_label.
Related: cb_keys.py, cb_inputs.py."""

import math

import bpy

from .. import compat
from . import cb_entry, cb_nodes

from .cb_nodes import (channel_prop, full_path, is_bone, joint_location, joint_location_indices, joint_translate,
                       lead, set_joint_translate)
from .cb_keys import (BLEND_PREFIX, CUSTOM_PREFIX, HISTORY_PREFIX, MAIN, MAIN_BY_KEY, MODEL_PREFIX, SHAPE_PREFIX,
                      blend_path, channel_path, input_parts, is_blend_key, is_constraint_key, is_history_key, is_input_key,
                      is_keyable, is_locked, is_shape_key, model_parts, nice_name)
from .cb_inputs import (SHAPE_PROPS, _row_kind, _row_read, _row_write, _virtual, blend_target, constrained_keys,
                        input_label, row_owner, row_choices,
                        shape_label)


def model_node(ob, key):
    from . import node_attributes
    if not isinstance(ob, bpy.types.Object):
        return None
    from ..operators import model_history
    kind, name, field = model_parts(key)
    node = node_attributes.target(bpy.context, ob)
    if node is not None and name:
        rec = model_history.find(ob, name)
        if rec is None and ob != lead():
            rec = next((r for r in reversed(model_history.records(ob)) if r.spec.kind == kind), None)
        if rec is not None and field in rec.params:
            return node_attributes.for_record(bpy.context, ob, rec)
        return None
    return node if (isinstance(node, node_attributes.ModelingNode) and node.spec.kind == kind
                    and field in node.params) else None


def shape_owner(ob, key):
    """The object data holding SHAPES channel ``key`` (None: ``ob`` has no such row)."""
    if not is_shape_key(key) or is_bone(ob):
        return None
    name = key[len(SHAPE_PREFIX):]
    if name not in SHAPE_PROPS.get(getattr(ob, "type", ""), ()):
        return None
    return row_owner(ob, "SHAPE", name)


def shape_paths(owner, key):
    """[(Blender data path, index)] a key / mute / delete on a SHAPES channel acts on: a Maya attribute
    kept differently in Blender keys its Blender properties (Color R = color[0], spot Cone / Penumbra = spot_size +
    spot_blend)."""
    name = key[len(SHAPE_PREFIX):]
    v = _virtual(owner, name)
    if v is not None:
        return list(getattr(v, "paths", ()))
    rna = owner.bl_rna.properties.get(name)
    return [(name, -1)] if rna is not None and rna.is_animatable else []


def shape_keyable(ob, key):
    """A Maya keyable attribute behind SHAPES channel ``key``: one the script command setKeyframe (with the
    transform or the shape) and Key All Keyable key along with the node. Not a camera's Locator Scale or a light's
    Light Radius (``keyable = False`` on the row's attribute), not a locator's Local Position / Scale (no paths)."""
    owner = shape_owner(ob, key)
    if owner is None or not shape_paths(owner, key):
        return False
    v = _virtual(owner, key[len(SHAPE_PREFIX):])
    return getattr(v, "keyable", True)


def input_owner(ob, key):
    """The modifier (or constraint) holding INPUTS channel ``key`` on ``ob``: the same type at the same position,
    like a typed value. A constraint weight is on an object or a joint, a modifier's property on an object."""
    if not is_input_key(key):
        return None
    if is_constraint_key(key):
        if not hasattr(ob, "constraints"):
            return None
        con_type, nth, name = input_parts(key)
        return row_owner(ob, "CONSTRAINT", name, con_type, nth)
    if is_bone(ob) or not hasattr(ob, "modifiers"):
        return None
    mod_type, nth, name = input_parts(key)
    return row_owner(ob, "INPUT", name, mod_type, nth)


def path_struct(owner, path):
    """(struct, property name) of ``path`` on ``owner``: a path through nested structs (a Geometry Nodes input's
    ``properties.inputs.Socket_2.value``) resolves to its last struct, which keys and names it."""
    head, dot, prop = path.rpartition(".")
    if not dot or path.startswith("["):
        i = path.find("[")
        if i > 0:       # an ID property of an object the owner points at (a lattice bend's handle: origin["..."])
            sub = owner.path_resolve(path[:i])
            if sub is not None:
                return sub, path[i:]
        return owner, path
    return owner.path_resolve(head), prop


def input_paths(owner, key):
    """[(path on the modifier, index)] a key on an INPUTS channel sets."""
    name = input_parts(key)[2]
    v = _virtual(owner, name)
    if v is not None:
        return list(getattr(v, "paths", ()))
    rna = owner.bl_rna.properties.get(name)
    return [(name, -1)] if rna is not None and rna.is_animatable else []


def constraint_weight(ob, key):
    """The ID property of ``ob`` holding the target weight behind constraint channel ``key`` when the constraint has
    its own weight (a one-target Maya constraint: operators/constrain_multi.ensure_single_weight), else None (the
    constraint's influence is the weight)."""
    if not is_constraint_key(key):
        return None
    con = input_owner(ob, key)
    if con is None:
        return None
    from ..operators import constrain_multi
    return constrain_multi.single_weight(con, ob)


def _own_weight(ob, key):
    """``constraint_weight``, after giving the constraint its own weight when Maya's one-target rule applies: a value
    written or keyed on the weight (any weight above 0 = fully on the target, 0 = the node's own channels)."""
    if not is_constraint_key(key):
        return None
    con = input_owner(ob, key)
    if con is None:
        return None
    from ..operators import constrain_multi
    return constrain_multi.ensure_single_weight(con, ob)


def input_owners(ob, key):
    """Every struct holding INPUTS channel ``key`` of ``ob``, the one rule of keying, deleting, muting and breaking a
    node attribute: a deformer made on several objects is one Maya node (Deform > Lattice on pCube1 and pCube2 = one
    ffd1, ``deformers.node_modifiers``), so its attribute is one value with one animation: the S key, Key Selected,
    Auto Key, Delete / Mute Selected and Break Connections act on its modifier on every object. ``input_owner``
    first; a constraint or a node on one object is the only one."""
    owner = input_owner(ob, key)
    if owner is None:
        return []
    if isinstance(owner, bpy.types.Modifier):
        from ..operators import deformers
        return deformers.node_modifiers(owner)
    return [owner]


def _curve_id_of(owner, key):
    if isinstance(owner, bpy.types.Modifier):
        paths = input_paths(owner, key)
        if paths:
            try:
                return path_struct(owner, paths[0][0])[0].id_data
            except (ValueError, AttributeError):
                pass
    return owner.id_data


def _curve_paths_of(ob, owner, key):
    prop = constraint_weight(ob, key)
    if prop is not None:
        from ..operators import constrain_multi
        return [(constrain_multi.weight_path(ob, prop), -1)]
    return [(sub.path_from_id(name), i) for p, i in input_paths(owner, key) for sub, name in [path_struct(owner, p)]]


def input_curve_id(ob, key):
    """The ID whose animation holds INPUTS channel ``key`` of ``ob``: the node's own, or for a deformer a handle or
    lattice shows (bend1 in the INPUTS of bend1Handle) the deformed object's, where the modifier is; a deformer value
    kept on its handle (a lattice bend's Curvature) the handle's."""
    owner = input_owner(ob, key)
    return None if owner is None else _curve_id_of(owner, key)


def input_curve_paths(ob, key):
    """[(data path on ``input_curve_id``, index)] of the animation behind INPUTS channel ``key`` of ``ob``."""
    owner = input_owner(ob, key)
    return [] if owner is None else _curve_paths_of(ob, owner, key)


def input_curve_sets(ob, key):
    """[(ID, [(data path, index)])] of the animation behind INPUTS channel ``key`` of ``ob`` on every struct of
    ``input_owners`` (one per object a deformer node deforms), ``input_curve_id`` first."""
    return [(_curve_id_of(o, key), _curve_paths_of(ob, o, key)) for o in input_owners(ob, key)]


def history_node_of(ob, key):
    """(owner, node) of ``ob``'s creation node when it has attribute ``key`` and the lead's node type, else (None,
    None) (a typed value goes to every selected object whose node has the same type)."""
    if not is_history_key(key) or not isinstance(ob, bpy.types.Object):
        return None, None
    from ..operators import prim_history
    owner, node = prim_history.node_of(ob)
    name = key[len(HISTORY_PREFIX):]
    if node is None or name not in prim_history.attrs(owner):
        return None, None
    ld = lead()
    if ld is not None and ld is not ob and isinstance(ld, bpy.types.Object):
        _o, lead_node = prim_history.node_of(ld)
        if lead_node is not None and lead_node["type"] != node["type"]:
            return None, None
    return owner, node


def _history_get(ob, key):
    from ..operators import prim_history
    owner, node = history_node_of(ob, key)
    name = key[len(HISTORY_PREFIX):]
    return prim_history.to_entry(node, name, prim_history.shown_attrs(owner)[name])


def _history_set(ob, key, value):
    from ..operators import prim_history, prim_shapes
    owner, node = history_node_of(ob, key)
    name = key[len(HISTORY_PREFIX):]
    value = prim_history.from_entry(node, name, value)
    if prim_history.entry_kind(node["type"], name) == "INT":
        value = math.floor(value + 0.5)      # a drag / slider gives floats: integer attributes step
    value = prim_shapes.clamp(node["type"], name, value)
    if value != prim_history.shown_attrs(owner)[name]:
        prim_history.rebuild(bpy.context, ob, prim_history.from_scene({name: value}))


def curve_owner(ob, key):
    """The ID whose animation holds channel ``key``'s curves."""
    if is_blend_key(key):
        kb = blend_target(ob, key)
        return kb.id_data if kb is not None else None
    if is_input_key(key):
        return input_curve_id(ob, key)
    if is_history_key(key):
        from ..operators import creation_keys
        return creation_keys.curve_owner(ob, key)
    return shape_owner(ob, key) if is_shape_key(key) else ob.id_data


def channel_label(key):
    if key.startswith(MODEL_PREFIX):
        from ..operators import extrude
        kind, _name, field = model_parts(key)
        return extrude.SPECS[kind].labels[field]
    if key.startswith(CUSTOM_PREFIX):
        return nice_name(key[len(CUSTOM_PREFIX):])
    if is_shape_key(key):
        ob = lead()
        name = key[len(SHAPE_PREFIX):]
        return shape_label(ob, name) if ob is not None and shape_owner(ob, key) is not None else nice_name(name)
    if is_input_key(key):
        ob = lead()
        owner = input_owner(ob, key) if ob is not None else None
        name = input_parts(key)[2]
        return input_label(owner, name) if owner is not None else nice_name(name)
    if is_history_key(key):
        from ..operators import prim_shapes
        _owner, node = history_node_of(lead(), key) if lead() is not None else (None, None)
        name = key[len(HISTORY_PREFIX):]
        return prim_shapes.spec(node["type"], name)[1] if node is not None else nice_name(name)
    if is_blend_key(key):
        return key[len(BLEND_PREFIX):]      # Maya names a weight after its target
    return MAIN_BY_KEY[key][1]


def has_channel(ob, key):
    if key.startswith(MODEL_PREFIX):
        return model_node(ob, key) is not None
    if key.startswith(CUSTOM_PREFIX):
        return key[len(CUSTOM_PREFIX):] in ob.keys()
    if is_shape_key(key):
        return shape_owner(ob, key) is not None
    if is_input_key(key):
        return input_owner(ob, key) is not None
    if is_history_key(key):
        return history_node_of(ob, key)[1] is not None
    if is_blend_key(key):
        return blend_target(ob, key) is not None
    # Maya rotation channels are always Rotate X / Y / Z: quaternion / axis-angle nodes show Euler
    return MAIN_BY_KEY[key][4] != "ROT" or hasattr(ob, "rotation_mode")


def _non_euler_rot(ob, kind):
    return kind == "ROT" and getattr(ob, "rotation_mode", 'XYZ') in ('QUATERNION', 'AXIS_ANGLE')


_JOINT_PATHS = {"LOC": "location", "ROT": "rotation_euler", "SCALE": "scale"}


def joint_curve_indices(ob, key):
    """The bone curve indices (on ``location`` / ``rotation_euler`` / ``scale``) behind joint ``ob``'s Translate,
    Rotate or Scale channel ``key``: the components the channel reads (``cb_nodes.joint_location_indices``,
    ``joint_rotate_indices``, the one bone axis a Scale lies on); None when ``key`` is no such channel of a joint (or
    the Rotate of a Quaternion joint, keyed as one rotation)."""
    c = MAIN_BY_KEY.get(key)
    if c is None or c[4] not in _JOINT_PATHS or not is_bone(ob):
        return None
    if c[4] == "LOC":
        return joint_location_indices(ob, c[3])
    if c[4] == "ROT":
        return cb_nodes.joint_rotate_indices(ob, c[3])
    return (cb_nodes.joint_channel_index(ob, "SCALE", c[3]),)


def joint_curve_path(key):
    """The bone property (``location`` / ``rotation_euler`` / ``scale``) joint channel ``key``'s curves are on."""
    return _JOINT_PATHS[MAIN_BY_KEY[key][4]]


def _joint_values_at(ob, path, frame):
    """Joint ``ob``'s bone ``path`` values at ``frame``: its curves there, the values now where none."""
    fcs, full = _fcurves(ob), full_path(ob, path)
    vals = getattr(ob, path).copy()
    for i in range(3):
        fc = fcs.find(full, index=i) if fcs is not None and full else None
        if fc is not None and len(fc.keyframe_points):
            vals[i] = fc.evaluate(frame)
    return vals


def _joint_maya(ob, kind, values=None):
    """Joint ``ob``'s Maya Translate / Rotate / Scale (Blender units) with bone ``values`` (None = now)."""
    if kind == "LOC":
        return joint_translate(ob, values)
    if kind == "ROT":
        return cb_nodes.joint_rotate(ob, values)
    return cb_nodes.joint_scale(ob, values)


def joint_value_at(ob, key, frame):
    """Joint ``ob``'s Translate / Rotate / Scale channel ``key`` at ``frame`` (Blender units): the number the Channel
    Box shows at that time, from the bone curves it reads (a key's value read by the script commands)."""
    c = MAIN_BY_KEY[key]
    return _joint_maya(ob, c[4], _joint_values_at(ob, _JOINT_PATHS[c[4]], frame))[c[3]]


def joint_location_at(ob, key, frame, value):
    """The bone values (location / rotation_euler / scale, ``joint_curve_path``) at ``frame`` that give joint
    ``ob``'s channel ``key`` ``value`` (Blender units) and keep its other channels of that kind: what a key value
    written in Maya terms stores on the bone curves (``joint_curve_indices`` are the components that change)."""
    c = MAIN_BY_KEY[key]
    vals = _joint_values_at(ob, _JOINT_PATHS[c[4]], frame)
    maya = _joint_maya(ob, c[4], vals)
    maya[c[3]] = value
    if c[4] == "ROT":
        return cb_nodes.joint_rotation(ob, maya, vals)      # nearest the key's own turn
    if c[4] == "SCALE":
        return cb_nodes.joint_bone_scale(ob, maya, vals)
    return joint_location(ob, maya)


def get_value(ob, key):
    path, idx, kind = channel_path(key)
    if kind == 'MODEL':
        return model_node(ob, key).params[path]
    if kind == "SHAPE":
        return _row_read(shape_owner(ob, key), "SHAPE", path)
    if kind == "INPUT":
        prop = constraint_weight(ob, key)
        if prop is not None:
            return ob[prop]
        return _row_read(input_owner(ob, key), "INPUT", path)
    if kind == "HISTORY":
        return _history_get(ob, key)
    if kind == "BLEND":
        return blend_target(ob, key).value
    if kind == "CUSTOM":
        return ob[key[len(CUSTOM_PREFIX):]]
    if kind == "VIS":
        return not (compat.bone_hidden(ob) if is_bone(ob) else ob.hide_viewport)
    if kind in _JOINT_PATHS and is_bone(ob):
        return _joint_maya(ob, kind)[idx]       # a joint: its Maya axes (cb_nodes.joint_translate / _rotate / _scale)
    if _non_euler_rot(ob, kind):
        from .. import rotation_display
        return rotation_display.shown_euler(ob)[idx]
    return getattr(ob, path)[idx]


_DRIVEN_KINDS = {"LOC": 0, "ROT": 1, "SCALE": 2}


def maya_euler(m3, order='XYZ'):
    """Maya's Euler angles of a rotation: the middle axis within +-90 degrees (Maya: aim (0 1 0) / up (1 0 0) ->
    -180 0 135, where Blender's ``to_euler`` gives -0 180 -45, the smaller angle sum)."""
    e = list(m3.to_euler(order))
    mid = "XYZ".index(order[1])
    if abs(e[mid]) > math.pi / 2 + 1e-6:
        for i in range(3):
            if i == mid:
                e[i] = math.pi - e[i]
                e[i] = e[i] - 2 * math.pi if e[i] > math.pi else e[i] + 2 * math.pi if e[i] <= -math.pi else e[i]
            else:
                e[i] = e[i] - math.pi if e[i] >= 0 else e[i] + math.pi
    return e


def evaluated_local(ob):
    """Maya's local matrix of ``ob`` after its constraints (without the pivot offset): what Maya's channels read."""
    from mathutils import Matrix, Vector
    from ..operators import constraint_nodes
    return (Matrix.Translation(-Vector(ob.delta_location)) @ constraint_nodes._raw_frame(ob).inverted_safe()
            @ ob.matrix_world)


def driven_value(ob, key):
    """The value a constraint gives a Translate / Rotate / Scale channel of an object, in the units of ``get_value``;
    None when no constraint drives the channel. Read from the object's place after its constraints, as it stands
    after the last scene update."""
    if is_bone(ob) or key not in MAIN_BY_KEY:
        return None
    _path, idx, kind = channel_path(key)
    part = _DRIVEN_KINDS.get(kind)
    if part is None or key not in constrained_keys(ob):
        return None
    m = evaluated_local(ob)
    if part == 1:
        order = ob.rotation_mode if ob.rotation_mode in ('XYZ', 'YZX', 'ZXY', 'XZY', 'YXZ', 'ZYX') else 'XYZ'
        return maya_euler(m.to_3x3().normalized(), order)[idx]
    t, _q, s = m.decompose()
    return (t, None, s)[part][idx]


def channel_value(ob, key):
    """The value a channel shows and a script reads (Channel Box, Attribute Editor, getAttr): for a channel a
    constraint drives, the value the constraint gives it, like Maya; else the node's own value (``get_value``)."""
    value = driven_value(ob, key)
    return get_value(ob, key) if value is None else value


# Called before the Channel Box writes a channel: (node, key). The Set Driven Key window keeps a
# typed value on a driven channel this way (operators/driven_key.hold_driven).
WRITE_HOOKS = []


def set_value(ob, key, value):
    for hook in WRITE_HOOKS:
        hook(ob, key)
    path, idx, kind = channel_path(key)
    if kind == 'MODEL':
        node = model_node(ob, key)
        node.preview(bpy.context, dict(node.params, **{path: node.descriptor(path).limit(value)}))
        return
    if kind == "SHAPE":
        _row_write(shape_owner(ob, key), "SHAPE", path, value)
        return
    if kind == "INPUT":
        prop = _own_weight(ob, key)
        if prop is not None:
            ob[prop] = max(0.0, float(value))      # a Maya weight is 0 or more
            ob.id_data.update_tag()     # an ID property write tags nothing: the influence driver would not update
            return
        owner = input_owner(ob, key)
        rna = owner.bl_rna.properties.get(path)
        if rna is not None and rna.type == 'INT' and not isinstance(value, bool):
            value = int(math.floor(value + 0.5))     # a drag / slider gives floats: integer attributes step
        _row_write(owner, "INPUT", path, value)
        return
    if kind == "HISTORY":
        _history_set(ob, key, value)
        return
    if kind == "BLEND":
        blend_target(ob, key).value = value
        return
    if kind == "CUSTOM":
        name = key[len(CUSTOM_PREFIX):]
        cur = ob[name]
        if isinstance(cur, (int, float)) and not isinstance(cur, bool):
            # Maya clamps a typed value to the attribute's Min / Max (Add Attribute)
            try:
                ui = ob.id_properties_ui(name).as_dict()
                value = max(ui.get("min", value), min(ui.get("max", value), value))
            except TypeError:
                pass
        ob[name] = type(cur)(value)
        ob.id_data.update_tag()   # an ID property write tags nothing: drivers reading it would not update
    elif kind == "VIS":
        if is_bone(ob):
            compat.set_bone_hidden(ob, not value)
            arm = ob.id_data
            if arm.mode == 'EDIT':          # skeleton Edit mode draws and picks the edit bone
                eb = arm.data.edit_bones.get(ob.name)
                if eb is not None:
                    eb.hide = not value
            if value:       # a joint a hide hid together with the joints below it brings them back too (#625)
                from ..operators import joint_visibility
                joint_visibility.shown_by_hand(ob.id_data, [ob.name])
            from . import layer_joints
            from ..operators import dag
            layer_joints.bump()          # Maya: the joints and objects below a hidden joint are hidden too
            dag.sync()
        else:
            from ..operators import dag
            dag.set_visibility(bpy.context, ob, not value)      # a picked object stays picked (Maya)
    elif kind == "LOC" and is_bone(ob):
        t = joint_translate(ob)
        t[idx] = value
        set_joint_translate(ob, t)
    elif kind == "ROT" and is_bone(ob):
        cb_nodes.set_joint_rotate(ob, idx, value)
    elif kind == "SCALE" and is_bone(ob):
        ob.scale = cb_nodes.joint_bone_scale(ob, [v if i != idx else value
                                                  for i, v in enumerate(cb_nodes.joint_scale(ob))])
    elif _non_euler_rot(ob, kind):
        from .. import rotation_display
        rotation_display.set_component(ob, idx, value)
    else:
        getattr(ob, path)[idx] = value


def write_channel(ob, key, value):
    """A value set on one channel of one node (Channel Box, Status Line, Attribute Editor, the script commands move /
    rotate / scale / xform): a locked channel keeps its value, with no message, like Maya. True when it was
    written."""
    if not has_channel(ob, key) or is_locked(ob, key):
        return False
    set_value(ob, key, value)
    return True


def enter_value(ob, key, value, context=None):
    """A value typed for one channel (Channel Box, Status Line): a locked channel keeps its value, and Auto Key keys
    a channel that has keys. True when it was written."""
    if not write_channel(ob, key, value):
        return False
    context = context or bpy.context
    from ..operators import auto_key
    auto_key.key_channels(ob, [key], context.scene)
    return True


def insert_key(struct, name, index, keytype='KEYFRAME', frame=None, group=None):
    """Key property ``name`` of ``struct`` (an ID or a struct inside one) at the current frame (``frame``: at that
    time, with the property's value now) with the default tangents (``group``: a new curve's channel group). True
    when a key was set."""
    from ..operators import graph_key_menu, references
    references.editable_action(struct.id_data)     # a referenced node animated in its file (#745)
    at = bpy.context.scene.frame_current if frame is None else frame
    when = {} if frame is None else {"frame": frame}
    if group:
        when["group"] = group
    try:
        if not struct.keyframe_insert(name, index=index, keytype=keytype, **when):
            return False
    except (TypeError, RuntimeError, ValueError):
        return False
    graph_key_menu.after_insert(struct, name, index, at)
    return True


def field_channel(struct, name, index):
    """The channel key a number field on ``struct`` edits (a Translate / Rotate / Scale component, a custom
    attribute), or None when the field is no channel of an object or a joint."""
    if not (isinstance(struct, bpy.types.Object) or is_bone(struct)):
        return None
    if name.startswith('["'):
        return CUSTOM_PREFIX + bpy.utils.unescape_identifier(name[2:-2])
    if name.startswith("rotation_"):
        from .. import rotation_display
        if _non_euler_rot(struct, "ROT"):       # one rotation: Rotate X / Y / Z key all its components
            return "rx" if name == rotation_display.curve_path(struct) else None
    return next((c[0] for c in MAIN if c[4] in {"LOC", "ROT", "SCALE"} and c[2] == name and c[3] == index), None)


def keyframe(ob, key, keytype='KEYFRAME', indices=None, frame=None):
    """Key channel ``key`` of ``ob`` at the current frame (the S key, Key Selected, Auto Key). ``indices``: for a
    joint's Translate, only these components of the bone's location (Auto Key keys the ones that changed); without it
    the ones the channel reads (``joint_curve_indices``). ``frame`` (a SHAPES / INPUTS channel: the script command setKeyframe -time): the key goes at that time
    with the channel's value now."""
    if is_locked(ob, key):
        # like Maya: a locked channel is never keyed (Key Selected, Key All Keyable, S, setKeyframe)
        return False
    prop = _own_weight(ob, key)
    if prop is not None:
        # a one-target constraint's own weight: an ID property of the node, keyed like a custom attribute
        path, idx, kind = f'["{bpy.utils.escape_identifier(prop)}"]', -1, "CUSTOM"
    else:
        path, idx, kind = channel_path(key)
    if kind == "HISTORY":
        # a creation node's attribute (polyCube1 Width): a curve on the mesh, played back by a rebuild
        from ..operators import creation_keys
        return creation_keys.key(ob, key, keytype, frame)
    if kind == "MODEL":
        return False
    path = channel_prop(ob, path)       # a joint's Visibility: its pose bone's hide
    from ..operators import references
    references.editable_action(ob.id_data)     # a referenced node animated in its file (#745)
    if kind == "BLEND":
        # a blendShape weight is keyed on the mesh's Key datablock (Graph Editor / Dope Sheet show it there)
        kb = blend_target(ob, key)
        return kb is not None and key_blend_weight(kb, keytype)
    if _non_euler_rot(ob, kind):
        # a quaternion is one rotation: Rotate X / Y / Z key all its components
        from .. import rotation_display
        path, idx = rotation_display.curve_path(ob), -1
    elif joint_curve_indices(ob, key) is not None:
        # like Maya, a joint's Translate X (Rotate X, Scale X) keys translateX alone: the bone components it reads
        if indices is None:
            indices = joint_curve_indices(ob, key)
        return any([keyframe_index(ob, path, i, keytype) for i in sorted(indices)])
    if kind in ("SHAPE", "INPUT"):
        owners = [shape_owner(ob, key)] if kind == "SHAPE" else input_owners(ob, key)
        done = False
        for owner in owners:
            if owner is None:
                continue
            for p, i in (shape_paths(owner, key) if kind == "SHAPE" else input_paths(owner, key)):
                try:
                    sub, name = path_struct(owner, p)
                except (TypeError, ValueError):
                    continue
                done = insert_key(sub, name, i, keytype, frame) or done
        return done
    return keyframe_index(ob, path, idx, keytype)


def key_blend_weight(kb, keytype='KEYFRAME'):
    """Key blendShape target weight ``kb`` (a shape key's Value) at the current frame: the Channel Box weight rows and
    Key > Set Blend Shape Target Weight Keys. On the selected animation layer when the weight's blendShape node is in
    layers (solved like Translate), else on the Key datablock with the default tangents. True when a key was set."""
    key = kb.id_data
    path = blend_path(kb.name)
    from ..operators import anim_layers, references
    references.editable_action(key)
    if anim_layers.has_layers(key):
        return anim_layers.key(key, path, -1)
    try:
        ok = key.keyframe_insert(path, keytype=keytype)
    except (TypeError, RuntimeError):
        return False
    if ok:
        from ..operators import graph_key_menu
        graph_key_menu.after_insert(key, path, -1, bpy.context.scene.frame_current)
    return ok


def keyframe_index(ob, path, idx, keytype='KEYFRAME'):
    """Key ``path`` / ``idx`` of a node or joint ``ob`` at the current frame: on the selected animation layer when it
    has layers, with the default tangents."""
    from ..operators import anim_layers
    if isinstance(ob, bpy.types.Object) and anim_layers.has_layers(ob):
        # Maya animation layers: the key goes to the selected layer, solved so the result is the value
        return anim_layers.key(ob, path, idx)
    if is_bone(ob) and anim_layers.has_layers(ob.id_data):
        # a joint of a layered armature (Blender's keying refuses NLA-stacked data)
        return anim_layers.key_pose_bone(ob, path, idx)
    ok = ob.keyframe_insert(path, index=idx, keytype=keytype)
    if ok and path == "location" and is_bone(ob):
        from ..operators import joint_free
        joint_free.request(ob)      # a keyed child joint's Translate moves it, like Maya
    if ok:      # Maya Tangents > Default In / Out Tangent
        from ..operators import graph_key_menu
        graph_key_menu.after_insert(ob, path, idx, bpy.context.scene.frame_current)
    return ok


# --- animation state ---------------------------------------------------------------------

def _fcurves(ob):
    from .. import compat
    return compat.id_fcurve_collection(ob.id_data)


def shape_fcurves(ob, key):
    owner = shape_owner(ob, key)
    if owner is None:
        return []
    fcs = compat.id_fcurve_collection(owner)
    if fcs is None:
        return []
    out = []
    for p, i in shape_paths(owner, key):
        fc = fcs.find(p, index=max(i, 0))
        if fc is not None:
            out.append(fc)
    return out


def input_fcurves(ob, key):
    """The F-curves of INPUTS channel ``key`` of ``ob``: on every object of its deformer node (``input_curve_sets``),
    ``ob``'s first."""
    out = []
    for owner, paths in input_curve_sets(ob, key):
        fcs = compat.id_fcurve_collection(owner) if paths else None
        if fcs is None:
            continue
        for p, i in paths:
            fc = fcs.find(p, index=max(i, 0))
            if fc is not None:
                out.append(fc)
    return out


def blend_fcurves(ob, key):
    kb = blend_target(ob, key)
    fcs = compat.id_fcurve_collection(kb.id_data) if kb is not None else None
    fc = fcs.find(blend_path(kb.name)) if fcs is not None else None
    return [fc] if fc is not None else []


def fcurve(ob, key):
    if is_history_key(key):
        from ..operators import creation_keys
        return creation_keys.fcurve(ob, key)
    if key.startswith(MODEL_PREFIX):
        return None
    if is_blend_key(key):
        fcs = blend_fcurves(ob, key)
        return fcs[0] if fcs else None
    if is_shape_key(key):
        fcs = shape_fcurves(ob, key)
        return fcs[0] if fcs else None
    if is_input_key(key):
        fcs = input_fcurves(ob, key)
        return fcs[0] if fcs else None
    fcs = _fcurves(ob)
    if fcs is None:
        return None
    path, idx, kind = channel_path(key)
    if _non_euler_rot(ob, kind):
        from .. import rotation_display
        path = full_path(ob, rotation_display.curve_path(ob))
        return None if path is None else next((fc for i in range(4) for fc in [fcs.find(path, index=i)] if fc), None)
    if joint_curve_indices(ob, key) is not None:
        c = MAIN_BY_KEY[key]
        idx = cb_nodes.joint_channel_index(ob, c[4], c[3])     # the component the channel reads most
    path = full_path(ob, path)
    return None if path is None else fcs.find(path, index=max(idx, 0))


def channel_fcurves(ob, key):
    """Every F-curve behind a channel (a SHAPES channel can have several: spot Cone Angle = size + blend)."""
    if is_shape_key(key):
        return shape_fcurves(ob, key)
    if is_input_key(key):
        return input_fcurves(ob, key)
    if is_blend_key(key):
        return blend_fcurves(ob, key)
    if is_history_key(key):
        fc = fcurve(ob, key)
        return [fc] if fc is not None else []
    if key.startswith(MODEL_PREFIX):
        return []
    if _non_euler_rot(ob, MAIN_BY_KEY.get(key, ("", "", "", 0, ""))[4]):
        from .. import rotation_display
        fcs, path = _fcurves(ob), full_path(ob, rotation_display.curve_path(ob))
        return [fc for i in range(4) for fc in [fcs.find(path, index=i) if fcs is not None and path else None] if fc]
    bone_loc = joint_curve_indices(ob, key)
    if bone_loc is not None:
        fcs, path = _fcurves(ob), full_path(ob, joint_curve_path(key))
        return [fc for i in bone_loc for fc in [fcs.find(path, index=i) if fcs is not None and path else None] if fc]
    fc = fcurve(ob, key)
    return [fc] if fc is not None else []


def remove_channel_curves(ob, key):
    """Delete the channel's animation curves (Maya cutKey -clear on the whole curve). True if any."""
    if is_input_key(key):
        done = False
        for owner, paths in input_curve_sets(ob, key):
            fcs = compat.id_fcurve_collection(owner) if paths else None
            for p, i in paths if fcs is not None else ():
                fc = fcs.find(p, index=max(i, 0))
                if fc is not None:
                    fcs.remove(fc)
                    done = True
        return done
    owner = curve_owner(ob, key)
    fcs = compat.id_fcurve_collection(owner) if owner is not None else None
    curves = channel_fcurves(ob, key)
    for fc in curves:
        fcs.remove(fc)
    return bool(curves)


class LockedChannel(ValueError):
    """Break Connections on a locked channel: nothing is removed. ``plug`` = "node.longName"; the text is the script
    command's error."""

    def __init__(self, plug):
        super().__init__(f"The attribute '{plug}' is locked and cannot be disconnected.")
        self.plug = plug


def plug_text(ob, key):
    """"node.longName" of a channel (translateX, visibility, a custom attribute's name)."""
    from .connection_editor import CHANNEL_KEYS
    long = next((m for m, k in CHANNEL_KEYS.items() if k == key), None)
    if long is None:
        long = key[len(CUSTOM_PREFIX):] if key.startswith(CUSTOM_PREFIX) else key
    return f"{ob.name}.{long}"


def break_connection(ob, key):
    """Maya Break Connections on one channel (= disconnectAttr on its plug): whatever feeds the channel goes (its
    animation curves and its driver: a connection, a set driven key), the channel keeps the value it shows now.
    A locked channel keeps everything: raises ``LockedChannel`` (the Channel Box skips it with a warning, the
    script command disconnectAttr fails). The one rule the Channel Box's Break Connections, the Connection
    Editor's Break and the script command disconnectAttr share. True if something was removed."""
    dr = driver(ob, key)
    curves = channel_fcurves(ob, key)
    if dr is None and not curves:
        return False
    if is_locked(ob, key):
        raise LockedChannel(plug_text(ob, key))
    try:
        keep = get_value(ob, key)
    except (AttributeError, KeyError, IndexError, TypeError):
        keep = None
    remove_channel_curves(ob, key)
    if is_input_key(key):
        for ad, d in input_drivers(ob, key):
            ad.drivers.remove(d)
    elif dr is not None:
        owner = curve_owner(ob, key) if is_blend_key(key) else ob.id_data
        joint = channel_path(key)[2] in _JOINT_PATHS and is_bone(ob)
        for d in joint_drivers(ob, key) if joint else [dr]:     # a joint channel: every component it reads
            owner.animation_data.drivers.remove(d)
    if keep is not None:
        set_value(ob, key, keep)
    return True


def input_drivers(ob, key):
    """[(animation data, driver)] feeding INPUTS channel ``key`` of ``ob`` on every object of its deformer node
    (``input_curve_sets``), ``ob``'s first."""
    out = []
    for owner, paths in input_curve_sets(ob, key):
        ad = owner.animation_data if paths else None
        if ad is None:
            continue
        out.extend((ad, d) for p, i in paths for d in [ad.drivers.find(p, index=max(i, 0))] if d is not None)
    return out


def driver(ob, key):
    if is_shape_key(key) or is_history_key(key) or key.startswith(MODEL_PREFIX):
        return None
    if is_blend_key(key):
        kb = blend_target(ob, key)
        ad = kb.id_data.animation_data if kb is not None else None
        return ad.drivers.find(blend_path(kb.name)) if ad is not None else None
    if is_input_key(key):
        return next((d for _ad, d in input_drivers(ob, key)), None)
    ad = ob.id_data.animation_data
    if ad is None:
        return None
    path, idx, kind = channel_path(key)
    if kind in _JOINT_PATHS and is_bone(ob):
        return next(iter(joint_drivers(ob, key)), None)
    path = full_path(ob, path)
    return None if path is None else ad.drivers.find(path, index=max(idx, 0))


def joint_drivers(ob, key):
    """The drivers on the bone components joint ``ob``'s Translate / Rotate / Scale channel ``key`` reads
    (``joint_curve_indices``, like its curves in ``channel_fcurves``), the one a driven key drives
    (``cb_nodes.joint_channel_index``) first: the channel is driven when any of them is, like Maya's one plug."""
    ad = ob.id_data.animation_data
    path, idx, kind = channel_path(key)
    path = full_path(ob, path)
    if ad is None or path is None:
        return []
    main = cb_nodes.joint_channel_index(ob, kind, idx)
    ids = [main] + [i for i in joint_curve_indices(ob, key) or () if i != main]
    return [d for i in ids for d in [ad.drivers.find(path, index=i)] if d is not None]


def channel_state(ob, key, frame=None):
    """'DRIVEN', 'MUTED', 'LAYERED', 'KEYED' (key on this frame), 'ANIMATED' or None (Maya
    muted = brown: Blender's UI has no brown, the mute icon marks it). A channel in an animation
    layer above BaseAnimation is teal #4db6ac in every layer state, keyed or not
    (Maya); the other channels of a layered object show their BaseAnimation keys.
    A channel is judged on every curve it reads (``channel_fcurves``: a joint's Translate / Rotate / Scale can read
    more than one bone curve): KEYED when any of them has a key on this frame, like Maya's one curve per channel."""
    if driver(ob, key) is not None:
        return 'DRIVEN'
    curves = channel_fcurves(ob, key)
    if is_blend_key(key):
        from ..operators import anim_layers
        kb = blend_target(ob, key)
        if kb is not None and anim_layers.has_layers(kb.id_data):
            path = blend_path(kb.name)
            if anim_layers.member_of_layer(kb.id_data, path, -1):
                return 'LAYERED'
            curves = [anim_layers.base_curve(kb.id_data, path, -1)]
    if (not is_shape_key(key) and not is_input_key(key) and not is_history_key(key) and not is_blend_key(key)
            and (isinstance(ob, bpy.types.Object) or is_bone(ob))):
        from ..operators import anim_layers
        id_ob = ob.id_data
        if anim_layers.has_layers(id_ob):
            path, idx, kind = channel_path(key)
            indices = (joint_curve_indices(ob, key) or (cb_nodes.joint_channel_index(ob, kind, idx),)
                       if kind in _JOINT_PATHS and is_bone(ob) else (idx,))
            path = full_path(ob, path) if path is not None else None
            if path is not None:
                if any(anim_layers.member_of_layer(id_ob, path, i) for i in indices):
                    return 'LAYERED'
                curves = [anim_layers.base_curve(id_ob, path, i) for i in indices]
    curves = [fc for fc in curves if fc is not None]
    if not curves:
        return None
    live = [fc for fc in curves if not fc.mute]
    if not live:
        return 'MUTED'
    frame = bpy.context.scene.frame_current if frame is None else frame
    return 'KEYED' if any(keyed_at(fc, frame) for fc in live) else 'ANIMATED'


def has_curve(ob, key):
    """The channel has animation: a curve behind it (a joint's Translate / Rotate / Scale: any bone curve it reads,
    ``channel_fcurves``). The one rule for "animated" in Auto Key, the script commands and the Channel Box."""
    return bool(channel_fcurves(ob, key))


def keyed_at(fc, frame):
    """F-curve ``fc`` has a key within half a frame of ``frame``. A long curve (motion capture: a key on every frame)
    is read in one call; the test is the same double-precision comparison either way."""
    kps = fc.keyframe_points
    n = len(kps)
    if n <= 32:
        return any(abs(kp.co[0] - frame) < 0.5 for kp in kps)
    import numpy as np
    co = np.empty(2 * n, dtype=np.float32)     # the stored type: read in one copy
    kps.foreach_get("co", co)
    return bool((np.abs(co[0::2].astype(np.float64) - frame) < 0.5).any())


_held_states = {}       # (lead pointer, channel key) -> its channel_state while a move runs (``row_state``)
_holding = [False]      # set by ALLSET_PT_channel_box.body for the draw
_UNSET = object()


def _holds_states(context):
    """A move runs in Object / Pose Mode and playback doesn't: until it ends the keys, drivers, layers and the frame
    stay as they are (an animation editor's move that drags keys updates their Action: ``_on_depsgraph`` drops the
    held states)."""
    from .maya_joints import transforming
    screen = getattr(context, "screen", None)
    return (getattr(context, "mode", None) in {'OBJECT', 'POSE'} and transforming()
            and not (screen is not None and screen.is_animation_playing))


def row_state(ob, key):
    """``channel_state`` of a drawn row; while a move runs the state found once is drawn again (every row looked its
    curves up on every redraw of the drag)."""
    if not _holding[0]:
        return channel_state(ob, key)
    k = (ob.as_pointer(), key)
    got = _held_states.get(k, _UNSET)
    if got is _UNSET:
        if len(_held_states) > 512:
            _held_states.clear()
        got = _held_states[k] = channel_state(ob, key)
    return got


def auto_keys(ob, key, context=None):
    """Auto Key keys this channel: keyable and (Maya) already keyed (the kit's own Auto Key,
    operators/auto_key.py)."""
    if not is_keyable(ob, key):
        return False
    return has_curve(ob, key)


# --- text entry ------------------------------------------------------------------

_KIND_ENTRY = {"LOC": "LENGTH", "ROT": "ROTATION", "SCALE": "NONE", "VIS": "BOOL"}


def entry_choices(ob, key):
    """The choice names of an enum channel (an INPUTS row of entry kind ENUM), else ()."""
    if is_input_key(key):
        return row_choices(input_owner(ob, key), input_parts(key)[2])
    return ()


def entry_kind(ob, key):
    if key.startswith(MODEL_PREFIX):
        node = model_node(ob, key)
        return node.spec.kinds[key.rsplit(':', 1)[1]] if node is not None else None
    if key.startswith(CUSTOM_PREFIX):
        return cb_entry.kind_of_value(ob.get(key[len(CUSTOM_PREFIX):]))
    if is_shape_key(key):
        return _row_kind(shape_owner(ob, key), "SHAPE", key[len(SHAPE_PREFIX):])
    if is_input_key(key):
        return _row_kind(input_owner(ob, key), "INPUT", input_parts(key)[2])
    if is_history_key(key):
        from ..operators import prim_history
        _owner, node = history_node_of(ob, key)
        kind = prim_history.entry_kind(node["type"], key[len(HISTORY_PREFIX):])
        return kind
    if is_blend_key(key):
        return "NONE"
    return _KIND_ENTRY[MAIN_BY_KEY[key][4]]
