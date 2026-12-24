# SPDX-License-Identifier: GPL-3.0-or-later
"""Maya's Joint Tool (``allset.joint_tool``): clicks / drags in a 3D View place joints (each a child of the last), a
click on a joint's drawn sphere branches from it, Z / Shift+Z undo / redo inside the tool, Enter / Q / W / E / R finish
(orient, radius, optional IK handle). Building blocks other code reuses: ``new_skeleton``, ``add_joint``,
``move_joint``, ``finish``, ``click_point``, ``view_under``, ``joint_sphere_radius``, ``pick_branch_joint``.
"""

import json

import bpy
from bpy.props import BoolProperty, EnumProperty, FloatProperty, StringProperty
from bpy_extras import view3d_utils
from mathutils import Matrix, Vector

from .. import compat, results
from . import click_tool, joint_preview, naming, scene_axes, units
from .joint_common import (SKELETON_BASE, _cb, begin_rest_edit, end_rest_edit, _InEditMode, next_joint_name,
                           stamp_last)
from .joint_frames import RADIUS, maya_frame, orient_new, set_maya_frame


STATUS = "Joint Tool: click to place, drag to position. Click a joint to branch. Enter finishes"


# --- placing joints ---------------------------------------------------------------------------

def click_point(region, rv3d, coord):
    """World point for a click (Maya Joint Tool depth): an orthographic view places on the view plane
    through the origin, a perspective view on the ground (z = 0), else at the origin's depth."""
    origin = Vector((0.0, 0.0, 0.0))
    if rv3d.is_perspective:
        start = view3d_utils.region_2d_to_origin_3d(region, rv3d, coord)
        ray = view3d_utils.region_2d_to_vector_3d(region, rv3d, coord)
        if abs(ray.z) > 1e-6:
            t = -start.z / ray.z
            if t > 0:
                return start + ray * t
    return view3d_utils.region_2d_to_location_3d(region, rv3d, coord, origin)


def new_skeleton(context):
    """``skeleton1``: an armature, selected, active, in edit mode (its origin goes on its first joint, add_joint)."""
    arm = bpy.data.armatures.new(SKELETON_BASE)
    from .joint_display import stamp
    stamp(arm, context.scene)
    ob = bpy.data.objects.new(SKELETON_BASE, arm)
    context.view_layer.active_layer_collection.collection.objects.link(ob)
    naming.apply_maya_name(ob, SKELETON_BASE, rename_data=False)
    arm.name = ob.name
    if context.active_object is not None and context.active_object.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    for other in context.selected_objects:
        other.select_set(False)
    ob.select_set(True)
    context.view_layer.objects.active = ob
    bpy.ops.object.mode_set(mode='EDIT')
    return ob


def edit_skeleton(context, ob):
    """``ob`` in Edit Mode as the active object. A command run while the tool is on (a new mesh, a selection) leaves
    another object active; the tool goes on with its own skeleton."""
    if context.view_layer.objects.active == ob and ob.mode == 'EDIT':
        return
    if context.mode != 'OBJECT' and context.active_object is not None:
        bpy.ops.object.mode_set(mode='OBJECT')
    for other in context.selected_objects:
        other.select_set(False)
    ob.select_set(True)
    context.view_layer.objects.active = ob
    begin_rest_edit(ob)         # its joints keep their Maya rotate order (``finish``)
    bpy.ops.object.mode_set(mode='EDIT')


def add_joint(ob, point, parent_name=None, up=Vector((0.0, 0.0, 1.0)), length=1.0):
    """Add a joint (edit bone) at world ``point`` under ``parent_name``; returns its name (the parent's
    name when the click repeats the parent's position). An end joint parent gets its tail moved here."""
    ebs = ob.data.edit_bones
    if not len(ebs) and ob.matrix_world == Matrix.Identity(4):
        # the first joint of a new skeleton: the skeleton's origin goes on it (Maya: the root joint is the skeleton's
        # transform, so its manipulator and pivot sit there)
        ob.matrix_world = Matrix.Translation(Vector(point))
    p = ob.matrix_world.inverted() @ Vector(point)
    parent = ebs.get(parent_name) if parent_name else None
    if parent is not None and (p - parent.head).length < 1e-6:
        return parent.name
    eb = ebs.new(next_joint_name())
    eb.inherit_scale = 'NONE'      # Maya segmentScaleCompensate on (the default; Blender 4.5)
    stamp_last(eb)                 # Maya child order = creation order
    eb.head = p
    if parent is None:
        eb.tail = p + Vector(up).normalized() * length
        return eb.name
    seg = p - parent.head
    if len(parent.children) == 0:
        parent.tail = p                      # the parent was an end joint: it now reaches this one
    eb.parent = parent
    eb.use_connect = (parent.tail - p).length < 1e-6
    eb.tail = p + seg.normalized() * seg.length * 0.5
    return eb.name


def move_joint(ob, name, point, up=Vector((0.0, 0.0, 1.0)), length=1.0):
    """Move the end joint ``name`` (just placed by ``add_joint``) to world ``point`` with the same rules: the bone
    from its parent follows when connected, its own tail keeps half the parent segment (a root: ``length`` along
    ``up``). A point on the parent joint itself is skipped (no zero-length bone). True when moved."""
    eb = ob.data.edit_bones.get(name)
    if eb is None:
        return False
    p = ob.matrix_world.inverted() @ Vector(point)
    parent = eb.parent
    if parent is None:
        eb.head = p
        eb.tail = p + Vector(up).normalized() * length
        return True
    seg = p - parent.head
    if seg.length < 1e-6:
        return False
    if eb.use_connect:
        parent.tail = p
    eb.head = p
    eb.tail = p + seg * 0.5
    return True


def orient_twins(ob, twins, reflect):
    """Orient the joints Symmetry placed on the other side from their finished originals, like Mirror Joints with
    Behavior. ``twins``: {joint: its opposite}; ``reflect``: the world reflection's diagonal."""
    r = Matrix.Diagonal(reflect)
    refl = ob.matrix_world.inverted().to_3x3() @ r @ ob.matrix_world.to_3x3()
    with _InEditMode(ob) as ebs:
        for name, twin in twins.items():
            src, dst = ebs.get(name), ebs.get(twin)
            if src is None or dst is None:
                continue
            dst.align_roll(refl @ src.z_axis)
            set_maya_frame(ob, dst, (r @ maya_frame(ob, src)) * -1.0)
            if RADIUS in src:
                dst[RADIUS] = src[RADIUS]


def finish(context, ob, names, top=None):
    """Pose mode, new joints rotate XYZ. Maya 2026 selects the top of the branch just made: the
    new chain's root, or ``top`` = the existing joint the chain branched from."""
    if ob.mode != 'POSE':
        bpy.ops.object.mode_set(mode='POSE')
    end_rest_edit(ob)           # the joints there before keep their Maya rotate order
    cb = _cb()
    for pb in ob.pose.bones:
        if pb.name in names:
            pb.rotation_mode = cb.euler_mode(pb, 'XYZ')     # Maya rotate order xyz in the joint's own axes
        cb.set_bone_selected(pb, False)
    head = top or (names[0] if names else None)
    pb = ob.pose.bones.get(head) if head else None
    if pb is not None:
        cb.set_bone_selected(pb, True)
        ob.data.bones.active = pb.bone


def view_under(window, x, y):
    """(area, WINDOW region) of the 3D View under window position x, y (not the Tool Box column or a toolbar)."""
    from ..ui import toolbox
    if window is None or click_tool.over_tools(window, x, y):
        return None
    for area in window.screen.areas:
        if area.type != 'VIEW_3D' or toolbox.is_toolbox(area.spaces.active):
            continue
        for region in area.regions:
            if region.type == 'WINDOW' and region.x <= x < region.x + region.width \
                    and region.y <= y < region.y + region.height:
                return area, region
    return None


# Maya Joint Tool settings the kit honours: Secondary Axis Y with
# Secondary Axis World Orientation + up (Joint Tool default; the scene's +Z here), Create IK handle off. Blender bones point their Y at the
# child (= Maya Primary Axis X); a joint's Maya Y / Z = the bone's Z / X (rig_tools.local_axis).
SECONDARY_AXES = (("X", "X", "Maya X is the primary axis: not allowed"), ("Y", "Y", "The bone's Z axis"),
                  ("Z", "Z", "The bone's X axis"), ("NONE", "None", "Leave the bone roll as placed"))
# Maya world axis (Y-up) -> Blender world vector (Z-up: X -> X, Y -> Z, Z -> -Y)
WORLD_AXES = {"X": Vector((1.0, 0.0, 0.0)), "Y": Vector((0.0, 0.0, 1.0)), "Z": Vector((0.0, -1.0, 0.0))}


# Joint Tool > Symmetry: each joint also gets one on the other side of the plane across this scene axis (through the
# world origin, or through the joint the new ones branch from)
SYMMETRY = (("OFF", "Off", "Place joints on one side only"),
            ("X", "X-Axis", "Also place each joint on the other side, mirrored along the scene's X axis"),
            ("Y", "Y-Axis", "Also place each joint on the other side, mirrored along the scene's Y axis"),
            ("Z", "Z-Axis", "Also place each joint on the other side, mirrored along the scene's Z axis"))
REFLECT = {"X": (-1.0, 1.0, 1.0), "Y": (1.0, -1.0, 1.0), "Z": (1.0, 1.0, -1.0)}


# A Joint Tool click inside a joint's drawn sphere branches from it (Maya 2026: the hit area is the drawn sphere,
# not a fixed radius). Blender draws an octahedral bone's joint as a sphere of radius
# JOINT_SPHERE x the bone length (a connected head: the incoming bone's tail sphere; Blender's bone point shape);
# the floor is Maya's click box (select_priority.RADIUS_PX), also the whole hit area of Stick bones.
JOINT_SPHERE = 0.05
BRANCH_MIN_PX = 5.0


def joint_sphere_radius(arm, bone):
    """World radius of the sphere Blender draws at ``bone``'s head (0 when it draws none: Stick / B-Bone / ...)."""
    scale = max(arm.matrix_world.to_scale())
    maya = bone.get(RADIUS)
    if maya is not None:     # the Maya joint radius (Joint Tool variable bone size) is the click sphere
        # x Display > Animation > Joint Size (Maya jointDisplayScale); the armature's own scale leaves it alone
        from .joint_display import radius_factor
        return float(maya) * radius_factor(arm, bpy.context.scene)
    if arm.data.display_type != 'OCTAHEDRAL':
        return 0.0
    src = bone.parent if bone.parent is not None and bone.use_connect else bone
    return JOINT_SPHERE * src.length * scale


def pick_branch_joint(region, rv3d, armatures, coord, floor):
    """(armature, bone name) whose head sphere holds ``coord`` (screen px), nearest first; None. A joint that is not
    drawn is not picked: its own Visibility off, its bone collections hidden, or hidden by a joint above it whose
    Visibility is off or by a display layer (``ui/layer_joints.hidden``), like Maya."""
    from bpy_extras import view3d_utils
    from ..ui import layer_joints
    right = rv3d.view_rotation @ Vector((1.0, 0.0, 0.0))
    best, best_d = None, None
    for arm in armatures:
        for bone in arm.data.bones:
            if compat.data_bone_hidden(arm, bone) or (
                    bone.collections and not any(c.is_visible_effectively for c in bone.collections)) or (
                    layer_joints.hidden(arm, bone.name)):
                continue
            head = arm.matrix_world @ bone.head_local
            p = view3d_utils.location_3d_to_region_2d(region, rv3d, head)
            if p is None:
                continue
            r = joint_sphere_radius(arm, bone)
            edge = view3d_utils.location_3d_to_region_2d(region, rv3d, head + right * r) if r > 0 else None
            radius = max(floor, (edge - p).length if edge is not None else 0.0)
            d = (Vector(coord) - p).length
            if d <= radius and (best_d is None or d < best_d):
                best, best_d = (arm, bone.name), d
    return best


class ALLSET_OT_joint_tool(bpy.types.Operator):
    """Maya Joint Tool: click in a view to place joints (each one a child of the last), Enter to finish"""
    bl_idname = "allset.joint_tool"
    bl_label = "Joint Tool"
    bl_options = {'UNDO'}

    symmetry: EnumProperty(name="Symmetry", items=SYMMETRY, default="OFF")
    secondary_axis: EnumProperty(name="Secondary Axis", items=SECONDARY_AXES, default="Y")
    secondary_world: EnumProperty(name="Secondary Axis World Orientation",
                                  items=[(a, a, f"The scene's {a} axis") for a in ("X", "Y", "Z")], default="Z")
    secondary_sign: EnumProperty(name="Sign", items=(("+", "+", ""), ("-", "-", "")), default="+")
    # Maya 2025+ Joint Tool default: auto orient secondary on; Orient Joint to World =
    # no orientation
    auto_secondary: BoolProperty(name="Auto orient secondary axis", default=True)
    orient_world: BoolProperty(name="Orient Joint to World", default=False)
    create_ik: BoolProperty(name="Create IK handle", default=False)
    ik_solver: EnumProperty(name="Current solver",
                            items=(("RP", "Rotate-Plane Solver", ""), ("SC", "Single-Chain Solver", "")), default="RP")
    ik_solver_enable: BoolProperty(name="Solver enable", default=True)
    ik_weight: FloatProperty(name="Weight", default=1.0, min=0.01, max=1.0)
    points: StringProperty(options={'SKIP_SAVE', 'HIDDEN'},
                           description="JSON list of world points: place these joints without clicks (scripts)")

    def execute(self, context):
        """Without clicks: a new skeleton with a joint at each of ``points``."""
        try:
            pts = [Vector(p) for p in json.loads(self.points)] if self.points else []
        except (ValueError, TypeError):
            pts = []
        if not pts:
            self.report({'WARNING'}, "Joint Tool: click in a view to place joints")
            return {'CANCELLED'}
        self._reset()
        self._ob = new_skeleton(context)
        for p in pts:
            self._add_pair(context, p, Vector((0.0, 0.0, 1.0)), False)
        return self._finish(context)

    def _reset(self):
        """Nothing placed yet (also after the skeleton went away behind the tool)."""
        self._names, self._ob, self._parent, self._top = [], None, None, None
        self._placed, self._redo = [], []   # joints placed by this tool run, newest last / undone ones
        self._drag = None          # (joint name, area pointer, region pointer) while the button is held
        self._twins = {}           # Symmetry: {joint: the one on the other side}
        self._center = Vector((0.0, 0.0, 0.0))     # a point of the mirror plane

    def _opposite(self, v, center=None):
        """World point ``v`` (a direction with ``center`` zero) on the other side of the Symmetry plane."""
        c = self._center if center is None else center
        return c + Matrix.Diagonal(REFLECT[self.symmetry]) @ (Vector(v) - c)

    def _add_pair(self, context, point, up, created):
        """The next joint at world ``point`` and, with Symmetry, the one on the other side; returns the joint's name
        (None when the point repeats the current joint)."""
        ob, parent = self._ob, self._parent
        ebs = ob.data.edit_bones
        unit = units.maya_unit(context.scene)

        def end_tail(name):
            eb = ebs.get(name) if name else None
            return eb.tail.copy() if eb is not None and len(eb.children) == 0 else None

        tail = end_tail(parent)
        name = add_joint(ob, point, parent, up=up, length=unit)
        if name == parent:
            return None
        twin = twin_parent = twin_tail = None
        # a new skeleton starts a second root, a branch starts both sides under the joint it branches from
        if self.symmetry != 'OFF' and (parent is None or parent == self._top or parent in self._twins):
            twin_parent = self._twins.get(parent, parent)
            twin_tail = end_tail(twin_parent) if twin_parent != parent else None
            twin = add_joint(ob, self._opposite(point), twin_parent, up=self._opposite(up, Vector()), length=unit)
            if twin_parent == parent:
                ebs[twin].use_connect = False      # only one of the two can move their parent's tail
            self._twins[name] = twin
        self._names.append(name)
        self._placed.append((name, parent, tail, Vector(point), Vector(up), created, twin, twin_parent, twin_tail))
        self._parent = name
        return name

    def invoke(self, context, event):
        if context.window is None:
            return {'CANCELLED'}
        # Maya never branches from a joint selected before the tool starts (joint1 selected, two
        # clicks -> an unparented chain); clicking an existing joint with the tool does
        # (``_branch_from``).
        self._reset()
        self._swallow = False
        self._cursor = False
        context.workspace.status_text_set(STATUS)
        from .. import command_line
        command_line.MODAL_HELP[self.bl_idname] = STATUS
        joint_preview.start()
        self._hover(context, event)
        context.window_manager.modal_handler_add(self)
        return {'RUNNING_MODAL'}

    def _end(self, context):
        context.workspace.status_text_set(None)
        joint_preview.stop()
        self._set_cursor(context, False)
        joint_preview.redraw(context.window)

    def _set_cursor(self, context, on):
        """Crosshair while the pointer is over a 3D View (where a click places a joint)."""
        if on == self._cursor or context.window is None:
            return
        if on:
            context.window.cursor_modal_set('CROSSHAIR')
        else:
            context.window.cursor_modal_restore()
        self._cursor = on

    def _sync_preview(self):
        st = joint_preview.STATE
        try:
            st["ob"] = self._ob.name if self._ob is not None else None
        except ReferenceError:
            st["ob"] = None
        st["names"] = self._names + list(self._twins.values())
        st["top"] = self._top
        st["current"] = self._parent

    def _hover(self, context, event):
        """Preview state for the pointer: where a click would place the next joint, or the joint it would branch
        from."""
        st = joint_preview.STATE
        st["dragging"] = self._drag is not None
        hit = view_under(context.window, event.mouse_x, event.mouse_y) if context.window is not None else None
        self._set_cursor(context, hit is not None)
        if hit is None:
            st.update(region=0, point=None, branch=None)
        else:
            _area, region = hit
            coord = (event.mouse_x - region.x, event.mouse_y - region.y)
            branch = None
            if self._ob is None:
                arms = [o for o in context.view_layer.objects if o is not None and o.type == 'ARMATURE' and o.visible_get()]
                scale = context.preferences.system.ui_scale or 1.0
                if arms:
                    found = pick_branch_joint(region, region.data, arms, coord, BRANCH_MIN_PX * scale)
                    branch = (found[0].name, found[1]) if found else None
            point = click_point(region, region.data, coord)
            st.update(region=region.as_pointer(), point=tuple(point), branch=branch)
        self._sync_preview()
        joint_preview.redraw(context.window)

    def _drag_to(self, context, event):
        """Move the joint placed by the press with the pointer (Maya: the joint follows until release)."""
        from .. import live_refs
        name, area_ptr, region_ptr = self._drag
        area = live_refs.area(area_ptr, context.window)
        region = live_refs.region(area, region_ptr)
        if region is None or self._ob is None:
            return
        rv3d = region.data
        coord = (event.mouse_x - region.x, event.mouse_y - region.y)
        point = click_point(region, rv3d, coord)
        up = rv3d.view_rotation @ Vector((0.0, 1.0, 0.0))
        unit = units.maya_unit(context.scene)
        if move_joint(self._ob, name, point, up=up, length=unit) and name in self._twins:
            move_joint(self._ob, self._twins[name], self._opposite(point), up=self._opposite(up, Vector()), length=unit)
        joint_preview.redraw(context.window)

    def _place(self, context, event):
        hit = view_under(context.window, event.mouse_x, event.mouse_y)
        if hit is None:
            return False
        area, region = hit
        rv3d = region.data
        coord = (event.mouse_x - region.x, event.mouse_y - region.y)
        self._drag = None
        if self._ob is None and self._branch_from(context, area, region, coord):
            return True
        point = click_point(region, rv3d, coord)
        up = rv3d.view_rotation @ Vector((0.0, 1.0, 0.0))
        self._redo.clear()
        name = self._add_at(context, area, region, point, up)
        if name is not None:
            self._drag = (name, area.as_pointer(), region.as_pointer())
        return True

    def _add_at(self, context, area, region, point, up):
        """Place the next joint at world ``point``; returns its name (None when the click repeats the current
        joint). Each placed joint is remembered so undo inside the tool can take it back."""
        created = self._ob is None
        if created:
            with context.temp_override(window=context.window, area=area, region=region):
                self._ob = new_skeleton(context)
        with context.temp_override(window=context.window, area=area, region=region):
            edit_skeleton(context, self._ob)
        name = self._add_pair(context, point, up, created)
        area.tag_redraw()
        return name

    def _undo_joint(self, context):
        """Undo inside the tool (like Maya): take back the last joint this run placed; the skeleton goes when its
        first joint does. The tool keeps running."""
        if not self._placed or self._ob is None:
            return
        name, parent, tail, point, up, created, twin, twin_parent, twin_tail = self._placed.pop()
        self._drag = None
        hit = self._any_view(context)
        override = dict(window=context.window, area=hit[0], region=hit[1]) if hit else dict(window=context.window)
        ob = self._ob
        with context.temp_override(**override):
            edit_skeleton(context, ob)
            ebs = ob.data.edit_bones
            for nm in (twin, name):
                eb = ebs.get(nm) if nm else None
                if eb is not None:
                    ebs.remove(eb)
            for nm, old in ((parent, tail), (twin_parent, twin_tail)):
                pe = ebs.get(nm) if nm else None
                if pe is not None and old is not None:
                    pe.tail = old
            self._twins.pop(name, None)
            if name in self._names:
                self._names.remove(name)
            self._parent = parent
            self._redo.append((point, up))
            if created:
                bpy.ops.object.mode_set(mode='OBJECT')
                arm = ob.data
                bpy.data.objects.remove(ob)
                if arm.users == 0:
                    bpy.data.armatures.remove(arm)
                self._ob, self._parent, self._names, self._placed, self._twins = None, None, [], [], {}
        if hit:
            hit[0].tag_redraw()

    def _redo_joint(self, context):
        """Redo inside the tool: place the joint the last undo took back."""
        if not self._redo:
            return
        point, up = self._redo.pop()
        hit = self._any_view(context)
        if hit is not None:
            self._add_at(context, hit[0], hit[1], point, up)

    def _check_alive(self):
        """The skeleton or its joints can be removed behind the tool (Edit > Undo, a script): forget what is
        gone instead of touching removed data."""
        if self._ob is None:
            return
        try:
            if not self._ob.visible_get():          # deleted or hidden
                raise ReferenceError
            ebs = self._ob.data.edit_bones if self._ob.mode == 'EDIT' else None
        except ReferenceError:
            self._reset()
            return
        if ebs is None:
            return
        self._names = [n for n in self._names if n in ebs]
        self._placed = [e for e in self._placed if e[0] in ebs]
        self._twins = {n: t for n, t in self._twins.items() if n in ebs and t in ebs}
        if self._parent is not None and self._parent not in ebs:
            self._parent = self._names[-1] if self._names else self._top
        if self._drag is not None and self._drag[0] not in ebs:
            self._drag = None

    def _branch_from(self, context, area, region, coord):
        """The first click on an existing joint: the new joints go under it (Maya Joint Tool). True when hit."""
        arms = [o for o in context.view_layer.objects if o is not None and o.type == 'ARMATURE' and o.visible_get()]
        scale = context.preferences.system.ui_scale or 1.0
        hit = pick_branch_joint(region, region.data, arms, coord, BRANCH_MIN_PX * scale) if arms else None
        if hit is None:
            return False
        arm, name = hit
        with context.temp_override(window=context.window, area=area, region=region):
            edit_skeleton(context, arm)
        self._ob, self._parent, self._top = arm, name, name
        self._center = arm.matrix_world @ arm.data.edit_bones[name].head
        area.tag_redraw()
        return True

    def modal(self, context, event):
        self._check_alive()
        if event.value == 'PRESS' and event.type in {'Z', 'Y'} and not (event.alt or event.oskey):
            plain = not (event.ctrl or event.shift)
            if (event.type == 'Z' and (plain or (event.ctrl and not event.shift))):
                self._undo_joint(context)
                self._hover(context, event)
                return {'RUNNING_MODAL'}
            if (event.type == 'Z' and event.shift) or (event.type == 'Y' and event.ctrl and not event.shift):
                self._redo_joint(context)
                self._hover(context, event)
                return {'RUNNING_MODAL'}
        # Maya 2026 ends the tool on Enter / Q / W / E / R with the branch top selected; Enter and Q leave the Select
        # Tool, W / E / R their tool.
        enter = event.type in {'RET', 'NUMPAD_ENTER'} and event.value == 'PRESS'
        if enter or (event.type in {'Q', 'W', 'E', 'R'} and event.value == 'PRESS'
                     and not (event.alt or event.ctrl or event.shift or event.oskey)):
            result = self._done(context)
            tool = {'Q': 'builtin.select_box', 'W': 'builtin.move',
                    'E': 'builtin.rotate', 'R': 'builtin.scale'}.get(event.type, 'builtin.select_box')
            hit = view_under(context.window, event.mouse_x, event.mouse_y) or self._any_view(context)
            if hit is not None and 'FINISHED' in result:
                with context.temp_override(window=context.window, area=hit[0], region=hit[1]):
                    bpy.ops.wm.tool_set_by_id(name=tool)
                # this command picked the Pose-mode tool itself; the one-tool carry must not
                # replace it with the placing mode's Select tool on the first Pose visit
                from . import tool_keys
                tool_keys._seen[context.mode] = tool
                tool_keys._mode[0] = context.mode
            return result
        if click_tool.pressed_tools(context, event):    # the Tool Box button does its own job on the finished chain
            result = self._done(context)
            # the new mode takes over the old tool now: later it would replace the one the button picks
            from . import tool_keys
            tool_keys._carry()
            return result | {'PASS_THROUGH'}
        if event.type == 'ESC' and event.value == 'PRESS':
            if not self._names:
                self._end(context)
                return {'CANCELLED'}
            return self._done(context)
        if event.type in {'MOUSEMOVE', 'INBETWEEN_MOUSEMOVE'}:
            if self._drag is not None:
                self._drag_to(context, event)
                return {'RUNNING_MODAL'}
            self._hover(context, event)
            return {'PASS_THROUGH'}
        if event.type == 'LEFTMOUSE':
            if event.value == 'PRESS' and not (event.alt or event.ctrl or event.shift or event.oskey):
                if self._place(context, event):
                    self._swallow = True
                    self._hover(context, event)
                    return {'RUNNING_MODAL'}
            elif event.value == 'RELEASE' and self._swallow:
                self._swallow = False
                if self._drag is not None:
                    self._drag_to(context, event)
                    self._drag = None
                self._hover(context, event)
                return {'RUNNING_MODAL'}
        return {'PASS_THROUGH'}

    @staticmethod
    def _any_view(context):
        from ..ui import toolbox
        if context.window is None:          # no window (background, #158)
            return None
        return next(((a, r) for a in context.window.screen.areas
                     if a.type == 'VIEW_3D' and not toolbox.is_toolbox(a.spaces.active)
                     for r in a.regions if r.type == 'WINDOW'), None)

    def _done(self, context):
        self._end(context)
        if self._ob is None or not self._names:
            return {'CANCELLED'}
        hit = self._any_view(context)
        override = dict(window=context.window, area=hit[0], region=hit[1]) if hit else dict(window=context.window)
        with context.temp_override(**override):
            edit_skeleton(context, self._ob)
            return self._finish(context)

    def _finish(self, context):
        ob, names = self._ob, self._names
        try:
            world, sign = scene_axes.signed_to_yup(self.secondary_world, self.secondary_sign)
            orient_new(ob, names, self.secondary_axis, world, sign, self.auto_secondary, self.orient_world)
        except RuntimeError as ex:
            self.report({'WARNING'}, str(ex))
        if self._twins:
            orient_twins(ob, self._twins, REFLECT[self.symmetry])
        finish(context, ob, names + list(self._twins.values()), self._top or names[0])
        msg = f"Created {len(names) + len(self._twins)} joint(s) in {ob.name}"
        if self.create_ik and len(names) >= 2:
            from .skin import create_ik
            handle = create_ik(context, ob, (names[0], 'HEAD'), (names[-1], 'HEAD'), self.ik_solver,
                               self.ik_solver_enable, self.ik_weight)
            if handle is not None:
                msg += f" and {handle.name}"
        results.result(self, msg)
        return {'FINISHED'}
