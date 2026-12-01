# SPDX-License-Identifier: GPL-3.0-or-later
"""Driven-key curves in the Graph Editor.

Maya: a channel driven by a Set Driven Key is listed under its node like a keyed one, and its driven-key curve is
drawn in the graph with the driver's value along the horizontal axis (the time axis numbers) and the driven value up.
The kit's driven key is a Blender driver whose F-curve holds those keys (``operators/driven_key.py``); Blender's
Graph Editor draws drivers only in its Drivers mode, so the kit draws the listed driven-key curves itself (WINDOW
POST_VIEW, the channel's Maya colour, with their keys, read only), the same way as ``graph_layers`` draws other
animation layers. Which curves: those of the listed channels (``graph_list.listed_nodes``); once rows are picked in
the outliner only the picked rows' curves (a picked node row = all its curves), like the keyed curves. A summed
channel (two or more drivers, Maya blendWeighted) draws each driver's curve. Mapping like Blender's: rotations in
degrees, View > Normalize.
"""

import bpy
import gpu
from gpu_extras.batch import batch_for_shader

KEY_PX = 6.0           # key point size in pixels at UI scale 1


def _curves_of(fc):
    """[(curve to draw, curve whose unit and colour it has)] of one listed driver channel: its own keyed driver curve,
    or each input curve of a summed channel."""
    from ..operators import driven_key_channels as dkc
    if dkc.is_blend(fc):
        return [(inp, fc) for _var, inp in dkc._inputs(fc) if inp is not None and len(inp.keyframe_points)]
    return [(fc, fc)] if len(fc.keyframe_points) else []


def driven_curves(context, space):
    """[(curve, channel curve)] the editor draws for its listed driven channels (picked rows only, once picked)."""
    from .graph_channels import one_pass
    with one_pass():           # the list and its rows are built once
        return _driven_curves(context, space)


def _driven_curves(context, space):
    from . import graph_list, graph_outliner
    from .graph_channels import is_driver, node_key
    nodes = graph_list.listed_nodes(context, space)
    if not any(is_driver(fc) for _k, _n, curves in nodes for fc in curves):
        return []
    all_rows = graph_list.rows(context, space)
    picked = graph_outliner.picked_ids(context, all_rows)
    picked_curves = {r[2].as_pointer() for r in all_rows
                     if r[2] is not None and r[0] in ("ATTR", "UP_SDK") and graph_list.row_id(r) in picked}
    out, seen = [], set()
    for _kind, node, curves in nodes:
        whole = not picked or node_key(node) in picked
        for fc in curves:
            if not is_driver(fc) or not (whole or fc.as_pointer() in picked_curves):
                continue
            for cur, chan in _curves_of(fc):
                ptr = cur.as_pointer()
                if ptr not in seen:
                    seen.add(ptr)
                    out.append((cur, chan))
    return out


def lines(context, region, space):
    """[(rgba, points, keys)] in view space: each driven curve sampled across the view and its key positions."""
    from .graph_channels import attr_color
    from .graph_layers import normalization, polyline, value_factor
    v2d = region.view2d
    x0, _y = v2d.region_to_view(0, 0)
    x1, _y = v2d.region_to_view(region.width, 0)
    n = min(2000, max(16, region.width // 2))
    normalize = bool(getattr(space, "use_normalization", False))
    out = []
    for fc, chan in driven_curves(context, space):
        off, k = normalization(fc) if normalize else (0.0, value_factor(context.scene, chan))
        keys = [(kp.co.x, (kp.co.y + off) * k) for kp in fc.keyframe_points]
        out.append((attr_color(chan), polyline(fc, x0, x1, n, k, off), keys))
    return out


def draw():
    context = bpy.context
    region = context.region
    space = context.space_data
    if region is None or region.type != 'WINDOW':
        return
    from . import editor_chrome
    try:
        if not editor_chrome.is_graph(space) or not editor_chrome.enabled(context):
            return
        items = lines(context, region, space)
    except (AttributeError, ReferenceError, TypeError):
        return
    if not items:
        return
    theme = context.preferences.themes[0].graph_editor
    key_rgba = (*tuple(theme.vertex)[:3], 1.0)
    shader = gpu.shader.from_builtin('UNIFORM_COLOR')
    gpu.state.blend_set('ALPHA')
    gpu.state.line_width_set(1.5)
    for rgba, pts, _keys in items:
        batch = batch_for_shader(shader, 'LINE_STRIP', {"pos": pts})
        shader.uniform_float("color", rgba)
        batch.draw(shader)
    gpu.state.point_size_set(KEY_PX * (context.preferences.system.ui_scale or 1.0))
    for _rgba, _pts, keys in items:
        if keys:
            batch = batch_for_shader(shader, 'POINTS', {"pos": keys})
            shader.uniform_float("color", key_rgba)
            batch.draw(shader)
    gpu.state.point_size_set(1.0)
    gpu.state.line_width_set(1.0)
    gpu.state.blend_set('NONE')


_handle = []


def register():
    _handle.append(bpy.types.SpaceGraphEditor.draw_handler_add(draw, (), 'WINDOW', 'POST_VIEW'))


def unregister():
    while _handle:
        bpy.types.SpaceGraphEditor.draw_handler_remove(_handle.pop(), 'WINDOW')
