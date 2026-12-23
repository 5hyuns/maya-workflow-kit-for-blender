# SPDX-License-Identifier: GPL-3.0-or-later
"""Maya's Display > Polygons edge display: Standard Edges, Soft/Hard Edges, Hard Edges (color), Hard Edges, and the
marking menus' Toggle Soft Edge Display.

Maya keeps the edge display on each mesh and shows it wherever the mesh's wire shows: on a selected object, in
wireframe shading, with Wireframe on Shaded and in component mode. An unselected shaded mesh looks the same.
- Soft/Hard Edges: soft edges dotted (2 pixels on, 2 off), hard edges solid.
- Hard Edges (color): hard edges twice as thick in a colour of their own, soft edges like the normal wire.
- Hard Edges: only those thick hard edges.
An edge is hard when it is marked sharp, a face beside it is flat shaded, or it is not between exactly two faces (an
open border is always hard).

The menu items set the display on every mesh, or with Limit to Selected on the selected ones
(``object_normals.targets``). Toggle Soft Edge Display acts on the selected meshes only: Standard turns to Soft/Hard
on all of them, anything else back to Standard, decided by the active mesh.

Drawing: in Object Mode ``selection_wire`` leaves the meshes with a display to ``draw_objects``; in component mode
``component_colors`` asks ``edit_wire`` / ``draw_edit`` for its every-edge wire. Where Blender draws its own wire on
the mesh too, the soft edges are first wiped from the view's overlay layer, so the gaps between the dots show the
surface: transparent pixels written without blending, as the shaded scene is in another layer. The view's background is
in the overlay layer itself (transparent there is black), so beside the mesh's outline, and everywhere in wireframe
shading, a wiped pixel takes the background's colour (``wipe_colors``).
With the kit's component colours off, component mode keeps Blender's own edges (its Sharp overlay marks the sharp
ones).
"""

import bpy
import numpy as np
from bpy.props import EnumProperty

from .. import results

PROP = "allset_edge_display"
ITEMS = (('STANDARD', "Standard Edges", "Every edge drawn the same"),
         ('SOFT_HARD', "Soft/Hard Edges", "Soft edges dotted, hard edges solid"),
         ('HARD_COLOR', "Hard Edges (color)", "Hard edges thick, in a colour of their own"),
         ('HARD', "Hard Edges", "Only the hard edges"))

HARD_SEL = "#7053a0"        # thick hard edges of a selected mesh and in component mode
HARD_DORMANT = "#1919e5"    # of an unselected mesh
HARD_PX = 2.0               # width of the thick hard edges
DOT_PX = 2.0                # a soft edge's dots and the gaps between them
CLEAR = (0.0, 0.0, 0.0, 0.0)
WIPE_OUTLINE, WIPE_ALL = 1, 2     # background colour on the outer side of outlines only, on every wiped pixel
WIPE_PX = 3.0               # wiped width: Blender's wire with its antialiased rim

_shaders = {}
_no_depth = []              # a 1 x 1 depth texture for the draws that read none
_cache = {}                 # object session_uid -> (selection_wire's entry, soft strips, hard strips)
_reported = []              # the first draw error, printed once


# --- soft / hard ------------------------------------------------------------------------------------

def _bools(me, name, domain, count):
    out = np.zeros(count, bool)
    att = me.attributes.get(name)
    if count and att is not None and att.domain == domain and att.data_type == 'BOOLEAN':
        att.data.foreach_get("value", out)
    return out


def hard_mask(n_edges, corner_edge, loop_total, flat, sharp):
    """bool per edge: marked ``sharp``, beside a ``flat`` face, or not between exactly two faces."""
    faces = np.bincount(corner_edge, minlength=n_edges)
    beside_flat = np.zeros(n_edges, bool)
    beside_flat[corner_edge[np.repeat(flat, loop_total)]] = True
    return sharp | beside_flat | (faces != 2)


def hard_edges(me):
    """``hard_mask`` of mesh ``me``."""
    n, loops, polys = len(me.edges), len(me.loops), len(me.polygons)
    corner_edge = np.empty(loops, np.intc)
    me.loops.foreach_get("edge_index", corner_edge)
    start = np.empty(polys, np.intc)
    me.polygons.foreach_get("loop_start", start)
    total = np.diff(np.append(start, loops))                # face corners are stored face by face
    return hard_mask(n, corner_edge, total, _bools(me, "sharp_face", 'FACE', polys),
                     _bools(me, "sharp_edge", 'EDGE', n))


def hard_edges_bmesh(bm):
    """``hard_mask`` of an edit mesh."""
    return np.fromiter((not e.smooth or len(e.link_faces) != 2 or not all(f.smooth for f in e.link_faces)
                        for e in bm.edges), bool, len(bm.edges))


# --- drawing ----------------------------------------------------------------------------------------

def _shader(over):
    """The edge shader: strips of a pixel width, solid, dotted or antialiased. ``over``: with the per-pixel surface
    test of ``selection_wire_over`` in place of the depth test."""
    sh = _shaders.get(over)
    if sh is None:
        import gpu
        from .selection_wire_gpu import DEPTH_OVER, over_inputs
        # the shader reads the view's depth for the surface test and for the wipe along outlines
        info = gpu.types.GPUShaderCreateInfo()
        info.push_constant('MAT4', 'mvp')
        info.push_constant('VEC4', 'color')
        info.push_constant('VEC4', 'top')            # wipe: the background at the top of the view (``color``: below)
        info.push_constant('INT', 'wipe')            # 0: a line, else ``WIPE_OUTLINE`` / ``WIPE_ALL``
        info.push_constant('VEC2', 'viewportSize')
        info.push_constant('FLOAT', 'halfWidth')
        info.push_constant('FLOAT', 'dots')          # length of a dot in pixels, 0: a solid line
        info.push_constant('FLOAT', 'rim')           # antialiased rim in pixels, 0: none
        over_inputs(info)
        info.vertex_in(0, 'VEC3', 'pos')
        info.vertex_in(1, 'VEC3', 'end_pos')
        interface = gpu.types.GPUStageInterfaceInfo('edge_display_over' if over else 'edge_display')
        interface.no_perspective('VEC2', 'place')    # pixels from the edge, pixels along it
        interface.no_perspective('VEC2', 'across')   # unit pixel step away from the edge
        info.vertex_out(interface)
        info.fragment_out(0, 'VEC4', 'fragColor')
        info.vertex_source("""void main() {
            vec4 a = mvp * vec4(pos, 1.0);
            vec4 b = mvp * vec4(end_pos, 1.0);
            place = vec2(0.0);
            across = vec2(0.0);
            gl_Position = vec4(0.0, 0.0, -2.0, 1.0);
            float near_a = a.z + a.w;
            float near_b = b.z + b.w;
            if (near_a < 0.0 && near_b < 0.0) return;
            if (near_a < 0.0) a = mix(a, b, near_a / (near_a - near_b));
            if (near_b < 0.0) b = mix(b, a, near_b / (near_b - near_a));
            if (a.w <= 0.0 || b.w <= 0.0) return;
            vec2 delta = (b.xy / b.w - a.xy / a.w) * viewportSize * 0.5;
            float span = length(delta);
            if (span <= 0.0) return;
            vec2 normal = vec2(-delta.y, delta.x) / span;
            across = normal;
            int corner = gl_VertexID % 4;
            float side = (corner == 0 || corner == 3) ? -(halfWidth + rim) : halfWidth + rim;
            // the dots have their length along the longer screen axis, like a stippled line
            place = vec2(side, corner < 2 ? 0.0 : max(abs(delta.x), abs(delta.y)));
            gl_Position = corner < 2 ? a : b;
            gl_Position.xy += normal * side * 2.0 / viewportSize * gl_Position.w;
        }""")
        info.fragment_source("""
        float empty(float reach) {      // 1: only background that far beside the edge
            ivec2 at = ivec2(floor(gl_FragCoord.xy + across * (reach - place.x))) - origin;
            return texelFetch(depth_tx, clamp(at, ivec2(0), textureSize(depth_tx, 0) - 1), 0).r >= 1.0 ? 1.0 : 0.0;
        }
        void main() {""" + (DEPTH_OVER if over else "") + """
            if (wipe > 0) {
                float share = 1.0;
                if (wipe == 1) {
                    float reach = halfWidth + 1.5;
                    float plus = empty(reach);
                    float minus = empty(-reach);
                    share = plus == minus ? plus : clamp(0.5 + place.x * (plus - minus), 0.0, 1.0);
                }
                vec4 back = mix(color, top, clamp((gl_FragCoord.y - float(origin.y)) / viewportSize.y, 0.0, 1.0));
                fragColor = back * share;
                return;
            }
            if (dots > 0.0 && mod(place.y, 2.0 * dots) >= dots) discard;
            float cover = rim > 0.0 ? clamp(halfWidth + rim - abs(place.x), 0.0, 1.0) : 1.0;
            fragColor = vec4(color.rgb, color.a * cover);
        }""")
        sh = _shaders[over] = gpu.shader.create_from_info(info)
    return sh


def _strips(points, edges):
    if not len(edges):
        return None
    from .selection_wire_gpu import _strip_batch
    return _strip_batch(_shader(False), points, edges)


def background(context):
    """The colour behind the meshes in the overlay layer, scene linear, at the bottom and the top of the view; ``CLEAR``
    where a world is drawn behind them in the scene's own layer."""
    from . import selection_wire
    space = context.space_data
    shading = space.shading
    if shading.type in {'MATERIAL', 'RENDERED'}:
        rendered = shading.type == 'RENDERED'
        world = shading.use_scene_world_render if rendered else shading.use_scene_world
        if not context.scene.render.film_transparent if world else shading.studiolight_background_alpha > 0.0:
            return CLEAR, CLEAR
    elif shading.background_type == 'VIEWPORT':
        return ((*shading.background_color, 1.0),) * 2
    elif shading.background_type == 'WORLD' and context.scene.world is not None:
        return ((*context.scene.world.color, 1.0),) * 2
    grad = context.preferences.themes[0].view_3d.space.gradients
    top = selection_wire._linear(grad.high_gradient)
    if grad.background_type == 'SINGLE_COLOR':
        return top, top
    return selection_wire._linear(grad.gradient), top


def wipe_colors(context):
    """The colour of ``steps`` that takes Blender's own wire off an edge: (background at the bottom, at the top, where
    it is used)."""
    return (*background(context), WIPE_ALL if context.space_data.shading.type == 'WIREFRAME' else WIPE_OUTLINE)


def _bind_depth(sh, depth):
    """Give ``sh`` the view's depth, or an empty one where nothing reads it."""
    import gpu
    from . import selection_wire_over
    if depth[0] is None:
        if not _no_depth:
            _no_depth.append(gpu.types.GPUTexture((1, 1), format='R32F', data=gpu.types.Buffer('FLOAT', 1, [1.0])))
        depth = _no_depth[0], tuple(gpu.state.viewport_get()[:2])
    selection_wire_over.bind_depth(sh, depth)


def over_offset(rv3d):
    """Clip-space depth that puts a line in front of Blender's own wire. The view's depth holds that wire, which
    Blender draws a little nearer than the surface: by 2.5e-6 x the view distance in an orthographic view, by about
    2e-6 in a perspective one. Twice that clears it on a face seen straight on, where nothing else tells them apart."""
    return 4e-6 if rv3d.is_perspective else 5e-6 * rv3d.view_distance


def steps(mode, wire, hard_color, wipe):
    """What to draw for edge display ``mode``, in order: [('SOFT' / 'HARD', colour, width, dotted)]. ``wipe``:
    ``wipe_colors`` to take Blender's own wire off the soft edges, None when there is none under them."""
    out = []
    if wipe is not None:
        out.append(('SOFT', wipe, WIPE_PX, False))
    if mode == 'HARD_COLOR':
        out.append(('SOFT', wire, 1.0, False))
    if mode == 'SOFT_HARD':
        out += [('SOFT', wire, 1.0, True), ('HARD', wire, 1.0, False)]
    else:
        out.append(('HARD', hard_color, HARD_PX, False))
    return out


def _draw_steps(sh, parts, px):
    """Draw ``parts`` [(batches, ``steps``, matrix, smooth)] with shader ``sh`` (bound, its size set), every wipe first
    and the thick hard edges last, so no mesh wipes or covers the lines of another. ``px``: the pixel size of a thin
    line. A value is set again only when it changes."""
    import gpu
    layers = ([], [], [])
    for batches, todo, mvp, smooth in parts:
        for which, color, width, dotted in todo:
            if batches[which] is not None:
                wipe = color[2] if width == WIPE_PX else 0
                layer = 0 if wipe else 1 if which == 'SOFT' else 2
                layers[layer].append((batches[which], mvp, color, (width, dotted, smooth and not wipe, wipe)))
    uniform = sh.uniform_float
    last_color = last_style = None
    for batch, mvp, color, style in (item for layer in layers for item in layer):
        if style != last_style:
            last_style = width, dotted, soft_rim, wipe = style
            gpu.state.blend_set('ALPHA' if soft_rim else 'NONE')
            uniform("halfWidth", width * px * 0.5)
            uniform("dots", DOT_PX * px if dotted else 0.0)
            uniform("rim", 0.5 if soft_rim else 0.0)
            sh.uniform_int("wipe", wipe)
        if color != last_color:
            last_color = color
            if wipe:
                uniform("color", color[0])
                uniform("top", color[1])
            else:
                uniform("color", color)
        uniform("mvp", mvp)
        batch.draw(sh)


def _object_batches(ob, uid, depsgraph):
    """{'SOFT' / 'HARD': strips} of ``ob``'s evaluated mesh, kept as long as ``selection_wire`` keeps its wire."""
    from . import selection_wire
    from .selection_wire_edges import edges_of
    entry = selection_wire._entry(ob, depsgraph, uid)
    got = _cache.get(uid)
    if got is None or got[0] is not entry:
        points, edges = edges_of(ob, depsgraph)
        hard = hard_edges(ob.evaluated_get(depsgraph).data)[:len(edges)]     # smooth preview 3: base edges only
        got = _cache[uid] = (entry, {'SOFT': _strips(points, edges[~hard]), 'HARD': _strips(points, edges[hard])})
    return got[1]


def marked(context):
    """The meshes of the view layer with an edge display other than Standard."""
    from . import object_normals
    return object_normals.named(context.view_layer, context.scene, PROP,
                                lambda ob: getattr(ob, PROP, 'STANDARD') != 'STANDARD')


def take(context, objs, leads, uids, dormant, live=()):
    """Split the meshes with an edge display from what ``selection_wire`` draws: (objs, leads, uids, dormant, mine),
    ``mine`` = [(object, 'LEAD' / 'OTHER' / 'DORMANT' / 'VIEW')]; 'VIEW': an unselected mesh on which Blender draws
    its wire in this view."""
    obs = marked(context)
    if not obs:
        return objs, leads, uids, dormant, []
    from . import selection_wire
    space = context.space_data
    names = {ob.session_uid for ob in obs}
    mine = [(ob, 'LEAD' if lead else 'OTHER') for ob, lead, uid in zip(objs, leads, uids) if uid in names]
    if mine:
        keep = [k for k, uid in enumerate(uids) if uid not in names]
        objs, leads, uids = ([seq[k] for k in keep] for seq in (objs, leads, uids))
    mine += [(ob, 'DORMANT') for ob in dormant if ob.session_uid in names]
    dormant = [ob for ob in dormant if ob.session_uid not in names]
    if space.overlay.show_wireframes or space.shading.type == 'WIREFRAME':
        done = {ob.session_uid for ob, _kind in mine} | {ob.session_uid for ob in live}
        mine += [(ob, 'VIEW') for ob in obs if ob.session_uid not in done and ob.mode == 'OBJECT'
                 and selection_wire._shown(ob, space)]
    return objs, leads, uids, dormant, mine


def draw_objects(context, mine, depsgraph, projection, xray):
    """Draw the wire of the meshes ``take`` kept."""
    try:
        _draw_objects(context, mine, depsgraph, projection, xray)
    except Exception as ex:     # noqa: BLE001  (the selection wire of the other objects is still drawn)
        _report(ex)


def _draw_objects(context, mine, depsgraph, projection, xray):
    import gpu
    from . import selection_wire, selection_wire_over
    linear, srgb = selection_wire._linear, selection_wire.srgb
    lead, other = selection_wire.wire_colors()
    theme = linear(context.preferences.themes[0].view_3d.wire)
    colors = {'LEAD': lead, 'OTHER': other, 'DORMANT': selection_wire.dormant_color(), 'VIEW': theme}
    hard_sel, hard_dormant = linear(srgb(HARD_SEL)), linear(srgb(HARD_DORMANT))
    space, region = context.space_data, context.region
    view_wire = space.shading.type == 'WIREFRAME' or space.overlay.show_wireframes
    px = max(1.0, float(context.preferences.system.pixel_size or 1.0))
    aa = selection_wire.antialiasing(context)
    aa_under = aa or selection_wire_over.blender_smooth(context)
    wiped = wipe_colors(context)

    objs, uids = [ob for ob, _kind in mine], [ob.session_uid for ob, _kind in mine]
    if len(_cache) > 2 * len(mine) + 1024:      # meshes no longer drawn
        for uid in _cache.keys() - set(uids):
            del _cache[uid]
    batches = [_object_batches(ob, uid, depsgraph) for ob, uid in zip(objs, uids)]
    if xray:
        biases = [0.0] * len(objs)
    else:
        biases = selection_wire.depth_biases(objs, depsgraph, projection, (region.width, region.height),
                                             boxes=[_cache[uid][0][2] for uid in uids], uids=uids)
    under = [view_wire or ob.show_wire for ob in objs]      # Blender's own wire is on this mesh too
    depth = selection_wire_over.depth_texture() if any(under) and not xray else (None, None)
    nearer = over_offset(context.region_data)
    parts = {False: [], True: []}               # with the depth test, with the per-pixel test over Blender's wire
    for (ob, kind), got, bias, wired in zip(mine, batches, biases, under):
        over = wired and depth[0] is not None
        world = ob.matrix_world
        mvp = projection @ world
        if over:
            mvp[2][3] -= nearer
        if bias:
            mvp[2] -= float(bias) * mvp[3]
        hard = hard_sel if kind in {'LEAD', 'OTHER'} else hard_dormant
        parts[over].append((got, steps(getattr(ob, PROP), colors[kind], hard, wiped if wired else None), mvp, aa_under if wired else aa))

    size = gpu.state.viewport_get()[2:]
    test, blend = gpu.state.depth_test_get(), gpu.state.blend_get()
    gpu.state.depth_mask_set(False)
    try:
        for over, todo in parts.items():
            if not todo:
                continue
            sh = _shader(over)
            sh.bind()
            sh.uniform_float("viewportSize", size)
            gpu.state.depth_test_set('NONE' if xray or over else 'LESS_EQUAL')
            _bind_depth(sh, depth)
            _draw_steps(sh, todo, px)
    finally:
        gpu.state.blend_set(blend)
        gpu.state.depth_test_set(test)


def edit_mode_display(ob):
    return getattr(ob, PROP, 'STANDARD')


def edit_batches(points, edges, hard):
    """{'SOFT' / 'HARD': strips} of an edit cage: its visible ``edges`` and which of them are ``hard``."""
    return {'SOFT': _strips(points, edges[~hard]), 'HARD': _strips(points, edges[hard])}


def draw_edit(context, batches, mode, wire, mvp, px, smooth):
    """The every-edge wire of a mesh in component mode (``component_colors`` sets the depth state). ``wire``: its
    colour, scene linear; Blender's own edit edges are under it."""
    import gpu
    from . import selection_wire, selection_wire_over
    wipe = wipe_colors(context)
    depth = selection_wire_over.depth_texture() if wipe[2] == WIPE_OUTLINE else (None, None)
    blend = gpu.state.blend_get()
    sh = _shader(False)
    sh.bind()
    sh.uniform_float("viewportSize", gpu.state.viewport_get()[2:])
    _bind_depth(sh, depth)
    todo = steps(mode, wire, selection_wire._linear(selection_wire.srgb(HARD_SEL)), wipe)
    try:
        _draw_steps(sh, [(batches, todo, mvp, smooth)], px)
    finally:
        gpu.state.blend_set(blend)


def _report(ex):
    if not _reported:
        _reported.append(ex)
        import traceback
        traceback.print_exc()


# --- the display of each mesh -----------------------------------------------------------------------

def _changed(ob, context):
    from . import component_colors, object_normals
    object_normals._on.clear()
    component_colors._dirty.add(ob.name)        # the cage is read again with its hard edges
    if context is not None and context.window_manager is not None:
        object_normals._redraw_views(context)


def selected_meshes(context):
    """The selected meshes, with the ones in component mode."""
    obs = list(context.selected_objects)
    obs += [ob for ob in (getattr(context, "objects_in_mode", None) or ()) if ob not in obs]
    return [ob for ob in obs if ob.type == 'MESH']


def _restore(_context, modes):
    for name, mode in modes.items():
        ob = bpy.data.objects.get(name)
        if ob is not None and getattr(ob, PROP) != mode:
            setattr(ob, PROP, mode)


def _remember(op, before, after):
    """An undo step made in component mode holds the mesh only: the kit puts the display back with it."""
    from .. import undo_steps
    from ..operators import pivot_follow
    undo_steps.with_step(op, lambda sid: pivot_follow.remember_step(sid, _restore, before, after))


class ALLSET_OT_poly_edge_display(bpy.types.Operator):
    """Maya Display > Polygons: how the edges of the meshes are drawn where their wire shows"""
    bl_idname = "allset.poly_edge_display"
    bl_label = "Edge Display"
    bl_options = {'REGISTER', 'UNDO'}

    mode: EnumProperty(items=ITEMS + (('TOGGLE_SOFT', "Toggle Soft Edge Display",
                                       "Soft edges dotted on the selected meshes, or back to the standard display"),),
                       name="Edges", default='STANDARD', options={'SKIP_SAVE'})

    def execute(self, context):
        from . import object_normals
        toggle = self.mode == 'TOGGLE_SOFT'
        limited = toggle or object_normals.limited(context)
        obs = selected_meshes(context) if limited else object_normals.targets(context, False)
        if not obs:
            self.report({'WARNING'}, "Select a polygon mesh first" if limited else "No polygon meshes")
            return {'CANCELLED'}
        mode = self.mode
        if toggle:
            first = getattr(object_normals._leader(context, obs), PROP)
            mode = 'SOFT_HARD' if first == 'STANDARD' else 'STANDARD'
        before = {ob.name: getattr(ob, PROP) for ob in obs}
        for ob in obs:
            if getattr(ob, PROP) != mode:
                setattr(ob, PROP, mode)
        if context.mode != 'OBJECT':
            _remember(self, before, dict.fromkeys(before, mode))
        results.result(self, next(label for key, label, _tip in ITEMS if key == mode))
        return {'FINISHED'}


def register():
    setattr(bpy.types.Object, PROP, EnumProperty(
        items=ITEMS, name="Display Edges", default='STANDARD', update=_changed,
        description="How this mesh's edges are drawn where its wire shows in the 3D View"))
    bpy.utils.register_class(ALLSET_OT_poly_edge_display)


def unregister():
    bpy.utils.unregister_class(ALLSET_OT_poly_edge_display)
    if hasattr(bpy.types.Object, PROP):
        delattr(bpy.types.Object, PROP)
    _cache.clear()
    _shaders.clear()
    _no_depth.clear()
    _reported.clear()
