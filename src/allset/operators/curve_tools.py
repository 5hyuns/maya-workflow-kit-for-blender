# SPDX-License-Identifier: GPL-3.0-or-later
"""Maya Curves / Surfaces commands Blender can build.

Results in Maya (defaults of the commands):
- Planar on a closed planar curve -> ``planarTrimmedSurface1``; here a copy of the curve filled in 2D (Blender fills
  closed 2D curves), placed in the curve's own plane; a curve that is not planar is left out, like Maya.
- Loft / Extrude: real NURBS surfaces (operators/surfaces_maya.py).
- Bevel Plus on a closed curve -> ``bevelPolygon1`` (a **mesh**, the curve kept): width 0.1, depth 0.1, extrude
  depth 0.25 in Maya units.
- Offset Curve -> ``offsetNurbsCurve1`` (distance 1), Sweep Mesh -> ``sweep1`` (an 8-sided tube mesh with a live
  ``sweepMeshCreator1``, operators/sweep_mesh.py): see the constants below.
- Pencil Curve Tool / Add Points Tool: Blender's curve Draw tool on a new curve / extruding the curve's end
  points (curve edit mode).

- Reverse Direction / Open/Close: the picked curves in curve edit mode, every selected curve whole in object mode;
  the menu items and the option window run the same functions.

The curves come in the order they were picked, the lead last (modify_maya.selection_order).
"""

import bpy
from mathutils import Matrix, Vector

from .. import undo_steps
from . import naming, units

# Maya Bevel Plus defaults (bevelPlus node): bevel width / depth 0.1, extrude depth 0.25.
BEVEL_WIDTH, BEVEL_DEPTH, EXTRUDE_DEPTH = 0.1, 0.1, 0.25
# Planar: how far (Maya units) a control point may sit off the curve's plane (Maya's planarTrimSurface tolerance)
PLANAR_TOLERANCE = 0.01


def _curves(context):
    """The selected curve objects in pick order, the lead last."""
    from .modify_maya import selection_order
    return [ob for ob in selection_order(context) if ob.type == 'CURVE']


def _link_new(context, ob, base, select=True):
    context.collection.objects.link(ob)
    naming.apply_maya_name(ob, base)
    if select:
        for o in context.selected_objects:
            o.select_set(False)
        ob.select_set(True)
        context.view_layer.objects.active = ob
    return ob


def _closed(curve):
    return any(sp.use_cyclic_u for sp in curve.splines)


def _object_mode(context):
    if context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')


# --- Planar -------------------------------------------------------------------------------------

def _control_points(data):
    """Local positions of every control point (Bezier anchors and handles, NURBS / poly CVs)."""
    out = []
    for sp in data.splines:
        if sp.type == 'BEZIER':
            for p in sp.bezier_points:
                out += [Vector(p.co), Vector(p.handle_left), Vector(p.handle_right)]
        else:
            out += [Vector(p.co[:3]) for p in sp.points]
    return out


def plane_frame(data, tolerance):
    """The frame (curve-local Matrix) whose XY plane holds every control point of ``data``, or None when they do
    not lie in one plane (Maya's Planar takes only planar curves). The identity when they lie in the local XY
    plane already."""
    pts = _control_points(data)
    if not pts:
        return None
    if all(abs(p.z) <= tolerance for p in pts):
        return Matrix.Identity(4)
    c = sum(pts, Vector()) / len(pts)
    n = Vector()
    for a, b in zip(pts, pts[1:] + pts[:1]):           # Newell's normal of the control polygon
        n += Vector(((a.y - b.y) * (a.z + b.z), (a.z - b.z) * (a.x + b.x), (a.x - b.x) * (a.y + b.y)))
    if n.length < 1e-12:                                  # a straight polygon: the widest pair of directions
        d = [p - c for p in pts]
        n = max((x.cross(y) for x in d for y in d), key=lambda v: v.length)
        if n.length < 1e-12:
            return None
    n.normalize()
    if any(abs((p - c).dot(n)) > tolerance for p in pts):
        return None
    x = Vector((1.0, 0.0, 0.0)) - n * n.x
    if x.length < 1e-6:
        x = Vector((0.0, 1.0, 0.0)) - n * n.y
    x.normalize()
    y = n.cross(x)
    m = Matrix((x, y, n)).transposed().to_4x4()
    m.translation = c
    return m


def to_frame(data, frame):
    """Move the control points of ``data`` into ``frame``'s local space."""
    inv = frame.inverted()
    for sp in data.splines:
        if sp.type == 'BEZIER':
            for p in sp.bezier_points:
                p.co, p.handle_left, p.handle_right = inv @ p.co, inv @ p.handle_left, inv @ p.handle_right
        else:
            for p in sp.points:
                p.co = (*(inv @ Vector(p.co[:3])), p.co[3])


def planar(context, ob, frame=None):
    """Maya Planar: a filled copy of a closed planar curve, in the curve's own plane (a curve off its local XY
    plane is filled in its plane, not flattened)."""
    if frame is None:
        frame = plane_frame(ob.data, PLANAR_TOLERANCE * units.maya_unit())
    data = ob.data.copy()
    if frame != Matrix.Identity(4):
        to_frame(data, frame)
    data.dimensions = '2D'
    data.fill_mode = 'BOTH'
    data.extrude = data.bevel_depth = 0.0
    data.bevel_mode = 'ROUND'
    data.bevel_object = None
    new = bpy.data.objects.new("planarTrimmedSurface", data)
    new.matrix_world = ob.matrix_world @ frame
    from . import surfaces_maya
    return surfaces_maya.record_planar(_link_new(context, new, "planarTrimmedSurface", select=False), ob, frame)


class ALLSET_OT_surface_planar(bpy.types.Operator):
    """Fill the selected closed curves with a flat surface (Maya Surfaces > Planar)"""
    bl_idname = "allset.surface_planar"
    bl_label = "Planar"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        _object_mode(context)
        tol = PLANAR_TOLERANCE * units.maya_unit()
        picks = [(ob, plane_frame(ob.data, tol)) for ob in _curves(context) if _closed(ob.data)]
        picks = [(ob, f) for ob, f in picks if f is not None]
        if not picks:
            self.report({'WARNING'}, "No valid items selected.  Select planar curves.")   # Maya's message
            return {'CANCELLED'}
        made = [planar(context, ob, f) for ob, f in picks]
        _select(context, made)
        return {'FINISHED'}


def _select(context, obs):
    for o in context.selected_objects:
        o.select_set(False)
    for o in obs:
        o.select_set(True)
    context.view_layer.objects.active = obs[-1]


# --- Loft ---------------------------------------------------------------------------------------

def _has_surface(data):
    """The curve is drawn as a surface (a tube or band by Bevel or Extrude, a filled closed 2D curve), not as a line."""
    if data.extrude or data.bevel_depth or (data.bevel_mode == 'OBJECT' and data.bevel_object):
        return True
    return data.dimensions == '2D' and data.fill_mode != 'NONE' and all(sp.use_cyclic_u for sp in data.splines)


def _line_copy(context, ob):
    """A copy of the curve object ``ob`` drawn as its line only, without Bevel, Extrude and fill (the caller removes
    it)."""
    data = ob.data.copy()
    data.animation_data_clear()           # a keyed or driven Bevel / Extrude would come back
    data.extrude = data.bevel_depth = 0.0
    data.bevel_mode = 'ROUND'
    data.bevel_object = None
    if data.dimensions == '2D':
        data.fill_mode = 'NONE'
    tmp = ob.copy()
    tmp.data = data
    context.scene.collection.objects.link(tmp)
    context.view_layer.update()
    return tmp


def curve_points(context, ob):
    """World-space points along the first spline of a curve object, and whether it is closed (of a curve with
    Bevel, Extrude or a fill: along the curve itself, not its surface)."""
    line = _line_copy(context, ob) if _has_surface(ob.data) else None
    try:
        return _drawn_points(context, line or ob, ob.matrix_world)
    finally:
        if line is not None:
            data = line.data
            bpy.data.objects.remove(line)
            bpy.data.curves.remove(data)


def _drawn_points(context, ob, matrix):
    ev = ob.evaluated_get(context.evaluated_depsgraph_get())
    me = ev.to_mesh()
    try:
        cos = [matrix @ v.co for v in me.vertices]
        adj = {i: [] for i in range(len(cos))}
        for e in me.edges:
            a, b = e.vertices
            adj[a].append(b)
            adj[b].append(a)
    finally:
        ev.to_mesh_clear()
    if not cos:
        return [], False
    start = next((i for i, n in adj.items() if len(n) == 1), 0)
    path, prev, cur, seen = [start], None, start, set()
    while True:
        nxt = next((n for n in adj[cur] if n != prev and n not in path[-2:]), None)
        if nxt is None or nxt == start or (cur, nxt) in seen:     # seen: going round without meeting the start
            break
        seen.add((cur, nxt))
        path.append(nxt)
        prev, cur = cur, nxt
    closed = len(adj[start]) == 2 and start in adj[path[-1]]
    return [cos[i] for i in path], closed


def resample(points, count, closed):
    """``count`` points spread evenly by arc length along a polyline."""
    pts = list(points) + ([points[0]] if closed else [])
    seg = [(pts[i + 1] - pts[i]).length for i in range(len(pts) - 1)]
    total = sum(seg) or 1.0
    steps = count if closed else count - 1
    out, i, acc = [], 0, 0.0
    for k in range(count):
        d = total * k / max(steps, 1)
        while i < len(seg) - 1 and acc + seg[i] < d:
            acc += seg[i]
            i += 1
        t = 0.0 if seg[i] == 0 else min(1.0, max(0.0, (d - acc) / seg[i]))
        out.append(pts[i].lerp(pts[i + 1], t))
    return out


# Loft / Extrude moved to operators/surfaces_maya.py (real NURBS surfaces).


# --- Bevel Plus ---------------------------------------------------------------------------------

def bevel_plus(context, ob):
    """A mesh like Maya's bevelPolygon1: the closed curve filled, extruded and bevelled front and back."""
    k = units.maya_unit(context.scene)
    data = ob.data.copy()
    data.dimensions = '2D'
    data.fill_mode = 'BOTH'
    data.extrude = EXTRUDE_DEPTH * k / 2          # Blender extrudes both ways
    data.bevel_mode = 'ROUND'
    data.bevel_object = None
    data.bevel_depth = BEVEL_DEPTH * k
    data.bevel_resolution = 0                     # straight bevel
    data.offset = -BEVEL_WIDTH * k                # Maya bevels inside the curve
    tmp = bpy.data.objects.new("bevelPlusTmp", data)
    context.collection.objects.link(tmp)
    try:
        context.view_layer.update()
        me = bpy.data.meshes.new_from_object(tmp.evaluated_get(context.evaluated_depsgraph_get()))
    finally:
        bpy.data.objects.remove(tmp)
        bpy.data.curves.remove(data)
    new = bpy.data.objects.new("bevelPolygon", me)
    new.matrix_world = ob.matrix_world
    _link_new(context, new, "bevelPolygon", select=False)
    me.materials.clear()
    return new


class ALLSET_OT_bevel_plus(bpy.types.Operator):
    """Make a bevelled solid from the selected closed curves, the curves kept (Maya Surfaces > Bevel Plus)"""
    bl_idname = "allset.bevel_plus"
    bl_label = "Bevel Plus"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        _object_mode(context)
        obs = [ob for ob in _curves(context) if _closed(ob.data)]
        if not obs:
            self.report({'WARNING'}, "Select closed curves.")
            return {'CANCELLED'}
        _select(context, [bevel_plus(context, ob) for ob in obs])
        return {'FINISHED'}


# --- Offset Curve -------------------------------------------------------------------------------
# Maya offsetCurve: distance 1, in the plane of the curve normal, towards normal x tangent (a line along
# +X with normal +Y moves to -Z; a radius-2 circle came out radius 1); result offsetNurbsCurve1, curve kept.
OFFSET_DISTANCE = 1.0
OFFSET_MIN_POINTS = 32


def offset_curve(context, ob, distance):
    from mathutils import Vector
    pts, closed = curve_points(context, ob)
    if len(pts) < 2:
        return None
    pts = resample(pts, max(OFFSET_MIN_POINTS, len(pts)), closed)
    normal = (ob.matrix_world.to_3x3() @ Vector((0.0, 0.0, 1.0))).normalized()
    out = []
    n = len(pts)
    for i, p in enumerate(pts):
        a = pts[(i - 1) % n] if closed or i > 0 else p
        b = pts[(i + 1) % n] if closed or i < n - 1 else p
        t = (b - a).normalized()
        out.append(p + normal.cross(t).normalized() * distance)
    data = bpy.data.curves.new("offsetNurbsCurveShape", 'CURVE')
    data.dimensions = '3D'
    sp = data.splines.new('POLY')
    sp.points.add(len(out) - 1)
    for p, q in zip(sp.points, out):
        p.co = (q.x, q.y, q.z, 1.0)
    sp.use_cyclic_u = closed
    return _link_new(context, bpy.data.objects.new("offsetNurbsCurve", data), "offsetNurbsCurve", select=False)


class ALLSET_OT_offset_curve(bpy.types.Operator):
    """Make a copy of the selected curves moved sideways in their plane (Maya Curves > Offset > Offset Curve)"""
    bl_idname = "allset.offset_curve"
    bl_label = "Offset Curve"
    bl_options = {'REGISTER', 'UNDO'}

    distance: bpy.props.FloatProperty(name="Offset Distance", default=OFFSET_DISTANCE,
                                      description="Maya units (offsetCurve distance)")

    def execute(self, context):
        _object_mode(context)
        k = units.maya_unit(context.scene)
        made = [o for o in (offset_curve(context, ob, self.distance * k) for ob in _curves(context)) if o]
        if not made:
            self.report({'WARNING'}, "Select curves to offset.")
            return {'CANCELLED'}
        _select(context, made)
        return {'FINISHED'}


# --- Sweep Mesh ---------------------------------------------------------------------------------
# Sweep Mesh: a mesh sweep1 / sweepShape1 around the curve with a live sweepMeshCreator1 node (by default an
# 8-sided profile of radius 1, 6 rings on a one-span curve); the curve is kept (operators/sweep_mesh.py).
SWEEP_RADIUS, SWEEP_SIDES = 1.0, 8


def sweep_mesh(context, ob):
    from . import sweep_mesh as sweep
    return sweep.create(context, ob)


class ALLSET_OT_sweep_mesh(bpy.types.Operator):
    """Make a tube mesh along the selected curves; its profile, size and steps stay editable and it follows the
    curves (Maya Create > Sweep Mesh)"""
    bl_idname = "allset.sweep_mesh"
    bl_label = "Sweep Mesh"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        _object_mode(context)
        obs = _curves(context)
        if not obs:
            self.report({'WARNING'}, "Select curves to sweep.")
            return {'CANCELLED'}
        _select(context, [sweep_mesh(context, ob) for ob in obs])
        return {'FINISHED'}


# --- Reverse Direction / Open/Close ---------------------------------------------------------------

EDIT_MODES = {'EDIT_CURVE', 'EDIT_SURFACE'}


def _whole_curves(context, command):
    """Run the curve edit ``command`` on what is picked in edit mode, or in object mode on every selected curve whole.
    False when there is no curve to work on."""
    if context.mode in EDIT_MODES:
        return 'FINISHED' in command()
    curves = _curves(context)
    if context.mode != 'OBJECT' or not curves:
        return False
    view_layer = context.view_layer
    selected, active = list(context.selected_objects), view_layer.objects.active
    for ob in selected:
        ob.select_set(ob in curves)
    view_layer.objects.active = curves[-1]
    try:
        bpy.ops.object.mode_set(mode='EDIT')
        bpy.ops.curve.select_all(action='SELECT')
        done = 'FINISHED' in command()
        bpy.ops.curve.select_all(action='DESELECT')
    finally:
        if context.mode != 'OBJECT':
            bpy.ops.object.mode_set(mode='OBJECT')
        for ob in selected:
            ob.select_set(True)
        view_layer.objects.active = active
    return done


def reverse_direction(context):
    """Maya Curves > Reverse Direction (menu item and option window)."""
    return _whole_curves(context, bpy.ops.curve.switch_direction)


def open_close(context):
    """Maya Curves > Open/Close: an open curve closes, a closed one opens."""
    return _whole_curves(context, bpy.ops.curve.cyclic_toggle)


class _WholeCurveOp:
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return context.mode in EDIT_MODES or (context.mode == 'OBJECT'
                                              and any(o.type == 'CURVE' for o in context.selected_objects))


@undo_steps.no_redo_panel
class ALLSET_OT_curve_reverse(_WholeCurveOp, bpy.types.Operator):
    """Reverse the direction of the selected curves (Maya Curves > Reverse Direction)"""
    bl_idname = "allset.curve_reverse"
    bl_label = "Reverse Direction"

    def execute(self, context):
        return {'FINISHED'} if reverse_direction(context) else {'CANCELLED'}


@undo_steps.no_redo_panel
class ALLSET_OT_curve_open_close(_WholeCurveOp, bpy.types.Operator):
    """Close the selected open curves and open the closed ones (Maya Curves > Open/Close)"""
    bl_idname = "allset.curve_open_close"
    bl_label = "Open/Close"

    def execute(self, context):
        return {'FINISHED'} if open_close(context) else {'CANCELLED'}


# --- Pencil Curve Tool / Add Points Tool --------------------------------------------------------

class ALLSET_OT_pencil_curve(bpy.types.Operator):
    """Draw a new curve freehand (Maya Create > Curve Tools > Pencil Curve Tool: Blender's curve Draw tool)"""
    bl_idname = "allset.pencil_curve"
    bl_label = "Pencil Curve Tool"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        _object_mode(context)
        data = bpy.data.curves.new("curveShape", 'CURVE')
        data.dimensions = '3D'
        _link_new(context, bpy.data.objects.new("curve", data), "curve")
        bpy.ops.object.mode_set(mode='EDIT')
        try:
            bpy.ops.wm.tool_set_by_id(name="builtin.draw", space_type='VIEW_3D')
        except RuntimeError:     # no tool keymaps in background (-b): the curve is still ready to draw on
            pass
        return {'FINISHED'}


def _end_points(curve):
    """Select only the last point of every open spline (Maya adds points at the curve's end)."""
    for sp in curve.splines:
        if sp.type == 'BEZIER':
            for p in sp.bezier_points:
                p.select_control_point = p.select_left_handle = p.select_right_handle = False
            if not sp.use_cyclic_u and len(sp.bezier_points):
                sp.bezier_points[-1].select_control_point = True
        else:
            for p in sp.points:
                p.select = False
            if not sp.use_cyclic_u and len(sp.points):
                sp.points[-1].select = True


class ALLSET_OT_add_points(bpy.types.Operator):
    """Add points at the end of the selected curve (Maya Curves > Add Points Tool: extrude the end point)"""
    bl_idname = "allset.add_points"
    bl_label = "Add Points Tool"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        ob = context.active_object
        return ob is not None and ob.type == 'CURVE'

    def invoke(self, context, event):
        ob = context.active_object
        if context.mode != 'EDIT_CURVE':
            bpy.ops.object.mode_set(mode='OBJECT')
            _end_points(ob.data)
            bpy.ops.object.mode_set(mode='EDIT')
        if context.area is None or context.area.type != 'VIEW_3D':
            return {'FINISHED'}
        return bpy.ops.curve.extrude_move('INVOKE_DEFAULT')

    def execute(self, context):
        ob = context.active_object
        bpy.ops.object.mode_set(mode='OBJECT')
        _end_points(ob.data)
        bpy.ops.object.mode_set(mode='EDIT')
        return {'FINISHED'}


classes = (ALLSET_OT_surface_planar, ALLSET_OT_bevel_plus,
           ALLSET_OT_offset_curve, ALLSET_OT_sweep_mesh, ALLSET_OT_pencil_curve, ALLSET_OT_add_points,
           ALLSET_OT_curve_reverse, ALLSET_OT_curve_open_close)
