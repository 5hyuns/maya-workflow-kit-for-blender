# SPDX-License-Identifier: GPL-3.0-or-later
"""Maya-style names: ``pCube1`` / ``pCubeShape1``.

Maya numbers a new node with a trailing integer and renames the shape to match
the transform. The number is one past the highest ``<base>N`` that exists, gaps are not filled (
sets / layers / anim layers / characters / bookmarks too);
Blender names are unique per datablock type, so it must be free for both the
object and its data.

#93: Maya names are unique among nodes that exist. Deleting a Blender object leaves its mesh with zero
users until the file is saved or purged, so that orphan held ``pCubeShape1`` and the next cube became ``pCube2``.
An orphan (local, no users, no fake user — Blender drops it on save anyway) whose name the kit wants is removed first.
"""

import re

import bpy

_TRAIL = re.compile(r"^(.*?)(\d+)$")


def base_name(name):
    """``pCube12`` -> ``pCube``; ``Cube.001`` -> ``Cube``; ``foo`` -> ``foo``."""
    name = re.sub(r"\.\d{3,}$", "", name)
    m = _TRAIL.match(name)
    return m.group(1) if m and m.group(1) else name


def next_number(base, taken, shape_taken=(), shape_base=None):
    """Maya's ``<base>#`` number: one more than the highest N of a taken name that starts with ``base`` + digits, then
    up past any ``shape_base+N`` already taken. Maya doesn't fill gaps (pCube2 / pCube3 left ->
    pCube4; pCube10 -> pCube11; pCube1x -> pCube2; a renamed shape pCubeShape6 doesn't count)."""
    shape_base = shape_base or f"{base}Shape"
    pattern = re.compile(re.escape(base) + r"(\d+)")
    n = 1 + max((int(m.group(1)) for name in taken if (m := pattern.match(name))), default=0)
    while f"{base}{n}" in taken or f"{shape_base}{n}" in shape_taken:
        n += 1
    return n


def free_name(name, taken, names=None):
    """``name`` when no node has it, else its base with one more than the highest number (Maya: a node renamed to a
    taken pSphere1 becomes pSphere2). ``names``: the names the number is counted over when they are more than
    ``taken`` (every node of the file, while only the nodes under the same parent take the name away)."""
    if name not in taken:
        return name
    base = base_name(name)
    return f"{base}{next_number(base, taken if names is None else set(names) | set(taken))}"


STARTUP_NAMES = ("persp", "top", "front", "side")     # Maya's startup cameras: their names are always taken


def numbered_shape(name):
    """Maya's shape name of a transform called ``name``: box -> boxShape, box1 -> boxShape1, box01 -> boxShape1."""
    m = _TRAIL.match(name)
    return f"{m.group(1)}Shape{int(m.group(2))}" if m and m.group(1) else f"{name}Shape"


def follow_shape(old, old_shape, new):
    """Maya's name for the shape ``old_shape`` of a transform renamed (or copied) ``old`` -> ``new``: a numbered
    shape (pCube1 / pCubeShape1) becomes the new name's (box01: boxShape1); a shape holding the old transform's name
    gets the new one in its place (ctrl / ctrlShape -> ctrl2Shape, box / boxMesh -> box1Mesh); any other shape
    becomes ``<new>Shape``."""
    if _TRAIL.match(old) and old_shape == numbered_shape(old):
        return numbered_shape(new)
    if old and old in old_shape:
        return old_shape.replace(old, new, 1)
    return f"{new}Shape"


# --- the names under one parent: joints and objects alike --------------------------------------------------------------
# Like Maya, a name is taken when a node under the same parent has it, whatever kind of node that is: a root joint
# and a mesh next to it share one level. The number a taken name gets counts every node of the file.

def _joints(skeleton):
    """(name, parent's name or "") of each joint of the skeleton object, as they are now (in its Edit mode too)."""
    bones = skeleton.data.edit_bones if skeleton.mode == 'EDIT' else skeleton.data.bones
    return [(b.name, b.parent.name if b.parent is not None else "") for b in bones]


def _skeletons():
    return [o for o in bpy.data.objects if o.type == 'ARMATURE']


def skeleton_of(joint):
    """The skeleton object of a joint (a pose bone, or an edit bone of the skeleton being edited)."""
    owner = joint.id_data
    if isinstance(owner, bpy.types.Object):
        return owner
    users = [o for o in _skeletons() if o.data == owner]
    return next((o for o in users if o.mode == 'EDIT'), users[0] if users else None)


def node_names():
    """Every node name of the file: the objects, the joints of every skeleton and the startup cameras."""
    names = {o.name for o in bpy.data.objects} | set(STARTUP_NAMES)
    for skeleton in _skeletons():
        names.update(name for name, _parent in _joints(skeleton))
    return names


def _level(ob):
    """The parent a node hangs under: (parent object, joint name or "")."""
    return ob.parent, (ob.parent_bone if ob.parent is not None and ob.parent_type == 'BONE' else "")


def level_joints(parent, joint=""):
    """The joint names under one parent: below joint ``joint`` of the skeleton ``parent``, else the root joints of
    the skeletons that hang under ``parent`` (None: the top level)."""
    if joint:
        return {name for name, up in _joints(parent) if up == joint}
    return {name for skeleton in _skeletons() if _level(skeleton) == (parent, "")
            for name, up in _joints(skeleton) if not up}


def level_objects(parent, joint=""):
    """The object names under one parent (a skeleton object stands for its root joints: ``level_joints``), with the
    startup cameras at the top level."""
    names = {o.name for o in bpy.data.objects if o.type != 'ARMATURE' and _level(o) == (parent, joint)}
    return names | set(STARTUP_NAMES) if parent is None else names


def _has_parent(node):
    """Whether something hangs above a node: an object's parent, the joint above a joint, for a root joint the parent
    of its skeleton."""
    if isinstance(node, bpy.types.Object):
        return node.parent is not None
    return node.parent is not None or skeleton_of(node).parent is not None


def _numbered(node, name, elsewhere):
    """The name the Status Line input makes for a node under a parent, or None where it goes by the rule of the other
    entries (a node at the top level, another entry). Like Maya: a number after the typed name, "_" and a number
    when it ends in a digit, also when no node has the name (box -> box1, pCube7 -> pCube7_1); the number is one more
    than the highest one in the file, like every other number. Picked alone ('SUFFIX'), a node takes a name ending
    in a digit that no node has as typed, and keeps its own name."""
    if elsewhere == 'KEEP' or not _has_parent(node):
        return None
    names = node_names() - {node.name}
    digit = name[-1].isdigit()
    if elsewhere == 'SUFFIX' and (name == node.name or digit and name not in names):
        return None
    base = f"{name}_" if digit else name
    return f"{base}{next_number(base, names)}"


def rename_picked(nodes, name):
    """The Status Line input's rename of the picked nodes (objects, or joints), one after the other in the order
    given: a node at the top level takes ``name``, the next one there its next number, and every node under a parent
    gets a number of its own (``_numbered``). A picked node under a parent that has ``name`` gives it up first (its
    shape too), as it gets a new one in its turn. Returns the new names."""
    elsewhere = 'EACH' if len(nodes) > 1 else 'SUFFIX'
    was = {}                                # a node that gave its name up: its name and its shape's before
    for node in nodes if len(nodes) > 1 else ():
        if node.name == name and _has_parent(node):
            shape = _own_shape(node) if isinstance(node, bpy.types.Object) else None
            was[node.as_pointer()] = name, shape.name if shape is not None else None
            node.name = f"__allset_tmp_{node.as_pointer()}"
            if shape is not None:
                shape.name = f"__allset_tmp_{shape.as_pointer()}"
    new = []
    for node in nodes:
        if isinstance(node, bpy.types.Object):
            old, old_shape = was.get(node.as_pointer(), (None, None))
            new.append(rename_object(node, name, elsewhere=elsewhere, old=old, old_shape=old_shape))
        else:
            new.append(rename_joint(node, name, elsewhere))
    return new


def _own_shape(ob):
    """The data of an object that a rename takes along: single-user, not linked; else None."""
    data = ob.data
    own = data is not None and data.users == 1 and getattr(data, "library", None) is None and hasattr(data, "name")
    return data if own else None


def rename_object(ob, name, shape=True, elsewhere='KEEP', old=None, old_shape=None):
    """Maya rename of a transform (one rule for every entry: Channel Box, Attribute Editor, Outliner, the Status
    Line input, maya.cmds rename): ``name`` is already a valid Maya name; one another node under the same parent has
    (an object, a joint, at the top level a startup camera) gets its base's next number (pCube2 -> "pCube1" stays
    pCube2, "top" -> top1, next to the root joint joint1 of a three-joint chain "joint1" -> joint4); a single-user
    shape follows (``follow_shape``). Blender keeps one name per object in a file, so a name an object under another
    parent has gets the next number too. ``elsewhere``: 'SUFFIX' / 'EACH' = the Status Line input's number for an
    object under a parent (``_numbered``). ``old`` / ``old_shape``: the object's and its shape's name when the
    caller has already taken them away (``rename_picked``). Returns the new name."""
    name = _numbered(ob, name, elsewhere) or name
    taken = {o.name for o in bpy.data.objects if o != ob} | set(STARTUP_NAMES)
    if ob.name in STARTUP_NAMES:
        taken.discard(ob.name)
    if ob.type != 'ARMATURE':
        taken |= level_joints(*_level(ob))
    old = old or ob.name
    ob.name = free_name(name, taken, node_names() - {ob.name})
    data = _own_shape(ob) if shape else None
    if data is not None:
        data.name = follow_shape(old, old_shape or data.name, ob.name)
    return ob.name


def rename_joint(joint, name, elsewhere='KEEP'):
    """Maya rename of a joint (a pose bone or an edit bone; one rule for every entry). ``name`` is already a valid
    Maya name. A name a node under the same parent has (a joint or an object; for a root joint the nodes next to its
    skeleton and the startup cameras) gets its base's next number, counted over every node of the file; a name that
    is only used somewhere else in the file the joint takes. ``elsewhere``: 'KEEP' = that rule (the script command,
    the Channel Box and Attribute Editor name fields, the Outliner row); 'SUFFIX' (one node picked) / 'EACH' (one of
    several) = the Status Line input, which numbers a joint under a parent on its own (``_numbered``: pCube9 ->
    pCube9_1, top -> top1).

    Blender keeps one name per joint in a skeleton, so a name another joint of the same skeleton has gets the next
    number where the joint would have taken it. Returns the new name."""
    numbered = _numbered(joint, name, elsewhere)
    if numbered is not None:
        joint.name = numbered
        return joint.name
    if name == joint.name:
        return name
    skeleton = skeleton_of(joint)
    parent = joint.parent.name if joint.parent is not None else ""
    joints = _joints(skeleton)
    own = {n for n, _up in joints if n != joint.name}
    if parent:
        level = {n for n, up in joints if up == parent and n != joint.name} | level_objects(skeleton, parent)
    else:
        level = (level_joints(*_level(skeleton)) - {joint.name}) | level_objects(*_level(skeleton))
    names = node_names() - {joint.name}
    if name in level:
        new = free_name(name, level, names)
    else:
        new = free_name(name, own, names)
    joint.name = new
    return joint.name


def orphan(idb):
    """True for local data nothing uses and Blender won't save (users 0, no fake user)."""
    return idb.users == 0 and not idb.use_fake_user and idb.library is None


def drop_orphans(coll, *bases):
    """Remove orphans in ``coll`` named ``<base><N>`` (or ``<base><N>.001``) so the names are free again."""
    for idb in [d for d in coll if orphan(d) and any(base_name(d.name) == b for b in bases)]:
        coll.remove(idb)


def _collection_for(data):
    if isinstance(data, bpy.types.Mesh):
        return bpy.data.meshes
    if isinstance(data, bpy.types.Curve):
        return bpy.data.curves
    if isinstance(data, bpy.types.Light):
        return bpy.data.lights
    if isinstance(data, bpy.types.Camera):
        return bpy.data.cameras
    return None


def apply_maya_name(ob, base, rename_data=True):
    """Rename ``ob`` to ``base<N>`` and its (single-user) data to ``base Shape<N>``."""
    data = ob.data if rename_data and ob.data is not None and ob.data.users == 1 else None
    coll = _collection_for(data) if data is not None else None
    drop_orphans(bpy.data.objects, base)
    if coll is not None:
        drop_orphans(coll, f"{base}Shape")
    taken = {o.name for o in bpy.data.objects if o is not ob}
    shape_taken = {d.name for d in coll if d is not data} if coll is not None else ()
    n = next_number(base, taken, shape_taken)
    ob.name = f"{base}{n}"
    if coll is not None:
        data.name = f"{base}Shape{n}"
    return n
