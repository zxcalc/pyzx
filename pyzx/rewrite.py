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

"""This module contains the ZX-diagram Rewrite class of PyZX.
Rewrites in pyzx are usually specified by a matcher function and an applier function.
Depending on the rule, the matcher might match on one vertex, two vertices, or something more complicated.
The applier then performs the rewrite on the matched vertices.
The matcher and applier functions are then wrapped in a Rewrite class instance to provide additional functionality.

The Rewrite class comes in several variants, depending on whether the rewrite can be applied automatically
on the entire graph or only manually on specific vertices.
The RewriteSingleVertex and RewriteDoubleVertex classes can only be run manually on specific vertices,
while the RewriteSimpSingleVertex and RewriteSimpDoubleVertex classes can also be run automatically on the entire graph.
The RewriteSimpGraph class is for rewrites that act on the entire graph at once, and cannot be run manually on specific vertices,
because their behaviour is too complex to fit into these other cases.
"""

from collections.abc import Callable
from typing import TYPE_CHECKING, Any, Generic

from .graph.base import ET, VT, BaseGraph

if TYPE_CHECKING:
    from .simplify import Stats

MatchF = Callable[[Any], bool]
"""Optional filter accepted by ``simp``: only vertices (or, for rules on two neighbouring vertices,
edges) for which it returns True are considered for matches."""


class Rewrite(Generic[VT, ET]):
    name: str = ''
    """Name printed when ``quiet=False`` and used as the key in :class:`.simplify.Stats`."""

    def __init__(self) -> None:
        pass

    def _report(self, n: int, rounds: int, quiet: bool, stats: 'Stats | None') -> None:
        """Records that round number ``rounds`` of ``simp`` applied ``n`` rewrites."""
        name = self.name or type(self).__name__
        if not quiet:
            if rounds == 1: print("{}: ".format(name), end='')
            print(n, end='. ')
        if stats is not None: stats.count_rewrites(name, n)

    @staticmethod
    def _report_end(rounds: int, quiet: bool) -> None:
        if not quiet and rounds > 0: print(' {!s} iterations'.format(rounds))

    def simp(self, graph: BaseGraph[VT, ET]) -> bool:
        raise Exception("This rewrite rule cannot terminate when run automatically. Try using apply() instead to manually target vertices.")

    def __call__(self, graph: BaseGraph[VT, ET]) -> bool:
        return self.simp(graph)

class RewriteSingleVertex(Rewrite[VT, ET]):
    """
    Rewrite class that works on a single vertex. Can only be run manually on specific vertices, otherwise may enter an infinite loop.
    Parameters
    ----------
    applier : Callable[[BaseGraph[VT, ET], VT], bool]
        function that will perform the rewrite rule.
    is_match : Callable[[BaseGraph[VT, ET], VT], bool]
        function that checks whether a given vertex can be rewritten.
    rmv_isolated : bool
        whether to remove isolated vertices after running the applier.
    """

    applier: Callable[[BaseGraph[VT, ET], VT], bool]
    is_match: Callable[[BaseGraph[VT, ET], VT], bool]
    rmv_isolated: bool


    def __init__(
        self,
        is_match: Callable[[BaseGraph[VT, ET], VT], bool],
        applier: Callable[[BaseGraph[VT, ET], VT], bool],
        rmv_isolated: bool = False
    ) -> None:
        super().__init__()
        self.is_match = is_match
        self.applier = applier
        self.rmv_isolated = rmv_isolated

    def apply(self, graph: BaseGraph[VT, ET], v: VT) -> bool:
        applied: bool = False
        if self.is_match(graph, v):
            applied = self.applier(graph, v)
            if self.rmv_isolated:
                graph.remove_isolated_vertices()
        return applied

class RewriteSimpSingleVertex(RewriteSingleVertex[VT, ET]):
    """
    Rewrite class that works on a single vertex. Can be run automatically using simp(g)
    Parameters
    ----------
    applier : Callable[[BaseGraph[VT, ET], VT], bool]
        function that will perform the rewrite rule.
    is_match : Callable[[BaseGraph[VT, ET], VT], bool]
        function that checks whether a given vertex can be rewritten.
    simp_match : Callable[[BaseGraph[VT, ET], VT], bool] | None
        optional function that checks whether graph can be rewritten automatically.
    rmv_isolated : bool
        whether to remove isolated vertices after running the applier.
    """
    simp_match: Callable[[BaseGraph[VT, ET], VT], bool] | None

    def __init__(
        self,
        is_match: Callable[[BaseGraph[VT, ET], VT], bool],
        applier: Callable[[BaseGraph[VT, ET], VT], bool],
        simp_match: Callable[[BaseGraph[VT, ET], VT], bool] | None = None,
        rmv_isolated: bool = False
    ) -> None:
        super().__init__(is_match, applier, rmv_isolated)
        self.simp_match = simp_match

    def find_all_matches(self, graph: BaseGraph[VT, ET], matchf: MatchF | None = None) -> set[VT]:
        all_matches: set[VT] = set()
        if self.simp_match is not None:
            match = self.simp_match
        else:
            match = self.is_match

        for v in graph.vertices():  # Make a subset of vertices
            if (matchf is None or matchf(v)) and match(graph, v):
                all_matches.add(v)
        return all_matches

    def simp(self, graph: BaseGraph[VT, ET], matchf: MatchF | None = None, quiet: bool = True, stats: 'Stats | None' = None) -> bool:
        """Applies the rewrite until no more matches are found.
        If ``matchf`` is given, only vertices ``v`` for which ``matchf(v)`` is True are considered."""
        if self.simp_match is not None:
            match = self.simp_match
        else:
            match = self.is_match
        applied: bool = False
        rounds = 0
        while True:
            j = 0
            all_matches = self.find_all_matches(graph, matchf)
            for m in all_matches:
                if match(graph, m):
                    j += 1
                    self.applier(graph, m)
                    applied = True
                    if self.rmv_isolated:
                        graph.remove_isolated_vertices()
            if j == 0: break
            rounds += 1
            self._report(j, rounds, quiet, stats)
        self._report_end(rounds, quiet)
        return applied

    def __call__(self, graph: BaseGraph[VT, ET], matchf: MatchF | None = None, quiet: bool = True, stats: 'Stats | None' = None) -> bool:
        return self.simp(graph, matchf, quiet, stats)

class RewriteDoubleVertex(Rewrite[VT, ET]):
    """
    Rewrite class that works on two vertices. Can only be run manually on specific vertices, otherwise may enter an infinite loop.
    Parameters
    ----------
    applier : Callable[[BaseGraph[VT, ET], VT, VT], bool]
        function that will perform the rewrite rule.
    is_match : Callable[[BaseGraph[VT, ET], VT, VT], bool]
        function that checks whether the given vertices can be rewritten.
    rmv_isolated : bool
        whether to remove isolated vertices after running the applier.
    """
    applier: Callable[[BaseGraph[VT, ET], VT, VT], bool]
    is_match: Callable[[BaseGraph[VT, ET], VT, VT], bool]

    def __init__(
        self,
        is_match: Callable[[BaseGraph[VT, ET], VT, VT], bool],
        applier: Callable[[BaseGraph[VT, ET], VT, VT], bool],
        rmv_isolated: bool = False
    ) -> None:
        super().__init__()
        self.is_match = is_match
        self.applier = applier
        self.rmv_isolated = rmv_isolated

    def apply(self, graph: BaseGraph[VT, ET], v1: VT, v2: VT) -> bool:
        applied: bool = False
        if self.is_match(graph, v1, v2):
            applied = self.applier(graph, v1, v2)
            if self.rmv_isolated:
                graph.remove_isolated_vertices()
        return applied


class RewriteSimpDoubleVertex(RewriteDoubleVertex[VT, ET]):
    """
    Rewrite class that works on two neighbouring vertices. Can be run automatically using simp(g)
    Parameters
    ----------
    applier : Callable[[BaseGraph[VT, ET], VT, VT], bool]
        function that will perform the rewrite rule.
    is_match : Callable[[BaseGraph[VT, ET], VT, VT], bool]
        function that checks whether the given vertices can be rewritten.
    simp_match : Callable[[BaseGraph[VT, ET], VT, VT], bool] | None
        optional function that checks whether graph can be rewritten automatically.
    rmv_isolated : bool
        whether to remove isolated vertices after running the applier.
    is_ordered : bool
        whether the matcher distinguishes the order of its two vertex arguments.
        If False (the default), `(v1, v2)` and `(v2, v1)` are deduplicated by sorting
        before being added to the match set. If True, both orderings are kept as
        distinct matches; use this when the rule is asymmetric in its arguments.
    simp_override : Callable[[BaseGraph[VT, ET], MatchF | None], bool] | None
        optional whole-graph routine to run instead of the default per-pair simp loop.
        It receives the ``matchf`` given to ``simp`` (or None).
        Use this when the rule needs to batch-match before any apply (e.g., rules
        that introduce new vertices which would otherwise interact with later matches).
    """
    simp_match: Callable[[BaseGraph[VT, ET], VT, VT], bool] | None
    simp_override: Callable[[BaseGraph[VT, ET], MatchF | None], bool] | None
    is_ordered: bool

    def __init__(
        self,
        is_match: Callable[[BaseGraph[VT, ET], VT, VT], bool],
        applier: Callable[[BaseGraph[VT, ET], VT, VT], bool],
        simp_match: Callable[[BaseGraph[VT, ET], VT, VT], bool] | None = None,
        is_ordered: bool = False,
        rmv_isolated: bool = False,
        simp_override: Callable[[BaseGraph[VT, ET], MatchF | None], bool] | None = None
    ) -> None:
        super().__init__(is_match, applier, rmv_isolated)
        self.simp_match = simp_match
        self.is_ordered = is_ordered
        self.simp_override = simp_override

    def find_all_matches(self, graph: BaseGraph[VT, ET], matchf: MatchF | None = None) -> set[tuple[VT, VT]]:
        all_matches: set[tuple[VT, VT]] = set()
        if self.simp_match is not None:
            match = self.simp_match
        else:
            match = self.is_match

        for v1 in graph.vertices():
            for v2 in graph.neighbors(v1):
                if v1 == v2: continue
                if matchf is not None and not matchf(graph.edge(v1, v2)): continue
                if match(graph, v1, v2):
                    pair = (v1, v2) if (self.is_ordered or v1 <= v2) else (v2, v1)
                    all_matches.add(pair)
        return all_matches

    def simp(self, graph: BaseGraph[VT, ET], matchf: MatchF | None = None, quiet: bool = True, stats: 'Stats | None' = None) -> bool:
        """Applies the rewrite until no more matches are found.
        If ``matchf`` is given, only edges ``e`` for which ``matchf(e)`` is True are considered
        (``simp_override`` gets ``matchf`` and applies its own filter)."""
        applied: bool = False
        if self.simp_override is not None:
            applied = self.simp_override(graph, matchf)
            if applied and self.rmv_isolated:
                graph.remove_isolated_vertices()
            if applied:
                self._report(1, 1, quiet, stats)
                self._report_end(1, quiet)
            return applied

        if self.simp_match is not None:
            match = self.simp_match
        else:
            match = self.is_match

        rounds = 0
        while True:
            j = 0
            all_matches = self.find_all_matches(graph, matchf)

            for m in all_matches:
                if match(graph, m[0], m[1]):
                    j += 1
                    self.applier(graph, m[0], m[1])
                    applied = True
                    if self.rmv_isolated:
                        graph.remove_isolated_vertices()
            if j == 0:
                break
            rounds += 1
            self._report(j, rounds, quiet, stats)
        self._report_end(rounds, quiet)
        return applied

    def __call__(self, graph: BaseGraph[VT, ET], matchf: MatchF | None = None, quiet: bool = True, stats: 'Stats | None' = None) -> bool:
        return self.simp(graph, matchf, quiet, stats)

class RewriteSimpGraph(Rewrite[VT, ET]):
    """Applies the rewrite rule on the entire graph, running manually on specific vertices will result in undefined behavior
    Parameters
    ----------
    applier : Callable[[BaseGraph[VT, ET], VT, VT], bool]
        function that both checks if a rewrite can be done and performs the rule.
    simp_applier : Callable[[BaseGraph[VT, ET]], bool]
        that both checks if a rewrite can be done and performs the rule on the entire graph.
    """
    applier: Callable[[BaseGraph[VT, ET], list[VT]], bool]
    simp_applier: Callable[[BaseGraph[VT, ET]], bool]
    is_ordered: bool

    def __init__(self,
                 applier: Callable[[BaseGraph[VT, ET], list[VT]], bool],
                 simp_applier: Callable[[BaseGraph[VT, ET]], bool]) -> None:
        super().__init__()
        self.applier = applier
        self.simp_applier = simp_applier


    def apply(self, graph: BaseGraph[VT, ET], vertices: list[VT]) -> bool:
        return self.applier(graph, vertices)

    def simp(self, graph: BaseGraph[VT, ET], matchf: MatchF | None = None, quiet: bool = True, stats: 'Stats | None' = None) -> bool:
        """Applies the rewrite to the entire graph.
        If ``matchf`` is given, only the vertices ``v`` for which ``matchf(v)`` is True are passed to ``applier`` as candidates."""
        if matchf is None:
            applied = self.simp_applier(graph)
        else:
            applied = self.applier(graph, [v for v in graph.vertices() if matchf(v)])
        if applied:
            self._report(1, 1, quiet, stats)
            self._report_end(1, quiet)
        return applied

    def __call__(self, graph: BaseGraph[VT, ET], matchf: MatchF | None = None, quiet: bool = True, stats: 'Stats | None' = None) -> bool:
        return self.simp(graph, matchf, quiet, stats)
