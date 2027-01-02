# SPDX-License-Identifier: GPL-3.0-or-later
"""Maya 4/5/6/7 viewport display modes.

Maya runTimeCommands DisplayWireframe, DisplayShaded,
DisplayShadedAndTextured, DisplayLight. Maya applies them to the panel under
the pointer; bound in the "3D View" keymap, Blender gives
us that area as ``context.space_data``.
"""

import bpy

from .. import after_steps
from .. import results

MODES = (
    ("WIREFRAME", "Wireframe", "Maya 4: wireframe"),
    ("SHADED", "Shaded", "Maya 5: smooth shaded, no textures"),
    ("TEXTURED", "Shaded + Textured", "Maya 6: shaded and textured"),
    ("LIGHTS", "All Lights", "Maya 7: lit by the scene's lights (Material Preview)"),
)


def apply_display_mode(shading, mode):
    """Set a View3DShading to the Blender look closest to a Maya display mode."""
    if mode == "WIREFRAME":
        shading.type = 'WIREFRAME'
    elif mode == "SHADED":
        shading.type = 'SOLID'
        shading.color_type = 'MATERIAL'
    elif mode == "TEXTURED":
        shading.type = 'SOLID'
        shading.color_type = 'TEXTURE'
    elif mode == "LIGHTS":
        # Maya "Use All Lights": no exact Blender twin. Material Preview with
        # scene lights is the closest real-time look.
        shading.type = 'MATERIAL'
        shading.use_scene_lights = True
        shading.use_scene_world = False
    else:
        raise ValueError(mode)


class ALLSET_OT_display_mode(bpy.types.Operator):
    """Switch the 3D view's display like Maya's 4/5/6/7 keys"""
    bl_idname = "allset.display_mode"
    bl_label = "Maya Display Mode"
    bl_options = {'REGISTER'}

    mode: bpy.props.EnumProperty(items=MODES, name="Mode", default="SHADED")

    @classmethod
    def poll(cls, context):
        return context.space_data is not None and context.space_data.type == 'VIEW_3D'

    def execute(self, context):
        from .focus_view import key_view
        _window, area, _region = key_view(context)
        if area is None:
            return {'CANCELLED'}
        apply_display_mode(area.spaces.active.shading, self.mode)
        return {'FINISHED'}


# --- 1/2/3 smooth mesh preview ------------------------------------------------
# Maya: 1 = no smoothing, 2 = cage + smooth,
# 3 = smooth mesh preview; per selected shape, geometry unchanged. Blender form:
# the kit's own preview Subsurf (never the user's Subsurf) plus a
# "Set Shade Smooth" geometry-nodes modifier right before it, so the preview looks
# smooth without touching the mesh's sharp_face data. The Subsurf stays last in the
# stack, which keeps Blender's GPU subdivision. Both are display only: not history
# (operators/history.py keeps them), hidden from INPUTS.

PREVIEW_MOD_NAME = "Maya Smooth Preview"
PREVIEW_SHADE_NAME = "Maya Smooth Preview Shading"
SHADE_GROUP_NAME = ".Allset Smooth Preview Shading"  # leading dot: hidden in node menus
# Maya's smooth normals weight each face by its area times its corner angle (Blender's by the corner angle only):
# a Weighted Normal modifier in that mode (weight 50 = no extra bias, sharp edges kept) gives Maya's normals. Display
# only like the preview modifiers, placed before them.
NORMALS_MOD_NAME = "Maya Normals"
PREVIEW_NAMES = (PREVIEW_MOD_NAME, PREVIEW_SHADE_NAME, NORMALS_MOD_NAME)
_WIRE_FLAG = "allset_preview_wire"  # object custom prop: we turned show_wire on


def is_preview(mod):
    """True for the kit's display modifiers: smooth preview and Maya normals (display only, not Maya history)."""
    return mod.name in PREVIEW_NAMES


def ensure_maya_normals(ob):
    """Give ``ob`` the Maya Normals modifier (before the smooth preview ones). Returns it."""
    md = ob.modifiers.get(NORMALS_MOD_NAME)
    if md is not None:
        return md
    md = ob.modifiers.new(NORMALS_MOD_NAME, 'WEIGHTED_NORMAL')
    md.mode = 'FACE_AREA_WITH_ANGLE'
    md.weight = 50
    md.keep_sharp = True
    md.show_expanded = False
    first = next((i for i, m in enumerate(ob.modifiers) if m.name in (PREVIEW_MOD_NAME, PREVIEW_SHADE_NAME)), None)
    if first is not None:
        with bpy.context.temp_override(object=ob):
            bpy.ops.object.modifier_move_to_index(modifier=md.name, index=first)
    return md


def _shade_group():
    """Node group that makes the preview smooth shaded: Set Shade Smooth on faces (sharp_face) and on edges
    (sharp_edge). Maya primitives keep their hard edges as sharp_edge (operators/prim_history.py
    fill_bmesh); the Subsurf hands that flag on to the child edges, so a face-only group left the preview
    faceted (#61). Maya's smooth mesh preview is smooth shaded everywhere."""
    ng = bpy.data.node_groups.get(SHADE_GROUP_NAME)
    if ng is not None and ng.bl_idname == 'GeometryNodeTree':
        if _shade_group_current(ng):
            return ng
        ng.nodes.clear()              # a 0.2.x file: face-only group, rebuild it in place
    else:
        ng = bpy.data.node_groups.new(SHADE_GROUP_NAME, 'GeometryNodeTree')
    if not ng.interface.items_tree:
        ng.interface.new_socket("Geometry", in_out='INPUT', socket_type='NodeSocketGeometry')
        ng.interface.new_socket("Geometry", in_out='OUTPUT', socket_type='NodeSocketGeometry')
    gin, gout = ng.nodes.new("NodeGroupInput"), ng.nodes.new("NodeGroupOutput")
    last = gin.outputs[0]
    for i, domain in enumerate(('FACE', 'EDGE')):
        smooth = ng.nodes.new("GeometryNodeSetShadeSmooth")
        smooth.domain = domain
        smooth.inputs["Shade Smooth"].default_value = True
        smooth.location = (i * 200, 0)
        ng.links.new(last, smooth.inputs["Geometry"])
        last = smooth.outputs[0]
    gin.location, gout.location = (-250, 0), (450, 0)
    ng.links.new(last, gout.inputs[0])
    return ng


def _shade_group_current(ng):
    return {n.domain for n in ng.nodes if n.bl_idname == "GeometryNodeSetShadeSmooth"} == {'FACE', 'EDGE'}


def _ensure_shade_modifier(ob, sub):
    """The shading modifier, placed directly before the preview Subsurf ``sub``."""
    shade = ob.modifiers.get(PREVIEW_SHADE_NAME)
    if shade is not None and (shade.node_group is None or not _shade_group_current(shade.node_group)):
        shade.node_group = _shade_group()
    if shade is None:
        shade = ob.modifiers.new(PREVIEW_SHADE_NAME, 'NODES')
        shade.node_group = _shade_group()
        shade.show_render = False
        shade.show_in_editmode = True
        shade.show_on_cage = False
        shade.show_expanded = False
    want = list(ob.modifiers).index(sub)
    if list(ob.modifiers).index(shade) != want - 1:
        # ObjectModifiers has no move() in 4.5; the operator only needs the object.
        with bpy.context.temp_override(object=ob):
            bpy.ops.object.modifier_move_to_index(modifier=shade.name, index=want)
    return shade


def preview_modifier(ob, create):
    """The object's preview Subsurf (never a user Subsurf), or a new one if ``create``."""
    mod = ob.modifiers.get(PREVIEW_MOD_NAME)
    if mod is not None and mod.type == 'SUBSURF':
        if create:
            _match_maya_smoothing(mod)
            _ensure_shade_modifier(ob, mod)
        return mod
    if not create:
        return None
    mod = ob.modifiers.new(PREVIEW_MOD_NAME, 'SUBSURF')
    mod.levels = 2          # Maya smooth preview divisions default
    mod.render_levels = 2
    mod.show_render = False  # preview only: renders unchanged
    mod.show_in_editmode = True
    mod.show_on_cage = False
    _match_maya_smoothing(mod)
    _ensure_shade_modifier(ob, mod)
    return mod


def _match_maya_smoothing(mod):
    """Maya's smooth preview points: each level is one Catmull-Clark step (not pushed to the limit surface) and
    open borders keep their corners."""
    if mod.use_limit_surface:
        mod.use_limit_surface = False
    if mod.boundary_smooth != 'PRESERVE_CORNERS':
        mod.boundary_smooth = 'PRESERVE_CORNERS'


def set_smooth_preview(ob, level):
    mod = preview_modifier(ob, create=level > 1)
    if mod is not None:
        mod.show_viewport = level > 1
        # 3 draws the wire and the components on the smooth surface, 2 on the cage, like Maya
        on_cage = level == 3
        if mod.show_on_cage != on_cage:
            mod.show_on_cage = on_cage
        # Maya's 3 draws only the base mesh's edges (on the smooth surface): Blender's own wire (Wireframe on
        # Shaded, wireframe shading) the same way; the kit's selection wire through ``cage_edge_count``
        if not mod.show_only_control_edges:
            mod.show_only_control_edges = True
        shade = ob.modifiers.get(PREVIEW_SHADE_NAME)
        if shade is not None:
            shade.show_viewport = level > 1
    # 2's cage and its base edges on the smooth surface are the kit's own lines (``preview_cage``,
    # ``cage_edge_count``): the object's Wireframe display, which earlier versions turned on for 2, goes off again
    if ob.get(_WIRE_FLAG):
        ob.show_wire = False
        del ob[_WIRE_FLAG]


def preview_mode(ob):
    """The smooth mesh preview ``ob`` shows: 1 (none), 2 (the cage around the smooth surface) or 3 (the smooth
    surface only)."""
    mod = ob.modifiers.get(PREVIEW_MOD_NAME) if ob.type == 'MESH' else None
    if mod is None or mod.type != 'SUBSURF' or not mod.show_viewport:
        return 1
    return 3 if mod.show_on_cage else 2


def preview_cage(ob):
    """Does ``ob`` get the straight cage of smooth preview 2 from its own mesh? Maya's 2 draws the base mesh's edges
    as straight lines around the smooth surface (always, selected or not) and the same edges as curves on it
    (``cage_edge_count``). The cage is the mesh the preview smooths: the object's own mesh when no modifier before
    the preview (other than the kit's display ones) is shown and no shape key moves it."""
    if preview_mode(ob) != 2:
        return False
    for m in ob.modifiers:
        if m.name == PREVIEW_MOD_NAME:
            break
        if m.show_viewport and not is_preview(m):
            return False
    keys = ob.data.shape_keys
    return keys is None or len(keys.key_blocks) < 2


def cage_edge_count(ob, me):
    """How many of the first edges of ``ob``'s evaluated mesh ``me`` are its base mesh's edges, or None to draw them
    all. Maya's smooth preview 2 and 3 draw the wire of the base mesh only, laid on the smooth surface (a smoothed
    cube shows its 12 edges as curves, not the edges the smoothing adds); in wireframe shading, with Wireframe on
    Shaded and in component mode as well (2 adds the straight cage, ``preview_cage``).

    Blender's subdivision puts the pieces of the input's edges first (2^level per edge, in edge order), then the
    edges inside the faces. The input's edge count follows from the output's counts: a level-L Catmull-Clark step has
    F = C·4^(L-1) faces and E = 2^L·E0 + C·Σ 2^(L-1-k)·4^k edges (C = face corners of the input), so modifiers before the
    preview that change the topology are covered too. None when the preview is not shown, is not the last modifier
    shown or the counts don't fit."""
    if ob.type != 'MESH':
        return None
    mods = ob.modifiers
    mod = mods.get(PREVIEW_MOD_NAME)
    if mod is None or mod.type != 'SUBSURF' or not mod.show_viewport:
        return None
    if ob.mode == 'EDIT' and not mod.show_in_editmode:
        return None
    after = list(mods)[list(mods).index(mod) + 1:]
    if any(m.show_viewport for m in after):
        return None
    level = mod.levels
    render = bpy.context.scene.render if bpy.context.scene is not None else None
    if render is not None and render.use_simplify:
        level = min(level, render.simplify_subdivision)
    if level < 1:
        return None
    faces, edges = len(me.polygons), len(me.edges)
    corners, rest = divmod(faces, 4 ** (level - 1))
    inner = corners * sum(2 ** (level - 1 - k) * 4 ** k for k in range(level))
    base, rest2 = divmod(edges - inner, 2 ** level)
    if rest or rest2 or base < 0:
        return None
    return base * 2 ** level


class ALLSET_OT_smooth_preview(bpy.types.Operator):
    """Maya 1/2/3: smooth mesh preview off / cage + smooth / smooth"""
    bl_idname = "allset.smooth_preview"
    bl_label = "Smooth Mesh Preview"
    bl_options = {'UNDO'}

    level: bpy.props.IntProperty(name="Level", min=1, max=3, default=3)

    @classmethod
    def poll(cls, context):
        return any(ob.type == 'MESH' for ob in cls._targets(context))

    @staticmethod
    def _targets(context):
        if context.mode == 'EDIT_MESH':
            return list(context.objects_in_mode)
        return list(context.selected_objects)

    def execute(self, context):
        for ob in self._targets(context):
            if ob.type == 'MESH':
                set_smooth_preview(ob, self.level)
        return {'FINISHED'}


SMOOTH_LEVELS = (0, 4)   # Page Up / Page Down move the preview level within this range
SMOOTH_LEVEL_MAX = 11    # the level itself (Attribute Editor Division Levels) goes up to this (Blender's highest)


def change_smoothing_level(ob, delta):
    """Maya PgUp / PgDn (Maya hotkeys): the smooth preview's division level, one step within ``SMOOTH_LEVELS``
    (Page Up stops at 4, Page Down at 0; a level typed above 4 stays until Page Down lowers it). An object without
    a preview gets a hidden one that keeps the level (Maya's smoothLevel shows only in 3 mode too). Returns the new
    level."""
    cur = _hidden_preview(ob).levels
    lo, hi = SMOOTH_LEVELS
    level = (cur if cur >= hi else min(hi, cur + delta)) if delta > 0 else max(lo, cur + delta)
    return set_smoothing_level(ob, level)


def _hidden_preview(ob):
    """The object's smooth preview; one it gets here stays hidden until 3 and keeps the level."""
    mod = preview_modifier(ob, create=False)
    if mod is None:
        mod = preview_modifier(ob, create=True)
        set_smooth_preview(ob, 1)
    return mod


def set_smoothing_level(ob, level):
    """Maya smoothLevel: the smooth preview's division level, 0 to ``SMOOTH_LEVEL_MAX`` (the one writer: PgUp / PgDn
    and the Attribute Editor's Division Levels). An object without a preview gets a hidden one that keeps the level.
    Returns the new level."""
    mod = _hidden_preview(ob)
    level = max(SMOOTH_LEVELS[0], min(SMOOTH_LEVEL_MAX, int(level)))
    if mod.levels != level:
        mod.levels = level
    return mod.levels


class ALLSET_OT_smooth_level(bpy.types.Operator):
    """Raise or lower the smooth preview level of the selection (Maya PgUp / PgDn)"""
    bl_idname = "allset.smooth_level"
    bl_label = "Smoothing Level"
    bl_options = {'UNDO'}

    delta: bpy.props.IntProperty(name="Delta", default=1, options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return ALLSET_OT_smooth_preview.poll(context)

    def execute(self, context):
        levels = [change_smoothing_level(ob, self.delta)
                  for ob in ALLSET_OT_smooth_preview._targets(context) if ob.type == 'MESH']
        results.result(self, f"Smooth preview level {', '.join(map(str, sorted(set(levels))))}")
        return {'FINISHED'}


# --- F7/F9/F10/F11 component modes ----------------------------------------------
# Maya: F9 vertex, F10 edge, F11 face, F7 multi.

COMPONENTS = (
    ("VERT", "Vertex", "Maya F9"),
    ("EDGE", "Edge", "Maya F10"),
    ("FACE", "Face", "Maya F11"),
    ("MULTI", "Multi-Component", "Maya F7: vertices, edges and faces together"),
)


class ALLSET_OT_component_mode(after_steps.RowEntry, bpy.types.Operator):
    """Enter a mesh component mode (Maya F7/F9/F10/F11)"""
    bl_idname = "allset.component_mode"
    bl_label = "Component Mode"
    bl_options = {'UNDO'}

    type: bpy.props.EnumProperty(items=COMPONENTS, name="Component")

    @classmethod
    def poll(cls, context):
        ob = context.active_object
        return ob is not None and ob.type == 'MESH'

    def execute(self, context):
        from . import mode_selection
        if context.mode != 'EDIT_MESH' and mode_selection.refused(self, context, context.active_object):
            return {'CANCELLED'}
        return {'FINISHED'} if mode_selection.switch(context, self.type) else {'CANCELLED'}


# Shift+Q marking menu check boxes: Maya pick-mask
# types that Blender has = the mesh select modes.
MASK_KINDS = (("VERT", "Poly Vertices", ""), ("EDGE", "Poly Edges", ""), ("FACE", "Faces", ""),
              ("ALL", "All Components On", ""))
_MASK_INDEX = {"VERT": 0, "EDGE": 1, "FACE": 2}


def toggled_mask(mask, kind):
    """Mesh select mode after toggling ``kind`` (Maya check box); Blender needs at least one mode on."""
    if kind == "ALL":
        return (True, True, True)
    new = list(mask)
    i = _MASK_INDEX[kind]
    new[i] = not new[i]
    return tuple(new) if any(new) else tuple(mask)


class ALLSET_OT_component_mask(bpy.types.Operator):
    """Toggle a component type in the pick mask (Maya Shift+Q marking menu)"""
    bl_idname = "allset.component_mask"
    bl_label = "Component Pick Mask"
    bl_options = {'UNDO'}

    kind: bpy.props.EnumProperty(items=MASK_KINDS, name="Kind")

    @classmethod
    def poll(cls, context):
        ob = context.active_object
        return ob is not None and ob.type == 'MESH'

    def execute(self, context):
        ts = context.scene.tool_settings
        # a hidden object: Maya sets the pick mask silently; Blender can't
        # enter edit mode on it, so only the mask changes
        from . import live, mode_selection
        if context.mode != 'EDIT_MESH' and context.active_object.visible_get() and not live.contains(context.scene, context.active_object):
            mode_selection.into_edit(context)
        mask = toggled_mask(tuple(ts.mesh_select_mode), self.kind)
        if context.mode == 'EDIT_MESH' and mask != tuple(ts.mesh_select_mode):
            mode_selection.switch(context, mode_selection.single_kind(mask) or 'MULTI')
        ts.mesh_select_mode = mask
        return {'FINISHED'}


classes = (ALLSET_OT_display_mode, ALLSET_OT_smooth_preview, ALLSET_OT_smooth_level,
           ALLSET_OT_component_mode, ALLSET_OT_component_mask)
