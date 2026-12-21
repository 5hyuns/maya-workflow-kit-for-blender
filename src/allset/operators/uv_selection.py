# SPDX-License-Identifier: GPL-3.0-or-later
"""Which UVs are selected: the one rule for the UV commands, the UV Editor's manipulator and its drags, the framing and
the read-outs, like Maya.

UV mode (UV Sync Selection off): the picked UVs. The mesh component modes (UV Sync Selection on): a vertex = every UV on
it; an edge = the UVs at its ends on the faces beside it; a face = the UVs of its own corners. UVs of other shells that
only share the vertex stay out."""

import bmesh
import numpy as np

from .. import compat

HELD = set()        # the ForTransform running now: uv_components' sticky mode watch leaves the setting alone


def synced_test(bm):
    """The rule for one loop with UV Sync Selection on."""
    mode = bm.select_mode
    if 'VERT' in mode:
        return lambda l: l.vert.select
    if 'EDGE' in mode:
        return lambda l: l.edge.select or l.link_loop_prev.edge.select
    return lambda l: l.face.select


def loop_test(bm, uv, synced):
    """The rule for one loop of a face the UV Editor shows."""
    return synced_test(bm) if synced else lambda l: compat.uv_vert_selected(l, uv)


def loop_mask(a, bm, uv, shown, synced, epoch=None):
    """The rule on ``uv_arrays`` arrays: a bool per loop (``epoch``: as for ``Arrays.uv_sel``)."""
    if not synced:
        return a.uv_sel(bm, uv, shown, epoch=epoch)
    mode = bm.select_mode
    if 'VERT' in mode:
        return a.mesh_sel(bm, 'VERT', epoch)[a.corner_vert]
    if 'EDGE' in mode:
        out = a.mesh_sel(bm, 'EDGE', epoch)[a.corner_edge]
        out[a.corner_next[np.nonzero(out)[0]]] = True      # the other end of each picked edge side
        return out
    return a.mesh_sel(bm, 'FACE', epoch)[a.corner_face]


class ForTransform:
    """While active Blender's transform in the UV Editor takes these UVs too. In Edge mode it would take every UV on the
    edge's vertices (sticky Shared Vertex, which draws a picked edge on each shell that has it)."""

    def __init__(self, context):
        ts = context.scene.tool_settings
        self.ts, self.sticky, self.obs = None, None, ()
        mask = tuple(ts.mesh_select_mode)
        if context.mode == 'EDIT_MESH' and ts.use_uv_select_sync and mask[1] and not mask[0]:
            self.ts = ts
            self.obs = [ob for ob in context.objects_in_mode_unique_data if ob.type == 'MESH']

    def __enter__(self):
        if self.ts is not None:
            for ob in self.obs:
                bm = bmesh.from_edit_mesh(ob.data)
                if bm.loops.layers.uv.active is not None:
                    bm.uv_select_sync_from_mesh()
            HELD.add(id(self))
            self.sticky = self.ts.uv_sticky_select_mode
            self.ts.uv_sticky_select_mode = 'SHARED_LOCATION'
        return self

    def __exit__(self, *_exc):
        if self.ts is not None:
            HELD.discard(id(self))
            self.ts.uv_sticky_select_mode = self.sticky
            for ob in self.obs:
                if ob.mode == 'EDIT':
                    bmesh.from_edit_mesh(ob.data).uv_select_sync_valid = False
            self.ts = None
        return False
