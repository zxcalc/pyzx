Binary Clifford tableaux
========================

``pyzx.CliffordTableau`` represents a signed binary tableau and allows
conversion to a circuit (with ancilla initialisations for isometries).

Representation
--------------

Let ``C`` be the Clifford isometry represented by the tableau, mapping ``n``
input qubits to ``m`` output qubits, with ``0 <= n <= m``. As a complex matrix,
``C`` has shape :math:`2^m \times 2^n` and satisfies :math:`C^\dagger C = I`.
When ``n=0``, the tableau represents a state.

The tableau is a binary matrix of shape ``(n + m, 2*m + 1)``. Both wire counts
can be inferred from this shape. Each output contributes two columns
(X and Z), and the last column stores the sign. Thus, a tableau with
:math:`R` rows and :math:`K` columns has :math:`m = (K-1)/2` outputs and
:math:`n = R-m` inputs.

Every row represents a signed Pauli string on the output wires. The rows
fall into three groups in the following order.

* First ``n`` logical X images ``X'_q`` satisfying :math:`X'_q C = C X_q`,
* next ``n`` logical Z images ``Z'_q`` satisfying :math:`Z'_q C = C Z_q`, and
* last ``m - n`` independent output stabilisers ``S`` satisfying
  :math:`S C = C`.

Here ``X_q`` and ``Z_q`` act as X or Z on input wire ``q`` and as identity
otherwise. Together, the rows determine the normalised ``C`` up to a global
phase.

Each row has the form ``[x_0, ..., x_(m-1), z_0, ..., z_(m-1), r]``. On
wire ``q``, the pair ``(x_q, z_q)`` encodes ``I=(0,0)``, ``X=(1,0)``,
``Z=(0,1)``, or ``Y=(1,1)``. Wire zero is leftmost. The sign
is :math:`(-1)^r`. Internally, rows use packed Python integers.

The constructor takes integer or boolean 0/1 data and checks the matrix
shape, commutation relations, and stabiliser independence. Invalid data raise
``ValueError``.

Example
-------

The following tableau encodes one input qubit into two output qubits:

.. code-block:: python

    import pyzx as zx

    tableau = zx.CliffordTableau([
        [1, 1, 0, 0, 0],  # X image: +XX
        [0, 0, 1, 0, 0],  # Z image: +ZI
        [0, 0, 1, 1, 0],  # Output stabiliser: +ZZ
    ])
    circuit = tableau.to_circuit()

There are five columns and thus :math:`m = (5-1)/2 = 2` outputs.
Since there are three rows, there is :math:`3-2 = 1` input.
The first row gives the image ``+XX`` of the input X, and the second gives
the image ``+ZI`` of the input Z. The last row, ``+ZZ``, stabilises both
encoded states. The resulting isometry maps
:math:`|0\rangle` to :math:`|00\rangle` and :math:`|1\rangle` to
:math:`|11\rangle` up to a common phase.

Synthesis
---------

``to_circuit()`` synthesises a unitary up to global phase using
Aaronson-Gottesman tableau elimination [1]_. When :math:`m > n`, it first
completes the symplectic basis by Gaussian elimination, using the output
stabilisers as the X images of the extra inputs. It prepares each extra
input in :math:`|+\rangle` with ``InitAncilla``. The synthesis does not
optimise the resulting circuit.

PyZX represents each preparation in ``circuit.to_matrix()`` as
:math:`|0\rangle + |1\rangle` with norm :math:`\sqrt{2}`. To recover
the normalised isometry up to global phase, the circuit matrix must be
divided by :math:`2^{(m-n)/2}`. In the example above,
:math:`(m-n)/2 = (2-1)/2 = 1/2` and the divisor is :math:`\sqrt{2}`.

.. [1] Aaronson and Gottesman, *Improved Simulation of Stabilizer Circuits*
   (2004).
   https://doi.org/10.1103/PhysRevA.70.052328
