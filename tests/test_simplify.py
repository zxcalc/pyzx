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


import unittest
import random
import sys
from types import ModuleType
from typing import Optional

from pyzx import VertexType

if __name__ == '__main__':
    sys.path.append('..')
    sys.path.append('.')
from pyzx.graph import EdgeType, Graph
from pyzx.circuit import Circuit
from pyzx.circuit.qasmparser import qasm
from pyzx.symbolic import Poly, Term, Var
from fractions import Fraction
from pyzx.generate import cliffordT
from pyzx.simplify import *
from pyzx.simplify import supplementarity_simp, to_clifford_normal_form_graph, copy_simp, Stats
from pyzx import compare_tensors
from pyzx.extract import extract_circuit
from pyzx.generate import cliffordT
from tests import STEANE_X_STABILISER_QASM

np: Optional[ModuleType]
try:
    import numpy as np
    from pyzx.tensor import tensorfy, compare_tensors
except ImportError:
    np = None

SEED = 1337


@unittest.skipUnless(np, "numpy needs to be installed for this to run")
class TestSimplify(unittest.TestCase):

    def setUp(self):
        random.seed(SEED)
        self.circuits = []
        self.circuits.append(cliffordT(3,20,0.3))
        self.circuits.append(cliffordT(3,10,0.1))
        # self.circuits.append(cliffordT(4,30,0.3))
        # self.circuits.append(cliffordT(5,50,0.08))
        # self.circuits.append(cliffordT(4,80,0.1))

    def func_test(self, func, prepare=None):
        for i,c in enumerate(self.circuits):
            with self.subTest(i=i):
                if prepare:
                    for f in prepare: f(c)
                t = tensorfy(c)
                func(c)
                t2 = tensorfy(c)
                self.assertTrue(compare_tensors(t,t2))
                del t, t2

    def test_spider_simp(self):
        self.func_test(spider_simp)
        

    def test_spider_simp_removes_preexisting_self_loops(self):
        """Regression test for issue #352.

        Test that spider_simp removes pre-existing self-loops in multigraphs."""
        from pyzx.graph.multigraph import Multigraph
        from pyzx import VertexType, EdgeType

        g = Multigraph()
        g.set_auto_simplify(False)
        g.add_vertex(VertexType.BOUNDARY, row=0)
        g.add_vertex(VertexType.X, row=1)
        g.set_inputs([0])
        g.add_edge((0, 1), EdgeType.SIMPLE)
        g.add_edge((1, 1), EdgeType.SIMPLE)

        self.assertTrue(g.connected(1, 1))
        spider_simp(g)
        self.assertFalse(g.connected(1, 1))

    def test_spider_simp_removes_self_loops_created_during_fusion(self):
        """Regression test for issue #352.

        Test that spider_simp removes self-loops created during spider fusion."""
        from pyzx.graph.multigraph import Multigraph
        from pyzx import VertexType, EdgeType

        g = Multigraph()
        g.set_auto_simplify(False)
        b = g.add_vertex(VertexType.BOUNDARY, row=0)
        v0 = g.add_vertex(VertexType.Z, row=1)
        v1 = g.add_vertex(VertexType.Z, row=2)
        g.add_edge((b, v0), EdgeType.SIMPLE)
        g.add_edge((v0, v1), EdgeType.SIMPLE)
        g.add_edge((v1, v1), EdgeType.HADAMARD)
        g.set_inputs([b])

        self.assertTrue(g.connected(v1, v1))
        spider_simp(g)

        for v in g.vertices():
            self.assertFalse(g.connected(v, v))

    def test_id_simp(self):
        self.func_test(id_simp)

    def test_full_reduce_preserves_h_edge_difference_on_multigraph(self):
        """full_reduce must preserve the semantics of multigraph diagrams
        with parallel mixed simple/Hadamard edges. Regression test:
        previously the (left simple, right H) variant was reduced to identity
        instead of X because parallel mixed edges were mishandled."""
        from pyzx.graph.multigraph import Multigraph
        from pyzx import VertexType, EdgeType

        def build(left_edge):
            g = Multigraph()
            b_in  = g.add_vertex(VertexType.BOUNDARY, qubit=0, row=0)
            x1    = g.add_vertex(VertexType.X,        qubit=0, row=1)
            x2    = g.add_vertex(VertexType.X,        qubit=0, row=2)
            b_out = g.add_vertex(VertexType.BOUNDARY, qubit=0, row=3)
            z     = g.add_vertex(VertexType.Z,        qubit=1, row=1)
            g.add_edge((b_in, x1),  EdgeType.SIMPLE)
            g.add_edge((x1, x2),    EdgeType.SIMPLE)
            g.add_edge((x2, b_out), EdgeType.SIMPLE)
            g.add_edge((x1, z),     left_edge)
            g.add_edge((x2, z),     EdgeType.HADAMARD)
            g.set_inputs((b_in,)); g.set_outputs((b_out,))
            return g

        g_id = build(EdgeType.HADAMARD)  # both H-edges → identity
        g_x  = build(EdgeType.SIMPLE)    # mixed → X gate
        t_id_before = g_id.to_tensor()
        t_x_before  = g_x.to_tensor()
        full_reduce(g_id)
        full_reduce(g_x)
        self.assertTrue(compare_tensors(t_id_before, g_id.to_tensor()))
        self.assertTrue(compare_tensors(t_x_before,  g_x.to_tensor()))

    def test_to_gh(self):
        self.func_test(to_gh)

    def test_pivot_simp(self):
        self.func_test(pivot_simp,prepare=[spider_simp,to_gh,spider_simp])

    def test_match_pivot_boundary_skips_grounded_neighbor(self):
        """Regression test that ``match_pivot_boundary`` skips a Pauli
        candidate whose neighbour is grounded."""
        from pyzx import EdgeType
        from pyzx.rewrite_rules.pivot_rule import match_pivot_boundary
        g = Graph()
        b = g.add_vertex(VertexType.BOUNDARY, qubit=0, row=0)
        w = g.add_vertex(VertexType.Z, qubit=0, row=1, phase=Fraction(1, 2))
        v = g.add_vertex(VertexType.Z, qubit=0, row=2, phase=Fraction(1))
        g.add_edge((b, w), EdgeType.SIMPLE)
        g.add_edge((w, v), EdgeType.HADAMARD)
        g.set_inputs([b])
        g.set_ground(w, True)

        # The only candidate `v` has the grounded `w` as a neighbour.
        vertex_count_before = len(list(g.vertices()))
        self.assertEqual(match_pivot_boundary(g), [])
        self.assertEqual(len(list(g.vertices())), vertex_count_before)

    def _make_boundary_pivot_graph(self):
        """Build a boundary-pivot configuration: interior Pauli ``v``
        adjacent to non-Pauli ``w`` with exactly one boundary neighbour."""
        from pyzx import EdgeType
        g = Graph()
        b_in = g.add_vertex(VertexType.BOUNDARY, qubit=0, row=0)
        w = g.add_vertex(VertexType.Z, qubit=0, row=1, phase=Fraction(1, 4))
        v = g.add_vertex(VertexType.Z, qubit=0, row=2, phase=Fraction(1))
        x = g.add_vertex(VertexType.Z, qubit=0, row=3, phase=Fraction(1, 2))
        b_out = g.add_vertex(VertexType.BOUNDARY, qubit=0, row=4)
        g.add_edge((b_in, w), EdgeType.SIMPLE)
        g.add_edge((w, v), EdgeType.HADAMARD)
        g.add_edge((v, x), EdgeType.HADAMARD)
        g.add_edge((x, b_out), EdgeType.SIMPLE)
        g.set_inputs([b_in])
        g.set_outputs([b_out])
        return g, v, w

    def _make_gadget_pivot_graph(self):
        """Build a gadget-pivot configuration matching the example diagram
        in issue #413: interior Pauli ``v`` adjacent to interior non-Pauli
        ``w``, each with two boundary-adjacent neighbours plus two shared
        boundary-adjacent neighbours."""
        from pyzx import EdgeType
        g = Graph()
        v = g.add_vertex(VertexType.Z, qubit=2, row=2, phase=Fraction(1))
        w = g.add_vertex(VertexType.Z, qubit=3, row=2, phase=Fraction(1, 4))

        # Two boundary-adjacent neighbours of v only (the "a_i" in the issue).
        a1 = g.add_vertex(VertexType.Z, qubit=0, row=1)
        ba1 = g.add_vertex(VertexType.BOUNDARY, qubit=0, row=0)
        a2 = g.add_vertex(VertexType.Z, qubit=1, row=1)
        ba2 = g.add_vertex(VertexType.BOUNDARY, qubit=1, row=0)
        g.add_edge((v, a1), EdgeType.HADAMARD)
        g.add_edge((a1, ba1), EdgeType.SIMPLE)
        g.add_edge((v, a2), EdgeType.HADAMARD)
        g.add_edge((a2, ba2), EdgeType.SIMPLE)

        # Two boundary-adjacent neighbours of w only (the "c_i" in the issue).
        c1 = g.add_vertex(VertexType.Z, qubit=4, row=3)
        bc1 = g.add_vertex(VertexType.BOUNDARY, qubit=4, row=4)
        c2 = g.add_vertex(VertexType.Z, qubit=5, row=3)
        bc2 = g.add_vertex(VertexType.BOUNDARY, qubit=5, row=4)
        g.add_edge((w, c1), EdgeType.HADAMARD)
        g.add_edge((c1, bc1), EdgeType.SIMPLE)
        g.add_edge((w, c2), EdgeType.HADAMARD)
        g.add_edge((c2, bc2), EdgeType.SIMPLE)

        # Two shared boundary-adjacent neighbours (the "b_i" in the issue).
        b1 = g.add_vertex(VertexType.Z, qubit=2, row=3)
        bb1 = g.add_vertex(VertexType.BOUNDARY, qubit=2, row=4)
        b2 = g.add_vertex(VertexType.Z, qubit=3, row=3)
        bb2 = g.add_vertex(VertexType.BOUNDARY, qubit=3, row=4)
        g.add_edge((v, b1), EdgeType.HADAMARD)
        g.add_edge((w, b1), EdgeType.HADAMARD)
        g.add_edge((b1, bb1), EdgeType.SIMPLE)
        g.add_edge((v, b2), EdgeType.HADAMARD)
        g.add_edge((w, b2), EdgeType.HADAMARD)
        g.add_edge((b2, bb2), EdgeType.SIMPLE)

        g.add_edge((v, w), EdgeType.HADAMARD)
        g.set_inputs([ba1, ba2])
        g.set_outputs([bb1, bb2, bc1, bc2])
        return g, v, w

    def test_pivot_boundary_simp_apply(self):
        """Regression test for issue #413: ``pivot_boundary_simp.apply``
        matches an interior Pauli vertex paired with a non-Pauli vertex
        with exactly one boundary neighbour and preserves the tensor.
        Also exercises the row-index fallback when ``w`` has no explicit
        row."""
        g, v, w = self._make_boundary_pivot_graph()
        self.assertTrue(pivot_boundary_simp.is_match(g, v, w))
        self.assertFalse(pivot_boundary_simp.is_match(g, w, v))

        t = g.to_tensor()
        self.assertTrue(pivot_boundary_simp.apply(g, v, w))
        self.assertTrue(compare_tensors(t, g.to_tensor(), preserve_scalar=True))

        # Graph constructed without an explicit row index for ``w``.
        g, v, w = self._make_boundary_pivot_graph()
        del g._rindex[w]
        self.assertTrue(pivot_boundary_simp.apply(g, v, w))

    def test_pivot_gadget_simp_apply(self):
        """Regression test for issue #413: ``pivot_gadget_simp.apply``
        matches an interior Pauli vertex paired with an interior non-Pauli
        vertex and preserves the tensor. Also exercises the row-index
        fallback when ``v`` and ``w`` have no explicit rows."""
        g, v, w = self._make_gadget_pivot_graph()
        self.assertTrue(pivot_gadget_simp.is_match(g, v, w))
        self.assertFalse(pivot_gadget_simp.is_match(g, w, v))
        # The boundary pivot rule should not match this configuration.
        self.assertFalse(pivot_boundary_simp.is_match(g, v, w))

        t = g.to_tensor()
        self.assertTrue(pivot_gadget_simp.apply(g, v, w))
        self.assertTrue(compare_tensors(t, g.to_tensor(), preserve_scalar=True))

        # Graph constructed without explicit row indices for ``v`` and ``w``.
        g, v, w = self._make_gadget_pivot_graph()
        del g._rindex[v]
        del g._rindex[w]
        self.assertTrue(pivot_gadget_simp.apply(g, v, w))

    def test_pivot_gadget_simp_apply_alignment(self):
        """Test that ``pivot_gadget_simp.apply`` mirrors the placement and
        qubit handling done by ``match_pivot_gadget``: the new gadget vertex
        sits at qubit -2 on the row of the Pauli vertex, and the Pauli vertex
        is moved to qubit -1."""
        g, v, w = self._make_gadget_pivot_graph()
        pauli_row = g.row(v)
        vertices_before = set(g.vertices())
        self.assertTrue(pivot_gadget_simp.apply(g, v, w))

        self.assertEqual(g.qubit(v), -1)
        new_vertices = set(g.vertices()) - vertices_before
        gadget_vs = [u for u in new_vertices
                     if g.qubit(u) == -2 and g.row(u) == pauli_row]
        self.assertEqual(len(gadget_vs), 1)

    def test_pivot_boundary_simp_negative_matches(self):
        """Test that ``pivot_boundary_simp.is_match`` rejects invalid configurations."""
        from pyzx import EdgeType
        g = Graph()
        b_in = g.add_vertex(VertexType.BOUNDARY, qubit=0, row=0)
        w = g.add_vertex(VertexType.Z, qubit=0, row=1, phase=Fraction(1, 4))
        v = g.add_vertex(VertexType.Z, qubit=0, row=2, phase=Fraction(1))
        b_out = g.add_vertex(VertexType.BOUNDARY, qubit=0, row=3)
        g.add_edge((b_in, w), EdgeType.SIMPLE)
        g.add_edge((w, v), EdgeType.HADAMARD)
        g.add_edge((v, b_out), EdgeType.SIMPLE)
        g.set_inputs([b_in])
        g.set_outputs([b_out])

        # v has a boundary neighbour, so the rule should not match.
        self.assertFalse(pivot_boundary_simp.is_match(g, v, w))

        # Both Pauli; this is a regular pivot match, not a boundary pivot.
        g2 = Graph()
        b2 = g2.add_vertex(VertexType.BOUNDARY, qubit=0, row=0)
        w2 = g2.add_vertex(VertexType.Z, qubit=0, row=1, phase=Fraction(1))
        v2 = g2.add_vertex(VertexType.Z, qubit=0, row=2, phase=Fraction(1))
        g2.add_edge((b2, w2), EdgeType.SIMPLE)
        g2.add_edge((w2, v2), EdgeType.HADAMARD)
        g2.set_inputs([b2])
        self.assertFalse(pivot_boundary_simp.is_match(g2, v2, w2))

    def test_pivot_gadget_simp_negative_matches(self):
        """Test that ``pivot_gadget_simp.is_match`` rejects invalid configurations."""
        from pyzx import EdgeType
        # w is a phase gadget (degree 1), should not match.
        g = Graph()
        v = g.add_vertex(VertexType.Z, qubit=0, row=0, phase=Fraction(1))
        w = g.add_vertex(VertexType.Z, qubit=0, row=1, phase=Fraction(1, 4))
        n = g.add_vertex(VertexType.Z, qubit=1, row=0)
        bn = g.add_vertex(VertexType.BOUNDARY, qubit=1, row=1)
        g.add_edge((v, w), EdgeType.HADAMARD)
        g.add_edge((v, n), EdgeType.HADAMARD)
        g.add_edge((n, bn), EdgeType.SIMPLE)
        g.set_outputs([bn])
        self.assertFalse(pivot_gadget_simp.is_match(g, v, w))

        # v has a boundary neighbour, so v is not interior.
        g2 = Graph()
        b = g2.add_vertex(VertexType.BOUNDARY, qubit=0, row=0)
        v2 = g2.add_vertex(VertexType.Z, qubit=0, row=1, phase=Fraction(1))
        w2 = g2.add_vertex(VertexType.Z, qubit=0, row=2, phase=Fraction(1, 4))
        n2 = g2.add_vertex(VertexType.Z, qubit=1, row=2)
        bn2 = g2.add_vertex(VertexType.BOUNDARY, qubit=1, row=3)
        g2.add_edge((b, v2), EdgeType.SIMPLE)
        g2.add_edge((v2, w2), EdgeType.HADAMARD)
        g2.add_edge((w2, n2), EdgeType.HADAMARD)
        g2.add_edge((n2, bn2), EdgeType.SIMPLE)
        g2.set_inputs([b])
        g2.set_outputs([bn2])
        self.assertFalse(pivot_gadget_simp.is_match(g2, v2, w2))

    def test_lcomp_simp(self):
        self.func_test(lcomp_simp,prepare=[spider_simp,to_gh,spider_simp])

    def test_clifford_simp(self):
        self.func_test(clifford_simp)

    def test_supplementarity_simp(self):
        g = Graph()
        v = g.add_vertex(1,0,0,phase=Fraction(1,4))
        w = g.add_vertex(1,1,0,phase=Fraction(7,4))
        g.add_edge((v,w),2)
        vs = []
        for i in range(3):
            h = g.add_vertex(1,i,2,Fraction(1))
            vs.append(h)
            g.add_edges([(v,h),(w,h)],2)
        t = g.to_tensor()
        i = supplementarity_simp(g)
        self.assertEqual(i,1)
        self.assertTrue(compare_tensors(t,g.to_tensor()))

    def test_teleport_reduce(self):
        """Tests whether teleport_reduce preserves semantics on a set of circuits that have been broken before."""
        for i,s in enumerate([qasm_1,qasm_2,qasm_3,qasm_4,qasm_5]):
            with self.subTest(i=i):
                c = qasm(s)
                g = c.to_graph()
                c2 = Circuit.from_graph(teleport_reduce(g))
                self.assertTrue(c.verify_equality(c2))

    def test_teleport_reduce_non_clifford_t_phases(self):
        """Regression test for #586: phase teleportation must keep track of the sign of a
        non-Clifford phase that was already fused into a Clifford vertex, which only shows up
        with phases that are not multiples of pi/4."""
        template = ("OPENQASM 2.0;\ninclude \"qelib1.inc\";\nqreg q[2];\n"
                    "t q[1];\nx q[1];\nt q[0];\nt q[1];\ncx q[0], q[1];\nt q[1];\n"
                    "h q[0];\ncz q[1], q[0];\nh q[0];\np(PHASE*pi) q[0];\n")
        for phase in ["1/8", "3/8", "1/3", "1/4"]:
            with self.subTest(phase=phase):
                c = qasm(template.replace("PHASE", phase))
                g = teleport_reduce(c.to_graph())
                self.assertTrue(compare_tensors(c, g))
                self.assertTrue(compare_tensors(c, Circuit.from_graph(g)))

    def test_teleport_reduce_preserves_scalar(self):
        """Fusing two phases with opposite signs uses X Z(a) X = e^(i pi a) Z(-a), so
        teleport_reduce must keep that global phase. NOT T NOT T is exactly e^(i pi/4) I."""
        c = Circuit(1)
        for gate in ["NOT", "T", "NOT", "T"]:
            c.add_gate(gate, 0)
        g = teleport_reduce(c.to_graph())
        self.assertTrue(compare_tensors(c, g, preserve_scalar=True))
        for phase in [Fraction(1, 8), Fraction(3, 16), Fraction(1, 3)]:
            with self.subTest(phase=phase):
                c = Circuit(2)
                c.add_gate("NOT", 0)
                c.add_gate("ZPhase", 0, phase)
                c.add_gate("CNOT", 0, 1)
                c.add_gate("NOT", 0)
                c.add_gate("ZPhase", 0, phase)
                g = teleport_reduce(c.to_graph())
                self.assertTrue(compare_tensors(c, g, preserve_scalar=True))

    def test_to_graph_like_introduce_boundary_vertices(self):
        c = qasm(qasm_5)
        g = c.to_graph()
        to_graph_like(g)
        self.assertTrue(compare_tensors(c,g))

    def test_to_graph_like_keeps_boundary_hadamard_edge(self):
        # full_reduce leaves input 0 connected to output 0 by a Hadamard edge
        c = Circuit(2)
        c.add_gate("HAD", 0)
        c.add_gate("T", 1)
        g = c.to_graph()
        full_reduce(g)
        to_graph_like(g)
        self.assertTrue(is_graph_like(g, strict=True))
        self.assertTrue(compare_tensors(c, g, preserve_scalar=False))
        c2 = extract_circuit(g.copy())
        self.assertTrue(compare_tensors(c, c2, preserve_scalar=False))

    def test_full_reduce_with_h_box(self):
        """Test that calls to :func:`full_reduce` with a graph containing general H-boxes raises an error.
        This is a common mistake made by users (e.g., see issues #161 and #200).
        """
        g = Graph()
        v0 = g.add_vertex(VertexType.BOUNDARY, 0, 0)
        v1 = g.add_vertex(VertexType.BOUNDARY, 0, 1)
        v2 = g.add_vertex(VertexType.BOUNDARY, 1, 0)
        h = g.add_vertex(VertexType.H_BOX, 1, 1)
        g.add_edge((v0, h))
        g.add_edge((v1, h))
        g.add_edge((v2, h))

        with self.assertRaises(ValueError) as context:
            full_reduce(g)
        self.assertTrue("Input graph is not a ZX-diagram" in str(context.exception))

    def test_full_reduce_with_arity_one_h_box(self):
        """Test that calls to :func:`full_reduce` fuses arity 1 H-boxes into adjacent Z spiders.
        Regression test for #497."""
        g = Graph()
        v0 = g.add_vertex(VertexType.BOUNDARY, 0, 0)
        v1 = g.add_vertex(VertexType.Z, 0, 1)
        v2 = g.add_vertex(VertexType.BOUNDARY, 0, 2)
        h = g.add_vertex(VertexType.H_BOX, 1, 1)
        g.add_edge((v0, v1))
        g.add_edge((v1, v2))
        g.add_edge((h, v1))

        g.auto_detect_io()
        t = g.to_tensor()
        full_reduce(g)
        self.assertTrue(g.phase(v1) == 1)
        self.assertTrue(compare_tensors(t, g.to_tensor()))

    def test_full_reduce_with_arity_two_h_box(self):
        """Test that calls to :func:`full_reduce` treats arity 2 H-boxes as Hadamard edges.
        Regression test for #497."""
        g = Graph()
        v0 = g.add_vertex(VertexType.BOUNDARY, 0, 0)
        v1 = g.add_vertex(VertexType.H_BOX, 0, 1)
        v2 = g.add_vertex(VertexType.BOUNDARY, 0, 2)
        g.add_edge((v0, v1))
        g.add_edge((v1, v2))

        g.auto_detect_io()
        t = g.to_tensor()
        full_reduce(g)
        self.assertTrue(g.edge_type((v0, v2)) is EdgeType.HADAMARD)
        self.assertTrue(compare_tensors(t, g.to_tensor()))

    def test_full_reduce_scalar(self):
        """Test that checks whether a scalar is correctly removed from a graph using full_reduce.
        """

        from pyzx import Graph, full_reduce
        g = Graph()
        g.add_vertex(ty=VertexType.Z, phase=Fraction(1, 2))
        g.add_vertex(ty=VertexType.Z, phase=1)
        g.add_edge((0, 1))

        full_reduce(g)

        g1 = Graph()
        g1.add_vertex(ty=VertexType.Z, phase=1)

        full_reduce(g1)

        self.assertTrue(g.num_vertices() == 0)
        self.assertTrue(g1.num_vertices() == 0)

    def test_matchf_restricts_strategies(self):
        """Regression test for issue #588: ``matchf`` must reach the rewrites."""
        random.seed(SEED)
        g = cliffordT(3, 40, p_t=0.2)
        for strategy in (full_reduce, clifford_simp):
            with self.subTest(strategy=strategy.__name__):
                h = g.copy()
                strategy(h, matchf=lambda _: False)
                self.assertEqual((h.num_vertices(), h.num_edges()), (g.num_vertices(), g.num_edges()))

                h_all = g.copy()
                h_default = g.copy()
                strategy(h_all, matchf=lambda _: True)
                strategy(h_default)
                self.assertEqual(h_all.num_vertices(), h_default.num_vertices())
                self.assertTrue(compare_tensors(g, h_all))

        # Rewrites that never touch the protected vertices must still preserve semantics.
        protected = set(list(g.vertices())[len(g.inputs()):][:10])
        h = g.copy()
        full_reduce(h, matchf=lambda x: not (set(x) if isinstance(x, tuple) else {x}) & protected)
        self.assertTrue(protected <= set(h.vertices()))
        self.assertTrue(compare_tensors(g, h))

    def test_quiet_and_stats(self):
        """Regression test for issue #588: ``quiet`` and ``stats`` must reach the rewrites."""
        import contextlib
        import io
        random.seed(SEED)
        g = cliffordT(3, 40, p_t=0.2)
        scalar = g.copy()
        scalar.apply_state('0' * scalar.num_inputs())
        scalar.apply_effect('0' * scalar.num_outputs())
        to_graph_like(scalar)
        for strategy, graph in ((full_reduce, g), (clifford_simp, g), (reduce_scalar, scalar)):
            with self.subTest(strategy=strategy.__name__):
                stats = Stats()
                out = io.StringIO()
                with contextlib.redirect_stdout(out):
                    strategy(graph.copy(), quiet=False, stats=stats)
                self.assertGreater(sum(stats.num_rewrites.values()), 0)
                self.assertIn('id_simp', stats.num_rewrites)
                self.assertIn('iterations', out.getvalue())

                out = io.StringIO()
                with contextlib.redirect_stdout(out):
                    strategy(graph.copy())
                self.assertEqual(out.getvalue(), '')

    def test_float_phase_rejected_under_strict(self):
        """Regression test for issue #457.

        Under the default ``settings.strict_phase_types = True``, a float
        phase must be rejected at the graph entry point with a clear
        ``TypeError`` rather than crashing deep inside a rewrite rule.
        """
        from pyzx import settings
        self.assertTrue(settings.strict_phase_types)
        for value in (0.0, 0.5, 0.124312):
            with self.subTest(value=value):
                g = Graph()
                with self.assertRaises(TypeError) as cm:
                    g.add_vertex(VertexType.Z, phase=value)
                self.assertIn("strict_phase_types", str(cm.exception))

    def test_float_phase_opt_in_conversion(self):
        """Opting out of strict phase types coerces floats to ``Fraction``.

        ``full_reduce`` then runs to completion without crashing, and the
        surviving non-Clifford spider carries the converted phase.
        """
        from pyzx import settings
        c = Circuit(1)
        c.add_gate("ZPhase", 0, phase=0.124312)
        settings.strict_phase_types = False
        try:
            g = c.to_graph()
            full_reduce(g)
        finally:
            settings.strict_phase_types = True
        zs = [v for v in g.vertices() if g.type(v) == VertexType.Z]
        self.assertEqual(len(zs), 1)
        phase = g.phase(zs[0])
        self.assertIsInstance(phase, Fraction)
        self.assertAlmostEqual(float(phase), 0.124312)


    def test_to_clifford_normal_form_graph(self):
        for _ in range(10):
            g = cliffordT(4, 20, p_t=0)
            g0 = g.copy()
            to_clifford_normal_form_graph(g)
            self.assertTrue(compare_tensors(g0, g, preserve_scalar=True))

    def test_copy_simp(self):
        g = Graph()

        v0 = g.add_vertex(VertexType.Z, 0, 0)
        v1 = g.add_vertex(VertexType.X, 0, 1)
        g.add_edge((v0, v1))
        v2 = g.add_vertex(VertexType.BOUNDARY, 0, 3)
        g.add_edge((v1, v2))
        v3 = g.add_vertex(VertexType.BOUNDARY, 1, 3)
        g.add_edge((v1, v3))

        g1 = g.copy()
        to_gh(g1)
        copy_simp(g1)

        g1.auto_detect_io()
        g.auto_detect_io()

        self.assertFalse(g.num_vertices() != g1.num_vertices())
        self.assertTrue(g1.num_vertices() == 4)
        self.assertTrue(compare_tensors(g1.to_tensor(),g.to_tensor()))

    def test_copy_simp_full_reduce(self):
        g = Graph()

        v0 = g.add_vertex(VertexType.Z, 0, 0)
        v1 = g.add_vertex(VertexType.X, 0, 1)
        g.add_edge((v0, v1))
        v2 = g.add_vertex(VertexType.BOUNDARY, 0, 3)
        g.add_edge((v1, v2))
        v3 = g.add_vertex(VertexType.BOUNDARY, 1, 3)
        g.add_edge((v1, v3))

        g1 = g.copy()
        to_gh(g)
        copy_simp(g)

        full_reduce(g1)
        g.auto_detect_io()
        g1.auto_detect_io()

        self.assertTrue(g.num_vertices() == g1.num_vertices())
        self.assertTrue(compare_tensors(g1.to_tensor(),g.to_tensor()))

    def test_reduce_symbolic_phases(self):
        """Verify that symbolic phase reduction prioritises the intended variables."""

        a, b, c, x, y, z,d  = Var("a"), Var("b"), Var("c"), Var("x"), Var("y"), Var("z"), Var("d")

        g = Graph()

        v1 = g.add_vertex(VertexType.Z, 0, 0, phase=Poly([
            (1, Term([(a, 1)]))
        ])) # a

        v2 = g.add_vertex(VertexType.Z, 0, 0, phase=Poly([
            (4, Term([(b, 2)]))
        ])) # 4b^2

        v3 = g.add_vertex(VertexType.Z, 0, 0, phase=Poly([
            (8, Term([(a, 2)])),
            (-4, Term([(c, 4)]))
        ])) # 8a^2 - 4c^4

        v4 = g.add_vertex(VertexType.Z, 0, 0, phase=Poly([
            (4, Term([(a, 1), (b, 1), (c, 2)]))
        ])) # 4abc^2

        v5 = g.add_vertex(VertexType.Z, 0, 0, phase=Poly([
            (3, Term([(x, 10)]))
        ])) # 3x^10

        v6 = g.add_vertex(VertexType.Z, 0, 0, phase=Poly([
            (1, Term([(d, 1)]))
        ])) # d

        g.scalar.add_node(Poly([
            (1, Term([(a, 1)])),
            (1, Term([(x, 1)]))
        ])) # a + x
        g.scalar.add_node(Poly([
            (2, Term([(b, 1)])),
            (1, Term([(y, 1)])),
            (1, Term([(z, 1)]))
        ])) # 2b + y + z
        g.scalar.add_node(Poly([
            (1, Term([(c, 2)])),
            (1, Term([(a, 1), (b, 1)]))
        ])) # c^2 + ab
        g.scalar.add_node(Poly([
            (1, Term([(d, 1)])),
            (1, Term([(a, 10)]))
        ])) # d + a^10
        g.scalar.add_node(Poly([
            (1, Term([(a, 10)])),
            (1, Term([(x, 1)]))
        ])) # a^10 + x

        g.reduce_symbolic_phases("x", "y", "z")

        self.assertEqual(
            g.phase(v1),
            Poly([(-1, Term([(x, 1)]))])
        ) # -x

        self.assertEqual(
            g.phase(v2),
            Poly([(1, Term([(y, 2)])), (2, Term([(y, 1), (z, 1)])), (1, Term([(z, 2)]))])
        ) # y^2 + 2yz + z^2

        self.assertEqual(
            g.phase(v3),
            Poly([(-1, Term([(x, 2), (y, 2)])), (-2, Term([(x, 2), (y, 1), (z, 1)])), (-1, Term([(x, 2), (z, 2)])), (8, Term([(x, 2)]))])
        ) # -x^2y^2 + -2x^2yz + -1x^2z^2 + 8x^2

        self.assertEqual(
            g.phase(v4),
            Poly([(-1, Term([(x, 2), (y, 2)])), (-2, Term([(x, 2), (y, 1), (z, 1)])), (-1, Term([(x, 2), (z, 2)]))])
        ) # -x^2y^2 + -2x^2yz + -1x^2z^2

        self.assertEqual(
            g.phase(v5),
            Poly([(-3, Term([(x, 1)]))])
        ) # -3x

        self.assertEqual(
            g.phase(v6),
            Poly([(1, Term([(x, 1)]))])
        ) # x

    def test_measurement_outcomes_survive_reduction(self):
        """Symbolic measurement outcomes must survive full_reduce.

        Regression test for tqec/tqec#528. In a circuit with mid-circuit
        resets, the measurement outcome must be on a separate leaf off the
        qubit wire so that the subsequent reset traces out only the
        post-measurement quantum state, not the classical result.
        """
        c = Circuit.from_qasm(STEANE_X_STABILISER_QASM)
        g = c.to_graph()
        full_reduce(g)

        # Ensure measurement outcomes take priority over reset variables
        g.reduce_symbolic_phases('c[0]', 'c[1]', 'c[2]')

        # Collect measurement-outcome vertices by phase label, keeping
        # all matches so duplicate labels can be detected. Filter to
        # ``Poly`` phases since numeric phases (``int``/``Fraction``)
        # introduced by ``full_reduce`` would otherwise be misclassified
        # as outcomes; reset variables (``_rN``) are also excluded.
        outcome_verts: dict = {}
        for v in g.vertices():
            p = g.phase(v)
            if not isinstance(p, Poly):
                continue
            ps = str(p)
            if ps.startswith('_r'):
                continue
            outcome_verts.setdefault(ps, []).append(v)

        for label in ('c[0]', 'c[1]', 'c[2]'):
            self.assertEqual(len(outcome_verts.get(label, [])), 1,
                f"expected exactly one outcome vertex for {label}, "
                f"got {len(outcome_verts.get(label, []))}")
        self.assertEqual(sorted(outcome_verts.keys()), ['c[0]', 'c[1]', 'c[2]'],
            "full_reduce destroyed measurement outcome phases")

        # Verify stabiliser connectivity: each outcome spider should
        # be connected (via Z neighbours) to exactly the data qubits
        # of the corresponding Steane X-stabiliser.
        expected_data_qubits = {
            'c[0]': {1, 2, 3, 4},
            'c[1]': {1, 2, 5, 6},
            'c[2]': {1, 3, 5, 7},
        }
        output_qubit = {v: int(g.qubit(v)) for v in g.outputs()}
        for label, vs in outcome_verts.items():
            v = vs[0]
            data_qubits = set()
            for n in g.neighbors(v):
                if g.type(n) == VertexType.BOUNDARY and n in g.inputs():
                    continue  # Ancilla input, not a data qubit.
                # Follow through to the output boundary to find the qubit.
                for nn in g.neighbors(n):
                    if nn in output_qubit:
                        data_qubits.add(output_qubit[nn])
            self.assertEqual(data_qubits, expected_data_qubits[label],
                f"{label} stabiliser has wrong data-qubit connectivity")

    def test_measurement_outcomes_survive_minimal_ancilla(self):
        """Minimal measure-reset-measure pattern keeps both outcomes.

        Two-qubit reduction of tqec/tqec#528: ``q[0]`` is reused as a
        parity-check ancilla against the data qubit ``q[1]``, so both
        outcomes are entangled with the data wire and must survive
        ``full_reduce``.
        """
        c = Circuit.from_qasm("""
        OPENQASM 2.0;
        include "qelib1.inc";
        qreg q[2];
        creg c[2];
        h q[0];
        cx q[0], q[1];
        measure q[0] -> c[0];
        reset q[0];
        h q[0];
        cx q[0], q[1];
        measure q[0] -> c[1];
        """)
        g = c.to_graph()
        full_reduce(g)

        # Ensure measurement outcomes take priority over reset variables
        g.reduce_symbolic_phases('c[0]', 'c[1]')

        # Both c[0] and c[1] must appear in a remaining symbolic phase
        # (possibly XOR-combined in a single Poly, e.g. ``c[0] + c[1]``,
        # since the CNOT couples the outcomes). Filter to ``Poly``
        # phases to avoid misclassifying numeric ``Fraction`` phases as
        # outcomes; reset variables (``_rN``) are also excluded.
        joined = " | ".join(
            str(g.phase(v)) for v in g.vertices()
            if isinstance(g.phase(v), Poly)
            and not str(g.phase(v)).startswith('_r')
        )
        self.assertIn('c[0]', joined,
            "full_reduce destroyed c[0] outcome phase")
        self.assertIn('c[1]', joined,
            "full_reduce destroyed c[1] outcome phase")


qasm_1 = """OPENQASM 2.0;
include "qelib1.inc";
qreg q[3];
x q[2];
ccx q[0], q[2], q[1];
x q[2];
ccx q[2], q[1], q[0];
cx q[2], q[0];
x q[2];
ccx q[0], q[2], q[1];
ccx q[0], q[2], q[1];
"""

qasm_2 = """OPENQASM 2.0;
include "qelib1.inc";
qreg q[3];
ccx q[0], q[1], q[2];
ccx q[0], q[1], q[2];
ccx q[1], q[0], q[2];
x q[0];
ccx q[1], q[0], q[2];
ccx q[2], q[1], q[0];
ccx q[2], q[1], q[0];
ccx q[1], q[0], q[2];
"""

qasm_3 = """OPENQASM 2.0;
include "qelib1.inc";
qreg q[3];
ccx q[1], q[2], q[0];
x q[0];
x q[1];
ccx q[1], q[0], q[2];
ccx q[1], q[0], q[2];
ccx q[1], q[0], q[2];
ccx q[0], q[1], q[2];
ccx q[0], q[2], q[1];
"""

qasm_4 = """OPENQASM 2.0;
include "qelib1.inc";
qreg q[3];
ccx q[1], q[2], q[0];
x q[1];
ccx q[2], q[1], q[0];
ccx q[2], q[1], q[0];
ccx q[0], q[1], q[2];
ccx q[0], q[2], q[1];
ccx q[2], q[0], q[1];
cx q[1], q[2];
"""

qasm_5 = """OPENQASM 2.0;
include "qelib1.inc";
qreg q[2];
h q[0];
h q[1];
cz q[0],q[1];
"""


if __name__ == '__main__':
    unittest.main()
