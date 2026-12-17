# Copyright (C) 2026 - PyZX contributors
# The Aaronson-Gottesman reduction is adapted from Qiskit,
# Copyright IBM 2021, 2022, under the Apache License, Version 2.0.
# Modified to use packed signed rows and PyZX circuits, without Qiskit's
# one-qubit synthesis shortcut.
# Licensed under the Apache License, Version 2.0. See LICENSE for details.

"""Binary Clifford tableaux and reference circuit synthesis."""

from __future__ import annotations

from collections.abc import Sequence

import numpy as np

from .circuit import Circuit
from .circuit.gates import InitAncilla

__all__ = ["CliffordTableau"]

_Row = tuple[int, int, int]  # Packed X support, packed Z support, sign bit.


class CliffordTableau:
    """A signed binary tableau for a Clifford unitary or isometry.

    An n-input, m-output tableau has shape ``(n + m, 2*m + 1)``. Its rows
    are first the n logical X images, next n logical Z images, and lastly m-n
    independent output stabilisers. Columns are
    ``[x_0, ..., x_(m-1), z_0, ..., z_(m-1), r]``;
    the sign is ``(-1)^r``. (x,z)=(1,1) stands for Y.
    Wire zero is the leftmost. The dimensions are inferred from the shape
    of the matrix with 0 <= n <= m.

    Logical images satisfy ``X'_q C = C X_q`` and ``Z'_q C = C Z_q``;
    output stabilisers satisfy ``S C = C``. These specify C up to global phase.
    A state preparation has n=0. The empty map has matrix shape ``(0, 1)``.

    :param matrix: A two-dimensional matrix of integer or boolean 0/1 entries.
    :raises ValueError: For invalid dimensions, entries, commutation relations,
        or dependent output stabilisers.
    """

    __slots__ = ("_rows", "_n_outputs")

    def __init__(self, matrix: Sequence[Sequence[int]] | np.ndarray) -> None:
        data = np.asarray(matrix)
        if data.ndim != 2 or data.shape[1] % 2 != 1:
            raise ValueError("a tableau must have shape (n+m, 2*m+1)")
        m = data.shape[1] // 2
        n = data.shape[0] - m
        if not 0 <= n <= m:
            raise ValueError("tableau dimensions must satisfy 0 <= n_inputs <= n_outputs")
        if data.dtype.kind not in "biu" or np.any((data != 0) & (data != 1)):
            raise ValueError("tableau entries must be integer or boolean 0/1 values")
        rows = tuple(
            (sum(int(row[q]) << q for q in range(m)),
             sum(int(row[m + q]) << q for q in range(m)), int(row[-1]))
            for row in data
        )
        for i, row in enumerate(rows):
            for j in range(i):
                paired_logicals = j < n and i == n + j
                if _commutes(row, rows[j]) == paired_logicals:
                    raise ValueError("tableau rows violate the commutation relations")
        basis: dict[int, int] = {}
        for x, z, _ in rows[2*n:]:
            support = x | (z << m)
            while support:
                pivot = support & -support
                if pivot not in basis:
                    basis[pivot] = support
                    break
                support ^= basis[pivot]
            if not support:
                raise ValueError("output stabilisers must be independent")
        self._rows = rows
        self._n_outputs = m

    @property
    def n_inputs(self) -> int:
        """Number of input wires."""
        return len(self._rows) - self._n_outputs

    @property
    def n_outputs(self) -> int:
        """Number of output wires."""
        return self._n_outputs

    @property
    def matrix(self) -> np.ndarray:
        """Returns a copy of the signed binary tableau as a uint8 array."""
        m = self.n_outputs
        return np.array([
            [(x >> q) & 1 for q in range(m)]
            + [(z >> q) & 1 for q in range(m)] + [r]
            for x, z, r in self._rows
        ], dtype=np.uint8).reshape(len(self._rows), 2*m + 1)

    def to_circuit(self) -> Circuit:
        r"""Synthesise a Clifford circuit by Aaronson-Gottesman elimination.

        For a unitary, the circuit implements the tableau up to global phase.
        When there are more outputs than inputs, synthesis first completes
        the symplectic basis and prepends ``InitAncilla`` gates to prepare
        the extra wires in :math:`|+\rangle`. ``Circuit.qubits`` counts only
        the open inputs.

        Each ancilla gives a factor of :math:`\sqrt{2}` to the circuit
        matrix. For :math:`n` inputs and :math:`m` outputs, divide the result
        of ``Circuit.to_matrix()`` by :math:`2^{(m-n)/2}` to obtain the
        normalised isometry up to global phase.

        Synthesis does not optimise gate count, depth, or connectivity.

        See Aaronson and Gottesman, *Improved Simulation of Stabilizer
        Circuits*, Phys. Rev. A 70, 052328 (2004).
        https://doi.org/10.1103/PhysRevA.70.052328
        """
        rows = _complete(self._rows, self.n_inputs, self.n_outputs)
        unitary = _synthesise_ag(rows, self.n_outputs)
        circuit = Circuit(self.n_inputs)
        circuit.gates.extend(InitAncilla(q) for q in range(self.n_inputs, self.n_outputs))
        circuit.gates.extend(unitary.gates)
        return circuit


def _commutes(a: _Row, b: _Row) -> bool:
    r"""Return whether the Pauli strings encoded by rows ``a`` and ``b`` commute.

    They commute exactly when the binary symplectic product
    :math:`x_a \cdot z_b + z_a \cdot x_b` is zero modulo two.
    """
    return not (((a[0] & b[1]).bit_count() + (a[1] & b[0]).bit_count()) & 1)


def _complete(rows: tuple[_Row, ...], n: int, m: int) -> list[_Row]:
    """Extend to a symplectic basis, taking output stabilisers as extra X rows.

    Solve <X_j,Z_i>=delta_ji and <Z_j,Z_i>=0 for missing Z partners with
    Gaussian elimination. Adding earlier extra X rows makes the new partners
    commute with one another. Their signs are free and chosen to be positive:
    only the original logical rows and stabilisers constrain the isometry.
    """
    xs, zs, stabilizers = rows[:n], rows[n:2*n], rows[2*n:]
    if not stabilizers:
        return list(rows)
    xs += stabilizers
    equations = [z | (x << m) | (1 << (2*m + j-n) if j >= n else 0)
                 for j, (x, z, _) in enumerate(xs)]
    equations.extend(z | (x << m) for x, z, _ in zs)
    pivots = []
    rank = 0
    for col in range(2*m):
        pivot = next((j for j in range(rank, len(equations)) if equations[j] & (1 << col)), None)
        if pivot is None:
            continue
        equations[rank], equations[pivot] = equations[pivot], equations[rank]
        for j in range(len(equations)):
            if j != rank and equations[j] & (1 << col):
                equations[j] ^= equations[rank]
        pivots.append(col)
        rank += 1
    mask = (1 << m) - 1
    partners: list[_Row] = []
    for i in range(m-n):
        support = sum(1 << col for col, row in zip(pivots, equations) if row & (1 << (2*m + i)))
        x, z = support & mask, support >> m
        for j, previous in enumerate(partners):
            if not _commutes((x, z, 0), previous):
                x ^= stabilizers[j][0]
                z ^= stabilizers[j][1]
        partners.append((x, z, 0))
    return list(xs + zs) + partners


def _conjugate(rows: list[_Row], name: str, a: int, b: int | None = None) -> None:
    r"""Conjugate every tableau row in place by the Clifford gate ``name``.

    For a gate :math:`G`, replace each signed Pauli :math:`P` by
    :math:`G P G^\dagger`. Single-qubit gates act on wire ``a``.
    For ``CNOT``, ``a`` is the control and ``b`` the target.
    For ``SWAP``, wires ``a`` and ``b`` are exchanged.
    """
    bit, other = 1 << a, 0 if b is None else 1 << b
    for j, (x, z, r) in enumerate(rows):
        xa, za = bool(x & bit), bool(z & bit)
        if name == "HAD":
            r ^= xa and za
            if xa != za:
                x ^= bit
                z ^= bit
        elif name == "S":
            r ^= xa and za
            if xa:
                z ^= bit
        elif name == "Z":
            r ^= xa
        elif name == "NOT":
            r ^= za
        elif name == "SWAP":
            if xa != bool(x & other):
                x ^= bit | other
            if za != bool(z & other):
                z ^= bit | other
        elif name == "CNOT":
            xb, zb = bool(x & other), bool(z & other)
            r ^= xa and zb and (xb == za)
            if xa:
                x ^= other
            if zb:
                z ^= bit
        else:
            raise ValueError(f"unknown synthesis gate: {name}")
        rows[j] = x, z, int(r)


def _synthesise_ag(rows: list[_Row], n: int) -> Circuit:
    """Aaronson-Gottesman elimination: X pivot, X row, Z row, then signs.

    The step order follows Qiskit's clifford_decompose_ag.py (Apache-2.0),
    using packed rows instead of numpy slices and PyZX instead of Qiskit gates.
    https://github.com/Qiskit/qiskit/blob/stable/2.6/qiskit/synthesis/clifford/clifford_decompose_ag.py
    """
    reduction = Circuit(n)

    def apply(name: str, a: int, b: int | None = None) -> None:
        """Record a reduction gate and apply it to the tableau."""
        if b is None:
            reduction.add_gate(name, a)
        else:
            reduction.add_gate(name, a, b)
        _conjugate(rows, name, a, b)

    for q in range(n):
        bit = 1 << q
        # X pivot
        if not rows[q][0] & bit:
            pivot = next((j for j in range(q+1, n) if rows[q][0] & (1 << j)), None)
            if pivot is not None:
                apply("SWAP", pivot, q)
            else:
                pivot = next(j for j in range(q, n) if rows[q][1] & (1 << j))
                apply("HAD", pivot)
                if pivot != q:
                    apply("SWAP", pivot, q)
        # Clears the rest of the X image (X components and then Z components).
        for j in range(q+1, n):
            if rows[q][0] & (1 << j):
                apply("CNOT", q, j)
        if rows[q][1] >> q:
            if not rows[q][1] & bit:
                apply("S", q)
            for j in range(q+1, n):
                if rows[q][1] & (1 << j):
                    apply("CNOT", j, q)
            apply("S", q)
        # Clears the rest of the Z image (Z components and then X components).
        for j in range(q+1, n):
            if rows[n+q][1] & (1 << j):
                apply("CNOT", j, q)
        if rows[n+q][0] >> q:
            apply("HAD", q)
            for j in range(q+1, n):
                if rows[n+q][0] & (1 << j):
                    apply("CNOT", q, j)
            if rows[n+q][1] & bit:
                apply("S", q)
            apply("HAD", q)
    # At this point, only signs remain.
    for q in range(n):
        if rows[q][2]:
            apply("Z", q)
        if rows[n+q][2]:
            apply("NOT", q)
    return reduction.adjoint()
