# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/).
Right now this project is in Beta and does not yet follow [Semantic Versioning](https://semver.org/spec/v2.0.0.html).
Hence, occasionally changes will be backwards incompatible (although they will all be documented here).

## [Unreleased]

### Fixed
- `Circuit.from_qasm` no longer rejects angles in scientific notation like `1.5e-3` as unbound variables. The phase parser only knew integers and plain decimals, so it read `1.5e-3` as `1.5*e - 3`. An `e` with no digits after it, like in `2e` or `e-1`, is still the variable `e` (#558) (by @kodeInInk).
- `Scalar.multiply_sum_of_phases` no longer discards the scalar's sum of phases when it is multiplied by an empty one (the factor 1). `Scalar.mult_with_scalar` does this for every scalar without a sum of phases, so `BaseGraph.compose` and `BaseGraph.tensor` gave wrong, order-dependent scalars when the left graph's scalar had a sum of phases, e.g. from the generic case of `Scalar.add_spider_pair`.
- A sum of phases whose terms all cancel now makes the scalar 0 in `Scalar.multiply_sum_of_phases` and `Scalar.substitute_variables`. It was stored as an empty sum, which reads as 1. `substitute_variables` also reduces substituted phases mod 2, so that terms such as `e^(i*pi*0)` and `e^(i*pi*2)` combine. `Scalar.to_number` and `rank_width.scalar_to_number_exp2` now test whether the sum of phases is empty rather than whether its value is 0, like `quimb.py` already does.
- `Multigraph.clone` no longer shares `Edge` objects with the original graph. It copied each vertex's neighbour dict shallowly, so adding or removing a parallel edge on the clone also changed the original, whose `num_edges()` then no longer matched its edges. `clone` now also keeps the `auto_simplify` setting instead of resetting it to `True`.
- `teleport_reduce` now keeps the global phase of the diagram. When it fused two phases with opposite signs it used `X Z(a) X = e^(i pi a) Z(-a)` without adding `e^(i pi a)` to the scalar, so for example `NOT T NOT T` (exactly `e^(i pi/4) I`) became `I`. The result was only equal up to a scalar, unlike the other simplifications. (by @0xrichardlu)
- `Circuit.to_qc` and `Circuit.to_quipper` now export `CSWAP` as its basic-gate decomposition. It used to inherit the names of its base class `CCZ` and was written out as a doubly controlled Z. (by @0xrichardlu)
- `parse_qsim` now reads `hz_1_2` as the square root of W = (X + Y)/sqrt(2), as qsim defines it, instead of a rotation about (X - Y)/sqrt(2), and raises a `TypeError` for gates it does not support instead of silently dropping them. (by @0xrichardlu)
- `pi_commute` now keeps the diagram equal instead of only proportional. Pushing a pi out of a spider with phase `alpha` negates `alpha`, which multiplies the diagram by `e^(-i*pi*alpha)`; the rule now multiplies the scalar by `e^(i*pi*alpha)` to make up for it. For a neighbour that can't absorb the pi, the spider it inserts on the edge now has phase pi; it had phase 0, so the result wasn't even proportional to the input.
- `full_reduce` and `zh_simp` no longer change the diagram when a Z-spider and an arity-1 H-box are connected by a Hadamard edge. `from_hypergraph_form` fused the H-box into the spider without looking at the edge type; it now turns the H-box into a Z-spider instead. In `zh_simp` this also happened for an X-spider with a regular edge to an arity-1 H-box.
- `zh_simp` no longer runs forever when a pi state is absorbed by an H-box. `copy_simp` updated the scalar in this case but did not remove the state.

## [0.10.9] - 2026-12-02

### Fixed
- `to_graph_like` no longer drops a Hadamard on a wire that connects an input directly to an output. It replaced such an edge with a chain equal to the identity regardless of the edge type, so a qubit that reduced to a single `H` (e.g. after `full_reduce`) lost it, and the extracted circuit and `GeneticOptimizer` results were wrong. (by @0xrichardlu)
- `tensorfy` with a rank-width strategy no longer raises an `OverflowError` or returns 0 when the diagram's scalar or the contracted tensor is outside the float range but their product is not, as can happen for large closed diagrams. The contraction now keeps the power of two in a separate integer, and the scalar is converted the same way, so they are only combined at the end. `preserve_scalar=False` no longer evaluates the scalar at all (#575) (by @gauthamkanagaraj).

### Added
- `PauliExponential` circuit gate for Pauli rotations on specified qubits. (by @pmitos)

### Fixed
- `Circuit.adjoint` now adjoints the inner gate of a `ConditionalGate`, so `if(c==1) s q[0];` becomes `if(c==1) sdg q[0];`. (by @anubhavlal07)
- Corrected scalar evaluation for opposite non-Clifford spider phases by converting pi units to radians in `Scalar.add_spider_pair`.
- `graph_to_circuit` and `parse_quipper_block` now add `XCX` gates correctly instead of raising `KeyError: 'CX'`, and `"CX"` is registered as an alias for `CNOT` in `gate_types` and exported in `pyzx.circuit`.
- `Circuit.from_qasm` now reads phases written with the OpenQASM 3 `π` constant, such as `rz(π/4)`, as multiples of π instead of dividing them by π a second time. (by @anubhavlal07)
- The graph-like matchers `check_lcomp`, `check_pivot`, `check_pivot_boundary`, and `check_pivot_gadget` now properly check that the neighbourhoods of the selected vertices are graph-like.
- The graph-like check used by these matchers (`utils.is_subgraph_graph_like`) now only looks at the edges of the subgraph instead of at every pair of its vertices, and `check_lcomp` checks the phase of the vertex before checking its neighbourhood. This removes the 2-3x slowdown of `full_reduce` that the stricter matchers caused; the results are unchanged. (by @KainanP)
- `generate.phase_poly_from_gadgets` no longer raises `TypeError` for numpy integer parities, and caps `n_gadgets` at the number of available parities instead of raising `ValueError` (#589). (by @0xrichardlu)
- `FSim.to_adjoint` now raises `NotImplementedError` instead of returning the gate unchanged, so `Circuit.adjoint` and `Circuit.verify_equality` no longer silently give wrong results for circuits containing `FSim` (#587). (by @0xrichardlu)
- `teleport_reduce` no longer changes the semantics of circuits with non-Clifford phases that are not multiples of pi/4 (e.g. pi/8): when a phantom non-Clifford phase was re-fused, `Simplifier.fuse_phases` lost its sign (#586). (by @0xrichardlu)

## [0.10.8] - 2026-11-01

### Added
- Cubic flow finding for XY, X, and Y measurements, with the previous finder available as `method="legacy"`. (by @pmitos)
- `pyzx.flow.pauli_flow` as the entry point for Pauli flow on XY, X, and Y measurements. (by @pmitos)
- Optional `layers_only=True` on cubic flow finders, returning partial order layers without correction sets. (by @pmitos)
- The X-H bialgebra rule now supports H-box with phases and complex labels. Automatic simplification remains restricted to standard H-boxes. (by @RazinShaikh)
- Added decompositions from https://arxiv.org/pdf/2412.17182, including a strategy that uses them, and tests.

### Changed
- The default flow finder always returns focused correction sets, which can differ from those returned by the legacy finder. Use `method="legacy", focus=False` to retain the previous choice. In the cubic method, the ground constraints for focused flow are selected separately with `include_ground_constraints`. `focus` is legacy only. (by @pmitos)
- Flow finding now lives in `pyzx.flow`; `pyzx.gflow` exports the public entry points for compatibility with existing imports. (by @pmitos)
- `simplify.full_reduce` now replaces arity 2 H-boxes with Hadamard edges and fuses arity 1 H-boxes into adjacent Z spiders. This is equivalent to calling `hsimplify.from_hypergraph_form` beforehand in older versions. (by @96-LB)

### Deprecated
- `gflow(..., pauli=True)` issues a `DeprecationWarning`; use `pauli_flow(...)` instead. The alias remains supported. (by @pmitos)

### Fixed
- OpenQASM export and parsing now support the `csxdg` gate (adjoint of `csx`).
- `RZZ` and `PhaseGadget` now print correct string representations instead of misleading `ParityPhase` strings, and `PhaseGadget.name` is now `'PhaseGadget'`.
- `Circuit.to_basic_gates` now properly decomposes `PhaseGadget` and `ParityPhase(as_gadget=True)` into basic CNOT and ZPhase gates, while `Circuit.to_graph` preserves phase gadgets as native ZX-diagram gadgets.
- `ParityPhase.to_graph` now adds the missing scalar correction factor $\sqrt{2}^{k-1}$ when `as_gadget=True` (and for `PhaseGadget`), ensuring that diagrams representing phase gadgets have the correct global scalar and unitary matrix semantics under `to_matrix()` and `compare_tensors(..., preserve_scalar=True)`.
- `basic_optimization`, and with it `full_optimize` and `phase_block_optimize`, applied an `XPhase` gate to the wrong qubit once it had rewritten a CNOT pair into a SWAP, returning a circuit that is not equivalent to the input (e.g. `CNOT(1,0)`, `CNOT(0,1)`, `XPhase(1, 1/2)`). The gates it passes back to `parse_gate` for an `XPhase` now use the unmapped qubit. (by @Shakhtar-Sankur)
- `graph_to_circuit()` in `graphparser.py` now raises a `NotImplementedError` when extracting conditional gates instead of silently returning a circuit with potentially incorrect gate ordering (by @akshaysoftware).
- `Var.rebind_to_registry` no longer loses a variable's Boolean type when the target registry does not know the variable yet (it read the type *after* switching registries). Copying a graph whose Boolean variables were created outside its registry silently turned them continuous, also on the original graph, so Pauli checks on symbolic phases failed.
- `Circuit.from_graph` no longer changes the measurement basis after a colour change of the measurement leaf (e.g. by `to_gh`). The edge to the leaf is not part of the qubit wire, so a Hadamard edge there no longer emits a `HAD` gate; instead the basis is read from the colours of the leaf and the on-wire spider (#520). (by @a6hinandh)
- `to_adjoint` now returns the correct adjoint for the `U2`, `U3`, `CU3`, `CU` and `CSX` gates, which were previously returned unchanged. This made `Circuit.adjoint` and `Circuit.verify_equality` give wrong results for circuits containing these gates (#519). `CSX` gained an `adjoint` argument, and adjoint gates without a dedicated QASM/.qc name are now exported as their basic gates. (by @a6hinandh)
- `YPhase` and `Y` now print like other gates instead of in Quipper syntax, and their Quipper output (`QRot["exp(-i%Y)",...]` and `QGate["Y"]`) can be read back by `Circuit.from_quipper` (#526). (by @a6hinandh)
- `Gate.__eq__` now also compares `phases`, so gates storing their angles there (`U2`, `U3`, `CU3`, `CU`) no longer compare equal when their angles differ. (by @a6hinandh)
- `Mat2.gauss` no longer shares pivot columns between calls; extraction and routing helpers avoid mutable defaults, and genetic optimizers copy caller-supplied action lists. (by @pmitos)
- Symbolic expression parsing now preserves mixed Boolean/continuous products regardless of multiplication order (#539). (by @mourya-17)
- `Poly.__mod__` no longer leaves a zero-coefficient term behind for Boolean phases, so fusing spiders with phases `(a+1)π` and `π` now gives `a` instead of `a + 0` (#544). (by @Nitesh71332)
- `PhaseGadget` and `RZZ` now copy, invert (`adjoint`), and tensor correctly without raising `TypeError`. `RZZ.reposition` now updates `control` and `target` attributes alongside `targets`, `ParityPhase.__eq__` distinguishes `RZZ` from `ParityPhase`/`PhaseGadget`, and `PhaseGadget` can now be exported to QASM, .qc, and Quipper formats.
- Multigraph phase addition now reduces Boolean polynomial phases modulo 2, fixing fused phases that could retain an even constant term (#544). (by @mourya-17)

### Removed
- Python 3.10 is no longer supported because it has reached end-of-life.
- The deprecated function `extract.streaming_extract()` was removed. Use `extract.extract_circuit()` instead.
- The deprecated functions `jsonparser.json_to_graph_old()` and `jsonparser.graph_to_dict_old()` were removed and are no longer used as a fallback when parsing JSON using `jsonparser.json_to_graph()`. This means that the old Quantomatic format can no longer be loaded.
- The deprecated function `d3.draw()` was removed. Use `drawing.draw_d3()` or `drawing.draw()` instead.
- The module `gadget_extract` was removed because it was experimental and incomplete.

## [0.10.7] - 2026-10-01

### Fixed
- Pauli-flow finder now correctly accounts for Pauli-Y vertices in correction sets.
- Moved `RootHeuristic.RootHeuristicProtocol` and `SplitHeuristic.SplitHeuristicProtocol` to module level to fix a `DeprecationWarning` in Python 3.11+. Though these classes exist only for type annotations, this is technically a breaking change. (by @96-LB)
- The `pyzx.web` module now raises an error when computing Pauli webs of a graph which has H-boxes with non-default phase, instead of returning an invalid web which ignores the phase. (by @96-LB)

### Removed
- Support for the PyQuil compiler was dropped. Breaking changes include the removal of `PyQuilCircuit`, `Architecture.to_quil_device`, `CompileMode.QUIL_COMPILER`, and any related functionality in the scripts module. (by @96-LB)
- Support for the `graph_tool` and `igraph` backends has been officially dropped. (by @96-LB)

## [0.10.6] - 2026-09-01

### Fixed
- `GraphDiff` now tracks, applies, and serializes changes to a graph's global scalar. (by @RazinShaikh)
- Automatic tensor contraction now falls back to the naive strategy for diagrams containing vertex types other than boundaries, Z-spiders, or X-spiders, fixing default contraction for W-spiders and Z-boxes (by @henriquejsza).
- `to_tikz` no longer drops Hadamards on edges that touch a boundary. Such an edge was exported as a plain wire plus a `hadamard` node that no `\draw` referenced, so the Hadamard was lost on reimport and the diagram gained a disconnected H-box. These edges now use the same `hadamard edge` style as every other Hadamard edge (by @gauthamkanagaraj).
- `match_phase_gadgets` no longer treats a symbolic boolean axel as constant pi in its scalar and `phase_negate` bookkeeping. Symbolic-axel parity groups are skipped by default; opt in via `apply_to_boolean_axels=True` on `merge_phase_gadgets_for_simp`/`_for_apply`. (by @dlyongemallo)

### Added
- Added support for the ZW-Bialgebra rule (by @doczenwiry).

## [0.10.5] - 2026-08-01

### Fixed
- `string_to_phase` no longer returns a constant `Poly` for a numeric expression that misses its fast parsing path (e.g. the `(1)*1/4` form the TikZ importer produces for `\frac{\pi}{4}`): a parse result without free variables is now collapsed to a `Fraction`. Such a `Poly` compared and printed like its numeric value but broke code that branches on the phase type, e.g. `to_tensor`/`to_matrix` raised `Can't convert diagram with parameters to tensor` after a `to_tikz`/`tikz_to_graph` round trip (by @gauthamkanagaraj).
- Correctly handling custom gate identifiers ending in `gate` (by @dlyongemallo).
- `Circuit.from_qasm` routes through the symbolic grammar and accepts parenthesised subexpressions in gate phase arguments, e.g., `rz((pi/2 + pi/4)) q[0];` or `u3(pi, (a+b)/2, c) q[0];` (by @dlyongemallo).
- Register identifier validation more closely matches OpenQASM 2 and 3 specs (by @dlyongemallo).

### Added
- `Circuit.from_qasm` supports parametrised custom gate definitions, e.g., `gate phase_kick(theta) q { rz(theta) q; ... }` (by @dlyongemallo).
- The symbolic expression parser (`pyzx.symbolic.parse`) now accepts division, e.g., `theta/2` or `(x + y)/2`. Divisors must be rational (or complex) constants; division by an integer produces an exact `Fraction` coefficient. As a side effect, `^` binds tighter than `*` and `/`. (by @dlyongemallo)
- Regression test for `unsafe_pivot` with boolean pivot phases (by @dlyongemallo).
- Added support for zooming in D3 drawings (by @doczenwiry).
- `apply_to_boolean_axels` opt-in flag to `(unsafe_)pauli_push`, so boolean parameters are not transformed into non-boolean phase by default (by @dlyongemallo).
- Added support for the detection/highlighting of overlapping nodes in D3 drawings (by @doczenwiry).

### Changed
- `Multigraph.edge(s, t)` now raises `ValueError` on ambiguous mixed-type parallel edges or when no matching edge exists, instead of silently returning one; pass `et` to disambiguate. The `et` default is now `None` on `BaseGraph.edge` (`GraphS.edge` and `GraphIG.edge` ignore it). Internal callers were updated to match; as a side effect, `PauliWeb.add_edge` and `PauliWeb.graph_with_errors` now propagate this error rather than silently preferring the `SIMPLE` edge (by @dlyongemallo).

## [0.10.4] - 2026-07-01

### Added
- Added the "magic cat" decomposition strategy from https://arxiv.org/pdf/2202.09202 (which previously only existed in Quizx). (by @mjsutcliffe99).
- `settings.strict_phase_types` (default `True`) rejects float phases at `set_phase`/`add_to_phase` rather than letting them flow into the graph and crash downstream rewrite rules. Set to `False` to opt in to automatic conversion to `Fraction` using `settings.float_to_fraction_max_denominator`, accepting the resulting precision loss. Fixes crash in `full_reduce` with non-Clifford spiders (by @dlyongemallo).

## [0.10.3] - 2026-06-01

### Added
- The circuit generation functions in pyzx.generate now accept an additional optional argument, sigma, allowing a CNOT spread based on a Gaussian distribution rather than a uniform distribution for control over how localised the CNOTs should be. (by @mjsutcliffe99).
- `pyzx.simplify.drop_orphan_reset_discards`: opt-in cleanup pass that removes the disconnected `boundary -- Z(0) -- X(_rN)` components left behind by `Circuit.to_graph(elide_initial_resets=False)` on circuits with leading resets, matching the elided graph with |0⟩ applied to those inputs (by @dlyongemallo).


### Deprecated
- Deprecated pyzx.simulate.py as it is starting to get bloated with all the new decompositions and strategies that have been added in recent years. All the functions in this file should still work (with deprecation warnings) but are rerouted to their new homes under the pyzx.simulation folder. (by @mjsutcliffe99).

### Changed
- Refactored the simulation API to make it more formulaic and extensible. Individual decompositions are no longer included as distinct functions inside pyzx.simulate.py but now are provided their own individual files under pyzx.simulation.decompositions and share a common caller function. For example, pyzx.simulate.apply_cat3(g,v) is instead now pyzx.simulation.apply_decomp(Decomp.CAT_3,g,v), etc. (by @mjsutcliffe99).
- Likewise, decomposition strategies are separated into individual files under pyzx.simulation.strategies and called similarly through e.g. zx.simulation.full_decompose(Strategy.BSS,g). (by @mjsutcliffe99).
- `pivot_boundary_simp` and `pivot_gadget_simp` are now `RewriteSimpDoubleVertex` instances (previously `RewriteSimpGraph`), so their `is_match` and `apply` methods take two vertices `(v, w)` rather than a `List[VT]`. Whole-graph simplification (calling them as a function or via `simp()`) is unchanged. This is a breaking change for code that relied on the old `apply(graph, vertices)` signature. (by @dlyongemallo)

### Fixed
- Multigraph handling of parallel mixed simple/Hadamard edges in tensor contraction, several rewrite rules, and `PauliWeb` (by @dlyongemallo).
- Reset gate representation changed from ground-based to symbolic boolean paradigm, avoiding paradigm-mixing issues that destroyed measurement phases during simplification of circuits with mid-circuit resets. As a side effect, `graph_to_circuit` now recovers conditional X-type rotations (`NOT`, `XPhase`, `SX`), since X-type vertices on the qubit wire are unambiguous now that measurement outcomes are represented as leaves. `Circuit.to_graph` gains an opt-in `elide_initial_resets` flag (default `False`) that skips the discard chain for a `Reset` on an unmodified input wire, useful for circuits with OpenQASM-style implicit |0⟩ inputs. Each `_rN` reset variable is allocated to the lowest name not already in the graph's variable registry to avoid aliasing user-supplied phases, and `graph_to_circuit` excludes vertices on classical-bit wires (e.g. the `Z`/`X` pair from `DiscardBit`) so hybrid graphs round-trip without extra phantom qubits (by @dlyongemallo).
- The boundary and gadget pivot rules now correctly match the `(P2)` and `(P3)` rules in the paper [arXiv:1903.10477](https://doi.org/10.1103/PhysRevA.102.022406) when applied manually, e.g., from ZXLive (by @dlyongemallo).

## [0.10.2] - 2026-05-01

## [0.10.1] - 2026-04-28

### Added
- X-H bialgebra support and tests for both Z-X and X-H bialgebra (by @dlyongemallo).
- `substitute_variables()` methods on `BaseGraph` and `Scalar` to substitute values into symbolic variables in graph phases, Z-box labels, and scalars, including symbolic-to-symbolic substitution via `Poly` values (by @dlyongemallo).

### Fixed
- Fixed `Term.__mul__` not reducing boolean variable exponents, e.g., `x^2 = x`. (by @dlyongemallo).
- Incorrect scalar in the Z-X bialgebra rule when both spiders carry Pauli phases, including symbolic Boolean phases (by @dlyongemallo).
- `subgraph_from_vertices` copies only variables used in the subgraph (by @dlyongemallo).
- `extract_circuit` raises `ValueError` for graphs containing ground vertices or mismatched input/output counts, instead of a `KeyError` crash (by @dlyongemallo).
- Missed copying `_grounds` in `clone()`, incorrectly checking destination `is_ground` instead of source in `tensor()` (by @dlyongemallo).
- Bialgebra rule to accept parallel edges; spread out the resulting vertices so they don't overlap (by @dlyongemallo).

### Removed
- `Measurement.to_graph_ground`; measurements now always use the symbolic boolean representation (by @dlyongemallo).
- The `galois` package dependency. PyZX now uses the internal `Mat2` class for computing Pauli webs in `pyzx.web`.

### Changed
- Migrated project configuration from `setup.py` to `pyproject.toml`. Make the `galois` package an optional dependency, as it is only used in `pyzx.web`. (by @dlyongemallo)
- Dropped support for Python 3.9 (end of life). Added support for Python 3.13. (by @dlyongemallo)

## [0.10.0] - 2026-03-12

The big change in this version is that the structure of the rewrite rules has been completely refactored. This shouldn't change anything for most users that just want to use the built-in simplification routines, but it might change how you use single rule calls. In particular, the simplification routines in `simplify`, like `spider_simp` are now no longer functions, but instances of the `Rewrite` class. This exposes a way to match, rewrite and automatically simplify with this rewrite rule. If you call it like a function as before, then it will have the same behaviour as the original simplification routine based on that rewrite rule.

Other changes include much better support for rewriting diagrams that involve symbolic (Clifford) phases; parsing qasm circuits that include measurements (and loading them in symbolic phases); representing CSS codes and Pauli webs; and many bug fixes that improve the reliability of `Multigraph`, transforming graphs to json and calculating the tensor of diagrams.

### Added
- Improved support for circuits and qasm files involving ancilla preparations and measurements. In particular, a measurement outcome can now be represented by a symbolic variable. This includes support for openQASM reset and measure operations. Implemented by  @dlyongemallo and @Zhaoyilunnn.
- Better support for doing rewrites involving symbolic phases. In particular, symbolic Clifford phases can now be used in graph-theoretic rewrites like local complementation and pivoting. Implemented by @RazinShaikh.
- Can now calculate all Pauliwebs in arbitrary Clifford diagrams (see demos/PauliWebs on Clifford circuits with measurements.ipynb). Implemented by @maximilianruesch.
- New `css.py` file with some utilities for working with CSS codes. In particular, `generate_css_encoder_graph` which generates a normal form diagram from a set of stabilizer generators. Implemented by @tinghui2012.
- Some big improvements to documentation. Functionality regarding routing, using symbolic variables and using a genetic coding heuristic for rewriting are now properly documented. In addition you can check out the `rules.ipynb` notebook in the docs for a full overview of all the rewrites in PyZX.
- New `auto_layout` option in `zx.draw` for graphs that don't have their own position information set. Implemented by @akissinger.
- New graphical Fourier transform function to go between phase gadgets and H-boxes in `fourier.py`. Implemented by @akissinger.
- Functions for `Graph.load` and `Graph.save` to load and directly from files (by @dlyongemallo).
- Several new H-box rewrite rules (by @dlyongemallo).
- Support for fault-equivalent rewrites (by @lunarr-eclipse and @boldar99)

### Changed
- Refactor of the structure of all the rewrites. Rewrites are now built out of a matcher and applier function grouped together in an `Rewrite` instance. The rewrites are all in the submodule `rewrite_rules`, with their `Rewrite` instances still part of `simplify.py` and `hsimplify.py`. The user-facing API is left intact as much as possible, so this should not affect users who have only used the top-level rewrite functions like `full_reduce`. Implemented by @lara-madison.
- `full_reduce` now also calls `copy_simp` and `supplementarity_simp` so that it indeed does all the rewrites that would simplify a graph. It now throws an exception when the diagram contains an H-box so to not get unexpected behaviour. Implemented by @lara-madison.
- TikZ export for graphs with symbolic phases now prepends a metadata comment carrying variable type information so `to_tikz`/`tikz_to_graph` round-trips preserve symbolic variables. This is an intentional breaking change for older PyZX versions, which will fail fast when opening such files.

### Fixed
- Many fixes to using and rewriting Multigraphs (by @RazinShaikh, @boldar99 and @lara-madison).
- Fixed several bugs in the jsonparser for transforming graphs into json and back (by @dlyongemallo).
- Fixed several bugs in calculating the tensor of a diagram in several edge-cases, in particular for scalar diagrams.

### Removed
- Some rewrite rules had  slightly different implementations in `rules.py`, `basicrules.py` and `editor_actions.py`. These have now been merged and streamlined into their respective subfiles in the `rewrite_rules` submodule.

## [0.9.0] - 2025-01-30

This new version comes with some new big features and changes.

PyZX now supports a `Multigraph` backend that allows graphs to have multiple edges. Meaning that parallel edges between spiders don't have to be automatically simplified to a single edge. This makes it easier to work with ZH- and ZW-diagrams, and makes it easier to implement other extensions like qudits in the future. As all rewrites have to be reworked to work with multigraphs it is very likely that there are still some semantics breaking things going on. If you use multigraphs be sure to regularly check whether semantics are preserved.

The other big change is that certain features are now deprecated. All Quantomatic features have been removed, since Quantomatic has not seen any major developments in the last 5 years. The file format for saving `Graph`s to json was based on the Quantomatic format and hence was quite complicated. A new simplified future proof format that also supports the new multigraphs is now implemented and replaces the old format. Graphs in the old format can still be loaded in for backwards compatibility. The diagram editor built into PyZX has also been deprecated as [ZXLive](https://github.com/zxcalc/zxlive) can now do pretty much everything better. It is still usable, but requires an older version of `ipywidgets` which was causing issues with compatibility with other libraries.

There are also some new experimental functions and features: calculating an extended gflow and Pauli flow for ZX-diagrams, calculating and visualising a Pauli web, and drawing diagrams in three dimensions.

### Added
- Multigraph graph backend that allows parallel edges between nodes. Many simplification routines work with the Multigraph backend, but some might still have some unexpected behaviour. Tread carefully. Many of the features and upgrades were implemented by @akissinger and @RazinShaikh.
- Can now compute focussed gflows, and extended gflows that can deal with Pauli vertices (see functions in `gflow.py`). Courtesy of @akissinger.
- Compute and draw Pauli webs for ZX-diagrams with Pauli flow. See `demos/PauliWebs.ipynb` and `pauliweb.py`. Courtesy of @akissinger.
- D3 drawing now supports drawing in 3D. Use function `drawing.draw_3d` for this. Courtesy of @akissinger.
- Some new useful rewrites for H-boxes in `hsimplify`: A `replace_hadamard` that replaces an H-box with a H-edge, and `had_edge_to_hbox` that does the opposite. Courtesy of @jvdwetering.
- A new function `cut_vertex` in `simulate` to decompose a single graph into two graphs with the vertex cut away. [link](https://github.com/zxcalc/pyzx/pull/216). Courtesy of @mjsutcliffe99.
- `generate.qft` for generating a quantum Fourier transform circuit. Courtesy of @akissinger.
- QASM parser now understands multi-character register names. [link](https://github.com/zxcalc/pyzx/pull/279). Courtesy of @contra-bit.
- `Circuit.verify_equality` function now takes optional parameter `up_to_global_phase`. Courtesy of @akissinger.


### Changed
- PyZX now uses a new simplified future-proof format for storing `Graph` instances, that also supports the new Multigraph backend. The old format based on the Quantomatic format still works, but is no longer the default.
- All functionality related to Quantomatic has been removed.
- The built-in editor for diagrams is now deprecated, and the version requirements for `ipywidgets` necessary for it to work have been removed.

### Fixed
- Bug in `to_graph_like` [link](https://github.com/zxcalc/pyzx/issues/195).
- Some more reasonable checks and error messages when calling `full_reduce` wrongly [link](https://github.com/zxcalc/pyzx/pull/212). Courtesy of @dlyongemallo.
- Scalar now correctly updates when creating `.adjoint()` of a Graph [link](https://github.com/zxcalc/pyzx/pull/230). Courtesy of @rafaelha.
- Several fixes for the ``Poly`` class for better support of symbolic angles. Courtesy of @lia-approves and @RazinShaikh.
- Can now generate single-qubit Clifford+T circuits using `generate.cliffordTmeas` [link](https://github.com/zxcalc/pyzx/pull/263). Courtesy of @amirebrahimi.
- Fixed bug in `simplify.to_clifford_normal_form_graph` [link](https://github.com/zxcalc/pyzx/pull/269). Courtesy of @rafaelha.
- Bug in the cat decomposition in `simulate.py`. [link](https://github.com/zxcalc/pyzx/pull/271). Courtesy of @alexkoziell.

## [0.8.0] - 2024-02-14

This release includes breaking changes!

Major new features are support for W-spiders and Z-boxes, which are generators used in certain extensions of the ZX-calculus, such as in [this paper](https://arxiv.org/abs/2302.12135) which served as the motivation.
It also adds more formal support for symbolic phases through the addition of a `Poly` class that can represented polynomial expressions containing Boolean and continuous variables.

These features were implemented to support the development of [ZXLive](https://github.com/zxcalc/zxlive), a new graphical proof assistant for ZX-diagrams.

This release includes some changes that are not backwards compatible. The most important of which is changing how inputs and outputs are stored in the json format. This means that json files produced by `Graph.to_json()` are not parsible by older versions, and older versions are no longer parsible by this newer version.
In addition, the gate `CX` has been renamed to `XCX` to make it more clear that it is in fact not an alternative name for the `CNOT` gate. Finally, the `FSim` gate now takes as first arguments the control and target, and only then the angles, in order to be consistent with the other gate definitions.

### Added
- Support for W nodes and Z boxes (courtesy of @RazinShaikh).
- Support for symbolic phases that can either be Boolean or continuous variables. This is implemented through the new `Poly` class (standing for Polynomial) (courtesy of @RazinShaikh).
- Support for Jupyter notebooks in documentation using nbsphinx (courtesy of @dlyongemallo).
- Jupyter notebook documenting all supported gates (courtesy of @dlyongemallo).
- Support for OpenQASM 3.0 (courtesy of @dlyongemallo).
- A function `is_well_formed` to check that a graph is a well-formed ZX-diagram (courtesy of @RazinShaikh).
- A function `is_pauli` to check whether a phase is Pauli (courtesy of @y-richie-y).
- A function `GraphDiff` that calculates what actions are needed to bring one graph to another (used in ZXLive).
- Functions `simplify.to_clifford_normal_form_graph` and `extract.extract_clifford_normal_form`.
- Lazy import of some dependencies to improve start-up time.

### Changed
- Class `CX`, which refers to an X-controlled X gate, renamed to `XCX` for clarity.
- Parameters for `FSim` changed to put control and target before angles, for consistency with other gates.
- json format correctly remembers input/output ordering (older json no longer parsible).

### Fixed
- A bunch of mypy issues.
- json export and import supports Poly phases.
- Grounds being dropped during composition and other operations (#177 courtesy of @ABorgna).
- The `tensorfy` function used the visual ordering of inputs and outputs, instead of the correct ordering (#168).
- Several qasmparser bugs (courtesy of @dlyongemallo).
- Incorrect gate name when optimization combines phases into single gate (#134 courtesy of @bichselb).
- The gflow function returned a gflow when it shouldn't (#114 courtesy of @mafaldaramoa).
- Error in qasmparser when importing a gate with a negative phase (#112).


## [0.7.3] - 2023-02-22
Hotfix for bug `Graph.compose()` function

### Fixed
- `BaseGraph.compose()` now functions as expected.



## [0.7.1] - 2023-02-02
This release improves support and documentation for routing circuits (courtesy of @aborgna-q). In particular it implements the architecture-aware synthesis technique for phase polynomials of [this paper](https://arxiv.org/abs/2004.06052).

The way that the D3 library is loaded is also changed, meaning that the D3 visualization should now work on more systems, in particular on Google Colab. This should also hopefully fix some errors with loading the diagram editor (although this still relies on Jupyter's widget library so that that will only work locally).

### Added
- New routing method for phase polynomial circuits `zx.routing.route_phase_poly` adapted from [this paper](https://arxiv.org/abs/2004.06052) (courtesy of @Aerylia and @aborgna-q).
- Support for more architectures in routing library (@Aerylia and @aborgna-q).
- Support for more gates of PyQuil (@Aerylia and @aborgna-q).
- New phase polynomial circuit generation functions `zx.generate.phase_poly`, `zx.generate.phase_poly_approximate` and `zx.generate.phase_poly_from_gadgets`
- New scripts `cnots` and `phasepoly` that generates random CNOT and phase polynomial circuits (@aborgna-q).
- Basic support for symbolic angles using `sympy` when doing rewriting (courtesy of @y-richie-y).
- Support for Quipper files that do not contain the "nocontrol" keyword.
- Added support for `ry` gates in QASM files (courtesy of @mgrzesiuk).


### Changed
- Requirement of `ipywidgets` has been updated from `ipywidgets>= 7.5` to `ipywidgets>=7.5,<8` as newer version broke the diagram editor.
- Script `mapper` has been renamed to `router`.

### Fixed
- Fixed bug in `Circuit.verify_equality` where it would sometimes say that circuits are equal while they are not (courtesy of Julian Verweij).



## [0.7.0] - 2022-02-19

This release adds several new features: support for evaluating ZX-diagrams as tensor networks using the hypergraph contraction methods of [quimb](https://quimb.readthedocs.io/en/latest/index.html), basic support for interacting with the Rust port of PyZX [quizx](https://github.com/zxcalc/quizx), support for 'hybrid' ZX-diagrams that contain classical wires and measurements, as well as several heuristics for trying to optimise the CNOT count of a circuit that is to be extracted from a ZX-diagram.

There is one small breaking change, which is that `Graph.inputs` and `Graph.outputs` are now methods  that return a list, instead of being lists themselves.

### Added
- Added support for evaluating ZX-diagrams as tensor networks in [quimb](https://quimb.readthedocs.io/en/latest/index.html) (courtesy of
Paul Tirlisan).
- Added [quizx](https://github.com/zxcalc/quizx) backend for the `Graph` class.
- `Graph` vertices can now carry a `ground` generator. This makes it possible to represent measurements and classical control in the diagrams. See the accompanying [paper](https://arxiv.org/abs/2109.06071) (courtesy of ABorgna).
- Added `extract.lookahead_extract` that uses heuristics to extract circuit with less CNOT gates (courtesy of VladMoldoveanu).
- Added `local_search` submodule for doing simulated annealing on rewrites of a ZX-diagram to try to get it to be extracted with less CNOTS (courtesy of Ryan Krueger).
- Added new rewrite rule for ZH-diagrams `hsimplify.par_hbox_intro_simp()` that can remove some H-boxes.
- Added several new rewrite rules to `basicrules` and `mbqc`.
- QASM parser: added support for controlled-Hadamard and controlled-Z phase gates.
- QC parser: added support for SWAP gates (courtesy of wdomitrz).
- Added `Graph.set_inputs()` and `Graph.set_outputs()` to set a list of vertices to be the inputs/outputs of a diagram.
- Added `Graph.num_inputs()` and `Graph.num_outputs()` to get the number of inputs and outputs of a diagram.

### Changed
- `Graph.inputs` is now a method that returns a list of inputs, instead of `Graph.inputs` being a list itself. The same for `Graph.outputs`.

### Fixed
- Several incorrect scalars were fixed in ZH-diagram rewrite rules.

## [0.6.4] - 2021-01-27

The main feature added is support for copying and pasting inside the editor. This release should also hopefully fix the issue where users of the PyPI version can't use zx.draw and the editor.

### Added
- Added functionality to copy and paste parts of a diagram in the editor.
- qasm files can now include u1/u2/u3 gates.
- Method BaseGraph.merge() to merge two graphs in place.
- Method BaseGraph.subgraph_from_vertices() to get the induced subgraph from a set of vertices.

### Changed
- tikz_to_graph() is now a bit more versatile in what it accepts as valid phases.
- matrix_to_latex() is slightly more intelligent about parsing numbers.
- Changed colours in editor to match those of zx.draw.

### Fixed
- Decomposing a Hadamard into Euler angles gave wrong scalar.
- Added d3.v5.min.js to the manifest, which hopefully prevents the issue where people using the PyPI version can't see graphs drawn with d3.


## [0.6.3] - 2020-12-2

### Added
- Added settings.drawing_auto_hbox to toggle the default value of auto_hbox when using zx.draw().
- Added function generate.spider to construct a graph containing a single spider.
- Added function Graph.translate(x,y) to translate all the coordinates in the Graph instance by the specified amount.
- Added additional rewrite rule to editor for H-box fusion.
- Added hsimplify.zh_simp() rewrite strategy that does a collection of rewrites of increasing difficulty to simply ZH-diagrams.

### Changed
- The par_hbox() simplification can now also handle wires with NOTs on them.
- The copy rule in the editor now also understands how to copy a |-> state through an H-box.

### Fixed
- Fixed exception in editor that made it unusable.
- Fixed bug when matching parallel Hadamards with match_hadamards().
- Undo in editor correctly remembers scalar.


## [0.6.2] - 2020-11-16

### Added
- Added extract_simple function as simple method for extracting circuits from ZX-diagrams that have causal flow.
- Added function find_scalar_correction(g1,g2) that gives the correct scalar to make g1 and g2 equal (assuming they represent the same linear map up to a global scalar).
- Added function drawing.graphs_to_gif that takes in a list of Graphs and outputs an animated gif showing them in sequence. Note that this requires imagio to be installed.
- The output classes for each of the vertex and edge types in the methods for converting a Graph to tikz format can now be set using zx.settings.tikz_classes.
- draw_matplotlib, draw_d3 (and hence zx.draw) and editor.edit have additional optional argument show_scalar to display the scalar of the Graph.
- Added argument draw_scalar to all functions converting a Graph into tikz format to toggle the display of the scalar of the Graph in the tikz output.
- The Graph method to_json now remembers the scalar of the graph by default (and Graph.from_json can handle this).


### Fixed
- basicrules.strong_comp now preserves scalar correctly.
- Undo in editor now remembers scalar correctly.
- bialg and copy rewrites in editor now preserve scalar correctly.


## [0.6.1] - 2020-10-30

### Added
- Mac users can now Command-click instead of Ctrl-click in the editor.
- Added ``Graph.to_tikz`` and ``Graph.from_tikz`` functions in order to convert ZX-diagrams to and from a tikz file.
- Can now compose ``Graph`` instances using the ``*`` operator.
- Added function ``Graph.add_edge_smart`` as a convenience wrapper for ``Graph.add_edge_table``.
- Added ``Graph.auto_detect_io`` as an alias of ``Graph.auto_detect_inputs``, perhaps deprecating the old function at some point.
- Added top-level scalar magic constants ``ONE, SQRT_TWO, TWO, SQRT_TWO_INV, TWO_INV`` in order to more easily set the value of ``g.scalar`` for ``Graph`` instances.

### Changed
- Changed default behaviour of ``preserve_scalar`` argument in ``compare_tensors``: now always defaults to ``False``.
- ``Circuit.verify_equality`` now doesn't say SWAP is equal to the identity. Added an argument to get back the original behaviour.
- Changed the output of ``zx.draw`` slightly: more visible labels, more colourblind friendly colours.

### Fixed
- Fixed several bugs in the rewriting with functions in ``editor_actions.py``
- Fixed bug where Graph.num_edges() wouldn't return correct number of edges.
- Fixed error that occurred when running pyzx from a different drive than the install drive on Windows.
- Fixed several bugs in ``hsimplify.hpivot_simp``.
- Fixed exception when entering negative phase in editor.


## [0.6.0] - 2020-06-16
This release has made many backwards incompatible changes to the API in order to remove some old functions and rename other functions to more logical or consistent names. In particular, all British spelling names have been renamed to American spelling names. After this release the API should be significantly more stable.

The license for this project has been changed from GPLv3 to Apache2, in order to streamline the process of using PyZX with other open-source quantum computing projects.

### Added
- All functions now have typing hints, and mypy runs successfully on PyZX.
- ZX-diagram editor that runs in a Jupyter notebook. See the documentation for the details.
- New function ``zx.matrix_to_latex`` to pretty-print a numpy matrix (useful in Jupyter notebook in combination with ``ipywidgets.Label``).
- There is now a ``zx.settings`` object that stores some global values that affect how PyZX draws stuff, and how it interacts with external executables.
- Added ``zx.draw_d3`` and ``zx.draw_matplotlib`` to account for new behaviour of ``zx.draw``.

### Changed
- Circuit extraction algorithm has been updated to use the one from the [There and back again](https://arxiv.org/abs/2003.01664) paper.
- Main circuit extraction function has been renamed from ``zx.extract.streaming_extract`` to``zx.extract_circuit``.
- ``zx.draw`` now intelligently changes whether to use d3 or matplotlib. Setting can be changed using ``zx.settings.drawing_backend``.
- The official language of PyZX is now American English, instead of a mix of British and American english.
- ``g.normalise()`` has been renamed to ``g.normalize()``.
- ``g.neighbours()`` has been renamed to ``g.neighbors()``.
- The various functions for converting ZX-diagrams into json or other formats now have become methods of the Graph instance themselves. I.e. ``g.to_json()`` instead of ``zx.io.graph_to_json(g)`` and ``Graph.from_json(js)`` instead of ``zx.io.json_to_graph(js)``.
- ``g.auto_detect_inputs()`` is now smarter, and turns any boundary node that 'points right' into an input, and similarly for outputs.
- ``zx.compare_tensors`` now automatically only checks equality up to scalar if one of the arguments is a Circuit.
- ``add_edge_table`` function in ``BaseGraph`` now supports more operations involving H-boxes, so that ZH-calculus simplifications can apply to more diagrams.
- Numerous small bugfixes that were found as a result of mypy type-checking that probably weren't affecting any existing code.

### Removed
- Several files and functions that weren't being used and only caused confusion to new users, including ``phasepoly.py``, and all the ``*_threaded`` functions from ``simplify.py``
- Removed support for running PyZX inside of Quantomatic, as this functionality probably didn't work anyway (since PyZX now used Python3 functionality).

### Deprecated
- ``zx.d3.draw`` is deprecated. Use ``zx.draw`` or ``zx.draw_d3`` instead.
- ``zx.extract.streaming_extract`` is deprecated. Use ``zx.extract_circuit`` instead.


## [0.5.1] - 2020-04-08
Hotfix release to fix syntax error that prevented scripts from being called.


## [0.5.0] - 2020-04-07
First PyPI release.
