# PyZX - Python library for quantum circuit rewriting
#        and optimization using the ZX-calculus
# Copyright (C) 2018 - Aleks Kissinger and John van de Wetering

# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at

#    http://www.apache.org/licenses/LICENSE-2.0

# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.


import itertools
import unittest
import sys
from fractions import Fraction

if __name__ == '__main__':
    sys.path.append('..')
    sys.path.append('.')

import numpy as np

from pyzx.graph import Graph
from pyzx.utils import EdgeType, VertexType
from pyzx.rewrite_rules.pi_commute_rule import pi_commute


PHASES = [Fraction(0), Fraction(1, 4), Fraction(1, 2), Fraction(1), Fraction(7, 4)]


def _star(center_type, alpha, neighbours):
    """A spider of type ``center_type`` and phase ``alpha``, connected to one spider per entry of
    ``neighbours`` (a list of (vertex type, edge type)), each of which is connected to an input."""
    g = Graph()
    v = g.add_vertex(center_type, 0, 2, alpha)
    inputs = []
    for q, (wt, et) in enumerate(neighbours):
        b = g.add_vertex(VertexType.BOUNDARY, q, 0)
        w = g.add_vertex(wt, q, 1, Fraction(1, 4))
        g.add_edge((b, w))
        g.add_edge((w, v), et)
        inputs.append(b)
    g.set_inputs(tuple(inputs))
    g.set_outputs(())
    return g, v


class TestPiCommuteRule(unittest.TestCase):

    def assert_same_tensor(self, g, v):
        before = g.to_tensor()
        self.assertTrue(pi_commute(g, v))
        after = g.to_tensor()
        # Equal, not just proportional: the rewrite must also keep the scalar.
        np.testing.assert_allclose(after, before, atol=1e-9)

    def test_neighbours_absorb_pi(self):
        """Every neighbour absorbs the pi, so only phases change, and the scalar must make up for
        negating the phase of v."""
        absorbing = {VertexType.Z: [(VertexType.X, EdgeType.SIMPLE), (VertexType.Z, EdgeType.HADAMARD)],
                     VertexType.X: [(VertexType.Z, EdgeType.SIMPLE), (VertexType.X, EdgeType.HADAMARD)]}
        for vt, alpha in itertools.product([VertexType.Z, VertexType.X], PHASES):
            with self.subTest(type=vt, alpha=alpha):
                g, v = _star(vt, alpha, absorbing[vt])
                num_vertices = g.num_vertices()
                self.assert_same_tensor(g, v)
                self.assertEqual(g.num_vertices(), num_vertices)
                self.assertEqual(g.phase(v), (-alpha) % 2)

    def test_neighbours_do_not_absorb_pi(self):
        """A neighbour that can't absorb the pi gets an X(pi) spider (Z(pi) for an X centre) on its edge."""
        not_absorbing = {VertexType.Z: [(VertexType.Z, EdgeType.SIMPLE), (VertexType.X, EdgeType.HADAMARD)],
                         VertexType.X: [(VertexType.X, EdgeType.SIMPLE), (VertexType.Z, EdgeType.HADAMARD)]}
        for vt, alpha in itertools.product([VertexType.Z, VertexType.X], PHASES):
            with self.subTest(type=vt, alpha=alpha):
                g, v = _star(vt, alpha, not_absorbing[vt])
                num_vertices = g.num_vertices()
                self.assert_same_tensor(g, v)
                self.assertEqual(g.num_vertices(), num_vertices + 2)

    def test_mixed_neighbours(self):
        neighbours = [(VertexType.X, EdgeType.SIMPLE), (VertexType.Z, EdgeType.SIMPLE),
                      (VertexType.Z, EdgeType.HADAMARD)]
        for alpha in PHASES:
            with self.subTest(alpha=alpha):
                g, v = _star(VertexType.Z, alpha, neighbours)
                self.assert_same_tensor(g, v)


if __name__ == '__main__':
    unittest.main()
