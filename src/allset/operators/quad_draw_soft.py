# SPDX-License-Identifier: GPL-3.0-or-later
"""Quad Draw drag with Soft Selection on (#775): like Maya, dragging a vertex (edge, face) also moves the vertices in
the Soft Selection radius by the falloff, and they stay on the live surface.

Each vertex in the radius moves by its falloff weight times the dragged vertices' mean move, then goes to the
closest live surface point (the visible one, as relaxed points do: ``quad_draw_relax.Session._project``). The
radius, falloff, Connected and Projected modes are the scene's Soft Selection (``quad_draw_relax.soft_area``).
"""

from mathutils import Vector


class SoftDrag:
    def __init__(self, context, ob, grabbed, refs, sym=None):
        """``sym`` (symmetry on): each pair is moved by its vertex nearer to the dragged ones, the other mirrors it."""
        from . import quad_draw_relax
        self.ob = ob
        self.refs = refs
        self.items = []          # (vertex index, weight, world position at press)
        c = quad_draw_relax.mesh_cache(context, ob)
        if c is None or not grabbed:
            return
        ids, weights = quad_draw_relax.soft_area(context, c, list(grabbed))
        mw = ob.matrix_world
        bm = c.bm
        bm.verts.ensure_lookup_table()
        skip = self.skipped = set(grabbed)
        for i in ids:
            i = int(i)
            w = float(weights[i])
            if i in skip or w <= 0.0 or i >= len(bm.verts):
                continue
            self.items.append((i, w, mw @ bm.verts[i].co))
        if sym is not None:
            self._one_of_each_pair(bm, sym, [mw @ bm.verts[i].co for i in grabbed])

    def _one_of_each_pair(self, bm, sym, anchors):
        seen = set()
        for i in self.skipped:
            seen.update((bm.verts[i], sym.find_pair(bm.verts[i])))
        kept = []
        for item in sorted(self.items, key=lambda item: min((item[2] - a).length for a in anchors)):
            v = bm.verts[item[0]]
            if v not in seen:
                kept.append(item)
                seen.update((v, sym.find_pair(v)))
        self.items = kept

    def _on_surface(self, context, point):
        if not self.refs:
            return point
        from . import live, quad_draw as q
        r, rv = context.region, context.region_data
        hit = live.nearest(context, point, self.refs)
        s = q._surface_point(context, hit) if hit else None
        if s is None or not q._reference_visible(context, r, rv, s, self.refs):
            s = q.project_point(context, point, self.refs, r, rv)
        return s if s is not None else point

    def move(self, context, bm, delta):
        """Place the soft vertices for a mean world move ``delta`` of the dragged ones; returns the moved BMVerts."""
        inv = self.ob.matrix_world.inverted_safe()
        moved = []
        for i, w, start in self.items:
            v = bm.verts[i]
            v.co = inv @ self._on_surface(context, start + delta * w)
            moved.append(v)
        return moved

    def restore(self, bm):
        inv = self.ob.matrix_world.inverted_safe()
        bm.verts.ensure_lookup_table()
        for i, _w, start in self.items:
            if i < len(bm.verts):
                bm.verts[i].co = inv @ start


def start(context, ob, grabbed, refs, sym=None):
    """A SoftDrag for this press, or None when Soft Selection is off."""
    if not context.scene.allset_soft_select:
        return None
    drag = SoftDrag(context, ob, grabbed, refs, sym)
    return drag if drag.items else None


def mean_move(starts, news):
    if not starts:
        return Vector()
    return sum((n - s for s, n in zip(starts, news)), Vector()) / len(starts)

