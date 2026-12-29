# SPDX-License-Identifier: GPL-3.0-or-later
"""Maya constraint nodes (parent / point / orient / scale / aim) on the kit's Blender constraints: one place for
every entry — Constrain > Parent / Point / Orient / Scale (menu, option windows, shelf), the Channel Box / Attribute
Editor weight rows and the script commands parentConstraint ... aimConstraint (command_line/cmds_constraints.py).

Like Maya, a constraint node is one node however many targets it has:
- several targets (and a joint following an object's rotation) = one multi-target group (operators/constrain_multi:
  weights ``<target>W<i>``, the weighted average with the weights divided by their sum);
- one target = one Blender constraint (Child Of / Copy Location / Copy Rotation / Copy Scale / Track To) whose weight
  follows Maya's one-target rule (``constrain_multi.set_weight``).
The node name ``<object>_<type>N`` is given once, when the node is made (renaming the object keeps it, like Maya), and
kept on the owner in ``NAMES`` ({group or constraint name: node name}); a node without an entry (older files, a
constraint made in Blender) is named from its owner and its place in the stack (``ui/cb_inputs.constraint_node_name``).
Every reader — the Channel Box, the Attribute Editor, the script queries (``-q -tl`` / ``-wal`` / ``-w``, getAttr /
setAttr ``<node>.<target>W<i>``, ls, listRelatives, delete) — goes through ``nodes`` / ``find``.
"""

import bpy
from mathutils import Matrix, Vector

from . import constrain_multi as multi

NAMES = "allset_cnode_names"         # owner ID property: {group / constraint name: Maya node name}
KINDS = "allset_cnode_types"         # owner ID property: {constraint name: Maya node type} of a one-target Child Of
#                                      that stands for a point / orient / scale node with Maintain Offset
UP_PREFIX = ".allset_up_"            # hidden helper (no scene, fake user): a script aim node's world-up space
WUT = "allset_wut"                   # that helper: the aim's world up type
NODE_TYPES = ("parentConstraint", "pointConstraint", "orientConstraint", "scaleConstraint", "aimConstraint")
BLENDER_TYPE = {"parentConstraint": 'CHILD_OF', "pointConstraint": 'COPY_LOCATION',
                "orientConstraint": 'COPY_ROTATION', "scaleConstraint": 'COPY_SCALE', "aimConstraint": 'TRACK_TO'}
MAYA_TYPE = {v: k for k, v in BLENDER_TYPE.items()}
CHANNELS = {"parentConstraint": "tr", "pointConstraint": "t", "orientConstraint": "r", "scaleConstraint": "s",
            "aimConstraint": "r"}


def _cb():
    from ..ui import cb_inputs
    return cb_inputs


# --- nodes ----------------------------------------------------------------------------------------------------------

class Node:
    """One Maya constraint node: ``owner`` (Object / PoseBone), ``head`` (the Blender constraint that stands for it),
    ``name``, ``type`` (Maya node type), ``group`` (multi-target group or None)."""
    __slots__ = ("owner", "head", "name", "type", "group")

    def __init__(self, owner, head, name, mtype):
        self.owner, self.head, self.name, self.type = owner, head, name, mtype
        mb = multi.member(head, owner)
        self.group = mb.group if mb is not None else None

    @property
    def cons(self):
        """Every Blender constraint of the node (a group's members and Interp Type blend, an aim's up turn)."""
        if self.group is not None:
            from . import constrain_interp
            blend = constrain_interp.blend_constraint(self.owner, self.group)
            return multi.members(self.owner, self.group) + ([blend] if blend is not None else [])
        return [self.head] + multi._companions(self.head, self.owner)

    def __repr__(self):
        return f"Node({self.name!r}, {self.type!r})"


def _key(owner, head):
    mb = multi.member(head, owner)
    return mb.group if mb is not None else head.name


def stored_name(owner, head):
    """The node name given when the node was made, else None."""
    names = owner.get(NAMES)
    if names is None:
        return None
    name = names.get(_key(owner, head))
    return str(name) if name else None


def _remember(owner, head, name):
    names = dict(owner.get(NAMES) or {})
    names[_key(owner, head)] = name
    owner[NAMES] = names


def _forget(owner, key):
    for prop in (NAMES, KINDS):
        d = owner.get(prop)
        if d is None or key not in d:
            continue
        d = dict(d)
        d.pop(key, None)
        if d:
            owner[prop] = d
        else:
            del owner[prop]


def stored_type(con):
    """The Maya node type recorded for one-target Child Of ``con`` (a point / orient / scale node with Maintain
    Offset), else None."""
    owner = multi.owner_of(con)
    kinds = owner.get(KINDS)
    t = kinds.get(con.name) if kinds is not None else None
    return str(t) if t else None


def nodes(owner):
    """[Node] of ``owner`` (Object / PoseBone) in stack order."""
    cb = _cb()
    out = []
    for c in cb.constraints(owner):
        if not multi.is_head(c, owner):
            continue
        mtype = cb.maya_constraint_type(c)
        if mtype in NODE_TYPES:
            out.append(Node(owner, c, cb.constraint_node_name(owner, c), mtype))
    return out


def owners():
    """Objects and pose bones of the scene that hold constraints."""
    for ob in bpy.context.scene.objects:
        if ob is None:
            continue
        if ob.constraints:
            yield ob
        if ob.type == 'ARMATURE' and ob.pose is not None:
            for pb in ob.pose.bones:
                if pb.constraints:
                    yield pb


def all_nodes():
    return [n for owner in owners() for n in nodes(owner)]


def find(name):
    """The Node named ``name`` (a DAG path's last part), else None."""
    short = str(name).rsplit("|", 1)[-1]
    if not short or bpy.data.objects.get(short) is not None:      # node names never take an object's name
        return None
    for n in all_nodes():
        if n.name == short:
            return n
    return None


def node_of(owner, mtype):
    """``owner``'s first node of Maya type ``mtype``, else None."""
    return next((n for n in nodes(owner) if n.type == mtype), None)


def node_of_constraint(con, owner=None):
    owner = owner if owner is not None else multi.owner_of(con)
    head = multi.head_of(con, owner)
    return next((n for n in nodes(owner) if n.head == head), None)


def new_name(owner, mtype, name=None, exclude=None):
    """A new node name, unique in the scene like Maya: ``name`` (or its next free number), else
    ``<owner>_<type>N``. ``exclude``: a constraint whose own node doesn't count."""
    from . import naming
    taken = {o.name for o in bpy.data.objects} | {n.name for n in all_nodes() if n.head != exclude}
    for ob in bpy.context.scene.objects:
        if ob is not None and ob.type == 'ARMATURE':
            taken |= {b.name for b in ob.data.bones}
    if name:
        if name not in taken:
            return name
        base = naming.base_name(name)
        return f"{base}{naming.next_number(base, taken)}"
    base = f"{owner.name}_{mtype}"
    return f"{base}{naming.next_number(base, taken)}"


def remember(owner, con, name):
    """Record ``name`` as the node name of ``con``'s node."""
    _remember(owner, multi.head_of(con, owner), name)


def adopt(owner, con, name=None):
    """Give a just-made constraint ``con`` its node name (Maya: fixed when the node is made). Returns the name."""
    mtype = _cb().maya_constraint_type(con)
    if mtype not in NODE_TYPES:
        return None
    head = multi.head_of(con, owner)
    name = new_name(owner, mtype, name, exclude=head)
    if multi.member(head, owner) is None:
        head.name = name
    _remember(owner, head, name)
    return name


# --- targets and weights -------------------------------------------------------------------------------------------

def _real(con):
    """(object, bone name) a node constraint follows: a kit helper (offset / joint axes / aim up) stands for its own
    target."""
    t = getattr(con, "target", None)
    sub = getattr(con, "subtarget", "") or ""
    if t is not None and (multi.H_CON in t.keys() or "allset_aim_up" in t.keys()) and t.constraints:
        for hc in t.constraints:
            rt = getattr(hc, "target", None)
            if rt is not None:
                return rt, getattr(hc, "subtarget", "") or ""
    return t, sub


def _members_by_index(node):
    """[(index, first member, label)] of a group in target order."""
    seen, out = set(), []
    for c in multi.members(node.owner, node.group):
        m = multi._NAME.match(c.name)
        i = int(m["index"])
        if i not in seen:
            seen.add(i)
            out.append((i, c, m["label"]))
    return out


def targets(node):
    """[(object, bone name)] of the node in target order."""
    if node.group is not None:
        return [_real(c) for _i, c, _l in _members_by_index(node)]
    return [_real(node.head)]


def target_names(node):
    return [multi.target_label(t, sub) if t is not None else "" for t, sub in targets(node)]


def aliases(node):
    """Maya weight attribute names ``<target>W<i>`` in target order."""
    if node.group is not None:
        return [label for _prop, label in multi.weights(node.owner, node.group)]
    return [_cb().weight_name(node.head)]


def weights(node):
    if node.group is not None:
        return [float(node.owner.get(prop, 1.0)) for prop, _label in multi.weights(node.owner, node.group)]
    prop = multi.single_weight(node.head, node.owner)
    return [float(node.owner[prop]) if prop is not None else float(node.head.influence)]


def set_weight(node, index, value):
    """Weight of target ``index`` (position in the target list) — the Channel Box / AE weight row, setAttr and the
    script ``-e -w`` all land here."""
    value = max(0.0, float(value))
    if node.group is not None:
        prop = multi.weights(node.owner, node.group)[index][0]
        node.owner[prop] = value
        node.owner.id_data.update_tag()
        return
    multi.set_weight(node.head, value, node.owner)


def index_of(node, target, sub=""):
    for i, (t, s) in enumerate(targets(node)):
        if t is target and (s or "") == (sub or ""):
            return i
    return None


def keeps_offset(node):
    """True when the node keeps its offset from the targets."""
    if node.group is not None:
        return any(h is not None and h.name.endswith("Offset")
                   for h in (multi.helper_of(c) for c in multi.members(node.owner, node.group)))
    con = node.head
    if con.type == 'CHILD_OF' and node.type != "parentConstraint":
        return True
    if con.type in ('COPY_LOCATION', 'COPY_ROTATION', 'COPY_SCALE'):
        return bool(getattr(con, "use_offset", False)) or getattr(con, "mix_mode", 'REPLACE') != 'REPLACE'
    if con.type == 'CHILD_OF' and isinstance(node.owner, bpy.types.Object):
        own = _no_scale(_own_world(node.owner)).inverted_safe()
        return any(abs(con.inverse_matrix[i][j] - own[i][j]) > 1e-5 for i in range(4) for j in range(4))
    return False


def offset(node):
    """An orient node's offset (XYZ Euler, radians); (0, 0, 0) for the others."""
    if node.type != "orientConstraint":
        return [0.0, 0.0, 0.0]
    if node.group is not None:
        from . import constrain_interp
        q = node.owner.get(constrain_interp.OFFSET + node.group)
        if q is None:
            return [0.0, 0.0, 0.0]
        from mathutils import Quaternion
        return list(Quaternion(q).to_euler('XYZ'))
    con = node.head
    if con.type == 'CHILD_OF' and isinstance(node.owner, bpy.types.Object):
        off = (con.inverse_matrix.to_quaternion().to_matrix()
               @ _own_world(node.owner).to_quaternion().to_matrix()).to_euler('XYZ')
        return [off.x, off.y, off.z]
    return [0.0, 0.0, 0.0]


_AXIS = {"X": (1.0, 0.0, 0.0), "Y": (0.0, 1.0, 0.0), "Z": (0.0, 0.0, 1.0)}


def _axis_vector(enum):
    neg = "NEGATIVE" in enum
    v = _AXIS[enum[-1]]
    return [-x if neg else x for x in v]


def aim_values(node):
    """{aim, up, wu, wut} of an aim node."""
    con = node.head
    out = {"aim": [1.0, 0.0, 0.0], "up": [0.0, 1.0, 0.0], "wu": [0.0, 1.0, 0.0], "wut": "vector"}
    if hasattr(con, "track_axis"):
        out["aim"] = _axis_vector(con.track_axis)
    if con.type == 'TRACK_TO':
        out["up"] = _axis_vector(con.up_axis)
    h = bpy.data.objects.get(UP_PREFIX + node.name)
    if h is not None:
        out["wu"] = [float(x) for x in h.matrix_world.to_3x3() @ Vector((0.0, 0.0, 1.0))]
        out["wut"] = str(h.get(WUT, "vector"))
    elif con.type == 'DAMPED_TRACK':
        out["wut"] = "none"
    return out


# --- making nodes ---------------------------------------------------------------------------------------------------

def _raw_frame(ob):
    """World matrix above ``ob``'s own values (``cb_nodes.above``); none for one that hangs on a joint or a vertex."""
    from ..ui import cb_nodes
    frame = cb_nodes.above(ob)
    return Matrix.Identity(4) if frame is None else frame


def _own_world(ob):
    """``ob``'s world matrix without its constraints."""
    return _raw_frame(ob) @ ob.matrix_basis


def _no_scale(m):
    t, q, _s = m.decompose()
    return Matrix.LocRotScale(t, q, None)


def _single(owner, target, sub, mtype, mo, skip):
    """The Blender constraint of a one-target node on object ``owner`` following ``target`` (bone ``sub`` of an
    armature, or the object; ``skip`` = {"t" / "r" / "s": axes left alone})."""
    cons = owner.constraints
    tw = multi._target_world(target, sub)
    if not mo and mtype == "pointConstraint":
        con = cons.new('COPY_LOCATION')
    elif not mo and mtype == "orientConstraint":
        con = cons.new('COPY_ROTATION')
    elif not mo and mtype == "scaleConstraint":
        con = cons.new('COPY_SCALE')
    else:
        con = cons.new('CHILD_OF')
    con.target = target
    if sub and target.type == 'ARMATURE':
        con.subtarget = sub
    if con.type in ('COPY_LOCATION', 'COPY_ROTATION', 'COPY_SCALE'):
        for a in "xyz":
            setattr(con, "use_" + a, a not in skip.get(CHANNELS[mtype], ()))
        return con
    # Child Of: parent (t r), or the one channel group of a point / orient / scale node with Maintain Offset
    groups = CHANNELS[mtype]
    for c, prop in (("t", "use_location_"), ("r", "use_rotation_"), ("s", "use_scale_")):
        for a in "xyz":
            setattr(con, prop + a, c in groups and a not in skip.get(c, ()))
    if mtype == "parentConstraint":
        con.inverse_matrix = _no_scale(tw if mo else _own_world(owner)).inverted_safe()
    elif mtype == "pointConstraint":
        con.inverse_matrix = Matrix.Translation(-tw.translation)
    elif mtype == "orientConstraint":
        con.inverse_matrix = tw.to_quaternion().to_matrix().to_4x4().inverted_safe()
    else:
        con.inverse_matrix = Matrix.Diagonal(Vector([*tw.to_scale(), 1.0])).inverted_safe()
    con.set_inverse_pending = False
    return con


def create(context, owner, target_list, mtype, maintain_offset=None, weight=1.0, name=None, skip=None):
    """Make Maya node ``mtype`` (parent / point / orient / scale) on ``owner`` (Object / PoseBone) from
    ``target_list`` [(object, bone name)] in Maya target order: the one maker behind the Constrain menu (two or more
    targets, a joint following an object) and the script commands. ``maintain_offset`` None = the menu's start
    value (Parent on, the others off). Returns the Node."""
    ctype = BLENDER_TYPE[mtype]
    skip = {k: tuple(v) for k, v in (skip or {}).items()}
    node_name = new_name(owner, mtype, name)
    t0, sub0 = target_list[0]
    # a parent over point / orient nodes, or a node on channels a key, a driver (Set Driven Key, expression,
    # connection) sets: the group's Copy Location / Copy Rotation replace what is there (Maya's pairBlend at weight 1:
    # the constraint wins, the old curve or driver stays), where a one-target Child Of would add to it
    over = any(_blends_under_parent(mtype, n) for n in nodes(owner)) or bool(
        requested_keys(mtype, skip) & animated_keys(owner))
    if len(target_list) > 1 or over or multi.needs_joint_axes(owner, t0, sub0, ctype) or isinstance(
            owner, bpy.types.PoseBone):
        head = multi.build(context, owner, target_list, ctype, maintain_offset, weight, skip=skip)
        _remember(owner, head, node_name)
    else:
        mo = multi.DEFAULT_OFFSET.get(ctype, False) if maintain_offset is None else bool(maintain_offset)
        head = _single(owner, t0, sub0, mtype, mo, skip)
        head.name = node_name
        _remember(owner, head, node_name)
        if head.type == 'CHILD_OF' and mtype != "parentConstraint":
            kinds = dict(owner.get(KINDS) or {})
            kinds[head.name] = mtype
            owner[KINDS] = kinds
        if float(weight) != 1.0:
            multi.set_weight(head, weight, owner)
    owner.id_data.update_tag()
    context.view_layer.update()
    return node_of_constraint(head, owner)


def add_targets(context, node, new, weight=1.0, maintain_offset=False):
    """Maya: the constraint command on an object that already has that node adds the new targets to it (the node
    keeps its name and the other targets their weights)."""
    old = list(zip(targets(node), weights(node)))
    new = [t for t in new if index_of(node, *t) is None]
    if not new:
        return node
    owner, name, mtype = node.owner, node.name, node.type
    mo = bool(maintain_offset) or keeps_offset(node)
    _remove(context, node, bake=False)
    every = [t for t, _w in old] + list(new)
    made = create(context, owner, every, mtype, mo, 1.0, name=name)
    for i, (_t, w) in enumerate(old):
        set_weight(made, i, w)
    for i in range(len(old), len(every)):
        set_weight(made, i, weight)
    context.view_layer.update()
    return find(name)


# --- adding a node to an object that may hold others (every entry: menu, option windows, script commands) -----------

class AlreadyConnected(RuntimeError):
    """Maya: a constraint on channels another constraint or a connection already drives makes nothing and fails with
    "Object is already connected." ``key`` = the first busy channel ("tx" ...)."""

    def __init__(self, owner, mtype, key):
        from .maya_errors import ALREADY_CONNECTED
        long = {"t": "translate", "r": "rotate", "s": "scale"}[key[0]] + key[1].upper()
        super().__init__(f"{mtype}: '{owner.name}.{long}' is already connected: {ALREADY_CONNECTED}")
        self.text = ALREADY_CONNECTED
        self.key = key


def requested_keys(mtype, skip=None):
    """Channel keys a ``mtype`` node with ``skip`` ({"t" / "r" / "s": axes left alone}) drives."""
    skip = skip or {}
    return {c + a for c in CHANNELS[mtype] for a in "xyz" if a not in skip.get(c, ())}


def _driven_by_others(owner, keep):
    """Channels of ``owner`` that constraints other than the nodes ``keep`` drive."""
    own = {c.name for n in keep for c in n.cons}
    return set(_cb().constrained_keys(_Stack([c for c in owner.constraints if c.name not in own])))


def animated_keys(owner):
    """Channels of ``owner`` (Object / PoseBone) a key or a driver sets (a quaternion / axis-angle rotation with any
    curve: all three)."""
    out = set()
    for c in "trs":
        busy = multi._animated(owner, c)
        if c == "r" and busy and owner.rotation_mode in ('QUATERNION', 'AXIS_ANGLE'):
            busy = {0, 1, 2}
        out |= {c + "xyz"[i] for i in busy if 0 <= i < 3}
    return out


class _Stack:
    __slots__ = ("constraints",)

    def __init__(self, cons):
        self.constraints = cons


def _blends_under_parent(mtype, other):
    # Maya: a parent constraint made after a point or an orient constraint blends with it (pairBlend, blendParent1 =
    # 1: the parent wins); after both (translate and rotate driven) it fails, and a point / orient after a parent fails
    if mtype != "parentConstraint" or other.type not in ("pointConstraint", "orientConstraint"):
        return False
    types = {n.type for n in nodes(other.owner)}
    return not {"pointConstraint", "orientConstraint"} <= types


def may_add(owner, mtype, skip=None):
    """Whether a ``mtype`` node may be added to ``owner``: raises ``AlreadyConnected`` when another constraint drives
    its channels; returns the owner's ``mtype`` node (the command adds to it), else None (a new node)."""
    node = node_of(owner, mtype)
    keep = [node] if node is not None else []
    keep += [n for n in nodes(owner) if _blends_under_parent(mtype, n)]
    busy = requested_keys(mtype, skip) & _driven_by_others(owner, keep)
    if busy:
        raise AlreadyConnected(owner, mtype, sorted(busy)[0])
    return node


def constrain(context, owner, target_list, mtype, maintain_offset=None, weight=1.0, name=None, skip=None):
    """Maya's constraint command on ``owner`` (the one rule of the Constrain menu, its option windows and the script
    commands parentConstraint / pointConstraint / orientConstraint / scaleConstraint):
    - the same type again = the existing node, the new targets added to it (the same targets: nothing new, no error);
    - channels another constraint drives = ``AlreadyConnected``, nothing made (a point / orient after
      a parent);
    - a parent after point / orient nodes = both kept, the parent wins on its channels;
    - channels a key or a driver (Set Driven Key, expression, connection) sets = no error, the node wins on them and
      the curve or driver stays.
    Returns the Node."""
    skip = {k: tuple(v) for k, v in (skip or {}).items()}
    node = may_add(owner, mtype, skip)
    if node is not None:
        return add_targets(context, node, target_list, weight, maintain_offset)
    return create(context, owner, target_list, mtype, maintain_offset, weight, name=name, skip=skip)


# --- removing -------------------------------------------------------------------------------------------------------

def _drop_up_helper(name):
    h = bpy.data.objects.get(UP_PREFIX + name)
    if h is not None:
        bpy.data.objects.remove(h)


def _remove(context, node, bake=True):
    owner = node.owner
    if bake:
        # the channels keep their last value, except those another constraint still drives (it acts on them)
        import types
        from .constrain_modify import bake as bake_channels
        mine = {c.name for c in node.cons}
        others = [c for c in owner.constraints if c.name not in mine]
        driven = _cb().constrained_keys(types.SimpleNamespace(constraints=others))
        letters = "".join(k for k in CHANNELS[node.type] if not any(k + a in driven for a in "xyz"))
        bake_channels(context, owner, letters)
    key = _key(owner, node.head)
    if node.group is not None:
        multi.remove_group(owner, node.group)
    else:
        prop = multi.single_weight(node.head, owner)
        for c in node.cons:
            try:
                c.driver_remove("influence")
            except TypeError:
                pass
            owner.constraints.remove(c)
        if prop is not None:
            multi._drop_weight(owner, prop)
    _forget(owner, key)
    _drop_up_helper(node.name)
    context.view_layer.update()


def delete(context, node):
    """Delete a node; like Maya the channels it drove keep their last value."""
    _remove(context, node, bake=True)


def remove_targets(context, node, gone):
    """Remove targets [(object, bone name)] from a node; the last one deletes the node (channels kept). Returns the
    node, or None when it went."""
    idx = {i for i in (index_of(node, *t) for t in gone) if i is not None}
    if not idx:
        return node
    if len(idx) >= len(targets(node)):
        delete(context, node)
        return None
    owner, group, name = node.owner, node.group, node.name
    by_index = _members_by_index(node)
    drop = {by_index[i][0] for i in idx}
    for c in list(multi.members(owner, group)):
        m = multi._NAME.match(c.name)
        if int(m["index"]) in drop:
            h = multi.helper_of(c)
            for prop in ("influence", "power"):
                try:
                    c.driver_remove(prop)
                except TypeError:
                    pass
            owner.constraints.remove(c)
            if h is not None:
                try:
                    bpy.data.objects.remove(h, do_unlink=True)
                except ReferenceError:
                    pass
    for k in [k for k in owner.keys() if k.startswith(f"{multi.WEIGHT}{group}:")]:
        m = multi._NAME.match(k[len(multi.WEIGHT):])
        if m is not None and int(m["index"]) in drop:
            del owner[k]
    first = multi.members(owner, group)[0]
    if first.type == 'COPY_SCALE':
        first.use_offset = False             # the first scale member replaces, the others multiply
    multi.drive_group(owner, group)
    owner.id_data.update_tag()
    context.view_layer.update()
    return find(name)


# --- copies: their own node names -------------------------------------------------------------------------------

def _rename(owner, node, name):
    """Give ``node`` the stored name ``name`` (a one-target node's constraint takes it too)."""
    key = _key(owner, node.head)
    if node.group is None:
        kinds = owner.get(KINDS)
        kind = kinds.get(key) if kinds is not None else None
        _forget(owner, key)
        node.head.name = name
        if kind:
            d = dict(owner.get(KINDS) or {})
            d[node.head.name] = kind
            owner[KINDS] = d
    _remember(owner, node.head, name)


def _owner_name_default(name, mtype):
    """True for a name made from an owner (``<object>_<type>N``), False for one given with ``-n``."""
    import re
    return re.fullmatch(r".+_" + re.escape(mtype) + r"\d+", name) is not None


def renew_names(owner):
    """A copy's nodes get names of their own, like Maya: the copy pCube2's node is pCube2_parentConstraint1, a node
    named ``myPC`` gets the next free ``myPC<n>``. Entries left by constraints the copy doesn't have go."""
    names = owner.get(NAMES)
    if names is None:
        return
    live = set()
    for node in nodes(owner):
        stored = stored_name(owner, node.head)
        if stored is None:
            continue
        given = None if _owner_name_default(stored, node.type) else stored
        name = new_name(owner, node.type, given, exclude=node.head)
        if name != stored:
            _rename(owner, node, name)
        live.add(_key(owner, node.head))
    for key in [k for k in (owner.get(NAMES) or {}) if k not in live]:
        _forget(owner, key)


def renew_copy(ob):
    """``renew_names`` for a copied object and its joints."""
    renew_names(ob)
    if ob.type == 'ARMATURE' and ob.pose is not None:
        for pb in ob.pose.bones:
            if NAMES in pb.keys():
                renew_names(pb)


# --- scenes saved with the older script-command node list --------------------------------------------------------

LEGACY = "allset_cmds_nodes"          # object ID property of older versions: {node: {type, targets, ...}}


def _convert_entry(context, ob, node_name, entry):
    mtype = str(entry.get("type", ""))
    infos = dict(entry.get("targets", {}))
    cons = [(ob.constraints.get(c), info) for c, info in infos.items()]
    cons = [(c, info) for c, info in cons if c is not None]
    if not cons or mtype not in NODE_TYPES:
        return
    if len(cons) == 1 or mtype == "aimConstraint":
        con, info = cons[0]
        con.name = node_name
        _remember(ob, con, node_name)
        if con.type == 'CHILD_OF' and mtype != "parentConstraint":
            d = dict(ob.get(KINDS) or {})
            d[con.name] = mtype
            ob[KINDS] = d
        h = bpy.data.objects.get(UP_PREFIX + node_name)
        if h is not None and entry.get("wut"):
            h[WUT] = str(entry["wut"])
        for c, _info in cons[1:]:                  # an aim's other targets: one node keeps the first
            ob.constraints.remove(c)
        w = float(info.get("w", 1.0))
        if w != 1.0:
            con.influence = 1.0
            multi.set_weight(con, w, ob)
        return
    # several targets: one multi-target node now, made where the old constraints had the object
    context.view_layer.update()
    seen = ob.matrix_world.copy()
    own = ob.matrix_basis.copy()
    ordered = sorted(cons, key=lambda ci: int(ci[1].get("i", 0)))
    targets_ = [(c.target, "") for c, _info in ordered if getattr(c, "target", None) is not None]
    ws = [float(info.get("w", 1.0)) for c, info in ordered if getattr(c, "target", None) is not None]
    for c, _info in cons:
        ob.constraints.remove(c)
    mo = bool(entry.get("mo", False))
    if mo:
        ob.matrix_world = seen                     # the offsets: where the node had the object
        context.view_layer.update()
    node = create(context, ob, targets_, mtype, mo, 1.0, name=None)
    _rename(ob, node, node_name)
    node = node_of_constraint(node.head, ob)
    for i, w in enumerate(ws):
        set_weight(node, i, w)
    if mo:
        ob.matrix_basis = own
    context.view_layer.update()


def convert_legacy(context=None):
    """Turn the older script-command node lists into today's nodes (one node, its old name). Returns how many."""
    context = context or bpy.context
    objs = getattr(bpy.data, "objects", None)
    if objs is None or getattr(context, "view_layer", None) is None:
        return 0
    n = 0
    for ob in [o for o in objs if LEGACY in o.keys()]:
        if getattr(ob, "library", None) is not None:
            continue
        reg = ob[LEGACY]
        reg = reg.to_dict() if hasattr(reg, "to_dict") else dict(reg)
        del ob[LEGACY]
        for node_name, entry in reg.items():
            try:
                _convert_entry(context, ob, node_name, entry)
                n += 1
            except (RuntimeError, ReferenceError, TypeError, ValueError, KeyError):
                pass
    return n


def _tick():
    try:
        convert_legacy()
    except Exception:          # never break a timer
        pass
    return None


@bpy.app.handlers.persistent
def _on_load(*_args):
    if not bpy.app.timers.is_registered(_tick):
        bpy.app.timers.register(_tick, first_interval=0.0)


def register_props():
    if _on_load not in bpy.app.handlers.load_post:
        bpy.app.handlers.load_post.append(_on_load)
    if not bpy.app.timers.is_registered(_tick):
        bpy.app.timers.register(_tick, first_interval=0.1)       # the file already open


def unregister_props():
    if _on_load in bpy.app.handlers.load_post:
        bpy.app.handlers.load_post.remove(_on_load)
    if bpy.app.timers.is_registered(_tick):
        bpy.app.timers.unregister(_tick)
