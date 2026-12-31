"""Tests for the independent self-intersection count."""

from __future__ import annotations

import importlib.util
import itertools
import random
import unittest

import fixtures
import self_intersection as si

BASE = ((0, 0, 0), (10, 0, 0), (0, 10, 0))


class Predicate(unittest.TestCase):
    def check(self, other, expected: bool):
        for a in itertools.permutations(BASE):
            for b in itertools.permutations(other):
                self.assertEqual(si.triangles_meet(a, b), expected, (a, b))
                self.assertEqual(si.triangles_meet(b, a), expected, (b, a))

    def test_known_configurations(self):
        self.check(((2, 2, -5), (3, 3, 5), (2, 3, 5)), True)       # crosses the interior
        self.check(((2, 2, 0), (3, 3, 5), (2, 3, 5)), True)        # one point touches the face
        self.check(((5, 0, -5), (5, 0, 5), (5, -9, 0)), True)      # touches an edge
        self.check(((2, 2, 1), (3, 3, 5), (2, 3, 5)), False)       # one unit above
        self.check(((20, 20, -5), (21, 20, 5), (20, 21, 5)), False)  # crosses the plane elsewhere
        self.check(((1, 1, 0), (2, 1, 0), (1, 2, 0)), True)        # coplanar and contained
        self.check(((6, 6, 0), (9, 9, 0), (6, 9, 0)), False)       # coplanar and separate
        self.check(((5, 5, 0), (9, 9, 0), (6, 9, 0)), True)        # coplanar, touches the hypotenuse

    def test_random_integer_triangles_against_separating_axes(self):
        """The separating axis theorem is a third formulation, used only here."""
        def separated(a, b) -> bool:
            edges = lambda t: [[q - p for p, q in zip(t[i - 1], t[i])] for i in range(3)]
            cross = lambda u, v: (u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0])
            na, nb = si.normal(a), si.normal(b)
            axes = [na, nb] + [cross(u, v) for u in edges(a) for v in edges(b)] + [cross(na, u) for u in edges(a) + edges(b)]
            for n in axes:
                left, right = ([sum(p * q for p, q in zip(n, v)) for v in t] for t in (a, b))
                if any(n) and (max(left) < min(right) or max(right) < min(left)):
                    return True
            return False

        rng, seen = random.Random(3), set()
        for _ in range(4000):
            a, b = (tuple(tuple(rng.randint(-3, 3) for _ in range(3)) for _ in range(3)) for _ in range(2))
            if any(si.normal(a)) and any(si.normal(b)):
                meets = si.triangles_meet(a, b)
                self.assertEqual(meets, not separated(a, b), (a, b))
                seen.add(meets)
        self.assertEqual(seen, {True, False})


@unittest.skipUnless(importlib.util.find_spec("numpy"), "NumPy not installed")
class Meshes(unittest.TestCase):
    @staticmethod
    def obj(*meshes) -> str:
        lines, base = [], 0
        for m in meshes:
            lines += ["v " + " ".join(repr(float(c)) for c in v) for v in m.vertices]
            lines += ["f " + " ".join(str(base + i + 1) for i in f) for f in m.faces]
            base += len(m.vertices)
        return "\n".join(lines)

    def test_clean_and_overlapping_boxes(self):
        one = fixtures.box((0, 0, 0), (2, 2, 2))
        self.assertEqual(si.count(self.obj(one))[1:], (0, si.count(self.obj(one))[2], 0))
        self.assertGreater(si.count(self.obj(one, fixtures.box((1, 1.25, 1.5), (2, 2, 2))))[3], 0)
        self.assertEqual(si.count(self.obj(one, fixtures.box((9, 0, 0), (2, 2, 2))))[3], 0)

    def test_scientific_notation_and_degenerate_faces(self):
        text = "v 1e-3 0 0\nv 1 0 0\nv 0 1 0\nv 2.5E-1 0.25 -1\nv 0.25 0.25 1\nv 0.3 0.25 1\nf 1 2 3\nf 4 5 6\nf 1 1 2\n"
        self.assertEqual(si.count(text), (3, 1, 1, 1))


if __name__ == "__main__":
    unittest.main()
