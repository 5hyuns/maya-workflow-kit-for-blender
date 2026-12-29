# SPDX-License-Identifier: GPL-3.0-or-later
"""Maya Modify > Align: Snap Align Objects, Snap Together Tool, Make Live, Match
Transformations.

Maya:

- S9 Point to Point: the object owning the first point moves (no rotation) so that point
  lands on the last one.
- S10/S11 2 / 3 Points to 2 / 3 Points: move + rotate so the points line up (first on first,
  the rest give the direction / plane).
- S11 Align Objects (default options): world X only, mid, to the average.
- S12 Snap Together Tool: operators/snap_together.py.
- S13 Make Live: a live surface the moves snap onto; "No Live Surface" in the Status Line.

Points: in object mode the pivots (Blender origins) of the selected objects, the active
one (Maya's last selected) being the target; in mesh edit mode each mesh's selected
vertices in selection order (``select_history``), the active object's being the target.
"""

import math

import bmesh
import bpy
from bpy.props import BoolProperty, BoolVectorProperty, EnumProperty, IntProperty, PointerProperty
from mathutils import Matrix, Vector

from .. import results
from .. import i18n

EPS = 1e-9


# --- maths (bpy-free apart from mathutils) -------------------------------------------------------

def _frame(points):
    """Orthonormal frame (3x3, columns) of 2 or 3 points: X along p0->p1, Z = plane normal."""
    x = points[1] - points[0]
    if x.length < EPS:
        return None
    x = x.normalized()
    if len(points) > 2:
        z = x.cross(points[2] - points[0])
        if z.length < EPS:
            z = None
        else:
            z = z.normalized()
    else:
        z = None
    if z is None:
        helper = Vector((0, 0, 1)) if abs(x.z) < 0.9 else Vector((0, 1, 0))
        z = x.cross(helper).cross(x).normalized()
        z = -z if z.dot(helper) < 0 else z
    y = z.cross(x).normalized()
    return Matrix((x, y, z)).transposed()


def points_transform(src, dst):
    """World matrix that takes ``src`` points onto ``dst`` (1: move, 2: move + aim, 3: + plane)."""
    n = min(len(src), len(dst))
    if n == 0:
        return Matrix.Identity(4)
    if n == 1:
        return Matrix.Translation(dst[0] - src[0])
    fs, fd = _frame(src[:n]), _frame(dst[:n])
    if fs is None or fd is None:
        return Matrix.Translation(dst[0] - src[0])
    if n == 2:
        # 2 points: only turn the p0->p1 direction onto the target direction (shortest arc)
        a = (src[1] - src[0]).normalized()
        b = (dst[1] - dst[0]).normalized()
        rot = a.rotation_difference(b).to_matrix()
    else:
        rot = fd @ fs.transposed()
    m = rot.to_4x4()
    return Matrix.Translation(dst[0]) @ m @ Matrix.Translation(-src[0])


def bbox_world(ob):
    corners = [ob.matrix_world @ Vector(c) for c in ob.bound_box]
    lo = Vector(tuple(min(c[i] for c in corners) for i in range(3)))
    hi = Vector(tuple(max(c[i] for c in corners) for i in range(3)))
    return lo, hi


# --- selections ---------------------------------------------------------------------------------

def _ordered_verts(ob):
    bm = bmesh.from_edit_mesh(ob.data)
    hist = [e for e in bm.select_history if isinstance(e, bmesh.types.BMVert)]
    rest = [v for v in bm.verts if v.select and v not in hist]
    return [ob.matrix_world @ v.co for v in hist + rest]


def point_sets(context):
    """(movers [(object, points)], target points) or None."""
    active = context.view_layer.objects.active
    if context.mode == 'EDIT_MESH':
        obs = [ob for ob in context.objects_in_mode_unique_data if ob.type == 'MESH']
        target = [ob for ob in obs if ob == active]
        movers = [ob for ob in obs if ob != active]
        if not target or not movers:
            return None
        return [(ob, _ordered_verts(ob)) for ob in movers], _ordered_verts(target[0])
    sel = [ob for ob in context.selected_objects]
    if active is None or active not in sel or len(sel) < 2:
        return None
    return ([(ob, [ob.matrix_world.translation.copy()]) for ob in sel if ob != active],
            [active.matrix_world.translation.copy()])


def snap_points(context, count):
    """Snap Align Objects > Point to Point / 2 Points / 3 Points. Returns the moved count."""
    sets = point_sets(context)
    if sets is None:
        return 0
    movers, target = sets
    done = 0
    for ob, pts in movers:
        n = min(count, len(pts), len(target))
        if n == 0:
            continue
        m = points_transform(pts[:n], target[:n])
        if ob.parent is None or ob.parent not in [o for o, _p in movers]:
            ob.matrix_world = m @ ob.matrix_world
            done += 1
    return done


def align_objects(context, axes=(True, False, False), mode='MID'):
    """Snap Align Objects > Align Objects with the default options (like Maya, S11): along world
    ``axes``, the bounding boxes' min / mid / max lined up at their average."""
    obs = list(context.selected_objects)
    if len(obs) < 2:
        return 0
    boxes = {ob: bbox_world(ob) for ob in obs}

    def key(bb, i):
        lo, hi = bb
        return lo[i] if mode == 'MIN' else hi[i] if mode == 'MAX' else (lo[i] + hi[i]) / 2

    for i, on in enumerate(axes):
        if not on:
            continue
        avg = sum(key(bb, i) for bb in boxes.values()) / len(obs)
        for ob, bb in boxes.items():
            d = Vector((0, 0, 0))
            d[i] = avg - key(bb, i)
            ob.matrix_world = Matrix.Translation(d) @ ob.matrix_world
    return len(obs)


# --- Match Transformations ------------------------------------------------------------------------

# A joint's Maya X / Y / Z = the bone's Y / Z / X, an object's Maya X / Y / Z = Blender X / Z / -Y,
# so an object lined up with a joint's Maya axes has world = bone world @ Rz(+90) (control shapes use the same turn).
_BONE_TO_OBJECT = Matrix.Rotation(math.pi / 2, 4, 'Z')


def _maya_frame(node):
    """World matrix of ``node`` (Object / PoseBone) in an object's axis convention (Maya Match compares Maya axes)."""
    if isinstance(node, bpy.types.PoseBone):
        return node.id_data.matrix_world @ node.matrix @ _BONE_TO_OBJECT
    return node.matrix_world.copy()


def _set_maya_frame(node, m):
    if isinstance(node, bpy.types.PoseBone):
        node.matrix = node.id_data.matrix_world.inverted_safe() @ m @ _BONE_TO_OBJECT.inverted()
    else:
        node.matrix_world = m


def _posable(ob):
    return ob.type == 'ARMATURE' and ob.pose is not None and ob.mode != 'EDIT'


def picked_bones(ob):
    """The joints / controls picked on skeleton ``ob``: its selected shown pose bones. They stay selected when another
    object is picked after them (the pick leaves Pose mode but keeps them), so a selected skeleton with picked bones
    stands for those bones, not for the armature object."""
    if not _posable(ob):
        return []
    from .. import compat
    return [pb for pb in ob.pose.bones if pb.select and not compat.bone_hidden(pb)]


def lead_bone(ob):
    """The active pose bone of skeleton ``ob`` (Pose mode, or Object mode with an active bone), else None."""
    if not _posable(ob) or ob.data.bones.active is None:
        return None
    return ob.pose.bones.get(ob.data.bones.active.name)


def match_lead(context):
    """(lead, others) of Maya Match Transformations: the last picked node is the lead, every node picked before it
    receives (#338). In Object mode the lead is the last picked of the selected objects, however it was picked (click,
    box, lasso, Outliner, select menus); in Pose mode the joint picked last, the rig's active bone. A skeleton lead
    stands for its active bone. The others are the selected objects, a selected skeleton with picked bones standing
    for those bones: a control picked first and a locator picked last moves the control, whether its rig is still in
    Pose mode or the pick left it."""
    from . import pick_order
    active = context.view_layer.objects.active
    if active is not None and active.mode == 'POSE':
        lead = active
    else:
        lead = pick_order.last(context)
    if lead is None:
        return None, []
    pb = lead_bone(lead)
    others = []
    for ob in context.selected_objects:
        if ob is lead:
            if pb is not None:
                others += [b for b in picked_bones(ob) if b != pb]
            continue
        others += picked_bones(ob) or [ob]
    return pb if pb is not None else lead, others


_CHANNELS = {"t": ("tx", "ty", "tz"), "r": ("rx", "ry", "rz"), "s": ("sx", "sy", "sz")}
_RAW = {"t": ("location",), "r": ("rotation_euler", "rotation_quaternion", "rotation_axis_angle"), "s": ("scale",)}


def box_size(node):
    """Size of ``node``'s own bounding box along its local X / Y / Z (object space, before its scale); None for a
    node without geometry (a joint, an empty)."""
    if not isinstance(node, bpy.types.Object) or node.data is None:
        return None
    corners = [Vector(c) for c in node.bound_box]
    size = Vector([max(c[i] for c in corners) - min(c[i] for c in corners) for i in range(3)])
    return size if size.length > 1e-9 else None


def _box_scale(scale, size, lead_size):
    """Match bounding box size: each scale axis grows by the lead's box size over the node's on that axis (an axis
    where either box is flat keeps the scale)."""
    if size is None or lead_size is None:
        return scale
    return Vector([s * (lb / b) if b > 1e-9 and lb > 1e-9 else s for s, b, lb in zip(scale, size, lead_size)])


def match_transform(context, translate=True, rotate=True, scale=True, axes=None, box=False):
    """Maya Match Transformations: the nodes picked before the lead take its translation / rotation / scale.
    ``axes`` (X, Y, Z) keeps only those channels of the matched transforms, like Maya's Match Translation / Rotation /
    Scaling options: a checked Translate / Rotate / Scale channel takes the value the full match gives it, the others
    stay. ``box`` (Match bounding box size) scales each matched scale axis by the lead's bounding box size over the
    node's, so both boxes end up the same size. The transforms not matched keep their channels as they are (under a
    turned, non-uniformly scaled parent a world matrix can't hold them unchanged)."""
    lead, others = match_lead(context)
    if lead is None or not others:
        return 0
    from ..ui import cb_values, channel_box
    lt, lr, ls = _maya_frame(lead).decompose()
    lead_size = box_size(lead) if box and scale else None
    for node in others:
        raw, kept = {}, {}
        for kind, on in (("t", translate), ("r", rotate), ("s", scale)):
            if not on:
                raw.update({prop: tuple(getattr(node, prop)) for prop in _RAW[kind] if hasattr(node, prop)})
            elif axes is not None:
                kept.update({key: channel_box.get_value(node, key)
                             for key, use in zip(_CHANNELS[kind], axes) if not use})
        # the matched channels a constraint drives alone: what they hold now (one kept by ``axes`` is not matched)
        held = {key: channel_box.get_value(node, key) for kind, on in (("t", translate), ("r", rotate), ("s", scale))
                for key in _CHANNELS[kind] if on and key not in kept and cb_values.edited_as_shown(node, key)}
        t, r, s = _maya_frame(node).decompose()
        target_s = ls if scale else s
        if lead_size is not None:
            target_s = _box_scale(target_s, box_size(node), lead_size)
        _set_maya_frame(node, Matrix.LocRotScale(lt if translate else t, lr if rotate else r, target_s))
        for prop, value in raw.items():
            setattr(node, prop, value)
        for key, value in kept.items():
            channel_box.set_value(node, key, value)
        given = {key: channel_box.get_value(node, key) for key in held}
        for key, value in held.items():
            channel_box.set_value(node, key, value)
        # like any value given to a constrained channel; Auto Key keys it by its own look at the changed nodes
        # (auto_key._on_depsgraph)
        for key, value in given.items():
            channel_box.write_channel(node, key, value, given)
        if isinstance(node, bpy.types.PoseBone):
            context.view_layer.update()      # the next bone's frame may hang below this one
    return len(others)


class _ObjOp:
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return context.mode in ('OBJECT', 'EDIT_MESH')


class ALLSET_OT_snap_points(_ObjOp, bpy.types.Operator):
    """Move (and turn) the first selected object so its points land on the last selected
    object's points (Maya Modify > Snap Align Objects > Point to Point / 2 / 3 Points)"""
    bl_idname = "allset.snap_points"
    bl_label = "Snap Points"

    count: IntProperty(name="Points", default=1, min=1, max=3)

    @classmethod
    @i18n.translated
    def description(cls, context, props):
        return {1: "Point to Point: move the object so its point lands on the target point",
                2: "2 Points to 2 Points: move and turn so two points line up",
                3: "3 Points to 3 Points: move and turn so three points line up"}[props.count]

    def execute(self, context):
        n = snap_points(context, self.count)
        if not n:
            self.report({'WARNING'}, "Select points on the object to move, then on the target (last)")
            return {'CANCELLED'}
        return {'FINISHED'}


class ALLSET_OT_align_objects(bpy.types.Operator):
    """Line the selected objects up along world X at the middle of their bounding boxes
    (Maya Modify > Snap Align Objects > Align Objects, default options)"""
    bl_idname = "allset.align_objects"
    bl_label = "Align Objects"
    bl_options = {'REGISTER', 'UNDO'}

    mode: EnumProperty(name="Align Mode", items=(('MIN', "Min", ""), ('MID', "Mid", ""), ('MAX', "Max", "")),
                       default='MID')
    axis_x: BoolProperty(name="World X", default=True)
    axis_y: BoolProperty(name="World Y", default=False)
    axis_z: BoolProperty(name="World Z", default=False)

    @classmethod
    def poll(cls, context):
        return context.mode == 'OBJECT'

    def execute(self, context):
        if not align_objects(context, (self.axis_x, self.axis_y, self.axis_z), self.mode):
            self.report({'WARNING'}, "Select two or more objects")
            return {'CANCELLED'}
        return {'FINISHED'}


class ALLSET_OT_match_transform(bpy.types.Operator):
    """Match the transforms of the selected objects, joints and controls to the last selected one
    (Maya Modify > Match Transformations)"""
    bl_idname = "allset.match_transform"
    bl_label = "Match Transformations"
    bl_options = {'REGISTER', 'UNDO'}

    kind: EnumProperty(items=(('ALL', "All Transforms", ""), ('TRANSLATE', "Translation", ""),
                              ('ROTATE', "Rotation", ""), ('SCALE', "Scaling", "")), default='ALL')
    # Match All Transforms: which transforms (Maya's option window, all on by default)
    translate: BoolProperty(name="Translate", default=True)
    rotate: BoolProperty(name="Rotate", default=True)
    scale: BoolProperty(name="Scale", default=True)
    # Match Translation / Rotation / Scaling: which X / Y / Z channels
    axes: BoolVectorProperty(name="Axes", size=3, default=(True, True, True), subtype='XYZ')
    box: BoolProperty(name="Match bounding box size", default=False,
                      description="Scale so the bounding box gets the size of the last selected object's")

    @classmethod
    def poll(cls, context):
        return context.mode in ('OBJECT', 'POSE')

    def draw(self, context):
        layout = self.layout
        layout.use_property_split = True
        layout.use_property_decorate = False
        if self.kind == 'ALL':
            col = layout.column(heading="Transforms")
            col.prop(self, "translate")
            col.prop(self, "rotate")
            col.prop(self, "scale")
        else:
            layout.row().prop(self, "axes", toggle=True)
        if self.kind in ('ALL', 'SCALE'):
            row = layout.row()
            row.enabled = self.kind == 'SCALE' or self.scale
            row.prop(self, "box")

    def execute(self, context):
        k = self.kind
        if k == 'ALL':
            t, r, s, axes = self.translate, self.rotate, self.scale, None
        else:
            t, r, s, axes = k == 'TRANSLATE', k == 'ROTATE', k == 'SCALE', tuple(self.axes)
        if not (t or r or s) or (axes is not None and not any(axes)):
            return {'CANCELLED'}      # nothing checked: Maya runs nothing
        n = match_transform(context, t, r, s, axes=None if axes == (True, True, True) else axes,
                            box=self.box and s)
        if not n:
            self.report({'WARNING'}, "Select the objects, then the target last")
            return {'CANCELLED'}
        return {'FINISHED'}


# --- Make Live (S13) ------------------------------------------------------------------------------

def make_live(context, ob):
    from . import live
    live.set_objects(context.scene, [ob] if ob else [])


class ALLSET_OT_make_live(bpy.types.Operator):
    """Make the selected surface live: moves snap onto it. With nothing selected the live
    surface is cleared (Maya Modify > Make Live)"""
    bl_idname = "allset.make_live"
    bl_label = "Make Live"
    bl_options = {'REGISTER', 'UNDO'}

    toggle: bpy.props.BoolProperty(default=False, options={'HIDDEN', 'SKIP_SAVE'},
                                   description="Status Line magnet: while something is live, turn Make Live off")

    @classmethod
    def poll(cls, context):
        from . import live
        return context.mode == 'OBJECT' or (context.mode == 'EDIT_MESH' and bool(live.objects(context.scene)))

    def invoke(self, context, event):
        if event.type == 'MIDDLEMOUSE':
            return bpy.ops.allset.live_list('EXEC_DEFAULT', False, action='RECENT')
        return self.execute(context)

    def execute(self, context):
        from . import live
        targets = live.selected(context) if context.mode == 'OBJECT' else []
        if self.toggle and live.objects(context.scene):
            targets = []                # Maya's Status Line magnet turns Make Live off whatever is selected
        try:
            live.set_objects(context.scene, targets)
        except ValueError as ex:
            self.report({'WARNING'}, str(ex))
            return {'CANCELLED'}
        label = live.text(context.scene)
        results.result(self, f"Live surface: {label}" if targets else "No Live Surface")
        from ..ui import view_message
        # Maya's Make Live message (topCenter).
        view_message.show(context, f"{label} is <hl>live</hl>." if targets else "Make Live is <hl>off</hl>.",
                          'TOP_CENTER')
        return {'FINISHED'}


classes = (ALLSET_OT_snap_points, ALLSET_OT_align_objects, ALLSET_OT_match_transform,
           ALLSET_OT_make_live)


def register_props():
    from . import live
    bpy.types.Scene.allset_live = PointerProperty(
        type=bpy.types.Object, name="Live Surface",
        description="First live surface (legacy script compatibility)", update=live.compatibility_changed)
    live.register()


def unregister_props():
    from . import live
    live.unregister()
    del bpy.types.Scene.allset_live


# --- Step Snap (Move/Rotate/Scale tool option) -----------------------------------------------

STEP_FLAGS = {'TRANSLATE': "use_snap_translate", 'ROTATE': "use_snap_rotate", 'RESIZE': "use_snap_scale"}
MAYA_ROTATE_STEP = 0.2617993877991494      # 15 degrees (Rotate tool snapValue)


# Issue #139: Blender's use_snap_translate / rotate / scale ("Affect") switch *all* snapping off for that
# transform, not only the increment. Step Snap Off used to clear use_snap_translate, so Snap to Grid / Points on the
# Status Line looked on but Move never snapped. The kit now keeps its per-tool Step Snap state in a scene ID property
# and leaves a transform's Affect flag on while any other snap mode (grid / curve / point / live) is on.
STEP_PROP = "allset_step_snap"
OTHER_SNAPS = ('GRID', 'VERTEX', 'EDGE', 'FACE', 'FACE_PROJECT', 'FACE_NEAREST', 'VOLUME', 'EDGE_MIDPOINT',
               'EDGE_PERPENDICULAR')


def _record(ts):
    scene = ts.id_data
    return dict(scene.get(STEP_PROP, {})) if scene is not None else {}


def _store(ts, rec):
    if ts.id_data is not None:
        ts.id_data[STEP_PROP] = rec


def own_step_on(ts, kind):
    """The tool ``kind``'s own Step Snap is on (the tool setting, whatever snap key is held)."""
    return (bool(ts.use_snap and 'INCREMENT' in ts.snap_elements and getattr(ts, STEP_FLAGS[kind]))
            and _record(ts).get(kind) != 'OFF')


def stepping(own, j_held, ctrl=False):
    """The one rule for step snapping a Move / Rotate / Scale drag: like Maya, J held flips the tool's own Step Snap
    (off -> on, on -> off); Ctrl inverts the result as in Blender's transforms."""
    return (bool(own) != bool(j_held)) != bool(ctrl)


def step_snap_mode(ts, kind):
    """'OFF' / 'RELATIVE' / 'ABSOLUTE' for the tool ``kind`` (Maya Step Snap) now, with the held snap keys."""
    from . import hold
    held = hold.held_step(ts, kind)
    if held is False or (held is None and not own_step_on(ts, kind)):
        return 'OFF'
    return step_kind(ts, kind)


# the Step Snap mode a tool starts with: like Maya, the Move, Rotate and Scale tools start with snap relative off
# (Absolute)
START_MODE = dict.fromkeys(STEP_FLAGS, 'ABSOLUTE')
# Like Maya, a tool keeps its snap on / off and its snap relative apart: STEP_PROP[kind] is 'OFF' or the mode it was
# turned on in (on), STEP_PROP[RELATIVE_KEY + kind] the tool's snap relative, kept while its Step Snap is off
RELATIVE_KEY = "relative:"


def _put(rec, kind, mode):
    """Store Step Snap ``mode`` ('OFF' / 'RELATIVE' / 'ABSOLUTE') of tool ``kind`` in ``rec``: Off leaves the tool's
    snap relative as it is."""
    rec[kind] = mode
    if mode != 'OFF':
        rec[RELATIVE_KEY + kind] = mode == 'RELATIVE'


def step_kind(ts, kind):
    """'RELATIVE' / 'ABSOLUTE': how the tool ``kind`` steps when it steps, whether its Step Snap is on or off (its
    snap relative, else ``START_MODE``). Like Maya, Relative, then Off, then on again steps relative."""
    if not absolute_offered(ts.id_data, kind):
        return 'RELATIVE'               # Move with another axis than World: like Maya, it has only Relative
    rec = _record(ts)
    relative = rec.get(RELATIVE_KEY + kind)
    if relative is not None:
        return 'RELATIVE' if relative else 'ABSOLUTE'
    own = rec.get(kind)
    if own in ('RELATIVE', 'ABSOLUTE'):         # stored before the snap relative was kept on its own
        return own
    return START_MODE[kind]


def reset_step_snap(ts, kind):
    """Reset Tool: the tool's Step Snap off and its snap relative back to the start (Absolute)."""
    set_step_snap(ts, kind, 'OFF')
    rec = _record(ts)
    rec.pop(RELATIVE_KEY + kind, None)
    _store(ts, rec)


# Issue #153: Maya keeps Relative / Absolute per tool (Move / Rotate /
# Scale tool snapRelative), Blender has one Absolute Grid Snap flag
# for every transform. The kit keeps each tool's mode in STEP_PROP and puts it into Blender's flag when a transform
# of that tool can start: the tool becomes active (tool_keys._watch), an LMB press on the manipulator
# (manip.ALLSET_OT_manip_press), an MMB drag (manip_mmb), and when the user picks the mode of the active tool.
TOOL_KINDS = {"builtin.move": 'TRANSLATE', "builtin.rotate": 'ROTATE', "builtin.scale": 'RESIZE'}


def absolute_offered(scene, kind):
    """Maya offers Move's Absolute step snap only while its axis orientation is World (Move Tool Settings);
    Rotate and Scale always offer it."""
    if kind != 'TRANSLATE' or scene is None:
        return True
    from ..ui import manipulator
    return manipulator.slot_type(scene, kind) == 'GLOBAL'


def follow_move_axis(scene):
    """The Move tool's axis orientation set to another than World (any entry: Tool Settings, the options marking
    menu, the pivot menus): like Maya, the tool's snap relative turns on and stays on when World comes back. True
    when it changed."""
    if scene is None or absolute_offered(scene, 'TRANSLATE'):
        return False
    ts = scene.tool_settings
    rec = _record(ts)
    if rec.get(RELATIVE_KEY + 'TRANSLATE') is True and rec.get('TRANSLATE') != 'ABSOLUTE':
        return False
    rec[RELATIVE_KEY + 'TRANSLATE'] = True
    if rec.get('TRANSLATE') == 'ABSOLUTE':
        rec['TRANSLATE'] = 'RELATIVE'
    _store(ts, rec)
    return True


# scene -> Blender's Absolute Grid Snap flag as the kit last knew it: another value is the user's, set in Blender's
# snapping menu (#792)
_absolute_known = {}


def note_absolute(ts):
    if ts.id_data is not None:
        _absolute_known[ts.id_data.session_uid] = ts.use_snap_grid_absolute


def forget_absolute():
    _absolute_known.clear()


def take_absolute(context):
    """Blender's Absolute Grid Snap switched in its own menu: the active tool's Step Snap mode (every stepping tool's
    without a Move / Rotate / Scale tool). True when a mode changed."""
    scene = context.scene
    if scene is None:
        return False
    ts = scene.tool_settings
    if _absolute_known.get(scene.session_uid) == ts.use_snap_grid_absolute:
        return False
    note_absolute(ts)
    mode = 'ABSOLUTE' if ts.use_snap_grid_absolute else 'RELATIVE'
    rec = _record(ts)
    kind = active_kind(context)
    # the active tool's snap relative (on or off); without one, every tool whose Step Snap is on
    kinds = (kind,) if kind else [k for k in STEP_FLAGS if rec.get(k) in ('RELATIVE', 'ABSOLUTE')]
    if mode == 'ABSOLUTE' and not absolute_offered(scene, 'TRANSLATE'):
        kinds = [k for k in kinds if k != 'TRANSLATE']     # Move stays Relative with another axis than World
        if kind == 'TRANSLATE':
            ts.use_snap_grid_absolute = False
            note_absolute(ts)
    changed = [k for k in kinds if step_kind(ts, k) != mode]
    if not changed:
        return False
    for k in changed:
        rec[RELATIVE_KEY + k] = mode == 'RELATIVE'
        if rec.get(k) in ('RELATIVE', 'ABSOLUTE'):
            rec[k] = mode
    _store(ts, rec)
    return True


def start_rotate_step(ts):
    """Blender's rotation increment still at its own start value: the kit's Rotate tool step (15 degrees) instead."""
    if abs(ts.snap_angle_increment_3d - 0.0872664600610733) < 1e-6:
        ts.snap_angle_increment_3d = MAYA_ROTATE_STEP
        return True
    return False


def apply_tool(ts, kind):
    """Blender's shared Absolute Grid Snap flag = the mode of tool ``kind`` (``step_kind``); the Rotate tool's step
    starts at 15 degrees. True when Blender's flag changed."""
    if kind not in STEP_FLAGS:
        return False
    if kind == 'ROTATE':
        start_rotate_step(ts)
    if kind == 'TRANSLATE':
        follow_move_axis(ts.id_data)
    want = step_kind(ts, kind) == 'ABSOLUTE'
    if ts.use_snap_grid_absolute != want:
        ts.use_snap_grid_absolute = want
        note_absolute(ts)
        return True
    note_absolute(ts)
    return False


def active_kind(context):
    """'TRANSLATE' / 'ROTATE' / 'RESIZE' of the active 3D View tool, else None."""
    workspace = getattr(context, "workspace", None)
    if workspace is None:
        return None
    try:
        tool = workspace.tools.from_space_view3d_mode(context.mode, create=False)
    except (AttributeError, RuntimeError, TypeError):
        return None
    return TOOL_KINDS.get(tool.idname) if tool is not None else None


def apply_active(context):
    kind = active_kind(context)
    return apply_tool(context.scene.tool_settings, kind) if kind and context.scene else False


def other_snaps_on(ts):
    """Any snap mode besides the increment step is on (grid / point / curve / live)."""
    return ts.use_snap and bool(set(ts.snap_elements) & set(OTHER_SNAPS))


def tool_snap_kinds(ts, kind, ctrl=False):
    """The snapping a Move / Rotate / Scale drag (``kind`` 'TRANSLATE' / 'ROTATE' / 'RESIZE') does now, a set of
    "point" / "curve" / "grid" / "step", for every entry that turns snapping on: held X / C / V / J, the Status Line
    snap buttons, the marking menu snap items. Like Maya, grid / curve / point snapping snaps only the Move tool;
    Rotate and Scale take only their own step (held X / C / V leave it as it is, held J flips it: ``stepping``).
    Ctrl inverts the snapping as in Blender's transforms (with snapping off for that transform, Ctrl gives step
    snapping). None when a snap kind or option that only Blender's move has is on."""
    from .manip_move import SNAP_KINDS
    from . import hold
    held = hold.held_step(ts, kind)
    if kind != 'TRANSLATE' and held is not None:
        return {"step"} if held != bool(ctrl) else set()
    if not getattr(ts, STEP_FLAGS[kind]):
        return {"step"} if ctrl else set()
    if bool(ts.use_snap) == bool(ctrl):
        return set()
    elements = set(ts.snap_elements)
    if kind != 'TRANSLATE':
        return {"step"} if 'INCREMENT' in elements else set()
    if not elements <= set(SNAP_KINDS) or ts.use_snap_align_rotation:
        return None
    kinds = {SNAP_KINDS[e] for e in elements}
    if held is False:
        kinds.discard("step")       # the increment is there for Rotate / Scale only
    return kinds


def _affect_kept(ts, kind):
    """A Move's Affect flag stays on while a grid / point / curve / live snap is on (#139); Rotate and Scale don't
    take those snaps, only their own step."""
    return kind == 'TRANSLATE' and other_snaps_on(ts)


def heal_affect(ts):
    """Turn the Move Affect flag back on when a grid / point / curve snap is on: Blender would otherwise ignore it for
    a move (#139). Rotate and Scale keep theirs (it stands for their own Step Snap only)."""
    if not _affect_kept(ts, 'TRANSLATE') or ts.use_snap_translate:
        return 0
    ts.use_snap_translate = True
    return 1


def settle_affect(ts):
    """After the Status Line snap set changed: with a grid / point / curve snap on, the Move Affect flag is on (#139);
    with none left, a tool whose Step Snap the user turned Off gets its Affect flag back off — otherwise it kept
    stepping by another tool's increment while showing Off."""
    if other_snaps_on(ts):
        n = heal_affect(ts)
        # like Maya, the grid / curve / point snap doesn't reach Rotate and Scale: with their Step Snap off their
        # Affect flag is off, so Blender's own rotate / scale (where the kit's drag doesn't run) doesn't snap either
        for kind in ('ROTATE', 'RESIZE'):
            flag = STEP_FLAGS[kind]
            if getattr(ts, flag) and step_snap_mode(ts, kind) == 'OFF':
                setattr(ts, flag, False)
                n += 1
        return n
    n = 0
    for kind, mode in _record(ts).items():
        flag = STEP_FLAGS.get(kind)
        if mode == 'OFF' and flag and getattr(ts, flag):
            setattr(ts, flag, False)
            n += 1
    return n


def toggle_relative(ts, kind):
    """The options marking menu's Relative item (Relative Mode for Move): like Maya, it flips only the tool's snap
    relative, whether its Step Snap is on or off. Move with another axis than World stays Relative. Returns the
    mode the tool steps in now."""
    if kind == 'TRANSLATE':
        follow_move_axis(ts.id_data)
    mode = 'ABSOLUTE' if step_kind(ts, kind) == 'RELATIVE' else 'RELATIVE'
    if mode == 'ABSOLUTE' and not absolute_offered(ts.id_data, kind):
        return 'RELATIVE'
    rec = _record(ts)
    rec[RELATIVE_KEY + kind] = mode == 'RELATIVE'
    if rec.get(kind) in ('RELATIVE', 'ABSOLUTE'):
        rec[kind] = mode
    _store(ts, rec)
    if own_step_on(ts, kind):
        ts.use_snap_grid_absolute = mode == 'ABSOLUTE'
        note_absolute(ts)
    return mode


def set_step_snap(ts, kind, mode):
    if mode == 'TOGGLE_RELATIVE':
        return toggle_relative(ts, kind)
    if kind == 'TRANSLATE':
        follow_move_axis(ts.id_data)
    if mode == 'TOGGLE':
        mode = 'OFF' if step_snap_mode(ts, kind) != 'OFF' else step_kind(ts, kind)
    if mode == 'ABSOLUTE' and not absolute_offered(ts.id_data, kind):
        mode = 'RELATIVE'               # like Maya, Move offers Absolute only with World axes
    rec = _record(ts)
    _put(rec, kind, mode)
    _store(ts, rec)
    if mode == 'OFF':
        # tools whose Step Snap the user turned on (Blender's Affect flags are on by default for all three)
        stepping = [k for k in STEP_FLAGS if k != kind and rec.get(k) in ('RELATIVE', 'ABSOLUTE')
                    and step_snap_mode(ts, k) != 'OFF']
        elements = set(ts.snap_elements) if ts.use_snap else set()
        if not stepping:
            elements.discard('INCREMENT')
        # the Move Affect flag stays on while a grid / point / curve snap is on: it would switch those off too
        setattr(ts, STEP_FLAGS[kind], kind == 'TRANSLATE' and bool(elements - {'INCREMENT'}))
        if elements:
            ts.snap_elements = elements
        else:
            ts.use_snap = False
        return 'OFF'
    # #153: the other tools keep their own Step Snap — one never set stays Off instead of following
    # Blender's shared increment snap (Maya: a tool context's -snap is its own)
    was_snapping = ts.use_snap and 'INCREMENT' in ts.snap_elements
    for other, flag in STEP_FLAGS.items():
        if other == kind or rec.get(other) in ('RELATIVE', 'ABSOLUTE', 'OFF'):
            continue
        if was_snapping and getattr(ts, flag):
            rec[other] = step_kind(ts, other)       # what it showed: keep it
            continue
        rec[other] = 'OFF'
        if not _affect_kept(ts, other):
            setattr(ts, flag, False)
    _store(ts, rec)
    ts.snap_elements = set(ts.snap_elements if ts.use_snap else ()) | {'INCREMENT'}
    ts.use_snap = True
    setattr(ts, STEP_FLAGS[kind], True)
    # this tool's own mode; Blender's shared flag follows it until another tool's transform starts
    ts.use_snap_grid_absolute = mode == 'ABSOLUTE'
    note_absolute(ts)
    if kind == 'ROTATE':
        start_rotate_step(ts)
    return mode


class ALLSET_OT_step_snap(bpy.types.Operator):
    """Maya Step Snap of the Move / Rotate / Scale tool: off, relative to the start, or to
    absolute steps (Discrete Move / Rotate / Snap Scale)"""
    bl_idname = "allset.step_snap"
    bl_label = "Step Snap"
    bl_options = {'REGISTER', 'UNDO'}

    kind: EnumProperty(items=(('TRANSLATE', "Move", ""), ('ROTATE', "Rotate", ""), ('RESIZE', "Scale", "")))
    mode: EnumProperty(items=(('OFF', "Off", ""), ('RELATIVE', "Relative", ""), ('ABSOLUTE', "Absolute", ""),
                              ('TOGGLE', "Toggle", ""), ('TOGGLE_RELATIVE', "Toggle Relative", "")))

    def execute(self, context):
        got = set_step_snap(context.scene.tool_settings, self.kind, self.mode)
        results.result(self, f"Step snap {got.lower()}")
        for area in context.screen.areas if context.screen else ():
            area.tag_redraw()
        return {'FINISHED'}


classes += (ALLSET_OT_step_snap,)


# UV Editor Step Snap (Move / Rotate / Scale UV tool option menus, marking/menus.UV_OPT_*): Blender's UV increment
# snapping, which the UV Editor keeps apart from the 3D View's (use_snap_uv / snap_uv_element); a transform snaps
# only while its Affect flag is on.
def uv_step_snap_on(ts, kind):
    return bool(ts.use_snap_uv and 'INCREMENT' in ts.snap_uv_element and getattr(ts, STEP_FLAGS[kind]))


def set_uv_step_snap(ts, kind, on):
    elements = set(ts.snap_uv_element) if ts.use_snap_uv else set()
    if on:
        ts.snap_uv_element = elements | {'INCREMENT'}
        ts.use_snap_uv = True
        setattr(ts, STEP_FLAGS[kind], True)
        return True
    elements.discard('INCREMENT')
    if elements:
        ts.snap_uv_element = elements
    else:
        ts.use_snap_uv = False
    return False


class ALLSET_OT_uv_step_snap(bpy.types.Operator):
    """Step Snap of the UV Editor's Move / Rotate / Scale tool: move, turn or scale UVs in fixed increments"""
    bl_idname = "allset.uv_step_snap"
    bl_label = "Step Snap"
    bl_options = {'REGISTER', 'UNDO'}

    kind: EnumProperty(items=(('TRANSLATE', "Move", ""), ('ROTATE', "Rotate", ""), ('RESIZE', "Scale", "")))

    def execute(self, context):
        ts = context.scene.tool_settings
        on = set_uv_step_snap(ts, self.kind, not uv_step_snap_on(ts, self.kind))
        results.result(self, f"UV step snap {'on' if on else 'off'}")
        for area in context.screen.areas if context.screen else ():
            area.tag_redraw()
        return {'FINISHED'}


classes += (ALLSET_OT_uv_step_snap,)
