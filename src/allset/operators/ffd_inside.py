# SPDX-License-Identifier: GPL-3.0-or-later
"""Points outside a lattice stay where they are (Maya's ffd Outside Lattice: Inside, how Deform > Lattice and the
script command ``lattice`` make it).

Maya's ffd moves only the points inside the box its base covers (ffd1Base): a point past a face or a corner of that
box doesn't move, neither with the lattice points nor with the lattice's transform; a point on the boundary moves with
its usual weights. The box is the base's: moving or scaling ffd1Lattice changes nothing about which points are in.

Maya's ffd works in world space: moving the deformed object slides it through the lattice, which stays (a point that
leaves the box isn't deformed any more); moving the lattice carries every point inside with it. The kit keeps the
base's matrix on the lattice object (``set_base``: world space, or its parent's space for a lattice parented to its
object) and the ``<ffd>Base`` Hook (``deformers._base_hook``) of each deformed object takes it against where that
object is now (``follow``, on every update): its rest matrix takes a point of the deformed object to the base's space,
where the lattice is the box -0.5 .. 0.5.
So a point is inside when ``rest @ point`` is in that box (``inside``). On a mesh a small Geometry Nodes modifier
``<ffd>Inside`` right before the Base Hook keeps the ffd's weights (its vertex group) for the points inside and gives
the others 0 for the Hook and the Lattice modifier after it; the group's own weights don't change. On the CVs of a
curve / surface the kit works the lattice out in Python (``nonlinear_math._lattice_shape``), which takes the same
rule each time it works the shape out again; a whole curve / surface whose CVs (Bezier handles too) are all inside
keeps Blender's own Lattice modifier, and the first time one of them is outside (``judge_curve``: when the lattice is
made and on every update, also after a file is opened) the lattice is worked out in Python from then on. ``sync`` gives
the modifier its Hook's rest matrix (after it changes: a new base, Freeze Transformations).
"""

import bpy

from .. import compat
from .frame_state import now, tag

GROUP = ".Allset ffd Inside"        # leading dot: hidden in node menus
VERSION_PROP = "allset_ffd_inside_version"
VERSION = 1
SUFFIX = "Inside"
HALF = 0.5                          # the lattice box in its own space: -0.5 .. 0.5
EPS = 1e-5                          # a point this close past the boundary is on it
BASE_PROP = "allset_ffd_base"        # on the lattice object: its base's matrix (world, or in its parent's space)
BASE_PARENT_PROP = "allset_ffd_base_parent"
_ROWS = ("Row X", "Row Y", "Row Z")
_OFFSET = "Offset"
_WEIGHTS = "Weights"


def set_base(lob, world=None):
    """Lattice object ``lob``'s base (Maya ffd1Base) = world matrix ``world`` (None: where the lattice is now). It is
    kept in world space, or in the space of the lattice's parent when it has one (a lattice parented to its object:
    its base goes with it)."""
    m = lob.matrix_world if world is None else world
    if lob.parent is not None:
        m = lob.parent.matrix_world.inverted_safe() @ m
        lob[BASE_PARENT_PROP] = lob.parent
    elif BASE_PARENT_PROP in lob:
        del lob[BASE_PARENT_PROP]
    lob[BASE_PROP] = [c for row in m for c in row]


def base(lob):
    """The world matrix of lattice object ``lob``'s base, or None (not kept)."""
    from mathutils import Matrix
    flat = lob.get(BASE_PROP)
    try:
        m = Matrix([list(flat[i * 4:i * 4 + 4]) for i in range(4)])
    except (TypeError, ValueError, IndexError):
        return None
    parent = lob.get(BASE_PARENT_PROP)
    if isinstance(parent, bpy.types.Object):
        m = parent.matrix_world @ m
    return m


def _close(a, b):
    """Matrices ``a`` and ``b`` agree to the precision a modifier keeps (single floats)."""
    return all(abs(a[r][c] - b[r][c]) <= 1e-6 * max(1.0, abs(b[r][c])) for r in range(4) for c in range(4))


def follow(ob):
    """Maya's ffd deforms in world space: each kit lattice's ``<ffd>Base`` Hook on ``ob`` takes the rest matrix of
    the lattice's base against where ``ob`` is now, so moving ``ob`` slides its points through the lattice (and
    out of its box) while moving the lattice carries them. True when a rest matrix changed (then ``sync``)."""
    from . import deformers
    done = False
    for md in [m for m in getattr(ob, "modifiers", ()) if m.type == 'LATTICE' and m.object is not None]:
        hk = ob.modifiers.get(md.name + "Base")
        if hk is None or hk.type != 'HOOK' or hk.object is not md.object or deformers.base_of(md) != "ffd":
            continue
        b = base(md.object)
        if b is None:                       # made before the base was kept: where its Hook puts it now
            set_base(md.object, ob.matrix_world @ hk.matrix_inverse.inverted_safe())
            continue
        want = b.inverted_safe() @ now(ob).matrix_world
        if not _close(hk.matrix_inverse, want):
            from .. import update_summary
            update_summary.wrote()
            hk.matrix_inverse = want
            done = True
    if done:
        sync(ob)
        tag(ob)
    return done


def inside(rest, co):
    """Point ``co`` (the deformed object's space) is inside or on the box of the lattice whose base has rest matrix
    ``rest``."""
    from mathutils import Vector
    v = rest @ Vector(co)
    return max(abs(v.x), abs(v.y), abs(v.z)) <= HALF + EPS


def base_rest(ob, name):
    """The rest matrix of ffd ``name``'s Base Hook on ``ob``, or None."""
    hk = ob.modifiers.get(name + "Base")
    return hk.matrix_inverse if hk is not None and hk.type == 'HOOK' else None


def curve_places(ob):
    """Object-space places of every CV of curve / surface ``ob`` the Lattice modifier moves (Bezier: the point and
    both handles)."""
    if ob.type == 'CURVE':
        for sp in ob.data.splines:
            if sp.type == 'BEZIER':
                for bp in sp.bezier_points:
                    yield bp.handle_left
                    yield bp.co
                    yield bp.handle_right
            else:
                for p in sp.points:
                    yield p.co[:3]
        return
    from . import deform_points
    yield from deform_points.places(ob, None)


def curve_inside(ob, name):
    """Every CV of curve / surface ``ob`` is inside or on the box of ffd ``name`` (no Base: True)."""
    rest = base_rest(ob, name)
    if rest is None:
        return True
    return all(inside(rest, co) for co in curve_places(ob))


def _keyed(ob, path):
    fcs = compat.id_fcurve_collection(ob) if getattr(ob, "animation_data", None) else None
    drivers = ob.animation_data.drivers if getattr(ob, "animation_data", None) else ()
    return any(fc.data_path == path for fc in (*(fcs or ()), *drivers))


def judge_curve(md):
    """Kit ffd modifier ``md`` on a whole curve / surface: when one of its CVs is outside the box of the lattice's
    base, the lattice is worked out in Python from now on (``nonlinear_math.add_lattice``, every CV, its Envelope
    carried over), so the CVs outside stay. True when it changed. A keyed or driven Envelope stays on Blender's
    Lattice modifier."""
    ob = md.id_data
    if ob.type not in ('CURVE', 'SURFACE') or md.type != 'LATTICE' or md.object is None or ob.mode == 'EDIT':
        return False                    # Edit Mode: the CVs are judged once it is left
    from . import deformers, nonlinear_math
    if deformers.base_of(md) != "ffd" or nonlinear_math.mask(ob, md.name) is not None:
        return False
    if curve_inside(ob, md.name) or _keyed(ob, f'modifiers["{md.name}"].strength'):
        return False
    from . import deform_points
    nonlinear_math.add_lattice(ob, md, range(len(deform_points.places(ob, None))), envelope=md.strength)
    return True


def node_group():
    ng = bpy.data.node_groups.get(GROUP)
    if ng is not None and ng.bl_idname == 'GeometryNodeTree' and ng.get(VERSION_PROP) == VERSION:
        return ng
    if ng is not None:
        ng.name = GROUP + ".old"
    ng = bpy.data.node_groups.new(GROUP, 'GeometryNodeTree')
    ng[VERSION_PROP] = VERSION
    ng.interface.new_socket("Geometry", in_out='INPUT', socket_type='NodeSocketGeometry')
    ng.interface.new_socket(_WEIGHTS, in_out='INPUT', socket_type='NodeSocketString')
    for name in (*_ROWS, _OFFSET):
        ng.interface.new_socket(name, in_out='INPUT', socket_type='NodeSocketVector')
    ng.interface.new_socket("Geometry", in_out='OUTPUT', socket_type='NodeSocketGeometry')
    from .wire_deformer import _B
    b = _B(ng)
    gin, gout = b.node("NodeGroupInput"), b.node("NodeGroupOutput")
    p = b.node("GeometryNodeInputPosition").outputs[0]
    comb = b.node("ShaderNodeCombineXYZ")
    for i, name in enumerate(_ROWS):
        b.link(b.vmath('DOT_PRODUCT', p, gin.outputs[name], out="Value"), comb.inputs[i])
    v = b.vmath('ABSOLUTE', b.vmath('ADD', comb.outputs[0], gin.outputs[_OFFSET]))
    sep = b.node("ShaderNodeSeparateXYZ")
    b.link(v, sep.inputs[0])
    far = b.math('MAXIMUM', b.math('MAXIMUM', sep.outputs[0], sep.outputs[1]), sep.outputs[2])
    keep = b.math('LESS_THAN', far, HALF + EPS)          # 1 inside / on the boundary, 0 outside
    weights = b.node("GeometryNodeInputNamedAttribute", data_type='FLOAT')
    b.link(gin.outputs[_WEIGHTS], weights.inputs["Name"])
    store = b.node("GeometryNodeStoreNamedAttribute", data_type='FLOAT', domain='POINT')
    b.link(gin.outputs["Geometry"], store.inputs["Geometry"])
    b.link(gin.outputs[_WEIGHTS], store.inputs["Name"])
    b.link(b.math('MULTIPLY', weights.outputs["Attribute"], keep), store.inputs["Value"])
    b.link(store.outputs[0], gout.inputs[0])
    return ng


def is_part(md):
    """``md`` is the ``<ffd>Inside`` modifier of a kit lattice (part of that ffd node)."""
    if md.type != 'NODES' or not md.name.endswith(SUFFIX):
        return False
    ng = md.node_group
    return ng is not None and (ng.name == GROUP or ng.name.startswith(GROUP + "."))


def part(md):
    """The ``<ffd>Inside`` modifier of kit ffd modifier ``md`` on its object, or None."""
    got = md.id_data.modifiers.get(md.name + SUFFIX)
    return got if got is not None and is_part(got) else None


def _key(ng, name):
    item = ng.interface.items_tree.get(name)
    return item.identifier if item is not None else None


def _write(gn, hk, group):
    """Give ``<ffd>Inside`` modifier ``gn`` Hook ``hk``'s rest matrix and the weights' group name (only what changed);
    True when something was written."""
    ng = gn.node_group
    m = hk.matrix_inverse
    want = {_WEIGHTS: group, _OFFSET: (m[0][3], m[1][3], m[2][3])}
    for i, name in enumerate(_ROWS):
        want[name] = (m[i][0], m[i][1], m[i][2])
    done = False
    for name, value in want.items():
        key = _key(ng, name)
        if key is None:
            continue
        have = compat.gn_input_get(gn, key)
        same = have == value if isinstance(value, str) else (
            have is not None and all(abs(a - b) <= 1e-9 for a, b in zip(have, value)))
        if not same:
            from .. import update_summary
            update_summary.wrote()
            compat.gn_input_set(gn, key, value)
            done = True
    if done:
        tag(gn.id_data)
    return done


def add(md):
    """Kit ffd modifier ``md`` on a mesh leaves the points outside its lattice alone: its ``<ffd>Inside`` modifier
    right before its ``<ffd>Base`` Hook. Returns the modifier, or None (not a mesh, no Base, no weights). On a whole
    curve / surface: ``judge_curve``."""
    ob = md.id_data
    if ob.type in ('CURVE', 'SURFACE'):
        judge_curve(md)
        return None
    hk = ob.modifiers.get(md.name + "Base")
    if ob.type != 'MESH' or hk is None or hk.type != 'HOOK' or not md.vertex_group:
        return None
    gn = part(md)
    if gn is None:
        gn = ob.modifiers.new(md.name + SUFFIX, 'NODES')
        gn.node_group = node_group()
        gn.show_in_editmode = hk.show_in_editmode
        gn.show_expanded = False
    mods = ob.modifiers
    i, h = mods.find(gn.name), mods.find(hk.name)
    if i != h - 1:
        mods.move(i, h if i > h else h - 1)
    _write(gn, hk, md.vertex_group)
    return gn


def sync(ob):
    """Every ``<ffd>Inside`` modifier of ``ob`` takes its Hook's rest matrix and group again (after the rest matrix
    changed). True when something was written."""
    done = False
    for gn in [m for m in getattr(ob, "modifiers", ()) if is_part(m)]:
        name = gn.name[:-len(SUFFIX)]
        hk, md = ob.modifiers.get(name + "Base"), ob.modifiers.get(name)
        if hk is not None and hk.type == 'HOOK' and md is not None and getattr(md, "vertex_group", ""):
            done |= _write(gn, hk, md.vertex_group)
    return done


def sync_all():
    """``follow`` on every object a kit lattice deforms; ``sync`` on every mesh that has such a modifier;
    ``judge_curve`` on every kit ffd of a whole curve / surface still on Blender's Lattice modifier."""
    for ob in bpy.data.objects:
        if ob.type in ('MESH', 'CURVE', 'SURFACE', 'LATTICE'):
            follow(ob)
        if ob.type == 'MESH' and any(is_part(m) for m in ob.modifiers):
            sync(ob)
        elif ob.type in ('CURVE', 'SURFACE'):
            for md in [m for m in ob.modifiers if m.type == 'LATTICE' and m.strength != 0.0]:
                judge_curve(md)


def upgrade():
    """Kit ffd nodes on meshes made by earlier versions take their ``<ffd>Inside`` modifier; on curves / surfaces
    with CVs outside the lattice they are worked out in Python."""
    from . import deformers
    for ob in bpy.data.objects:
        if ob.type in ('CURVE', 'SURFACE'):
            for md in [m for m in ob.modifiers if m.type == 'LATTICE']:
                judge_curve(md)
            continue
        if ob.type != 'MESH':
            continue
        for md in [m for m in ob.modifiers if m.type == 'LATTICE' and deformers.base_of(m) == "ffd"]:
            if part(md) is None:
                add(md)
