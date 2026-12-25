# SPDX-License-Identifier: GPL-3.0-or-later
"""Maya ikRPsolver on chains of four joints or more (no bpy: plain 3x3 rotation maths).

Maya 2026 solves such a chain the same way on every evaluation, from the joints' preferred angles (the start joint's
too); the Rotate values the joints have when the handle moves play no part:

- B = the chain with every joint at its preferred angle; s = the start joint, d0 = |end joint - s| in B,
  d = |goal - s|.
- Goal nearer than d0: each in-between joint's Rotate X / Y / Z = its preferred angle + t * g, where g is minus the
  change of |end joint - s| per unit of that Rotate channel in B (the start joint stays as in B), and t is the
  smallest t > 0 at which |end joint - s| = d. Where |end joint - s| along that line stops getting shorter before d,
  the chain goes on from its shortest point along g taken there.
- Goal farther than d0: every in-between joint's Rotate values go from the preferred angles toward a straight pose
  of the chain by the same fraction; at full length (and beyond) the chain is straight.
- Then the whole chain turns about s so that the end joint points at the goal and the plane normal of the chain at
  its preferred angles (start -> end in B crossed with the pole vector Maya would give a new handle there, see
  ``ik_rp.default_pole_vector``) goes onto the normal of the solve plane (start -> goal crossed with the pole vector,
  turned about start -> goal by Twist), both taken across the start -> end line.
"""

import math

import numpy as np

_AXIS = {"X": 0, "Y": 1, "Z": 2}


def _rot_axis(k, a):
    c, s = math.cos(a), math.sin(a)
    if k == 0:
        return np.array(((1.0, 0.0, 0.0), (0.0, c, -s), (0.0, s, c)))
    if k == 1:
        return np.array(((c, 0.0, s), (0.0, 1.0, 0.0), (-s, 0.0, c)))
    return np.array(((c, -s, 0.0), (s, c, 0.0), (0.0, 0.0, 1.0)))


def euler_matrix(r, order):
    """Rotation of Rotate values ``r`` (radians, X Y Z) in rotate order ``order`` ('XYZ' turns about X first)."""
    m = np.eye(3)
    for ch in order:
        k = _AXIS[ch]
        m = _rot_axis(k, r[k]) @ m
    return m


def euler_of(m, order):
    """Rotate values (X Y Z, radians) of rotation ``m`` in ``order`` (the inverse of ``euler_matrix``)."""
    a, b, c = (_AXIS[ch] for ch in order)
    parity = 1.0 if (b - a) % 3 == 1 else -1.0
    sb = max(-1.0, min(1.0, -parity * m[c][a]))
    r = [0.0, 0.0, 0.0]
    r[b] = math.asin(sb)
    r[a] = math.atan2(parity * m[c][b], m[c][c])
    r[c] = math.atan2(parity * m[b][a], m[a][a])
    return np.array(r)


def _unit(v):
    n = float(np.linalg.norm(v))
    return v / n if n > 1e-300 else v * 0.0


def _across(v, u):
    return v - u * float(np.dot(v, u))


def axis_angle(axis, angle):
    k = _unit(np.asarray(axis, float))
    kx = np.array(((0.0, -k[2], k[1]), (k[2], 0.0, -k[0]), (-k[1], k[0], 0.0)))
    return np.eye(3) + math.sin(angle) * kx + (1.0 - math.cos(angle)) * (kx @ kx)


def _shortest(a, b):
    """The smallest rotation taking direction ``a`` onto ``b``."""
    a, b = _unit(a), _unit(b)
    v = np.cross(a, b)
    s = float(np.linalg.norm(v))
    c = float(np.dot(a, b))
    if s < 1e-15:
        if c > 0.0:
            return np.eye(3)
        p = np.cross(a, (1.0, 0.0, 0.0))
        if np.linalg.norm(p) < 1e-6:
            p = np.cross(a, (0.0, 1.0, 0.0))
        return axis_angle(p, math.pi)
    return axis_angle(v / s, math.atan2(s, c))


class Chain:
    """A joint chain: ``parent`` = world rotation the start joint's jointOrient sits in, ``start`` = the start
    joint's world position, ``orients[j]`` = joint j's jointOrient (3x3, in its parent joint's frame; the start
    joint's in ``parent``), ``offsets[j]`` (j >= 1) = joint j's position in joint j - 1's frame, ``offsets[m]`` = the
    end joint's in the last one's, ``orders[j]`` = rotate order, ``preferred[j]`` = preferred angle (Rotate X Y Z,
    radians). Joints 0 .. m - 1 turn; the end joint (m) is a position."""

    def __init__(self, parent, start, orients, offsets, orders, preferred):
        self.parent = np.asarray(parent, float)
        self.start = np.asarray(start, float)
        self.jo = [np.asarray(m, float) for m in orients]
        self.t = [None] + [np.asarray(v, float) for v in offsets[1:]]
        self.orders = list(orders)
        self.m = len(self.jo)
        self.base = [np.asarray(p, float) for p in preferred]
        self.base_mats = [euler_matrix(r, o) for r, o in zip(self.base, self.orders)]
        self._grad = None
        self._straight = None

    # --- forward kinematics ------------------------------------------------------------------------------------
    def frames(self, mats):
        """World frames of joints 0 .. m - 1 and positions of joints 0 .. m, every joint turned by ``mats``."""
        f = self.parent @ self.jo[0] @ mats[0]
        frames, pts = [f], [self.start.copy()]
        for j in range(1, self.m):
            pts.append(pts[-1] + frames[-1] @ self.t[j])
            frames.append(frames[-1] @ self.jo[j] @ mats[j])
        pts.append(pts[-1] + frames[-1] @ self.t[self.m])
        return frames, pts

    def _reach(self, mats):
        _f, pts = self.frames(mats)
        return float(np.linalg.norm(pts[-1] - pts[0]))

    def base_points(self):
        return self.frames(self.base_mats)[1]

    def full_length(self):
        return float(sum(np.linalg.norm(v) for v in self.t[1:]))

    # --- nearer goals: along minus the gradient of the reach, Rotate channels of the in-between joints ------------
    def _gradient(self, rot):
        """Minus the change of the reach per radian of each in-between joint's Rotate X / Y / Z at Rotate ``rot``."""
        mats = [euler_matrix(r, o) for r, o in zip(rot, self.orders)]
        g = [np.zeros(3) for _ in range(self.m)]
        h = 1e-6
        for j in range(1, self.m):
            for k in range(3):
                for sign in (1.0, -1.0):
                    r = rot[j].copy()
                    r[k] += sign * h
                    mm = list(mats)
                    mm[j] = euler_matrix(r, self.orders[j])
                    g[j][k] -= sign * self._reach(mm) / (2.0 * h)
        return g

    def _along(self, rot, g, t):
        return [rot[j] + t * g[j] for j in range(self.m)]

    def _line(self, rot, g, d):
        """(t, reached) on the line ``rot`` + t ``g``: the first t > 0 with reach d, else the t of the shortest
        reach (reached False)."""
        size = max(float(np.max(np.abs(np.concatenate(g[1:])))) if self.m > 1 else 0.0, 1e-12)
        step = math.radians(1.0) / size
        reach = lambda t: self._reach([euler_matrix(r, o) for r, o in zip(self._along(rot, g, t), self.orders)])
        t0, r0 = 0.0, reach(0.0)
        if r0 <= d:
            return 0.0, True
        limit = 4.0 * math.pi / size
        while t0 < limit:
            t1 = t0 + step
            r1 = reach(t1)
            if r1 <= d:
                lo, hi = t0, t1
                for _ in range(60):
                    mid = 0.5 * (lo + hi)
                    if reach(mid) > d:
                        lo = mid
                    else:
                        hi = mid
                return 0.5 * (lo + hi), True
            if r1 > r0:                 # past the shortest reach: golden section between t0 - step and t1
                lo, hi = max(0.0, t0 - step), t1
                for _ in range(60):
                    a = lo + (hi - lo) * 0.381966
                    b = lo + (hi - lo) * 0.618034
                    if reach(a) < reach(b):
                        hi = b
                    else:
                        lo = a
                return 0.5 * (lo + hi), False
            t0, r0 = t1, r1
        return t0, False

    def nearer(self, d):
        rot = [r.copy() for r in self.base]
        if self._grad is None:
            self._grad = self._gradient(rot)
        g = self._grad
        for _stage in range(4):
            if all(float(np.max(np.abs(x))) < 1e-7 * max(self.full_length(), 1e-12) for x in g[1:]):
                break                   # a straight chain: nothing bends it shorter
            t, reached = self._line(rot, g, d)
            rot = self._along(rot, g, t)
            if reached:
                break
            g = self._gradient(rot)
        return [euler_matrix(r, o) for r, o in zip(rot, self.orders)]

    # --- farther goals: toward straight by the same fraction ------------------------------------------------------
    def _straight_rotate(self):
        """Rotate values of the in-between joints at which the chain is straight: from the preferred angles, steps
        that each change the Rotate channels as little as they can for the reach they add, until the reach is the
        chain's length."""
        if self._straight is None:
            full = self.full_length()
            x = np.concatenate(self.base[1:]) if self.m > 1 else np.zeros(0)

            def reach(v):
                rot = [self.base[0]] + [v[3 * i:3 * i + 3] for i in range(self.m - 1)]
                return self._reach([euler_matrix(r, o) for r, o in zip(rot, self.orders)])

            h = 1e-7
            best, best_res = x, None
            for _ in range(100):
                res = full - reach(x)
                if best_res is None or res < best_res:
                    best, best_res = x, res
                if res < 1e-11 * max(full, 1e-12):
                    break
                g = np.zeros_like(x)
                for k in range(len(x)):
                    e = np.zeros_like(x)
                    e[k] = h
                    g[k] = (reach(x + e) - reach(x - e)) / (2.0 * h)
                gg = float(np.dot(g, g))
                if gg < 1e-30:
                    break
                x = x + g * (res / gg)
            x = best
            self._straight = [self.base[0]] + [x[3 * i:3 * i + 3] for i in range(self.m - 1)]
        return self._straight

    def _toward_straight(self, f):
        rs = self._straight_rotate()
        return [euler_matrix(self.base[j] + f * (rs[j] - self.base[j]), self.orders[j]) for j in range(self.m)]

    def farther(self, d):
        top = self._reach(self._toward_straight(1.0))
        if d >= top:
            return self._toward_straight(1.0)
        lo, hi = 0.0, 1.0
        for _ in range(60):
            mid = 0.5 * (lo + hi)
            if self._reach(self._toward_straight(mid)) < d:
                lo = mid
            else:
                hi = mid
        return self._toward_straight(0.5 * (lo + hi))

    # --- the whole solve ----------------------------------------------------------------------------------------
    def solve(self, goal, pole, pole_ref, twist=0.0):
        """World frames of joints 0 .. m - 1 (and positions 0 .. m) for the handle at ``goal`` with pole vector
        ``pole`` (world), Twist ``twist`` (radians); ``pole_ref`` = the pole vector a new handle would get on the
        chain at its preferred angles (``base_points``)."""
        goal = np.asarray(goal, float)
        base_pts = self.base_points()
        s = self.start
        d0 = float(np.linalg.norm(base_pts[-1] - s))
        d = float(np.linalg.norm(goal - s))
        if d < 1e-12 or d0 < 1e-12:
            return self.frames(self.base_mats)
        mats = self.nearer(d) if d < d0 else self.farther(d)
        frames, pts = self.frames(mats)
        u_s = _unit(pts[-1] - s)
        u_g = (goal - s) / d
        u_0 = _unit(base_pts[-1] - s)
        pole = np.asarray(pole, float)
        if abs(twist) > 1e-12:
            pole = axis_angle(u_g, twist) @ pole
        n1 = _across(np.cross(u_0, np.asarray(pole_ref, float)), u_s)
        n2 = _across(np.cross(u_g, pole), u_g)
        if np.linalg.norm(n1) < 1e-9 or np.linalg.norm(n2) < 1e-9:
            turn = _shortest(u_s, u_g)
        else:
            n1, n2 = _unit(n1), _unit(n2)
            a = np.column_stack((u_s, n1, np.cross(u_s, n1)))
            b = np.column_stack((u_g, n2, np.cross(u_g, n2)))
            turn = b @ a.T
        return [turn @ f for f in frames], [s + turn @ (p - s) for p in pts]
