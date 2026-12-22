# SPDX-License-Identifier: GPL-3.0-or-later
"""Giving one skin influence a new weight on some vertices, Maya's way (skinPercent -transformValue): the Component
Editor's Smooth Skins cells, Paint Skin Weights Flood (Replace, Add, Scale, Smooth ...) and the script command
skinPercent -tv all come to ``set_weights``; ``share`` is the rule for one vertex.

Normalize Weights Interactive (the skin's normalizeWeights 1):
- held influences (Hold = the vertex group's lock) keep their weight; the new weight is clamped to what they leave;
- the rest goes to the other unheld influences in proportion to their current weights;
- when those all weigh 0, it goes to them in proportion to 1 / distance from the vertex to each influence's bone (the
  segment from the joint to each child joint, an end joint is a point), both where they were at bind (the mesh's own
  points, the skeleton's rest pose); with Maintain max influences on, only as many of the nearest ones as the skin's
  max influences leave room for take it (with max 2: all of it to the nearest bone);
- when no unheld influence can take the rest, the weight cannot drop (the vertex stays normalized).
Post and None: only the influence's weight changes.
"""

import bmesh

from . import skin_cluster

ON_BONE = 1e-4          # a vertex this close to a bone: the bones it sits on share the rest equally


def share(row, target, value, held=(), inv_dist=None, max_influences=0):
    """One vertex: ``row`` {influence: weight} over every influence of the skin (0 included); returns the new row after
    giving ``target`` the weight ``value`` with Interactive normalization. ``inv_dist`` (influence -> 1 / distance to
    its bone at bind, or a function returning that dict) shares the rest when the other influences all weigh 0
    (without it they share it equally); ``max_influences`` > 0 = Maintain max influences."""
    out = dict(row)
    keys = list(row)
    held = {k for k in held if k != target and k in row}
    others = [k for k in keys if k != target and k not in held]
    room = max(0.0, 1.0 - sum(row[k] for k in held))
    old = row.get(target, 0.0)
    value = min(max(float(value), 0.0), room)
    rest = room - value
    cur = sum(row[k] for k in others)
    if cur > 1e-12:
        for k in others:
            out[k] = row[k] * rest / cur
        out[target] = value
        return out
    takers = []
    if others and rest > 0.0:
        inv = inv_dist() if callable(inv_dist) else inv_dist
        inv = {k: (inv.get(k, 0.0) if inv is not None else 1.0) for k in others}
        order = {k: i for i, k in enumerate(keys)}
        takers = sorted((k for k in others if inv[k] > 0.0), key=lambda k: (-inv[k], -order[k]))
        if max_influences > 0:
            used = (value > 0.0) + sum(1 for k in held if row[k] > 0.0)
            takers = takers[:max(0, max_influences - used)]
    if not takers:
        out[target] = max(value, min(room, old))
        return out
    total = sum(inv[k] for k in takers)
    for k in takers:
        out[k] = rest * inv[k] / total
    out[target] = value
    return out


# --- a skinned mesh -------------------------------------------------------------------------------------------------

def _segment_distance(p, a, b):
    ab = b - a
    ll = ab.dot(ab)
    t = 0.0 if ll <= 0.0 else min(1.0, max(0.0, (p - a).dot(ab) / ll))
    return (p - (a + t * ab)).length


def _bones(mesh, groups):
    """{group index: [(a, b) world segments]} of the influences at bind (the skeleton's rest pose)."""
    md = skin_cluster.armature_modifier(mesh)
    arm = md.object if md is not None else None
    if arm is None:
        return {}
    mw = arm.matrix_world
    out = {}
    for g in groups:
        bone = arm.data.bones.get(g.name)
        if bone is not None:
            a = mw @ bone.head_local
            out[g.index] = [(a, mw @ c.head_local) for c in bone.children] or [(a, a)]
    return out


def _inverse_distances(point, bones):
    dist = {k: min(_segment_distance(point, a, b) for a, b in segs) for k, segs in bones.items()}
    on = [k for k, d in dist.items() if d <= ON_BONE]
    if on:
        return {k: (1.0 if k in on else 0.0) for k in dist}
    return {k: 1.0 / d for k, d in dist.items()}


class _Rows:
    """Reads and writes vertex group weights in object, paint and edit mode (zero weights leave the group)."""

    def __init__(self, mesh):
        self.mesh = mesh
        self.edit = mesh.mode == 'EDIT'
        if self.edit:
            self.bm = bmesh.from_edit_mesh(mesh.data)
            self.bm.verts.ensure_lookup_table()
            self.layer = self.bm.verts.layers.deform.verify()

    def row(self, vi):
        if self.edit:
            return dict(self.bm.verts[vi][self.layer].items())
        return {e.group: e.weight for e in self.mesh.data.vertices[vi].groups}

    def co(self, vi):
        return (self.bm.verts[vi] if self.edit else self.mesh.data.vertices[vi]).co

    def write(self, vi, g, w, had):
        if self.edit:
            dv = self.bm.verts[vi][self.layer]
            if w > 0.0:
                dv[g] = w
            elif g in dv:
                del dv[g]
        elif w > 0.0:
            self.mesh.vertex_groups[g].add([vi], w, 'REPLACE')
        elif had:
            self.mesh.vertex_groups[g].remove([vi])

    def flush(self):
        if self.edit:
            bmesh.update_edit_mesh(self.mesh.data, loop_triangles=False, destructive=False)
        self.mesh.data.update()


def set_weights(mesh, group, values, mode=None, held=()):
    """Give vertex group ``group`` (index) the weight ``values[vi]`` on each vertex ``vi`` of the skinned ``mesh``.
    ``mode``: 'INTERACTIVE', 'POST' or 'NONE' (default: the skin's Normalize Weights); ``held``: group indices kept
    like held ones (besides the locked groups). Returns the number of vertices changed."""
    from .skin_basics import MAINTAIN_MAX
    from .skin_influences import MAX_INFLUENCES, MAX_INFLUENCES_PROP
    mode = mode or skin_cluster.normalize_mode(mesh)
    groups = skin_cluster.influences(mesh)
    keys = [g.index for g in groups]
    interactive = mode == "INTERACTIVE" and group in keys
    locked = {g.index for g in groups if g.lock_weight} | set(held)
    max_inf = int(mesh.get(MAX_INFLUENCES_PROP, MAX_INFLUENCES)) if mesh.get(MAINTAIN_MAX, False) else 0
    world = mesh.matrix_world
    bones = None
    rows = _Rows(mesh)
    changed = 0
    for vi, value in values.items():
        before = rows.row(vi)
        if interactive:
            row = {k: before.get(k, 0.0) for k in keys}

            def inv(vi=vi):
                nonlocal bones
                if bones is None:
                    bones = _bones(mesh, groups)
                return _inverse_distances(world @ rows.co(vi), bones)
            new = share(row, group, value, locked, inv, max_inf)
        else:
            new = {group: min(1.0, max(0.0, float(value)))}
        moved = False
        for g, w in new.items():
            if abs(w - before.get(g, 0.0)) > 1e-9:
                rows.write(vi, g, w, g in before)
                moved = True
        changed += moved
    rows.flush()
    return changed
