# SPDX-License-Identifier: GPL-3.0-or-later
"""Maya Multi-Cut (GitHub #27).

The kit tool ``allset.multi_cut_tool`` (ui/mesh_tools.py) runs ``allset.multi_cut``, a modal that places Maya's cut
points and cuts on completion:

- click an edge = a point on it (``NN%`` from the edge's first vertex, like polySplit's edge fraction),
  a vertex = start there, inside a face = a point on the face; press-drag slides an edge point along its edge, a
  vertex along the edges that leave it and a face point anywhere on the mesh, Shift snaps it to the Snap Step %; a
  placed point can be dragged again (not an edge / vertex point that starts the cut: a click on it closes the cut);
  a live line runs from the last point to the mouse; between points that share no face the cut is a straight line in
  the view (the view at the time of the click);
- Backspace / Delete removes the last point, Ctrl+Z / Z takes back the last click or drag, Enter / RMB (the tool
  stays) or another tool completes the cut (one undo step), Esc drops the points (with none placed it leaves the
  tool for Select);
- one edge point alone = a vertex on that edge; a cut that starts inside a face is joined to the nearest corner of
  that face; a cut that ends inside a face is not made;
- Ctrl+click on an edge = an edge loop through the ring at that point (``allset.multicut_loop``, so its
  Position is in Adjust Last Operation; Ctrl+Shift = at the Snap Step, Ctrl+MMB = in the middle); Ctrl hover
  previews the loop;
- a drag that starts off the mesh = slice along the dragged line, the faces the line passes (Shift: its angle in
  10 degree steps; with Delete Faces / Extract Faces the whole plane), and the Slice Along Plane YZ / ZX / XY buttons
  slice at once through the middle of the mesh;
- the middle button, like Maya: a drag from off the mesh or from inside a face slices from there, a drag on a placed
  point (also the one that starts the cut) moves it; a middle click places no point and closes nothing;
- with symmetry on (Object / World / Topology), cuts, loops and slices are made on both sides, and the preview shows
  the mirrored side too (``multi_cut_mirror``).

The cut itself (``cut``) and the slice (``slice_mesh``) are bmesh-only (tests/test_step129_multi_cut.py); picking
uses the pre-selection caches (numpy + BVH occlusion).
"""

import math

import bmesh
import bpy
import gpu
from bpy_extras import view3d_utils
from gpu_extras.batch import batch_for_shader
from mathutils import Vector, geometry

from . import mesh_tools, preselect

TOOL = "allset.multi_cut_tool"
VERT_PX = 16.0          # a press this close to a vertex starts there
PLACED_PX = 10.0        # a press this close to a placed cut point takes that point
EDGE_PX = 16.0          # pre-selection radius, as in preselect.RADIUS_PX
SLICE_PX = 8.0          # a press-drag longer than this off the mesh = slice, on a vertex = off along an edge
END_T = 0.001           # an edge point this close to an end is that vertex
POINT_RGB = (1.0, 0.85, 0.1)       # Maya draws the cut points / line yellow-ish
PREVIEW_RGB = (0.85, 0.85, 0.85)
LOOP_RGB = (1.0, 0.55, 0.1)
REJECT_RGB = (0.9, 0.2, 0.2)
POINT_PX = 7.0
LINE_PX = 2.0

# slice plane (scene axes, like the Channel Box) -> plane normal
PLANE_NORMALS = {'YZ': Vector((1, 0, 0)), 'ZX': Vector((0, 1, 0)), 'XY': Vector((0, 0, 1))}


# --- pure: the cut (bmesh) ------------------------------------------------------------------------------

def point_faces(bm, point):
    """Faces a cut point lies on (for the "consecutive points share a face" rule)."""
    kind, index = point[0], point[1]
    if kind == 'VERT':
        return set(bm.verts[index].link_faces)
    if kind == 'EDGE':
        return set(bm.edges[index].link_faces)
    return {bm.faces[index]}


def same_point(a, b):
    if a[0] != b[0] or a[1] != b[1]:
        return False
    if a[0] == 'EDGE':
        return abs(a[2] - b[2]) < 1e-6
    if a[0] == 'FACE':
        return (Vector(a[2]) - Vector(b[2])).length < 1e-9
    return True


def accepts(bm, points, new, sight=None):
    """Like Maya: the next point is on a face of the previous one, or the cut can run from one to the other across
    the faces in between (``across``). Never the previous point itself, and the cut never crosses itself."""
    if not points:
        return True
    last = points[-1]
    if same_point(last, new):
        return False
    if not (point_faces(bm, last) & point_faces(bm, new)) and across(bm, last, new, sight) is None:
        return False
    return not crosses(bm, points, new, sight)


def route(bm, points, via, sight=None):
    """The crossings between ``points``: a list per point, those on the way to it from the point before. ``via``: the
    ones known already (None = find them now). None when a point can't follow the one before it (``accepts``)."""
    out, path = [], []
    for p, known in zip(points, via):
        if known is None:
            if not accepts(bm, path, p, sight):
                return None
            known = (across(bm, path[-1], p, sight) or []) if path else []
            path += known + [p]
        else:
            for q in (*known, p):
                if path and crosses(bm, path, q):
                    return None
                path.append(q)
        out.append(known)
    return out


def full_path(points, via):
    return [q for p, known in zip(points, via) for q in (*known, p)]


def _segments(bm, path):
    """[(faces that hold the segment, start, end)] of a path with its crossings."""
    return [(point_faces(bm, a) & point_faces(bm, b), _point_co(bm, a), _point_co(bm, b))
            for a, b in zip(path, path[1:])]


def crosses(bm, points, new, sight=None):
    """The cut from the last of ``points`` to ``new`` would cross the cut through ``points`` inside a face (points
    they share and a touch don't count)."""
    if len(points) < 2:
        return False
    earlier = _segments(bm, with_crossings(bm, points, sight))
    for faces, a, b in _segments(bm, with_crossings(bm, [points[-1], new], sight)):
        for others, c, d in earlier:
            for f in faces & others:
                eps = 1e-6 * (b - a).length * (d - c).length
                s0, s1 = (b - a).cross(c - a).dot(f.normal), (b - a).cross(d - a).dot(f.normal)
                s2, s3 = (d - c).cross(a - c).dot(f.normal), (d - c).cross(b - c).dot(f.normal)
                if min(abs(s0), abs(s1), abs(s2), abs(s3)) > eps and s0 * s1 < 0.0 and s2 * s3 < 0.0:
                    return True
    return False


# --- pure: a cut across faces between two points ---------------------------------------------------------

def _point_co(bm, point):
    if point[0] == 'VERT':
        return bm.verts[point[1]].co.copy()
    if point[0] == 'FACE':
        return Vector(point[2])
    e = bm.edges[point[1]]
    return e.verts[0].co.lerp(e.verts[1].co, point[2])


def _point_normal(bm, point):
    """The mean of the unit normals of the faces a cut point lies on."""
    faces = point_faces(bm, point)
    n = Vector()
    for f in faces:
        n += f.normal
    return n.normalized() if n.length > 1e-12 else n


def _plane_normals(bm, a, b, d):
    """Normals of the cut planes to try between points ``a`` and ``b`` (``d`` = b - a): the plane holds the line and
    the sum of the two points' normals; when that is along the line (opposite normals), a start face's normal."""
    out = []
    for n in [_point_normal(bm, a) + _point_normal(bm, b)] + [f.normal.copy() for f in point_faces(bm, a)]:
        m = d.cross(n)
        if m.length > 1e-9 * max(1.0, d.length * n.length):
            out.append(m.normalized())
    return out


def _walk(bm, a, b, S, m, eps):
    """Crossings of the plane (through ``S``, normal ``m``) on the way from point ``a`` to point ``b`` over the
    surface: [('EDGE', i, t) / ('VERT', i)] without the ends, the shortest of the ways found, or None."""
    target_faces = point_faces(bm, b)
    best = None

    def side(v):
        s = m.dot(v.co - S)
        return 0.0 if abs(s) <= eps else s

    def exits(face, entry):
        """Plane crossings on the boundary of ``face`` other than the element it was entered by."""
        out = []
        # an edge the plane only crosses is left behind; along an edge that lies in the plane the cut goes on
        behind = bm.edges[entry[1]].verts if entry[0] == 'EDGE' else ()
        if behind and all(side(v) == 0.0 for v in behind):
            behind = ()
        for v in face.verts:
            if side(v) == 0.0 and not (entry[0] == 'VERT' and entry[1] == v.index) and v not in behind:
                out.append(('VERT', v.index))
        for e in face.edges:
            if entry[0] == 'EDGE' and entry[1] == e.index:
                continue
            s0, s1 = side(e.verts[0]), side(e.verts[1])
            if s0 * s1 < 0.0:
                out.append(('EDGE', e.index, s0 / (s0 - s1)))
        return out

    def next_faces(face, point):
        if point[0] == 'EDGE':
            return [f for f in bm.edges[point[1]].link_faces if f is not face]
        return [f for f in bm.verts[point[1]].link_faces if f is not face]

    stack = [(f, a, [], 0.0, {f}) for f in point_faces(bm, a)]
    steps = 0
    while stack and steps < 20000:
        steps += 1
        face, entry, path, length, seen = stack.pop()
        here = _point_co(bm, entry)
        if face in target_faces:
            total = length + (here - _point_co(bm, b)).length
            if best is None or total < best[0] - 1e-9:
                best = (total, path)
            continue
        for x in exits(face, entry):
            step = length + (here - _point_co(bm, x)).length
            if best is not None and step >= best[0]:
                continue
            for f in next_faces(face, x):
                if f not in seen:
                    stack.append((f, x, path + [x], step, seen | {f}))
    return None if best is None else best[1]


def sight_lines(rv3d, ob):
    """``sight`` for ``across``: the direction of view at a local point of ``ob``."""
    inv = ob.matrix_world.inverted_safe()
    if rv3d.is_perspective:
        eye = inv @ rv3d.view_matrix.inverted_safe().translation
        return lambda co: co - eye
    along = inv.to_3x3() @ (rv3d.view_rotation @ Vector((0, 0, -1)))
    return lambda co: along


def across(bm, a, b, sight=None):
    """Like Maya: the points where a cut from point ``a`` to ``b`` crosses edges / passes vertices on the faces in
    between (an empty list when they share a face), or None when there is no such cut. With ``sight``
    (``sight_lines``) the cut is straight in the view; without a view it runs in the plane through both points that
    holds the sum of their normals."""
    if point_faces(bm, a) & point_faces(bm, b):
        return []
    S, E = _point_co(bm, a), _point_co(bm, b)
    d = E - S
    if d.length < 1e-12:
        return None
    eps = 1e-6 * max(1.0, d.length)
    if sight is not None:
        m = d.cross(sight(S))
        planes = [m.normalized()] if m.length > 1e-9 * d.length * sight(S).length else []
    else:
        planes = _plane_normals(bm, a, b, d)
    for m in planes:
        path = _walk(bm, a, b, S, m, eps)
        if path is not None:
            return path
    return None


def with_crossings(bm, points, sight=None):
    """``points`` with the crossings of every cut across faces put in between (see ``across``)."""
    out = []
    for p in points:
        if out:
            extra = across(bm, out[-1], p, sight)
            if extra:
                out += extra
        out.append(p)
    return out


def normalize(bm, point):
    """An edge point at an end is that vertex."""
    if point[0] == 'EDGE':
        e = bm.edges[point[1]]
        if point[2] <= END_T:
            return ('VERT', e.verts[0].index)
        if point[2] >= 1.0 - END_T:
            return ('VERT', e.verts[1].index)
    return point


def finished(bm, points):
    """The path Enter cuts, like Maya: nothing when the last point is inside a face; a first point inside a face is
    joined to the nearest corner of that face (points that only lead back to that corner are left out)."""
    points = [normalize(bm, p) for p in points]
    if not points or points[-1][0] == 'FACE':
        return []
    if points[0][0] == 'FACE':
        co = _point_co(bm, points[0])
        corner = ('VERT', min(bm.faces[points[0][1]].verts, key=lambda v: (v.co - co).length).index)
        first = next(i for i, p in enumerate(points) if p[0] != 'FACE')
        points = points[first:] if points[first] == corner else [corner] + points
    return points


def _inside(face, co):
    try:
        return bmesh.geometry.intersect_face_point(face, co)
    except (AttributeError, ValueError):
        return False


def _split_face(bm, a, b, coords):
    """Split the face shared by vertices ``a`` and ``b`` along a -> coords -> b. Returns the new edges (cut chain)."""
    if a is b:
        return []
    if not coords and bm.edges.get((a, b)) is not None:
        return []               # already joined (two points on the same edge)
    shared = [f for f in a.link_faces if b in f.verts]
    if not shared:
        return []
    probe = coords[0] if coords else (a.co + b.co) / 2
    face = next((f for f in shared if _inside(f, probe)), None)
    if face is None:
        face = min(shared, key=lambda f: (f.calc_center_median() - probe).length)
    before = set(face.verts)
    try:
        new_face, _loop = bmesh.utils.face_split(face, a, b, coords=[tuple(c) for c in coords])
    except ValueError:
        return []
    if new_face is None:
        return []
    created = [v for v in set(face.verts) | set(new_face.verts) if v not in before]
    chain = [a]
    for c in coords:
        if created:
            v = min(created, key=lambda v: (v.co - c).length)
            created.remove(v)
            chain.append(v)
    chain.append(b)
    out = []
    for x, y in zip(chain, chain[1:]):
        e = bm.edges.get((x, y))
        if e is not None:
            out.append(e)
    return out


def cut(bm, points, subdivisions=1, smoothing_angle=math.pi, mirrored=None):
    """Maya polySplit: cut ``bm`` along ``points`` (each ``('VERT', i)``, ``('EDGE', i, t)`` with t from
    ``edges[i].verts[0]``, or ``('FACE', i, local co)``). Consecutive vertex / edge points are joined across the face
    they share, or across the faces in between when they share none (``across``); face points in between become
    vertices inside that face; an edge point alone is a new vertex on that edge (see
    ``finished`` for a path that starts or ends inside a face). ``mirrored``: a second path on the same
    mesh (symmetry), cut together with the first. Returns the new cut edges."""
    bm.verts.ensure_lookup_table()
    bm.edges.ensure_lookup_table()
    bm.faces.ensure_lookup_table()
    paths = [with_crossings(bm, finished(bm, path))
             for path in ([points] + ([mirrored] if mirrored else []))]
    # resolve every element before the mesh changes (BMesh references survive the splits, indices don't matter)
    chains = {}           # original edge -> [(t, vert)] sorted, ends included

    def edge_vert(edge, t):
        chain = chains.setdefault(edge, [(0.0, edge.verts[0]), (1.0, edge.verts[1])])
        for tt, v in chain:
            if abs(tt - t) < 1e-6:
                return v
        for k in range(len(chain) - 1):
            (ta, va), (tb, vb) = chain[k], chain[k + 1]
            if ta < t < tb:
                e = bm.edges.get((va, vb))
                if e is None:
                    return None
                u = (t - ta) / (tb - ta)
                co = va.co.lerp(vb.co, u)
                _e, nv = bmesh.utils.edge_split(e, va, u)
                nv.co = co
                chain.insert(k + 1, (t, nv))
                return nv
        return None

    every = []            # per path: ('B', vert) / ('E', edge, t) / ('F', None, local co), all before any change
    for path in paths:
        resolved = []
        for p in path:
            if p[0] == 'VERT':
                resolved.append(('B', bm.verts[p[1]], None))
            elif p[0] == 'EDGE':
                resolved.append(('E', bm.edges[p[1]], p[2]))
            else:
                resolved.append(('F', None, Vector(p[2])))
        every.append(resolved)
    new_edges = []
    for resolved in every:
        verts = []        # boundary vertices in order, with the face coords that lead to them
        pending = []
        for kind, el, val in resolved:
            if kind == 'F':
                pending.append(val)
                continue
            v = el if kind == 'B' else edge_vert(el, val)
            if v is None:
                pending = []
                continue
            verts.append((v, pending))
            pending = []
        for (a, _c), (b, coords) in zip(verts, verts[1:]):
            new_edges += _split_face(bm, a, b, divided([a.co, *coords, b.co], subdivisions)[1:-1])
    for e in new_edges:
        if len(e.link_faces) == 2:
            e.smooth = e.calc_face_angle(0.0) <= smoothing_angle + 1e-6
    bm.verts.index_update()
    bm.edges.index_update()
    bm.faces.index_update()
    return new_edges


def divided(chain, subdivisions):
    """Maya Subdivisions: every segment of the cut chain split into ``subdivisions`` equal parts."""
    n = max(1, int(subdivisions))
    out = [chain[0].copy()]
    for a, b in zip(chain, chain[1:]):
        out += [a.lerp(b, k / n) for k in range(1, n)] + [b.copy()]
    return out


def loop(bm, edge_index, t, smoothing_angle=math.pi, mirror=None):
    """Maya Ctrl+click: an edge loop through the ring of ``edge_index`` at ``t`` (from its first vertex).
    ``mirror`` (multi_cut_mirror.Mirror, symmetry on): the mirrored loop too."""
    from . import multi_cut_mirror
    bm.edges.ensure_lookup_table()
    t = min(max(t, 0.001), 0.999)
    partner = multi_cut_mirror.loop_partner(bm, mirror, edge_index, t) if mirror is not None else None
    edges = mesh_tools.insert_loop(bm, bm.edges[edge_index], t)
    if partner is not None:
        edges += multi_cut_mirror.insert_partner(bm, partner, mirror.eps, mesh_tools.insert_loop)
    for e in edges:
        if len(e.link_faces) == 2:
            e.smooth = e.calc_face_angle(0.0) <= smoothing_angle + 1e-6
    bm.verts.index_update()
    bm.edges.index_update()
    bm.faces.index_update()
    return edges


def loop_segments(bm, edge_index, t):
    """Local-space segments of the loop ``loop`` would insert (Ctrl hover preview)."""
    bm.edges.ensure_lookup_table()
    edge = bm.edges[edge_index]
    ring = mesh_tools.edge_ring(edge, edge.verts[0], min(max(t, 0.001), 0.999))
    pos = {e: e.verts[0].co.lerp(e.verts[1].co, u) for e, u in ring.items()}
    segs, seen = [], set()
    for e in ring:
        for f in e.link_faces:
            if f in seen:
                continue
            others = [o for o in f.edges if o is not e and o in pos]
            if others:
                seen.add(f)
                segs.append((pos[e].copy(), pos[others[0]].copy()))
    return segs


def slice_mirrored(bm, plane_co, plane_no, faces_of, mirror=None, delete=False, extract=None, within=None):
    """``slice_mesh`` with the faces ``faces_of(bm)`` picks, then (``mirror``, symmetry on) again along the mirrored
    plane with the mirrored extract offset and extent. Returns the new cut edges."""
    edges = slice_mesh(bm, plane_co, plane_no, faces_of(bm), delete=delete, extract=extract, within=within)
    other = mirror.plane(plane_co, plane_no) if mirror is not None and mirror.matrix is not None else None
    if other is not None:
        ext = None if extract is None else mirror.matrix.to_3x3() @ extract
        edges = [e for e in edges if e.is_valid]
        there = None if within is None else (lambda co: within(mirror.matrix @ co))
        edges += slice_mesh(bm, other[0], other[1], faces_of(bm), delete=delete, extract=ext, within=there)
    return [e for e in edges if e.is_valid]


def _passed(edges, faces, plane_co, plane_no, within):
    """What a slice line of limited length cuts: (edges, faces), the faces where it passes at least two edges /
    corners at points ``within`` accepts, and the edges of theirs it crosses there."""
    def side(v):
        s = (v.co - plane_co).dot(plane_no)
        return 0.0 if abs(s) <= 1e-6 else s

    hit = {v for v in {v for f in faces for v in f.verts} if side(v) == 0.0 and within(v.co)}
    for e in edges:
        a, b = e.verts
        s0, s1 = side(a), side(b)
        if s0 * s1 < 0.0 and within(a.co.lerp(b.co, s0 / (s0 - s1))):
            hit.add(e)
    faces = [f for f in faces if sum(x in hit for x in (*f.verts, *f.edges)) >= 2]
    return [e for e in {e for f in faces for e in f.edges} if e in hit], faces


def slice_mesh(bm, plane_co, plane_no, faces=None, delete=False, extract=None, within=None):
    """Maya Slice Tool: cut ``faces`` (default every face) with a plane (local space). ``delete``: remove the faces on
    the plane's positive side; ``extract`` (local offset vector): split them off and move them. ``within`` (local
    point -> bool): how far the drawn line reaches; only the faces it passes are cut. Returns the new cut edges."""
    faces = [f for f in (faces if faces is not None else bm.faces) if f.is_valid]
    if not faces:
        return []
    edges = list({e for f in faces for e in f.edges})
    if within is not None:
        edges, faces = _passed(edges, faces, plane_co, plane_no, within)
        if not faces:
            return []
    verts = list({v for f in faces for v in f.verts})
    res = bmesh.ops.bisect_plane(bm, geom=verts + edges + faces, dist=1e-6, plane_co=plane_co, plane_no=plane_no)
    cut_edges = [e for e in res["geom_cut"] if isinstance(e, bmesh.types.BMEdge)]
    if delete or extract is not None:
        region = set(faces)
        for e in edges:
            region.update(e.link_faces)
        side = [f for f in region if f.is_valid and (f.calc_center_median() - plane_co).dot(plane_no) > 1e-7]
        if delete and side:
            bmesh.ops.delete(bm, geom=side, context='FACES')
            cut_edges = [e for e in cut_edges if e.is_valid]
        elif extract is not None and side:
            border = [e for e in cut_edges if e.is_valid]
            if border:
                bmesh.ops.split_edges(bm, edges=border)
            moved = {v for f in side if f.is_valid for v in f.verts}
            for v in moved:
                v.co += extract
    bm.verts.index_update()
    bm.edges.index_update()
    bm.faces.index_update()
    return [e for e in cut_edges if e.is_valid]


def complete(context, ob, points):
    """Enter / right-click in the tool: cut the edit mesh of ``ob`` along ``points`` with the tool's settings, and
    along their mirror too while symmetry is on. True when the mesh changed."""
    from . import multi_cut_mirror
    s = _settings(context)
    bm = bmesh.from_edit_mesh(ob.data)
    bm.verts.ensure_lookup_table()
    bm.edges.ensure_lookup_table()
    bm.faces.ensure_lookup_table()
    mirror = multi_cut_mirror.for_object(context, ob, bm)
    other = mirror.path([normalize(bm, p) for p in points]) if mirror is not None else None
    before = mesh_size(bm)
    cut(bm, points, s.subdivisions, math.radians(s.smoothing_angle), mirrored=other)
    bmesh.update_edit_mesh(ob.data)
    preselect.invalidate()
    return mesh_size(bm) != before


def mesh_size(bm):
    return len(bm.verts), len(bm.edges), len(bm.faces)


def slice_objects(context, objects, plane_of, within_of=None):
    """Slice the edit meshes of ``objects`` with the Slice Tool options. ``plane_of(ob)``: its plane in world space
    (point, unit normal); ``within_of(ob)``: how far the drawn line reaches on it (see ``slice_mesh``). True when a
    mesh changed."""
    from . import multi_cut_mirror, units
    s = _settings(context)
    rv3d = context.region_data
    view_dir = rv3d.view_rotation @ Vector((0, 0, -1)) if rv3d is not None else None
    changed = False
    for ob in objects:
        mw = ob.matrix_world
        inv = mw.inverted_safe()
        bm = bmesh.from_edit_mesh(ob.data)
        plane_co, plane_no = plane_of(ob)
        local_view = (inv.to_3x3() @ view_dir).normalized() if view_dir is not None else None

        def faces_of(bm, local_view=local_view):
            if s.ignore_backfaces and local_view is not None:
                return [f for f in bm.faces if not f.hide and f.normal.dot(local_view) < 0]
            return [f for f in bm.faces if not f.hide]
        extract = None
        if s.extract_faces:         # away from the slice: its normal, each scene axis times that axis' offset
            move = Vector([o * n for o, n in zip(s.extract_offset, plane_no)])
            extract = inv.to_3x3() @ (move * units.maya_unit(context.scene))
        # Delete Faces / Extract Faces need a whole side: they slice with the whole plane
        within = within_of(ob) if within_of is not None and not (s.delete_faces or s.extract_faces) else None
        before = mesh_size(bm)
        slice_mirrored(bm, inv @ plane_co, (mw.to_3x3().transposed() @ plane_no).normalized(), faces_of,
                       multi_cut_mirror.for_object(context, ob, bm), delete=s.delete_faces, extract=extract,
                       within=within)
        bmesh.update_edit_mesh(ob.data)
        changed = changed or mesh_size(bm) != before
    preselect.invalidate()
    return changed


def middle(ob):
    """The middle of the world-space bounding box of ``ob``'s edit mesh."""
    cos = [ob.matrix_world @ v.co for v in bmesh.from_edit_mesh(ob.data).verts]
    return Vector([(min(c[i] for c in cos) + max(c[i] for c in cos)) / 2 for i in range(3)])


# --- picking -------------------------------------------------------------------------------------------

def _ui_scale(context):
    return context.preferences.system.ui_scale or 1.0


def _occluded(cs, region, rv3d, p, xray):
    if xray:
        return False
    p2 = view3d_utils.location_3d_to_region_2d(region, rv3d, p)
    if p2 is None:
        return True
    o = view3d_utils.region_2d_to_origin_3d(region, rv3d, p2)
    d = p - o
    dist = d.length
    if dist < 1e-12:
        return False
    d /= dist
    for _ob, c in cs:
        h = c.ray(o, d)
        if h is not None and h[0] < dist * (1.0 - 1e-4) - 1e-6:
            return True
    return False


def ray_edge_t(region, rv3d, a, b, mouse):
    """Where the view ray under ``mouse`` passes the world segment a-b (0 at a)."""
    origin = view3d_utils.region_2d_to_origin_3d(region, rv3d, mouse)
    direction = view3d_utils.region_2d_to_vector_3d(region, rv3d, mouse)
    hit = geometry.intersect_line_line(a, b, origin, origin + direction)
    seg = b - a
    if hit is None or seg.length_squared < 1e-12:
        return 0.5
    return max(0.0, min(1.0, (hit[0] - a).dot(seg) / seg.length_squared))


def pick(context, region, rv3d, mouse, only=None, edges_only=False):
    """(object name, point) under ``mouse``: ``('VERT', i)``, ``('EDGE', i, t)`` or ``('FACE', i, local co)``,
    or None. ``only``: object name to look at. Select mode doesn't matter (Maya's Multi-Cut picks all three)."""
    import numpy as np
    cs = [(ob, c) for ob, c in preselect.caches(context) if only is None or ob.name == only]
    if not cs:
        return None
    xray = preselect._xray(context.space_data)
    scale = _ui_scale(context)
    persp = rv3d.perspective_matrix
    origin = view3d_utils.region_2d_to_origin_3d(region, rv3d, mouse)
    direction = view3d_utils.region_2d_to_vector_3d(region, rv3d, mouse)
    face_hit = None
    for ob, c in cs:
        h = c.ray(origin, direction)
        if h is not None and (face_hit is None or h[0] < face_hit[0]):
            face_hit = (h[0], ob, c, h[1])
    best = None
    for ob, c in cs:
        xy, front = preselect.project(c.co, persp, region.width, region.height)
        if not edges_only:
            i = preselect.pick_vert(xy, c.vok & front, mouse, VERT_PX * scale,
                                    lambda i, c=c: not _occluded(cs, region, rv3d, Vector(c.co[i]), xray))
            if i is not None:
                d = math.hypot(xy[i, 0] - mouse[0], xy[i, 1] - mouse[1])
                if best is None or best[0] != 'VERT' or d < best[1]:
                    best = ('VERT', d, ob, i)
    if best is not None:
        return best[2].name, ('VERT', best[3])
    for ob, c in cs:
        if not len(c.edges):
            continue
        xy, front = preselect.project(c.co, persp, region.width, region.height)
        ok = c.eok & front[c.edges[:, 0]] & front[c.edges[:, 1]]

        def vis(i, t, c=c):
            a, b = c.co[c.edges[i, 0]], c.co[c.edges[i, 1]]
            return not _occluded(cs, region, rv3d, Vector(a + (b - a) * t), xray)
        i = preselect.pick_edge(xy, c.edges, ok, mouse, EDGE_PX * scale, vis)
        if i is not None:
            d, _t = preselect.segment_distance(mouse, xy[c.edges[[i], 0]], xy[c.edges[[i], 1]])
            d = float(np.asarray(d)[0])
            if best is None or d < best[1]:
                best = ('EDGE', d, ob, i, c)
    if best is not None:
        _k, _d, ob, i, c = best
        a, b = Vector(c.co[c.edges[i, 0]]), Vector(c.co[c.edges[i, 1]])
        return ob.name, ('EDGE', i, ray_edge_t(region, rv3d, a, b, mouse))
    if face_hit is not None and not edges_only:
        dist, ob, c, fi = face_hit
        world = origin + direction.normalized() * dist
        return ob.name, ('FACE', fi, tuple(c.inv @ world))
    return None


SLICE_ANGLE_STEP = 10.0   # degrees: the screen angle steps of a slice dragged with Shift


def slice_end(start, end, shift):
    """The end of a slice line dragged from ``start`` to ``end`` (region pixels): with Shift its angle on screen is
    rounded to the nearest ``SLICE_ANGLE_STEP`` degrees, keeping its length."""
    if not shift:
        return end
    dx, dy = end[0] - start[0], end[1] - start[1]
    length = math.hypot(dx, dy)
    if length < 1e-9:
        return end
    step = math.radians(SLICE_ANGLE_STEP)
    angle = math.floor(math.atan2(dy, dx) / step + 0.5) * step
    return (start[0] + length * math.cos(angle), start[1] + length * math.sin(angle))


def snapped(point, step, shift):
    """An edge point snapped to the Snap Step % while Shift is held."""
    if shift and point is not None and point[0] == 'EDGE':
        return ('EDGE', point[1], mesh_tools.snap_factor(point[2], step))
    return point


def world_of(ob, point):
    bm = bmesh.from_edit_mesh(ob.data)
    mw = ob.matrix_world
    if point[0] == 'VERT':
        bm.verts.ensure_lookup_table()
        return mw @ bm.verts[point[1]].co
    if point[0] == 'EDGE':
        bm.edges.ensure_lookup_table()
        e = bm.edges[point[1]]
        return mw @ e.verts[0].co.lerp(e.verts[1].co, point[2])
    return mw @ Vector(point[2])


def placed_at(region, rv3d, ob, points, mouse, radius):
    """Index of the placed cut point nearest to ``mouse`` within ``radius`` pixels, or None."""
    best = None
    for i, p in enumerate(points):
        xy = view3d_utils.location_3d_to_region_2d(region, rv3d, world_of(ob, p))
        if xy is not None:
            d = math.hypot(xy[0] - mouse[0], xy[1] - mouse[1])
            if d < radius and (best is None or d < best[0]):
                best = (d, i)
    return None if best is None else best[1]


def slid(region, rv3d, ob, bm, start, mouse):
    """The edge point a drag from the edge / vertex point ``start`` gives: on its edge, or for a vertex on the edge
    that leaves it nearest to the mouse. None when there is none."""
    mw = ob.matrix_world
    if start[0] == 'EDGE':
        edges = [bm.edges[start[1]]]
    else:
        edges = [e for e in bm.verts[start[1]].link_edges if not e.hide]
    best = None
    for e in edges:
        a, b = mw @ e.verts[0].co, mw @ e.verts[1].co
        t = ray_edge_t(region, rv3d, a, b, mouse)
        xy = view3d_utils.location_3d_to_region_2d(region, rv3d, a.lerp(b, t))
        d = math.inf if xy is None else math.hypot(xy[0] - mouse[0], xy[1] - mouse[1])
        if best is None or d < best[0]:
            best = (d, ('EDGE', e.index, t))
    return None if best is None else best[1]


def line_extent(region, rv3d, a, b, matrix):
    """``within`` for ``slice_mesh``: a local point (``matrix`` = local to world) lies between the ends of the line
    drawn from ``a`` to ``b`` (region pixels)."""
    dx, dy = b[0] - a[0], b[1] - a[1]
    length2 = dx * dx + dy * dy

    def within(co):
        xy = view3d_utils.location_3d_to_region_2d(region, rv3d, matrix @ co)
        return xy is not None and 0.0 <= (xy[0] - a[0]) * dx + (xy[1] - a[1]) * dy <= length2
    return within


# --- live state (drawn by _draw) ---------------------------------------------------------------------

# "via": for each point, the crossings on the way to it from the point before (``route``)
STATE = {"ob": None, "points": [], "via": [], "hover_via": [], "hover": None, "hover_ok": True, "loop": None,
         "slice": None, "ctrl": False}


def reset_state():
    STATE.update(ob=None, points=[], via=[], hover_via=[], hover=None, hover_ok=True, loop=None, slice=None, ctrl=False)


def tool_active(context):
    return context.mode == 'EDIT_MESH' and preselect.tool_id(context) == TOOL


def _settings(context):
    return mesh_tools.settings(context)


def _update_hover(context, region, rv3d, mouse, ctrl, shift):
    s = _settings(context)
    STATE["ctrl"] = ctrl
    STATE["loop"] = None
    STATE["hover"] = None
    STATE["hover_ok"] = True
    if ctrl and not STATE["points"]:
        hit = pick(context, region, rv3d, mouse, edges_only=True)
        if hit is not None:
            name, p = hit
            t = mesh_tools.snap_factor(p[2], s.snap_step, inner=True) if shift else p[2]
            STATE["loop"] = (name, p[1], t)
        return
    hit = pick(context, region, rv3d, mouse, only=STATE["ob"])
    if hit is None:
        return
    name, p = hit
    p = snapped(p, s.snap_step, shift)
    ob = bpy.data.objects.get(name)
    if ob is None:
        return
    bm = bmesh.from_edit_mesh(ob.data)
    bm.verts.ensure_lookup_table()
    bm.edges.ensure_lookup_table()
    bm.faces.ensure_lookup_table()
    p = normalize(bm, p)
    STATE["hover"] = (name, p)
    sight = sight_lines(rv3d, ob)
    path = full_path(STATE["points"], STATE["via"])
    STATE["hover_ok"] = accepts(bm, path, p, sight)
    STATE["hover_via"] = (across(bm, path[-1], p, sight) or []) if path and STATE["hover_ok"] else []


# --- drawing --------------------------------------------------------------------------------------------

_handles = []


def _shader_lines(region, pts, rgb, px):
    if len(pts) < 2:
        return
    shader = gpu.shader.from_builtin('POLYLINE_UNIFORM_COLOR')
    shader.uniform_float("viewportSize", (region.width, region.height))
    shader.uniform_float("lineWidth", px)
    shader.uniform_float("color", (*rgb, 1.0))
    batch_for_shader(shader, 'LINES', {"pos": pts}).draw(shader)


def _shader_points(pts, rgb, px):
    if not pts:
        return
    shader = gpu.shader.from_builtin('POINT_UNIFORM_COLOR')
    gpu.state.point_size_set(px)
    shader.uniform_float("color", (*rgb, 1.0))
    batch_for_shader(shader, 'POINTS', {"pos": pts}).draw(shader)


_preview_mirror = {}


def _mirror_of(context, ob):
    """The symmetry Mirror for the preview, kept while the mesh and the symmetry state stay the same."""
    from . import multi_cut_mirror, symmetry
    sym = symmetry.state(context.scene)
    if not sym.on:
        return None
    bm = bmesh.from_edit_mesh(ob.data)
    key = (ob.name, id(bm), len(bm.verts), len(bm.edges), len(bm.faces), symmetry.mode_of(sym),
           tuple(tuple(r) for r in ob.matrix_world))
    if _preview_mirror.get("key") != key:
        _preview_mirror.clear()
        _preview_mirror.update(key=key, mirror=multi_cut_mirror.for_object(context, ob, bm))
    return _preview_mirror["mirror"]


def _mirrored_world(context, ob, points):
    """World positions of the mirrors of ``points`` (None where a point has no partner)."""
    mirror = _mirror_of(context, ob)
    if mirror is None:
        return None
    out = []
    for p in points:
        q = mirror.point(p)
        out.append(None if q is None else tuple(world_of(ob, q)))
    return out


def _draw_mirror(context, region, scale, ob, pts_points, hover):
    """The mirrored cut path and hover point (symmetry on)."""
    if ob is None:
        return
    points = list(pts_points) + ([hover] if hover is not None else [])
    if not points:
        return
    world = _mirrored_world(context, ob, points)
    if world is None:
        return
    done = world[:len(pts_points)]
    if None not in done and len(done) > 1:
        line = _mirrored_world(context, ob, full_path(pts_points, STATE["via"]))
        if line is not None and None not in line:
            _shader_lines(region, [q for a, b in zip(line, line[1:]) for q in (a, b)], POINT_RGB, LINE_PX * scale)
    if hover is not None and world[-1] is not None:
        if done and done[-1] is not None and STATE["hover_ok"]:
            line = _mirrored_world(context, ob, [pts_points[-1], *STATE["hover_via"], hover])
            if line is not None and None not in line:
                _shader_lines(region, [q for a, b in zip(line, line[1:]) for q in (a, b)], PREVIEW_RGB,
                              LINE_PX * scale)
        _shader_points([world[-1]], PREVIEW_RGB if STATE["hover_ok"] else REJECT_RGB, POINT_PX * scale)
    _shader_points([w for w in done if w is not None], POINT_RGB, POINT_PX * scale)


def _draw_view():
    context = bpy.context
    try:
        if not tool_active(context):
            return
        scale = _ui_scale(context)
        region = context.region
        gpu.state.blend_set('ALPHA')
        gpu.state.depth_test_set('NONE')
        if STATE["loop"] is not None:
            name, ei, t = STATE["loop"]
            ob = bpy.data.objects.get(name)
            if ob is not None:
                mw = ob.matrix_world
                bm = bmesh.from_edit_mesh(ob.data)
                segs = loop_segments(bm, ei, t)
                mirror = _mirror_of(context, ob)
                if mirror is not None:
                    q = mirror.point(('EDGE', ei, t))
                    if q is not None and not (q[1] == ei and abs(q[2] - t) < 1e-6):
                        segs = segs + loop_segments(bm, q[1], q[2])
                _shader_lines(region, [tuple(mw @ p) for s in segs for p in s], LOOP_RGB, LINE_PX * scale)
        ob = bpy.data.objects.get(STATE["ob"]) if STATE["ob"] else None
        pts = [tuple(world_of(ob, p)) for p in STATE["points"]] if ob is not None else []
        if len(pts) > 1:
            path = [tuple(world_of(ob, p)) for p in full_path(STATE["points"], STATE["via"])]
            _shader_lines(region, [q for a, b in zip(path, path[1:]) for q in (a, b)], POINT_RGB, LINE_PX * scale)
        hover = STATE["hover"]
        if hover is not None:
            hob = bpy.data.objects.get(hover[0])
            if hob is not None:
                hp = tuple(world_of(hob, hover[1]))
                rgb = PREVIEW_RGB if STATE["hover_ok"] else REJECT_RGB
                if pts and STATE["hover_ok"]:
                    path = [tuple(world_of(ob, p))
                            for p in [STATE["points"][-1], *STATE["hover_via"], hover[1]]]
                    _shader_lines(region, [q for a, b in zip(path, path[1:]) for q in (a, b)], PREVIEW_RGB,
                                  LINE_PX * scale)
                _shader_points([hp], rgb, POINT_PX * scale)
        _shader_points(pts, POINT_RGB, POINT_PX * scale)
        hob = bpy.data.objects.get(hover[0]) if hover is not None else None
        _draw_mirror(context, region, scale, ob or hob, STATE["points"] if ob is not None else [],
                     hover[1] if hover is not None and (ob is None or hob is ob) else None)
        gpu.state.blend_set('NONE')
    except (ReferenceError, AttributeError, IndexError, ValueError):
        pass


def _label_points():
    out = []
    hover = STATE["hover"]
    for name, p in ([(STATE["ob"], q) for q in STATE["points"][-1:]] if STATE["ob"] else []) + (
            [hover] if hover is not None else []):
        if p[0] == 'EDGE':
            out.append((name, p, f"{p[2] * 100:.0f}%"))
    if STATE["loop"] is not None:
        name, ei, t = STATE["loop"]
        out.append((name, ('EDGE', ei, t), f"{t * 100:.0f}%"))
    return out


def _draw_pixel():
    context = bpy.context
    try:
        if not tool_active(context):
            return
        import blf
        region, rv3d = context.region, context.region_data
        scale = _ui_scale(context)
        font = 0
        blf.size(font, 12 * scale)
        for name, p, text in _label_points():
            ob = bpy.data.objects.get(name)
            if ob is None:
                continue
            xy = view3d_utils.location_3d_to_region_2d(region, rv3d, world_of(ob, p))
            if xy is None:
                continue
            blf.color(font, *POINT_RGB, 1.0)
            blf.position(font, xy.x + 8 * scale, xy.y + 8 * scale, 0)
            blf.draw(font, text)
        sl = STATE["slice"]
        if sl is not None:
            shader = gpu.shader.from_builtin('POLYLINE_UNIFORM_COLOR')
            shader.uniform_float("viewportSize", (region.width, region.height))
            shader.uniform_float("lineWidth", LINE_PX * scale)
            shader.uniform_float("color", (*POINT_RGB, 1.0))
            batch_for_shader(shader, 'LINES', {"pos": [(*sl[0], 0.0), (*sl[1], 0.0)]}).draw(shader)
    except (ReferenceError, AttributeError, IndexError, ValueError):
        pass


def _redraw(context):
    if context.area is not None:
        context.area.tag_redraw()


# --- operators ------------------------------------------------------------------------------------------

def _view_ok(context):
    r = context.region
    return r is not None and r.type == 'WINDOW' and context.region_data is not None


class ALLSET_OT_multi_cut_hover(bpy.types.Operator):
    """Multi-Cut hover preview: the point / loop under the mouse (passes the event on)"""
    bl_idname = "allset.multi_cut_hover"
    bl_label = "Multi-Cut Preview"
    bl_options = {'INTERNAL'}

    @classmethod
    def poll(cls, context):
        return context.mode == 'EDIT_MESH'

    def invoke(self, context, event):
        if _view_ok(context) and not STATE["points"] and STATE["slice"] is None:
            ctrl = event.ctrl or (event.type in {'LEFT_CTRL', 'RIGHT_CTRL'} and event.value == 'PRESS')
            if event.type in {'LEFT_CTRL', 'RIGHT_CTRL'} and event.value == 'RELEASE':
                ctrl = False
            shift = event.shift or (event.type in {'LEFT_SHIFT', 'RIGHT_SHIFT'} and event.value == 'PRESS')
            if event.type in {'LEFT_SHIFT', 'RIGHT_SHIFT'} and event.value == 'RELEASE':
                shift = False
            try:
                _update_hover(context, context.region, context.region_data,
                              (event.mouse_region_x, event.mouse_region_y), ctrl, shift)
            except (ReferenceError, ValueError, IndexError):
                pass
            _redraw(context)
        return {'PASS_THROUGH'}


class ALLSET_OT_multi_cut(bpy.types.Operator):
    """Maya Multi-Cut: click edges / faces / vertices to place cut points, Enter or right-click to cut.
    Ctrl+click = edge loop, Shift = Snap Step %, Backspace = remove the last point, drag from off the mesh = slice"""
    bl_idname = "allset.multi_cut"
    bl_label = "Multi-Cut"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return context.mode == 'EDIT_MESH' and context.area is not None and context.area.type == 'VIEW_3D'

    # -- helpers
    def _ob(self):
        return bpy.data.objects.get(STATE["ob"]) if STATE["ob"] else None

    def _bm(self, name):
        ob = bpy.data.objects.get(name)
        bm = bmesh.from_edit_mesh(ob.data)
        bm.verts.ensure_lookup_table()
        bm.edges.ensure_lookup_table()
        bm.faces.ensure_lookup_table()
        return ob, bm

    def _mouse(self, event):
        return (event.mouse_region_x, event.mouse_region_y)

    def _add_point(self, context, hit, shift):
        name, p = hit
        if STATE["ob"] is not None and name != STATE["ob"]:
            return False
        ob, bm = self._bm(name)
        p = normalize(bm, snapped(p, _settings(context).snap_step, shift))
        via = route(bm, [*STATE["points"], p], [*STATE["via"], None], sight_lines(context.region_data, ob))
        if via is None:
            if STATE["points"]:
                self.report({'WARNING'}, "Multi-Cut: the cut can't reach this point from the last point")
            return False
        STATE["ob"] = name
        STATE["points"].append(p)
        STATE["via"] = via
        return True

    def _complete(self, context):
        ob = self._ob()
        points = full_path(STATE["points"], STATE["via"])
        if ob is None or not points:
            return False
        return complete(context, ob, points)

    def _remember(self):
        """Before a click / drag changes the points: what Ctrl+Z goes back to."""
        self._undo.append((STATE["ob"], list(STATE["points"]), list(STATE["via"])))
        self._redo.clear()

    def _step(self, back):
        """Undo / redo on the placed points. False when there is nothing to take back / redo."""
        source, target = (self._undo, self._redo) if back else (self._redo, self._undo)
        if not source:
            return False
        target.append((STATE["ob"], list(STATE["points"]), list(STATE["via"])))
        STATE["ob"], STATE["points"], STATE["via"] = source.pop()
        STATE["hover"] = None
        return True

    def _press_at(self, context, mouse, shift):
        """A press on the mesh: take the placed point under the mouse, or place a new one there. False when the mouse
        is off the mesh or no point can go there."""
        region, rv3d = context.region, context.region_data
        points = STATE["points"]
        self._press = mouse
        self._moved = False
        if points:
            ob, _bm = self._bm(STATE["ob"])
            k = placed_at(region, rv3d, ob, points, mouse, PLACED_PX * _ui_scale(context))
            if k is not None and (k > 0 or points[0][0] == 'FACE'):
                self._drag, self._start, self._new = k, points[k], False
                return True
            if k == 0:              # the edge / vertex point the cut starts with: close the cut there
                return len(points) > 1 and self._place(context, (STATE["ob"], points[0]), False)
        hit = pick(context, region, rv3d, mouse, only=STATE["ob"])
        return hit is not None and self._place(context, hit, shift)

    def _middle_at(self, context, mouse):
        """A middle press while points are placed: hold the one under the mouse (the first one too). False elsewhere."""
        ob, _bm = self._bm(STATE["ob"])
        k = placed_at(context.region, context.region_data, ob, STATE["points"], mouse, PLACED_PX * _ui_scale(context))
        if k is None:
            return False
        self._press, self._moved = mouse, False
        self._drag, self._start, self._new = k, STATE["points"][k], False
        return True

    def _place(self, context, hit, shift):
        self._remember()
        if not self._add_point(context, hit, shift):
            self._undo.pop()
            return False
        self._drag, self._start, self._new = len(STATE["points"]) - 1, STATE["points"][-1], True
        return True

    def _drag_point(self, context, mouse, shift):
        """The held point follows the mouse: an edge point along its edge, a vertex along the edges that leave it, a
        face point anywhere on the mesh. It stays where it was when the cut can't run through the new place."""
        region, rv3d = context.region, context.region_data
        ob, bm = self._bm(STATE["ob"])
        if not self._moved:
            far = math.hypot(mouse[0] - self._press[0], mouse[1] - self._press[1])
            if far == 0.0 or (self._start[0] == 'VERT' and far <= SLICE_PX * _ui_scale(context)):
                return
        if self._start[0] == 'FACE':
            hit = pick(context, region, rv3d, mouse, only=STATE["ob"])
            q = None if hit is None else hit[1]
        else:
            q = slid(region, rv3d, ob, bm, self._start, mouse)
        if q is None:
            return
        q = normalize(bm, snapped(q, _settings(context).snap_step, shift))
        trial = list(STATE["points"])
        trial[self._drag] = q
        # the way to the moved point and on from it is found again, the rest stays as it was clicked
        via = [None if i in {self._drag, self._drag + 1} else v for i, v in enumerate(STATE["via"])]
        via = route(bm, trial, via, sight_lines(rv3d, ob))
        if via is None:
            return
        if not self._moved and not self._new:
            self._remember()
        self._moved = True
        STATE["points"], STATE["via"] = trial, via

    def _end(self, context, result):
        reset_state()
        _redraw(context)
        context.workspace.status_text_set(None)
        return result

    def _status(self, context):
        context.workspace.status_text_set(
            "Multi-Cut: click edges / faces to place points, Enter or right-click to cut, Backspace: remove the "
            "last point, Shift: Snap Step, Ctrl+click: edge loop, Esc: cancel")

    # -- slice
    def _slice(self, context, a, b):
        """Slice the meshes in edit mode along the line from ``a`` to ``b`` (region pixels)."""
        region, rv3d = context.region, context.region_data
        obs = [o for o in context.objects_in_mode_unique_data if o.type == 'MESH']
        if not obs:
            return False
        depth = obs[0].matrix_world.translation
        pa = view3d_utils.region_2d_to_location_3d(region, rv3d, a, depth)
        pb = view3d_utils.region_2d_to_location_3d(region, rv3d, b, depth)
        view = view3d_utils.region_2d_to_vector_3d(region, rv3d, ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2))
        n = (pb - pa).cross(view)
        if n.length < 1e-9:
            return False
        plane = pa, n.normalized()
        return slice_objects(context, obs, lambda ob: plane,
                             lambda ob: line_extent(region, rv3d, a, b, ob.matrix_world))

    # -- invoke / modal
    def invoke(self, context, event):
        if not _view_ok(context):
            return {'PASS_THROUGH'}
        if event.alt:
            return {'PASS_THROUGH'}      # Maya Alt+drag = navigation
        reset_state()
        if event.ctrl:
            # Ctrl+click / Ctrl+Shift+click / Ctrl+MMB are allset.multicut_loop items ahead of this one in the tool
            # keymap (their own undo step + Adjust Last Operation Position); off an edge they pass through to here.
            return {'PASS_THROUGH'}
        self._undo, self._redo, self._size = [], [], None
        self._button = event.type
        mouse = self._mouse(event)
        if event.type == 'MIDDLEMOUSE':
            from ..ui import in_view
            if not in_view.plain_middle_free(context, event):
                return {'PASS_THROUGH'}      # the In-View Editor's drag, the emulated Alt drag
            hit = pick(context, context.region, context.region_data, mouse)
            if hit is not None and hit[1][0] != 'FACE':
                return {'CANCELLED'}         # on an edge / vertex a middle drag does nothing
            self._press, self._state = mouse, 'PRESS'
        else:
            self._state = 'DRAG' if self._press_at(context, mouse, event.shift) else 'PRESS'
        context.window_manager.modal_handler_add(self)
        self._status(context)
        _redraw(context)
        return {'RUNNING_MODAL'}

    def _other_region(self, context, event):
        """The mouse is over another region (Tool Settings, Tool Box, another editor)."""
        x, y = event.mouse_x, event.mouse_y

        def over(o):
            return o.x <= x < o.x + o.width and o.y <= y < o.y + o.height
        return not over(context.region) or any(
            o.type != 'WINDOW' and o.width > 1 and o.height > 1 and over(o) for o in context.area.regions)

    def modal(self, context, event):
        ob = self._ob()
        if STATE["points"] and ob is not None and context.mode == 'EDIT_MESH' and ob.mode == 'EDIT':
            size = mesh_size(bmesh.from_edit_mesh(ob.data))
            if self._size is None:
                self._size = size
            elif self._size != size:            # another command changed the mesh: the points mean nothing now
                return self._end(context, {'CANCELLED', 'PASS_THROUGH'})
            if not tool_active(context):        # another tool completes the cut
                done = self._complete(context)
                return self._end(context, {'FINISHED' if done else 'CANCELLED', 'PASS_THROUGH'})
        if not tool_active(context) or not _view_ok(context):
            return self._end(context, {'CANCELLED'})
        mouse = self._mouse(event)
        region, rv3d = context.region, context.region_data
        moving = event.type in {'MOUSEMOVE', 'INBETWEEN_MOUSEMOVE'}
        state = self._state

        if state == 'PRESS':
            if moving and math.hypot(mouse[0] - self._press[0], mouse[1] - self._press[1]) > SLICE_PX * _ui_scale(
                    context):
                self._state = 'SLICE'
                self._slice_mouse = mouse
                STATE["slice"] = (self._press, slice_end(self._press, mouse, event.shift))
                _redraw(context)
            elif event.type == self._button and event.value == 'RELEASE':
                return self._end(context, {'CANCELLED'})
            return {'RUNNING_MODAL'}

        if state == 'SLICE':
            if moving:
                self._slice_mouse = mouse
            shift_key = event.type in {'LEFT_SHIFT', 'RIGHT_SHIFT'}
            if moving or shift_key:
                shift = event.value == 'PRESS' if shift_key else event.shift
                STATE["slice"] = (self._press, slice_end(self._press, self._slice_mouse, shift))
                _redraw(context)
            elif event.type == self._button and event.value == 'RELEASE':
                ok = self._slice(context, self._press, slice_end(self._press, mouse, event.shift))
                return self._end(context, {'FINISHED'} if ok else {'CANCELLED'})
            elif event.type in {'ESC', 'RIGHTMOUSE'} and event.value == 'PRESS':
                return self._end(context, {'CANCELLED'})
            return {'RUNNING_MODAL'}

        if state == 'DRAG':
            if moving:
                self._drag_point(context, mouse, event.shift)
                _redraw(context)
            elif event.type == self._button and event.value == 'RELEASE':
                self._state = 'POINTS'
            return {'RUNNING_MODAL'}

        # POINTS: waiting for the next point / completion
        if moving:
            try:
                _update_hover(context, region, rv3d, mouse, False, event.shift)
            except (ReferenceError, ValueError, IndexError):
                pass
            _redraw(context)
            return {'RUNNING_MODAL'}
        if event.value == 'PRESS' and event.type in {'RET', 'NUMPAD_ENTER', 'RIGHTMOUSE'}:
            ok = self._complete(context)
            return self._end(context, {'FINISHED'} if ok else {'CANCELLED'})
        if event.value == 'PRESS' and event.type in {'BACK_SPACE', 'DEL'}:
            if STATE["points"]:
                self._remember()
                STATE["points"].pop()
                STATE["via"].pop()
            if not STATE["points"]:
                STATE["ob"] = None
            _redraw(context)
            return {'RUNNING_MODAL'}
        if event.value == 'PRESS' and event.type == 'ESC':
            return self._end(context, {'CANCELLED'})
        if event.value == 'PRESS' and not event.alt and (
                event.type == 'Z' or (event.type == 'Y' and (event.ctrl or event.oskey))):
            # Maya undo (Z, Ctrl+Z) and redo (Shift+Z, Ctrl+Y) go through the points, then the commands before them
            back = event.type == 'Z' and not event.shift
            if not self._step(back) and back:
                return self._end(context, {'CANCELLED', 'PASS_THROUGH'})
            _redraw(context)
            return {'RUNNING_MODAL'}
        if event.type == 'LEFTMOUSE' and event.value == 'PRESS' and not event.alt:
            if self._other_region(context, event):
                return {'PASS_THROUGH'}
            self._button = event.type
            if self._press_at(context, mouse, event.shift):
                STATE["hover"] = None
                self._state = 'DRAG'
            _redraw(context)
            return {'RUNNING_MODAL'}
        if event.type == 'LEFTMOUSE' and event.value == 'RELEASE' and not event.alt:
            return {'RUNNING_MODAL'}
        if event.type == 'MIDDLEMOUSE' and event.value == 'PRESS' and not (
                event.shift or event.alt or event.ctrl or self._other_region(context, event)):
            from ..ui import in_view
            if in_view.plain_middle_free(context, event):
                # never passed on: the tool's own middle press would start anew and drop the placed points
                if STATE["points"]:
                    state = 'DRAG' if self._middle_at(context, mouse) else None
                else:
                    hit = pick(context, region, rv3d, mouse)
                    state = 'PRESS' if hit is None or hit[1][0] == 'FACE' else None
                    self._press = mouse
                if state:
                    self._button, self._state = event.type, state
                    STATE["hover"] = None
                    _redraw(context)
                return {'RUNNING_MODAL'}
        return {'PASS_THROUGH'}     # navigation (Alt+drag, wheel), view keys


class ALLSET_OT_multi_cut_exit(bpy.types.Operator):
    """Leave the Multi-Cut tool for the Select tool (Maya Esc / Q in the tool)"""
    bl_idname = "allset.multi_cut_exit"
    bl_label = "Exit Multi-Cut"
    bl_options = {'INTERNAL'}

    @classmethod
    def poll(cls, context):
        return tool_active(context)

    def execute(self, context):
        reset_state()
        bpy.ops.wm.tool_set_by_id(name="builtin.select_box", space_type='VIEW_3D')
        return {'FINISHED'}


class ALLSET_OT_multi_cut_slice_plane(bpy.types.Operator):
    """Slice the mesh through its middle along this world plane, with the Slice Tool options"""
    bl_idname = "allset.multi_cut_slice_plane"
    bl_label = "Slice Along Plane"
    bl_options = {'REGISTER', 'UNDO'}

    plane: bpy.props.EnumProperty(
        name="Slice Along Plane", default='YZ',
        items=(('YZ', "YZ", ""), ('ZX', "ZX", ""), ('XY', "XY", "")))

    @classmethod
    def poll(cls, context):
        return context.mode == 'EDIT_MESH'

    def execute(self, context):
        reset_state()
        obs = [o for o in context.objects_in_mode_unique_data
               if o.type == 'MESH' and len(bmesh.from_edit_mesh(o.data).verts)]
        normal = -PLANE_NORMALS[self.plane]         # Delete / Extract Faces take the negative side of the axis
        return {'FINISHED'} if slice_objects(context, obs, lambda ob: (middle(ob), normal)) else {'CANCELLED'}


class ALLSET_OT_multi_cut_reset(bpy.types.Operator):
    """Reset the Multi-Cut options to their default values, like Maya (Tool Settings > Reset Tool)"""
    bl_idname = "allset.multi_cut_reset"
    bl_label = "Reset Multi-Cut"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        reset_settings(_settings(context))
        return {'FINISHED'}


SETTINGS = ("snap_step", "smoothing_angle", "edge_flow", "edge_flow_adjust", "subdivisions", "ignore_backfaces",
            "delete_faces", "extract_faces", "extract_offset")


def reset_settings(s):
    for name in SETTINGS:
        s.property_unset(name)


classes = (ALLSET_OT_multi_cut_hover, ALLSET_OT_multi_cut, ALLSET_OT_multi_cut_exit, ALLSET_OT_multi_cut_slice_plane,
           ALLSET_OT_multi_cut_reset)


def register_handlers():
    if not _handles:
        _handles.append(bpy.types.SpaceView3D.draw_handler_add(_draw_view, (), 'WINDOW', 'POST_VIEW'))
        _handles.append(bpy.types.SpaceView3D.draw_handler_add(_draw_pixel, (), 'WINDOW', 'POST_PIXEL'))


def unregister_handlers():
    from . import multi_cut_mirror
    while _handles:
        bpy.types.SpaceView3D.draw_handler_remove(_handles.pop(), 'WINDOW')
    reset_state()
    _preview_mirror.clear()
    multi_cut_mirror.clear()
