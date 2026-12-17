import itertools
import unittest

import numpy as np

import pyzx as zx
from pyzx.circuit.gates import InitAncilla


I = np.eye(2, dtype=complex)
X = np.array([[0, 1], [1, 0]], dtype=complex)
Y = np.array([[0, -1j], [1j, 0]], dtype=complex)
Z = np.diag([1, -1]).astype(complex)


def pauli_matrix(row):
    """Independent dense interpretation of a signed binary row."""
    m = (len(row)-1)//2
    result = np.array([[(-1)**int(row[-1])]], dtype=complex)
    for q in range(m):
        result = np.kron(result, (I, X, Z, Y)[int(row[q]) + 2*int(row[m+q])])
    return result


class TestCliffordTableau(unittest.TestCase):
    def check_synthesis(self, rows):
        tableau = zx.CliffordTableau(rows)
        n, m = tableau.n_inputs, tableau.n_outputs
        circuit = tableau.to_circuit()
        self.assertEqual(circuit.qubits, n)
        self.assertEqual(circuit.gates[:m-n], [InitAncilla(q) for q in range(n, m)])
        matrix = circuit.to_matrix()
        self.assertEqual(matrix.shape, (1 << m, 1 << n))
        gram = matrix.conj().T @ matrix
        # Each unnormalised plus state doubles the squared norm.
        np.testing.assert_allclose(gram, 2**(m-n) * np.eye(1 << n), atol=1e-9)
        # Signed intertwining and stabiliser relations determine the isometry.
        for i, row in enumerate(tableau.matrix):
            expected = matrix
            if i < 2*n:
                logical = [0]*(2*n+1)
                logical[i] = 1
                expected = matrix @ pauli_matrix(logical)
            np.testing.assert_allclose(pauli_matrix(row) @ matrix, expected, atol=1e-9)

    def test_signed_single_qubit_unitaries(self):
        for x, z in itertools.permutations(((1, 0), (0, 1), (1, 1)), 2):
            for a, b in itertools.product((0, 1), repeat=2):
                with self.subTest(x=x, z=z, signs=(a, b)):
                    self.check_synthesis([list(x)+[a], list(z)+[b]])

    def test_entangling_unitary_and_isometries(self):
        examples = [
            [[0, 0, 0, 1, 0], [1, 0, 1, 0, 1],  # Signed two-qubit unitary.
             [1, 1, 1, 0, 1], [0, 0, 1, 1, 1]],
            [[1, 1, 0, 0, 0], [0, 0, 1, 0, 0],  # One-to-two encoder.
             [0, 0, 1, 1, 0]],
            [[1, 1, 1, 0, 1, 0, 1],             # Signed three-qubit state.
             [0, 0, 0, 1, 1, 0, 0], [0, 0, 0, 0, 1, 1, 0]],
        ]
        for rows in examples:
            with self.subTest(rows=rows):
                self.check_synthesis(rows)

    def test_single_qubit_preparations(self):
        for x, z in ((1, 0), (0, 1), (1, 1)):
            for sign in (0, 1):
                with self.subTest(x=x, z=z, sign=sign):
                    self.check_synthesis([[x, z, sign]])

    def test_matrix_copies_and_empty_map(self):
        original = np.eye(2, 3, dtype=bool)
        tableau = zx.CliffordTableau(original)
        original[:] = 0
        exported = tableau.matrix
        exported[:] = 1
        np.testing.assert_array_equal(tableau.matrix, np.eye(2, 3, dtype=np.uint8))
        empty = zx.CliffordTableau(np.empty((0, 1), dtype=np.uint8))
        self.assertEqual((empty.n_inputs, empty.n_outputs), (0, 0))
        self.assertEqual(empty.matrix.shape, (0, 1))
        self.assertEqual(empty.to_circuit().gates, [])

    def test_invalid_tableaux(self):
        cases = [
            [1, 0, 0], [[1, 0]], np.zeros((3, 3), dtype=int),  # Dimensions.
            [[2, 0, 0], [0, 1, 0]], [[1.0, 0, 0], [0, 1, 0]],  # Entries.
            [[1, 0, 0], [1, 0, 0]],  # Logical X/Z must anticommute.
            [[0, 0, 1]],  # Identity cannot be an independent stabiliser.
            [[1, 0, 0, 0, 0], [1, 0, 0, 0, 1]],  # Dependent stabilisers.
            [[1, 0, 0, 0, 0], [0, 0, 1, 0, 0]],  # Anticommuting stabilisers.
            [[1, 0, 0, 0, 0], [0, 0, 1, 0, 0], [1, 0, 0, 0, 0]],
        ]
        for rows in cases:
            with self.subTest(rows=rows), self.assertRaises(ValueError):
                zx.CliffordTableau(rows)


if __name__ == '__main__':
    unittest.main()
