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
import os
from fractions import Fraction
from types import ModuleType
from typing import Optional

if __name__ == '__main__':
    sys.path.append('..')
    sys.path.append('.')
mydir = os.path.dirname(__file__)
from pyzx.generate import cliffordT, cliffords, qft
from pyzx.simplify import clifford_simp, tcount
from pyzx.symbolic import new_var
from pyzx.extract import extract_circuit
from pyzx.circuit import Circuit, PauliExponential, PhaseGadget
from pyzx.circuit.gates import ParityPhase, FSim, U2, U3, CU3, CU, CSX, RZZ, CNOT, ZPhase, XCX, CX
from pyzx.utils import VertexType, EdgeType
from fractions import Fraction

np: Optional[ModuleType]
try:
    import numpy as np
    from pyzx.tensor import tensorfy, compare_tensors
    import math
except ImportError:
    np = None

SEED = 1337


@unittest.skipUnless(np, "numpy needs to be installed for this to run")
class TestCircuit(unittest.TestCase):

    def setUp(self):
        c = Circuit(3)
        c.add_gate("CNOT",0,1)
        c.add_gate("S",2)
        c.add_gate("CNOT",2,1)
        self.c = c

    def test_to_graph_and_back(self):
        g = self.c.to_graph()
        c2 = Circuit.from_graph(g)
        self.assertEqual(self.c.qubits, c2.qubits)
        self.assertListEqual(self.c.gates,c2.gates)

    def test_to_qasm_and_back(self):
        s = self.c.to_qasm()
        c2 = Circuit.from_qasm(s)
        self.assertEqual(self.c.qubits, c2.qubits)
        self.assertListEqual(self.c.gates,c2.gates)

    def test_to_qc_and_back(self):
        s = self.c.to_qc()
        c2 = Circuit.from_qc(s)
        self.assertEqual(self.c.qubits, c2.qubits)
        self.assertListEqual(self.c.gates,c2.gates)

    def test_to_quipper_and_back(self):
        s = self.c.to_quipper()
        c2 = Circuit.from_quipper(s)
        self.assertEqual(self.c.qubits, c2.qubits)
        self.assertListEqual(self.c.gates,c2.gates)

    def test_yphase_to_quipper_and_back(self):
        # Regression test for #526.
        from pyzx.circuit.gates import YPhase, Y
        self.assertEqual(str(YPhase(0, Fraction(1,3))), "YPhase(0,phase=1/3)")
        self.assertEqual(str(Y(0)), "Y(0)")
        for gate in [YPhase(0, Fraction(1,3)), YPhase(0, Fraction(-3,4)), Y(0)]:
            with self.subTest(gate=str(gate)):
                c = Circuit(1)
                c.add_gate(gate)
                c2 = Circuit.from_quipper(c.to_quipper())
                self.assertTrue(compare_tensors(c.to_matrix(), c2.to_matrix(), preserve_scalar=False))

    def test_cswap_to_qc_and_quipper_and_back(self):
        # CSWAP used to be exported as CCZ, inherited from its base class.
        for qubits in [(0, 1, 2), (2, 0, 1), (1, 2, 0)]:
            c = Circuit(3)
            c.add_gate("CSWAP", *qubits)
            for c2 in [Circuit.from_qc(c.to_qc()), Circuit.from_quipper(c.to_quipper())]:
                with self.subTest(qubits=qubits):
                    self.assertTrue(compare_tensors(c.to_matrix(), c2.to_matrix(), preserve_scalar=False))
    def test_qsim_single_qubit_gates(self):
        from pyzx.circuit.qsimparser import parse_qsim
        h = (1 + 1j) / 2
        s = 1 / np.sqrt(2)
        # Matrices of qsim's GateX2, GateY2 and GateHZ2 (lib/gates_qsim.h)
        expected = {
            'x_1_2': np.array([[h, h.conjugate()], [h.conjugate(), h]]),
            'y_1_2': np.array([[h, -h], [h, h]]),
            'hz_1_2': np.array([[h, -1j * s], [s, h]]),
        }
        for name, matrix in expected.items():
            with self.subTest(gate=name):
                c = parse_qsim("1\n0 {} 0\n".format(name))
                self.assertTrue(compare_tensors(c.to_matrix(), matrix, preserve_scalar=False))

    def test_qsim_unsupported_gate_raises(self):
        from pyzx.circuit.qsimparser import parse_qsim
        with self.assertRaises(TypeError):
            parse_qsim("2\n0 h 0\n")

    def test_xcx_graph_and_quipper_roundtrip(self):
        # CX is an alias for CNOT
        self.assertIs(CX, CNOT)
        c_cx = Circuit(2)
        c_cx.add_gate("CX", 0, 1)
        self.assertIsInstance(c_cx.gates[0], CNOT)

        # XCX gate roundtrip
        c = Circuit(2)
        c.add_gate("XCX", 0, 1)
        self.assertIsInstance(c.gates[0], XCX)

        # Graph roundtrip with zh=True preserving XCX gate
        g = c.to_graph(zh=True)
        c_from_graph = Circuit.from_graph(g)
        self.assertEqual(len(c_from_graph.gates), 1)
        self.assertIsInstance(c_from_graph.gates[0], XCX)
        self.assertTrue(compare_tensors(c.to_tensor(), c_from_graph.to_tensor(), True))

        # Quipper roundtrip
        q_str = c.to_quipper()
        self.assertIn('QGate["X"](1) with controls=[+0]', q_str)
        c_from_quipper = Circuit.from_quipper(q_str)
        self.assertEqual(len(c_from_quipper.gates), 1)
        self.assertIsInstance(c_from_quipper.gates[0], XCX)
        self.assertEqual(c.gates, c_from_quipper.gates)
        self.assertTrue(compare_tensors(c.to_tensor(), c_from_quipper.to_tensor(), True))

    def test_load_quipper_from_file(self):
        c1 = Circuit.from_quipper_file(os.path.join(mydir,"test_circuit.circuit"))
        c2 = Circuit.from_quipper_file(os.path.join(mydir,"test_circuit_nocontrol_noqubits.circuit"))
        self.assertEqual(c1.qubits, c2.qubits)
        self.assertListEqual(c2.gates,c2.gates)

    def test_cliffordT_preserves_graph_semantics(self):
        for i in range(1,5):
            with self.subTest(i):
                random.seed(SEED)
                g = cliffordT(i,20,0.2)
                c = Circuit.from_graph(g)
                g2 = c.to_graph()
                t = tensorfy(g,False)
                t2 = tensorfy(g2,False)
                self.assertTrue(compare_tensors(t,t2, False))

    def test_cliffordT_raises_exception_with_pcnot(self):
        self.assertRaises(ValueError, cliffordT, 1, 1, p_cnot=0.1)

    def test_cliffords_preserves_graph_semantics(self):
        random.seed(SEED)
        g = cliffords(5,30)
        c = Circuit.from_graph(g)
        g2 = c.to_graph()
        t = tensorfy(g,False)
        t2 = tensorfy(g2,False)
        self.assertTrue(compare_tensors(t,t2,False))

    def test_circuit_extract_preserves_semantics(self):
        random.seed(SEED)
        g = cliffordT(5, 70, 0.15)
        t = g.to_tensor(False)
        clifford_simp(g)
        c = extract_circuit(g)
        t2 = c.to_tensor(False)
        self.assertTrue(compare_tensors(t,t2,False))

    def test_two_qubit_gate_semantics(self):
        c = Circuit(2)
        c.add_gate("CNOT",0,1)
        cnot_matrix = np.array([[1,0,0,0],[0,1,0,0],[0,0,0,1],[0,0,1,0]])
        self.assertTrue(compare_tensors(c.to_matrix(),cnot_matrix))
        c = Circuit(2)
        c.add_gate("CZ",0,1)
        cz_matrix = np.array([[1,0,0,0],[0,1,0,0],[0,0,1,0],[0,0,0,-1]])
        self.assertTrue(compare_tensors(c.to_matrix(),cz_matrix))

    def test_gate_equality_compares_phases(self):
        from pyzx.circuit.gates import U2, U3, CU3, CU, ConditionalGate
        self.assertEqual(U3(0, Fraction(1,2), Fraction(1,4), 0), U3(0, Fraction(1,2), Fraction(1,4), 0))
        self.assertNotEqual(U3(0, Fraction(1,2), Fraction(1,4), Fraction(-1,2)), U3(0, 0, 0, 0))
        self.assertNotEqual(U2(0, Fraction(1,3), 0), U2(0, 0, Fraction(1,3)))
        self.assertNotEqual(CU3(0, 1, Fraction(1,3), 0, 0), CU3(0, 1, 0, 0, 0))
        self.assertNotEqual(CU(0, 1, 0, 0, 0, Fraction(1,4)), CU(0, 1, 0, 0, 0, 0))
        self.assertNotEqual(ConditionalGate("c", 1, U3(0, Fraction(1,2), 0, 0), 1),
                            ConditionalGate("c", 1, U3(0, 0, 0, 0), 1))

    def test_tcount_of_composite_gates(self):
        # Gates without their own tcount, like CRZ and CHAD, used to be counted as 0.
        from pyzx.circuit.gates import CHAD, CPhase, CRX, CRY, CRZ, CSWAP, CY, CZ, RXX, SWAP, YPhase
        quarter, half, one = Fraction(1, 4), Fraction(1, 2), Fraction(1)
        for gate, expected in [
            (CHAD(0, 1), 2), (CSX(0, 1), 3), (CSX(0, 1, adjoint=True), 3),
            (CRX(0, 1, half), 2), (CRY(0, 1, half), 2), (CRZ(0, 1, half), 2), (CPhase(0, 1, half), 3),
            (RXX(0, 1, quarter), 3), (U2(0, quarter, quarter), 2), (U3(0, quarter, quarter, quarter), 3),
            (CU3(0, 1, half, Fraction(0), Fraction(0)), 2), (CU(0, 1, half, Fraction(0), Fraction(0), quarter), 3),
            (CSWAP(0, 1, 2), 7), (YPhase(0, quarter), 1), (RZZ(0, 1, quarter), 1),
            (CRX(0, 1, one), 0), (CRY(0, 1, one), 0), (CRZ(0, 1, one), 0), (CPhase(0, 1, one), 0),
            (U3(0, half, one, -half), 0), (CNOT(0, 1), 0), (CY(0, 1), 0), (CZ(0, 1), 0), (XCX(0, 1), 0), (SWAP(0, 1), 0),
        ]:
            with self.subTest(gate=str(gate)):
                c = Circuit(3)
                c.add_gate(gate)
                self.assertEqual(c.tcount(), expected)
                self.assertEqual(c.stats_dict()["tcount"], expected)
                self.assertEqual(c.to_basic_gates().tcount(), expected)
                self.assertEqual(tcount(c.to_graph()), expected)

    def test_tcount_of_qft(self):
        c = qft(4)
        self.assertEqual(c.tcount(), 18)
        self.assertEqual(c.tcount(), tcount(c.to_graph()))

    def test_tcount_of_symbolic_phases(self):
        from pyzx.circuit.gates import CRZ, XPhase, YPhase
        a, b = new_var('a', is_bool=False), new_var('b', is_bool=True)
        for gate in (ZPhase, XPhase, YPhase):
            self.assertEqual(gate(0, a).tcount(), 1)
            self.assertEqual(gate(0, b).tcount(), 0)
        self.assertEqual(CRZ(0, 1, a).tcount(), 2)

    def test_measurement_gate(self):
        c = Circuit(2)
        c1 = Circuit(2)
        c.add_gate("Measurement", 0)
        c1.add_gate("Measurement", 0, None)

        self.assertTrue(c.gates[0] == c1.gates[0])
        g = c.to_graph()
        g1 = c1.to_graph()
        self.assertTrue(len(g.vertices()) == len(g1.vertices()))


    def test_verify_equality_permutation_option(self):
        c1 = Circuit(2)
        c2 = Circuit(2)
        c2.add_gate("SWAP",0,1)
        self.assertTrue(c1.verify_equality(c2,up_to_swaps=True))
        self.assertFalse(c1.verify_equality(c2,up_to_swaps=False))

    def test_from_graph_rejects_conditional_gate(self):
        from pyzx.circuit.gates import ConditionalGate, Measurement, S
        from pyzx.circuit.graphparser import graph_to_circuit
        circuit = Circuit(2, bit_amount=1)
        circuit.add_gate("HAD", 0)
        circuit.add_gate("HAD", 1)
        circuit.add_gate(Measurement(0, result_bit=0))
        circuit.add_gate(ConditionalGate("c", 1, S(1), 1))

        for compress_rows in (True, False):
            graph = circuit.to_graph(compress_rows=compress_rows)
            for converter in (Circuit.from_graph, graph_to_circuit):
                for split_phases in (True, False):
                    with self.subTest(compress_rows=compress_rows,
                                      converter=converter.__name__,
                                      split_phases=split_phases):
                        with self.assertRaisesRegex(
                                NotImplementedError, "does not support conditional gates"):
                            converter(graph, split_phases=split_phases)

    def test_from_graph_preserves_symbolic_rotations(self):
        from pyzx.circuit.graphparser import graph_to_circuit
        from pyzx.symbolic import new_var

        for gate_name in ("ZPhase", "XPhase"):
            circuit = Circuit(1)
            circuit.add_gate(gate_name, 0, phase=new_var("alpha", is_bool=False))
            graph = circuit.to_graph()
            for converter in (Circuit.from_graph, graph_to_circuit):
                with self.subTest(gate=gate_name, converter=converter.__name__):
                    self.assertEqual(converter(graph).gates, circuit.gates)

    def test_adjoint_of_parametrised_gates(self):
        # Regression test for #519: gates storing their angles in .phases instead of .phase
        # were returned unchanged by to_adjoint.
        gates = [
            U2(0, Fraction(1,3), Fraction(3,4)),
            U3(0, Fraction(1,2), Fraction(1,4), Fraction(-1,2)),
            CU3(0, 1, Fraction(1,3), Fraction(1,4), Fraction(5,6)),
            CU(0, 1, Fraction(1,3), Fraction(1,4), Fraction(5,6), Fraction(1,8)),
            CSX(0, 1),
            CSX(1, 0),
        ]
        for gate in gates:
            with self.subTest(gate=str(gate)):
                c = Circuit(2)
                c.add_gate(gate)
                adj = c.adjoint()
                self.assertTrue(compare_tensors(c.to_matrix().conj().T, adj.to_matrix(), preserve_scalar=False))
                self.assertTrue(compare_tensors(adj.adjoint().to_matrix(), c.to_matrix(), preserve_scalar=False))
                # verify_equality is only a one-sided check, and full_reduce cannot prove
                # the controlled gates with generic angles equal to themselves.
                if not isinstance(gate, (CU3, CU)):
                    self.assertTrue(c.verify_equality(c.copy()))

    def test_fsim_adjoint_not_silently_wrong(self):
        # FSim stores its angles in theta/phi, so the generic to_adjoint returned the gate unchanged
        # and verify_equality reported non-equivalent circuits as equal.
        c1 = Circuit(2)
        c1.add_gate(FSim(0, 1, Fraction(1, 2), Fraction(1, 2)))
        c2 = Circuit(2)
        for _ in range(3):
            c2.add_gate(FSim(0, 1, Fraction(1, 2), Fraction(1, 2)))
        with self.assertRaises(NotImplementedError):
            c1.adjoint()
        with self.assertRaises(NotImplementedError):
            c1.verify_equality(c2)

    def test_adjoint_of_conditional_gate(self):
        header = 'OPENQASM 2.0;\ninclude "qelib1.inc";\nqreg q[1];\ncreg c[2];\n'
        cases = [
            ("s q[0];", "sdg q[0];"),
            ("sdg q[0];", "s q[0];"),
            ("t q[0];", "tdg q[0];"),
            ("rz(pi/4) q[0];", "rz(-0.25*pi) q[0];"),
        ]
        for inner, expected in cases:
            with self.subTest(inner=inner):
                c = Circuit.from_qasm(header + "if(c==2) " + inner)
                gate = c.gates[0]
                before = gate.to_qasm()
                adj = c.adjoint().gates[0]
                self.assertEqual(adj.to_qasm(), "if(c==2) " + expected)
                self.assertEqual(adj.condition_register, gate.condition_register)
                self.assertEqual(adj.condition_value, gate.condition_value)
                self.assertEqual(adj.register_size, gate.register_size)
                self.assertEqual(adj.target, gate.target)
                self.assertEqual(gate.to_qasm(), before)
                check = Circuit(1)
                check.add_gate(gate.inner_gate)
                check.add_gate(adj.inner_gate)
                self.assertTrue(compare_tensors(check.to_matrix(), Circuit(1).to_matrix(), preserve_scalar=False))

    def test_verify_equality_u3(self):
        header = 'OPENQASM 2.0;\ninclude "qelib1.inc";\nqreg q[1];\n'
        left = Circuit.from_qasm(header + "u3(pi/2,pi/4,-pi/2) q[0];")
        right = Circuit.from_qasm(header + "u3(-pi/2,pi/2,-pi/4) q[0];")
        self.assertFalse(left.verify_equality(right))
        self.assertTrue(left.verify_equality(left.copy()))

    def test_csx_adjoint_to_qasm(self):
        c = Circuit(2)
        c.add_gate(CSX(0, 1, adjoint=True))
        qasm = c.to_qasm()
        self.assertNotIn('undefined', qasm)
        self.assertIn('csxdg q[0], q[1];', qasm)
        c2 = Circuit.from_qasm(qasm)
        self.assertEqual(len(c2.gates), 1)
        self.assertIsInstance(c2.gates[0], CSX)
        self.assertTrue(c2.gates[0].adjoint)
        self.assertEqual(c.gates, c2.gates)
        self.assertTrue(c.verify_equality(c2))

    def test_csx_adjoint_to_qc(self):
        c = Circuit(2)
        c.add_gate(CSX(0, 1, adjoint=True))
        self.assertNotIn('undefined', c.to_qc())
        c2 = Circuit.from_qc(c.to_qc())
        self.assertTrue(c.verify_equality(c2))

@unittest.skipUnless(np, "numpy needs to be installed for this to run")
class TestPhaseGadgetGate(unittest.TestCase):
    def test_gate_creation(self):
        pg = PhaseGadget(Fraction(1, 4), 0, 1, 2)
        self.assertIsInstance(pg, ParityPhase)
        self.assertEqual(pg.name, 'PhaseGadget')
        self.assertEqual(pg.phase, Fraction(1, 4))
        self.assertEqual(pg.targets, (0, 1, 2))
        self.assertTrue(pg.as_gadget)
        self.assertEqual(str(pg), 'PhaseGadget(1/4, 0, 1, 2)')

    def test_as_gadget_parameter(self):
        # Test direct use of as_gadget parameter on ParityPhase.
        pp = ParityPhase(Fraction(1, 4), 0, 1, 2, as_gadget=True)
        self.assertTrue(pp.as_gadget)
        self.assertEqual(pp.phase, Fraction(1, 4))
        self.assertEqual(pp.targets, (0, 1, 2))

        # Default should be False.
        pp2 = ParityPhase(Fraction(1, 4), 0, 1, 2)
        self.assertFalse(pp2.as_gadget)

    def test_add_to_circuit(self):
        c = Circuit(3)
        c.add_gate("PhaseGadget", Fraction(1, 2), 0, 1, 2)
        self.assertIsInstance(c.gates[0], ParityPhase)
        self.assertEqual(c.gates[0].phase, Fraction(1, 2))
        self.assertEqual(c.gates[0].targets, (0, 1, 2))
        self.assertTrue(c.gates[0].as_gadget)

        c2 = Circuit(3)
        c2.add_gate(PhaseGadget(Fraction(1, 4), 0, 2))
        self.assertEqual(c2.gates[0].phase, Fraction(1, 4))
        self.assertEqual(c2.gates[0].targets, (0, 2))
        self.assertTrue(c2.gates[0].as_gadget)

    def test_to_graph_structure(self):
        c = Circuit(3)
        c.add_gate("PhaseGadget", Fraction(1, 4), 0, 1, 2)
        g = c.to_graph()

        leaf_candidates = [v for v in g.vertices()
                           if g.type(v) == VertexType.Z
                           and g.phase(v) == Fraction(1, 4)
                           and g.vertex_degree(v) == 1]

        self.assertEqual(len(leaf_candidates), 1, "Should find exactly one phase gadget leaf")
        leaf = leaf_candidates[0]

        hub = list(g.neighbors(leaf))[0]
        self.assertEqual(g.type(hub), VertexType.Z)
        self.assertEqual(g.phase(hub), 0)

        self.assertEqual(g.vertex_degree(hub), 4)

        self.assertEqual(g.edge_type(g.edge(leaf, hub)), EdgeType.HADAMARD)

        neighbors = list(g.neighbors(hub))
        neighbors.remove(leaf)
        for n in neighbors:
            self.assertEqual(g.edge_type(g.edge(hub, n)), EdgeType.HADAMARD)
            self.assertEqual(g.type(n), VertexType.Z)
            self.assertEqual(g.phase(n), 0)

    def test_extract_phase_gadget(self):
        c = Circuit(3)
        c.add_gate("PhaseGadget", Fraction(1, 4), 0, 1, 2)
        g = c.to_graph()

        c2 = extract_circuit(g)
        self.assertEqual(c.qubits, c2.qubits)

        self.assertTrue(compare_tensors(c.to_tensor(), c2.to_tensor(), False))

    def test_gadget_vs_basic_gates_semantics(self):
        # ParityPhase with as_gadget=True and as_gadget=False should have the exact same semantics including scalar.
        for k in (1, 2, 3, 4):
            for phase in (0, Fraction(1, 4), Fraction(1, 2), Fraction(3, 4), 1):
                c_gadget = Circuit(k)
                c_gadget.add_gate(ParityPhase(phase, *range(k), as_gadget=True))

                c_basic = Circuit(k)
                c_basic.add_gate(ParityPhase(phase, *range(k), as_gadget=False))

                # Tensors must match with scalar preserved.
                self.assertTrue(compare_tensors(c_gadget.to_tensor(), c_basic.to_tensor(), True))
                # The gate must be strictly unitary.
                m = c_gadget.to_matrix()
                self.assertTrue(np.allclose(m @ m.conj().T, np.eye(2**k)))

    def test_parity_phase_copy_preserves_as_gadget(self):
        pp = ParityPhase(Fraction(1, 4), 0, 1, 2, as_gadget=True)
        pp_copy = pp.copy()
        self.assertTrue(pp_copy.as_gadget)
        self.assertEqual(pp_copy.phase, pp.phase)
        self.assertEqual(pp_copy.targets, pp.targets)

        pp2 = ParityPhase(Fraction(1, 4), 0, 1, 2, as_gadget=False)
        pp2_copy = pp2.copy()
        self.assertFalse(pp2_copy.as_gadget)

    def test_phase_gadget_copy(self):
        pg = PhaseGadget(Fraction(1, 4), 0, 1, 2)
        pg_copy = pg.copy()
        self.assertIsInstance(pg_copy, PhaseGadget)
        self.assertEqual(pg_copy.phase, Fraction(1, 4))
        self.assertEqual(pg_copy.targets, (0, 1, 2))
        self.assertTrue(pg_copy.as_gadget)

    def test_phase_gadget_circuit_operations(self):
        c = Circuit(3)
        c.add_gate(PhaseGadget(Fraction(1, 4), 0, 1, 2))
        c_copy = c.copy()
        self.assertEqual(len(c_copy.gates), 1)
        self.assertIsInstance(c_copy.gates[0], PhaseGadget)
        self.assertTrue(c_copy.gates[0].as_gadget)

        c_adj = c.adjoint()
        self.assertEqual(len(c_adj.gates), 1)
        self.assertEqual(c_adj.gates[0].phase, -Fraction(1, 4))
        self.assertTrue(c_adj.gates[0].as_gadget)

        c_tensor = c @ c
        self.assertEqual(c_tensor.qubits, 6)
        self.assertEqual(c_tensor.gates[1].targets, (3, 4, 5))

    def test_phase_gadget_export(self):
        c = Circuit(3)
        c.add_gate(PhaseGadget(Fraction(1, 4), 0, 1, 2))
        qasm = c.to_qasm()
        self.assertNotIn("undefined", qasm)
        self.assertIn("cx q[0], q[1];", qasm)
        self.assertIn("rz(0.25*pi) q[2];", qasm)
        self.assertNotIn("undefined", c.to_qc())
        self.assertNotIn("undefined", c.to_quipper())

    def test_phase_gadget_to_basic_gates(self):
        pg = PhaseGadget(Fraction(1, 4), 0, 1)
        bg = pg.to_basic_gates()
        self.assertEqual(bg, [CNOT(0, 1), ZPhase(1, Fraction(1, 4)), CNOT(0, 1)])
        for b in bg:
            self.assertEqual(b.to_basic_gates(), [b])

        c = Circuit(3)
        c.add_gate(PhaseGadget(Fraction(1, 4), 0, 1, 2))
        c_basic = c.to_basic_gates()
        self.assertEqual(len(c_basic.gates), 5)  # 2 CNOTs + 1 ZPhase + 2 CNOTs
        self.assertFalse(any(isinstance(g, ParityPhase) for g in c_basic.gates))
        self.assertTrue(compare_tensors(c.to_tensor(), c_basic.to_tensor(), True))

        # preserve_gadgets=True retains the PhaseGadget
        c_pres = c.to_basic_gates(preserve_gadgets=True)
        self.assertEqual(len(c_pres.gates), 1)
        self.assertIsInstance(c_pres.gates[0], PhaseGadget)

        # to_graph() still creates the native phase gadget structure in ZX-graph
        g = c.to_graph()
        leaf_candidates = [v for v in g.vertices()
                           if g.type(v) == VertexType.Z
                           and g.phase(v) == Fraction(1, 4)
                           and g.vertex_degree(v) == 1]
        self.assertEqual(len(leaf_candidates), 1)
        hub = list(g.neighbors(leaf_candidates[0]))[0]
        self.assertTrue(g.is_phase_gadget(hub))

    def test_rzz_gate_operations(self):
        rzz = RZZ(0, 1, Fraction(1, 4))
        self.assertEqual(rzz.name, 'RZZ')
        self.assertEqual(str(rzz), 'RZZ(0,1,phase=1/4)')
        self.assertEqual(repr(rzz), 'RZZ(0,1,phase=1/4)')
        rzz_copy = rzz.copy()
        self.assertIsInstance(rzz_copy, RZZ)
        self.assertEqual(rzz_copy.name, 'RZZ')
        self.assertEqual(str(rzz_copy), 'RZZ(0,1,phase=1/4)')
        self.assertEqual(rzz_copy.control, 0)
        self.assertEqual(rzz_copy.target, 1)
        self.assertEqual(rzz_copy.targets, (0, 1))
        self.assertEqual(rzz_copy.phase, Fraction(1, 4))

        rzz_adj = rzz.to_adjoint()
        self.assertEqual(rzz_adj.name, 'RZZ')
        self.assertEqual(str(rzz_adj), 'RZZ(0,1,phase=-1/4)')
        self.assertEqual(rzz_adj.phase, -Fraction(1, 4))
        self.assertEqual(rzz_adj.control, 0)
        self.assertEqual(rzz_adj.target, 1)

    def test_gate_string_representations(self):
        pp = ParityPhase(Fraction(1, 4), 0, 1)
        self.assertEqual(str(pp), 'ParityPhase(1/4, 0, 1)')
        self.assertEqual(repr(pp), 'ParityPhase(1/4, 0, 1)')

        pp_gadget = ParityPhase(Fraction(1, 4), 0, 1, as_gadget=True)
        self.assertEqual(str(pp_gadget), 'ParityPhase(1/4, 0, 1, as_gadget=True)')
        self.assertEqual(repr(pp_gadget), 'ParityPhase(1/4, 0, 1, as_gadget=True)')

        pg = PhaseGadget(Fraction(1, 4), 0, 1)
        self.assertEqual(pg.name, 'PhaseGadget')
        self.assertEqual(str(pg), 'PhaseGadget(1/4, 0, 1)')
        self.assertEqual(repr(pg), 'PhaseGadget(1/4, 0, 1)')
        self.assertEqual(str(pg.copy()), 'PhaseGadget(1/4, 0, 1)')
        self.assertEqual(str(pg.to_adjoint()), 'PhaseGadget(-1/4, 0, 1)')

        rzz = RZZ(0, 1, Fraction(1, 4))
        self.assertEqual(rzz.name, 'RZZ')
        self.assertEqual(str(rzz), 'RZZ(0,1,phase=1/4)')
        self.assertEqual(repr(rzz), 'RZZ(0,1,phase=1/4)')
        self.assertEqual(str(rzz.copy()), 'RZZ(0,1,phase=1/4)')
        self.assertEqual(str(rzz.to_adjoint()), 'RZZ(0,1,phase=-1/4)')

    def test_rzz_reposition(self):
        rzz = RZZ(0, 1, Fraction(1, 4))
        rzz_rep = rzz.reposition([2, 3])
        self.assertEqual(rzz_rep.control, 2)
        self.assertEqual(rzz_rep.target, 3)
        self.assertEqual(rzz_rep.targets, (2, 3))
        # Original should be unchanged
        self.assertEqual(rzz.control, 0)
        self.assertEqual(rzz.target, 1)
        self.assertEqual(rzz.targets, (0, 1))
        self.assertIn("q[2], q[3]", rzz_rep.to_qasm())

    def test_rzz_circuit_operations(self):
        c = Circuit(2)
        c.add_gate(RZZ(0, 1, Fraction(1, 4)))
        c_copy = c.copy()
        self.assertEqual(c_copy.gates[0], c.gates[0])

        c_adj = c.adjoint()
        self.assertEqual(c_adj.gates[0].phase, -Fraction(1, 4))

        c_tens = c @ c
        self.assertEqual(c_tens.qubits, 4)
        self.assertEqual(c_tens.gates[1].control, 2)
        self.assertEqual(c_tens.gates[1].target, 3)

    def test_parity_phase_rzz_equality(self):
        rzz = RZZ(0, 1, Fraction(1, 4))
        pp = ParityPhase(Fraction(1, 4), 0, 1)
        pg = PhaseGadget(Fraction(1, 4), 0, 1)
        self.assertNotEqual(rzz, pp)
        self.assertNotEqual(rzz, pg)
        self.assertNotEqual(pp, pg)
        self.assertEqual(pg, ParityPhase(Fraction(1, 4), 0, 1, as_gadget=True))
        self.assertEqual(ParityPhase(Fraction(1, 4), 0, 1, as_gadget=True), pg)
        self.assertEqual(RZZ(0, 1, Fraction(1, 4)), RZZ(1, 0, Fraction(1, 4)))

    def test_parity_phase_validation(self):
        with self.assertRaises(ValueError):
            ParityPhase(Fraction(1, 4))
        with self.assertRaises(ValueError):
            ParityPhase(Fraction(1, 4), 0, 0)
        with self.assertRaises(ValueError):
            RZZ(1, 1, Fraction(1, 4))

    def test_qasm_roundtrip_semantic_equivalence(self):
        c_pg = Circuit(3)
        c_pg.add_gate(PhaseGadget(Fraction(1, 4), 0, 1, 2))
        c_pg_rt = Circuit.from_qasm(c_pg.to_qasm())
        self.assertTrue(compare_tensors(c_pg.to_tensor(), c_pg_rt.to_tensor(), True))

        c_rzz = Circuit(2)
        c_rzz.add_gate(RZZ(0, 1, Fraction(1, 4)))
        c_rzz_rt = Circuit.from_qasm(c_rzz.to_qasm())
        self.assertTrue(compare_tensors(c_rzz.to_tensor(), c_rzz_rt.to_tensor(), False))

    def test_rzz_reposition_non_identity(self):
        rzz = RZZ(0, 1, Fraction(1, 4))
        rzz_rep = rzz.reposition([2, 0])
        self.assertEqual(rzz_rep.control, 2)
        self.assertEqual(rzz_rep.target, 0)
        self.assertEqual(rzz_rep.targets, (2, 0))
        self.assertEqual(rzz_rep.targets, (rzz_rep.control, rzz_rep.target))

    def test_phase_gadget_copy_to_graph_structure(self):
        pg = PhaseGadget(Fraction(1, 4), 0, 1, 2)
        pg_copy = pg.copy()
        c = Circuit(3)
        c.add_gate(pg_copy)
        g = c.to_graph()
        leaf_candidates = [v for v in g.vertices()
                           if g.type(v) == VertexType.Z
                           and g.phase(v) == Fraction(1, 4)
                           and g.vertex_degree(v) == 1]
        self.assertEqual(len(leaf_candidates), 1)
        hub = list(g.neighbors(leaf_candidates[0]))[0]
        self.assertTrue(g.is_phase_gadget(hub))

    def test_fsim_reposition(self):
        g = FSim(0, 1, Fraction(1, 2), Fraction(1, 4))
        g2 = g.reposition([2, 3, 0, 1])
        self.assertEqual(g2.control, 2)
        self.assertEqual(g2.target, 3)
        # Original should be unchanged.
        self.assertEqual(g.control, 0)
        self.assertEqual(g.target, 1)


@unittest.skipUnless(np, "numpy needs to be installed for this to run")
class TestPauliExponential(unittest.TestCase):
    def test_mixed_axis_graph_and_adjoint(self):
        angle = -Fraction(9, 4)
        x = np.array([[0, 1], [1, 0]])
        y = np.array([[0, -1j], [1j, 0]])
        z = np.diag([1, -1])
        pauli = np.kron(np.kron(x, np.eye(2)), np.kron(y, z))
        theta = np.pi * float(angle) / 2
        expected = np.cos(theta) * np.eye(16) - 1j * np.sin(theta) * pauli

        circuit = Circuit(4)
        circuit.add_gate("PauliExponential", ["X", "Y", "Z"], angle, 0, 2, 3)
        graph = circuit.to_graph()
        gadget_degrees = [graph.vertex_degree(v) for v in graph.vertices() if graph.is_phase_gadget(v)]
        self.assertEqual(gadget_degrees, [4])
        np.testing.assert_allclose(graph.to_matrix(), expected, atol=1e-12)
        np.testing.assert_allclose(circuit.adjoint().to_matrix(), expected.conj().T, atol=1e-12)
        self.assertEqual(circuit.tcount(), 1)

        remapped = Circuit(4)
        remapped.add_circuit(circuit, mask=[3, 2, 0, 1])
        self.assertEqual(remapped.gates, [PauliExponential("XYZ", angle, 3, 0, 1)])

        prefix = Circuit(1)
        prefix.add_gate("HAD", 0)
        tensored = prefix @ circuit
        self.assertEqual(tensored.gates[-1], PauliExponential("XYZ", angle, 1, 3, 4))
        np.testing.assert_allclose(tensored.to_matrix(), np.kron(prefix.to_matrix(), expected), atol=1e-12)

    def test_all_z_scalar_relative_to_parity_gates(self):
        for angle, tcount in ((Fraction(-1, 2), 0), (Fraction(1, 4), 1)):
            rotation = PauliExponential("ZZ", angle, 0, 2)
            expected = np.exp(1j * np.pi * float(angle) / 2) * rotation.to_graph().to_matrix()
            self.assertEqual(rotation.tcount(), tcount)
            for gate_class in (ParityPhase, PhaseGadget):
                with self.subTest(angle=angle, gate_class=gate_class):
                    circuit = Circuit(3)
                    circuit.add_gate(gate_class(angle, 0, 2))
                    np.testing.assert_allclose(circuit.to_matrix(), expected, atol=1e-12)

    def test_basic_gates_and_exports_up_to_global_phase(self):
        for pauli, angle in (("XY", Fraction(-1, 4)), ("ZZ", Fraction(0))):
            with self.subTest(pauli=pauli, angle=angle):
                circuit = Circuit(2)
                gate = PauliExponential(pauli, angle, 0, 1)
                circuit.add_gate(gate)
                expected = circuit.to_matrix()
                quipper = circuit.to_quipper()
                self.assertIn('QRot["exp(-i%Z)",', quipper)
                if angle == 0:
                    self.assertEqual(gate.to_basic_gates(), PhaseGadget(angle, 0, 1).to_basic_gates())
                for alternative in (
                    circuit.to_basic_gates(),
                    Circuit.from_qasm(circuit.to_qasm()),
                    Circuit.from_qasm(circuit.to_qasm(version=3)),
                    Circuit.from_qc(circuit.to_qc()),
                    Circuit.from_quipper(quipper),
                ):
                    actual = alternative.to_matrix()
                    phase = np.vdot(expected, actual) / len(expected)
                    self.assertAlmostEqual(abs(phase), 1)
                    np.testing.assert_allclose(actual, phase * expected, atol=1e-12)

    def test_symbolic_angle_and_scalar(self):
        from pyzx.symbolic import new_var

        angle = new_var("theta", is_bool=False)
        graph = PauliExponential("Y", angle, 0).to_graph()
        bound = graph.substitute_variables({"theta": Fraction(1)})
        np.testing.assert_allclose(bound.to_matrix(), [[0, -1], [1, 0]], atol=1e-12)

    def test_text_export_rejects_unbound_angle(self):
        from pyzx.symbolic import new_var

        angle = new_var("theta", is_bool=False) / 2
        circuit = Circuit(2)
        circuit.add_gate(PauliExponential("ZZ", angle, 0, 1))
        for export in (circuit.to_qasm, circuit.to_qc, circuit.to_quipper):
            with self.subTest(export=export.__name__):
                with self.assertRaisesRegex(TypeError, "bind the Pauli exponential angle"):
                    export()

    def test_rejects_invalid_paulis_and_targets(self):
        cases = (("I", [0]), ("-X", [0, 1]), (["XY"], [0]), ("ZZ", [0]),
                 ("ZZ", [0, 0]), ("Z", [-1]), ("Z", [0.5]), ("", []))
        for pauli, targets in cases:
            with self.subTest(pauli=pauli, targets=targets), self.assertRaises(ValueError):
                PauliExponential(pauli, Fraction(1, 3), *targets)
        gate = PauliExponential("ZY", Fraction(1, 3), 0, 1)
        for mask in ([0, 0], [0, -1]):
            with self.subTest(mask=mask), self.assertRaises(ValueError):
                gate.reposition(mask)


if __name__ == '__main__':
    unittest.main()

