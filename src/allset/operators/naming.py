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


def free_name(name, taken):
    """``name`` when no node has it, else its base with one more than the highest number (Maya: a node renamed to a
    taken pSphere1 becomes pSphere2)."""
    if name not in taken:
        return name
    base = base_name(name)
    return f"{base}{next_number(base, taken)}"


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


def rename_object(ob, name, shape=True, old=None, old_shape=None):
    """Maya rename of a transform (one rule for every entry: Channel Box, Attribute Editor, Outliner, the Status
    Line input, maya.cmds rename): ``name`` is already a valid Maya name; one another node (or a startup camera) has
    gets its base's next number (pCube2 -> "pCube1" stays pCube2, "top" -> top1); a single-user
    shape follows (``follow_shape``). ``old`` / ``old_shape``: the transform's and its shape's name before the rename
    when the caller has already set them aside (several nodes renamed at once). Returns the new name."""
    taken = {o.name for o in bpy.data.objects if o != ob} | set(STARTUP_NAMES)
    if ob.name in STARTUP_NAMES:
        taken.discard(ob.name)
    old = ob.name if old is None else old
    ob.name = free_name(name, taken)
    data = ob.data
    if shape and data is not None and data.users == 1 and getattr(data, "library", None) is None \
            and hasattr(data, "name"):
        data.name = follow_shape(old, data.name if old_shape is None else old_shape, ob.name)
    return ob.name


def rename_objects(obs, names):
    """``rename_object`` for several transforms at once (the Status Line input with several nodes picked): the old
    names of the transforms and of their shapes are set aside first, so two of them can swap names and a shape can
    take the name another picked node's shape had. Returns the new names."""
    old = [ob.name for ob in obs]
    shapes = []
    for ob in obs:
        data = ob.data
        own = data is not None and data.users == 1 and getattr(data, "library", None) is None \
            and hasattr(data, "name")
        shapes.append(data.name if own else None)
        ob.name = f"__allset_tmp_{ob.as_pointer()}"
        if own:
            data.name = f"__allset_tmp_{data.as_pointer()}"
    return [rename_object(ob, name, old=was, old_shape=was_shape)
            for ob, name, was, was_shape in zip(obs, names, old, shapes)]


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
