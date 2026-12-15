# PyZX - Python library for quantum circuit rewriting
#       and optimization using the ZX-calculus
# Copyright (C) 2018 - Aleks Kissinger and John van de Wetering

# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at

#   http://www.apache.org/licenses/LICENSE-2.0

# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

import itertools
from collections import Counter
from collections.abc import Collection, Iterable, Iterator
from fractions import Fraction
from typing import Any, cast

from ..utils import (EdgeType, FloatInt, FractionLike, VertexType,
                     assert_phase_real, get_z_box_label, normalize_phase,
                     set_z_box_label, vertex_is_zx_like)
from .base import BaseGraph


class Edge:
    """A structure for storing the number of simple and number of Hadamard edges
    between two vertices"""
    s: int
    h: int
    w_io: int

    def __init__(self, s: int = 0, h: int = 0, w_io: int = 0):
        self.s = s
        self.h = h
        self.w_io = w_io

    def add(self, s: int = 0, h: int = 0, w_io: int = 0) -> None:
        self.s += s
        self.h += h
        self.w_io += w_io
        if self.s < 0 or self.h < 0:
            raise ValueError('Cannot have negative edges')
        if self.w_io not in (0,1):
            raise ValueError('Invalid number of W-IO edges')
        if self.w_io == 1 and self.s + self.h > 0:
            raise ValueError('Cannot have W-IO edge and other edges')

    def remove(self, s: int = 0, h: int = 0, w_io: int = 0) -> None:
        self.add(s=-s, h=-h, w_io=-w_io)

    def is_empty(self) -> bool:
        return self.s == 0 and self.h == 0 and self.w_io == 0

    def get_edge_count(self, ty: EdgeType) -> int:
        if ty == EdgeType.SIMPLE: return self.s
        elif ty == EdgeType.HADAMARD: return self.h
        else: return self.w_io


class Multigraph(BaseGraph[int, tuple[int, int, EdgeType]]):
    """Purely Pythonic multigraph implementation of :class:`~graph.base.BaseGraph`."""
    backend = 'multigraph'

    #The documentation of what these methods do
    #can be found in base.BaseGraph
    def __init__(self) -> None:
        BaseGraph.__init__(self)
        self.graph: dict[int, dict[int, Edge]] = {}
        self._auto_simplify: bool = True
        self._vindex: int = 0
        self.nedges: int = 0
        self.ty: dict[int, VertexType] = {}
        self._phase: dict[int, FractionLike] = {}
        self._qindex: dict[int, FloatInt] = {}
        self._maxq: FloatInt = -1
        self._rindex: dict[int, FloatInt] = {}
        self._maxr: FloatInt = -1
        self._grounds: set[int] = set()

        self._vdata: dict[int, Any] = {}
        self._edata: dict[tuple[int, int, EdgeType], dict[str, Any]] = {}
        self._inputs: tuple[int, ...] = tuple()
        self._outputs: tuple[int, ...] = tuple()


    def clone(self) -> 'Multigraph':
        cpy = Multigraph()
        # graph[v][w] and graph[w][v] are the same mutable Edge object, so copy each Edge once and
        # use the copy in both directions. A shallow copy of the dicts would share the Edges with self.
        edges: dict[int, Edge] = {}
        for v, d in self.graph.items():
            cpy.graph[v] = {}
            for w, e in d.items():
                if id(e) not in edges:
                    edges[id(e)] = Edge(e.s, e.h, e.w_io)
                cpy.graph[v][w] = edges[id(e)]
        cpy._auto_simplify = self._auto_simplify
        cpy._vindex = self._vindex
        cpy.nedges = self.nedges
        cpy.ty = self.ty.copy()
        cpy._phase = self._phase.copy()
        cpy._qindex = self._qindex.copy()
        cpy._maxq = self._maxq
        cpy._rindex = self._rindex.copy()
        cpy._maxr = self._maxr
        cpy._vdata = self._vdata.copy()
        cpy._edata = {k: v.copy() for k, v in self._edata.items()}
        cpy.scalar = self.scalar.copy()
        cpy._grounds = self._grounds.copy()
        cpy._inputs = tuple(list(self._inputs))
        cpy._outputs = tuple(list(self._outputs))
        cpy.track_phases = self.track_phases
        cpy.phase_index = self.phase_index.copy()
        cpy.phase_master = self.phase_master
        cpy.phase_mult = self.phase_mult.copy()
        cpy.max_phase_index = self.max_phase_index
        return cpy

    def set_auto_simplify(self, s: bool) -> None:
        """Automatically remove parallel edges as edges are added"""
        self._auto_simplify = s

    def get_auto_simplify(self) -> bool:
        return self._auto_simplify

    def multigraph(self) -> bool:
        return False

    def vindex(self) -> int:
        return self._vindex
    
    def depth(self) -> float:
        if self._rindex: self._maxr = max(self._rindex.values())
        else: self._maxr = -1
        return self._maxr
    
    def qubit_count(self) -> FloatInt:
        if self._qindex: self._maxq = max(self._qindex.values())
        else: self._maxq = -1
        return self._maxq + 1

    def inputs(self) -> tuple[int, ...]:
        return self._inputs

    def num_inputs(self) -> int:
        return len(self._inputs)

    def set_inputs(self, inputs: tuple[int, ...]) -> None:
        self._inputs = inputs

    def outputs(self) -> tuple[int, ...]:
        return self._outputs

    def num_outputs(self) -> int:
        return len(self._outputs)

    def set_outputs(self, outputs: tuple[int, ...]) -> None:
        self._outputs = outputs

    def add_vertices(self, amount: int) -> range:
        for i in range(self._vindex, self._vindex + amount):
            self.graph[i] = {}
            self.ty[i] = VertexType.BOUNDARY
            self._phase[i] = 0
        self._vindex += amount
        return range(self._vindex - amount, self._vindex)
    
    def add_vertex_indexed(self, v: int) -> None:
        """Adds a vertex that is guaranteed to have the chosen index (i.e. 'name').
        If the index isn't available, raises a ValueError.
        This method is used in the editor to support undo, which requires vertices
        to preserve their index."""
        if v in self.graph: raise ValueError("Vertex with this index already exists")
        if v >= self._vindex: self._vindex = v+1
        self.graph[v] = {}
        self.ty[v] = VertexType.BOUNDARY
        self._phase[v] = 0

    def add_edges(self, edge_pairs: Iterable[tuple[int, int]], edgetype: EdgeType = EdgeType.SIMPLE) -> None:
        for ep in edge_pairs: self.add_edge(ep, edgetype)

    def add_edge(self, edge_pair: tuple[int, int], edgetype: EdgeType = EdgeType.SIMPLE) -> tuple[int, int, EdgeType]:
        self.nedges += 1
        s,t = edge_pair
        if not t in self.graph[s]:
            e = Edge()
            self.graph[s][t] = e
            self.graph[t][s] = e
        else:
            e = self.graph[s][t]

        if edgetype == EdgeType.SIMPLE: e.add(s=1)
        elif edgetype == EdgeType.HADAMARD: e.add(h=1)
        else: e.add(w_io=1)

        if self._auto_simplify: # This currently can keep a parallel regular and Hadamard edge
            t1 = self.ty[s]
            t2 = self.ty[t]
            if (vertex_is_zx_like(t1) and vertex_is_zx_like(t2)):
                if s == t: # turn self-loops in pi phases
                    e.s = 0
                    if e.h % 2 == 1:
                        if t1 == VertexType.Z_BOX:
                            set_z_box_label(self, s, get_z_box_label(self, s) * -1)
                        else:
                            self.add_to_phase(s, 1)
                    self.scalar.add_power(-e.h)
                    self.nedges = self.nedges - e.h
                    e.h = 0
                else: # apply spider and hopf to merge/cancel parallel edges
                    if t1 == t2:
                        if e.s > 0:
                            self.nedges = self.nedges - e.s + 1
                            e.s = 1
                        if e.h > 0:
                            self.nedges = self.nedges - (e.h - e.h % 2)
                            self.scalar.add_power(-(e.h - (e.h % 2)))
                            e.h = e.h % 2
                    else:
                        if e.h > 0:
                            self.nedges = self.nedges - e.h + 1
                            e.h = 1
                        if e.s > 0:
                            self.nedges = self.nedges - (e.s - e.s % 2)
                            self.scalar.add_power(-(e.s - (e.s % 2)))
                            e.s = e.s % 2
            if e.is_empty():
                del self.graph[s][t]
                if s != t:
                    del self.graph[t][s]
                self._edata.pop((s, t, edgetype), None)

        return (s,t, edgetype) if s <= t else (t,s,edgetype)

    def remove_vertices(self, vertices: Iterable[int]) -> None:
        for v in vertices:
            vs = list(self.graph[v])
            # remove all edges
            for v1 in vs:
                e = self.graph[v][v1]
                self.nedges -= e.s + e.h
                # Remove all edata for all edge types between v and v1
                for ty in EdgeType:
                    self._edata.pop((min(v, v1), max(v, v1), ty), None)
                del self.graph[v][v1]
                if v != v1: del self.graph[v1][v]
            # remove the vertex
            del self.graph[v]
            del self.ty[v]
            del self._phase[v]
            if v in self._inputs:
                self._inputs = tuple(u for u in self._inputs if u != v)
            if v in self._outputs:
                self._outputs = tuple(u for u in self._outputs if u != v)
            try: del self._qindex[v]
            except: pass
            try: del self._rindex[v]
            except: pass
            try: del self.phase_index[v]
            except: pass
            self._grounds.discard(v)
            self._vdata.pop(v,None)
        self._vindex = max(self.vertices(),default=0) + 1

    def remove_vertex(self, vertex: int) -> None:
        self.remove_vertices([vertex])

    def remove_edges(self, edges: Iterable[tuple[int, int, EdgeType]]) -> None:
        for e in edges:
            self.remove_edge(e)

    def remove_edge(self, edge: tuple[int, int, EdgeType]) -> None:
        s,t,ty = edge
        e = self.graph[s][t]
        if ty == EdgeType.SIMPLE: e.remove(s=1)
        elif ty == EdgeType.HADAMARD: e.remove(h=1)
        else: e.remove(w_io=1)

        if e.is_empty():
            del self.graph[s][t]
            if s != t: del self.graph[t][s]
            self._edata.pop(edge, None)

        self.nedges -= 1

    def num_vertices(self) -> int:
        return len(self.graph)

    def num_edges(self, s: int | None = None, t: int | None = None, et: EdgeType | None = None) -> int:
        if s is not None and t is not None:
            if et is None:
                return len(list(self.edges(s, t)))
            if t not in self.graph[s]:
                return 0
            if et == EdgeType.SIMPLE:
                return self.graph[s][t].s
            elif et == EdgeType.HADAMARD:
                return self.graph[s][t].h
            elif et == EdgeType.W_IO:
                return self.graph[s][t].w_io
            else:
                raise ValueError("Unkown EdgeType: %s" % repr(et))
        elif s is not None:
            return self.vertex_degree(s)
        else:
            return self.nedges

    def vertices(self) -> Collection[int]:
        return self.graph.keys()

    def vertices_in_range(self, start: int, end: int) -> Iterator[int]:
        """Returns all vertices with index between start and end
        that only have neighbours whose indices are between start and end"""
        for v in self.graph.keys():
            if not start<v<end: continue
            if all(start<v2<end for v2 in self.graph[v]):
                yield v

    def edges(self, s: int | None = None, t: int | None = None) -> Iterator[tuple[int, int, EdgeType]]:
        if s is None:
            for v0,adj in self.graph.items():
                for v1, e in adj.items():
                    if v1 >= v0:
                        for _ in range(e.s): yield (v0, v1, EdgeType.SIMPLE)
                        for _ in range(e.h): yield (v0, v1, EdgeType.HADAMARD)
                        for _ in range(e.w_io): yield (v0, v1, EdgeType.W_IO)
        elif t is not None:
            s, t = (s, t) if s < t else (t, s)
            if t not in self.graph[s]:
                return
            e = self.graph[s][t]
            for _ in range(e.s): yield (s, t, EdgeType.SIMPLE)
            for _ in range(e.h): yield (s, t, EdgeType.HADAMARD)
            for _ in range(e.w_io): yield (s, t, EdgeType.W_IO)

    # def edges_in_range(self, start, end, safe=False):
    #    """like self.edges, but only returns edges that belong to vertices
    #    that are only directly connected to other vertices with
    #    index between start and end.
    #    If safe=True then it also checks that every neighbour is only connected to vertices with the right index"""
    #    if not safe:
    #        for v0,adj in self.graph.items():
    #            if not (start<v0<end): continue
    #            #verify that all neighbours are in range
    #            if all(start<v1<end for v1 in adj):
    #                for v1 in adj:
    #                    if v1 > v0: yield (v0,v1)
    #    else:
    #        for v0,adj in self.graph.items():
    #            if not (start<v0<end): continue
    #            #verify that all neighbours are in range, and that each neighbour
    #            # is only connected to vertices that are also in range
    #            if all(start<v1<end for v1 in adj) and all(all(start<v2<end for v2 in self.graph[v1]) for v1 in adj):
    #                for v1 in adj:
    #                    if v1 > v0:
    #                        yield (v0,v1)

    def edge(self, s: int, t: int, et: EdgeType | None = None) -> tuple[int, int, EdgeType]:
        s, t = (s, t) if s < t else (t, s)
        adj = self.graph.get(s)
        if adj is None or t not in adj:
            raise ValueError(f"No edge between {s} and {t}")
        e = adj[t]
        if et is not None:
            if e.get_edge_count(et):
                return (s, t, et)
            raise ValueError(f"No edge of type {et} between {s} and {t}")
        found: EdgeType | None = None
        for ty in (EdgeType.SIMPLE, EdgeType.HADAMARD, EdgeType.W_IO):
            if e.get_edge_count(ty):
                if found is not None:
                    raise ValueError(
                        f"edge({s}, {t}) is ambiguous on a multigraph: parallel "
                        f"edges of multiple types exist (simple={e.s}, "
                        f"hadamard={e.h}, w_io={e.w_io}). Pass et explicitly, "
                        f"or use g.edges(s, t) / g.incident_edges(v) to iterate."
                    )
                found = ty
        if found is None:
            raise ValueError(f"No edge between {s} and {t}")
        return (s, t, found)


    def edge_set(self) -> Counter[tuple[int, int, EdgeType]]:
        return Counter(self.edges())

    def edge_st(self, edge: tuple[int, int, EdgeType]) -> tuple[int, int]:
        return (edge[0], edge[1])

    def neighbors(self, vertex: int) -> Collection[int]:
        return self.graph[vertex].keys()

    def vertex_degree(self, vertex: int) -> int:
        d = 0
        for e in self.graph[vertex].values():
            for ty in EdgeType:
                d += e.get_edge_count(ty)
        return d

    def incident_edges(self, vertex: int) -> Iterable[tuple[int, int, EdgeType]]:
        return list(itertools.chain.from_iterable(
            self.edges(vertex, v1) for v1 in self.graph[vertex]
        ))

    def connected(self, v1: int, v2: int) -> bool:
        return v2 in self.graph[v1]

    def edge_type(self, e: tuple[int, int, EdgeType]) -> EdgeType:
        if len(e) == 2:
            edges = list(self.edges(e[0],e[1]))
            if len(edges) == 0:
                raise ValueError('Edge not found')
            if len(edges) > 1:
                # if all edges are of the same type, return that type
                if all(e[2] == edges[0][2] for e in edges):
                    return edges[0][2]
                else:
                    raise ValueError('Cannot determine edge type')
            e = edges[0]
        return e[2]

    def set_edge_type(self, e: tuple[int, int, EdgeType], t: EdgeType) -> None:
        v1,v2,ty = e
        if ty != t:
            edge = self.graph[v1][v2]
            # decrement the old type and increment the new type
            if ty == EdgeType.SIMPLE: edge.add(s=-1)
            elif ty == EdgeType.HADAMARD: edge.add(h=-1)
            else: edge.add(w_io=-1)
            if t == EdgeType.SIMPLE: edge.add(s=1)
            elif t == EdgeType.HADAMARD: edge.add(h=1)
            else: edge.add(w_io=1)

    def type(self, vertex: int) -> VertexType:
        return self.ty[vertex]
    
    def types(self) -> dict[int, VertexType]:
        return self.ty
    
    def set_type(self, vertex: int, t: VertexType) -> None:
        self.ty[vertex] = t

    def phase(self, vertex: int) -> FractionLike:
        return self._phase.get(vertex, Fraction(1))
    
    def phases(self) -> dict[int, FractionLike]:
        return self._phase
    
    def set_phase(self, vertex: int, phase: FractionLike) -> None:
        assert_phase_real(phase)
        phase = normalize_phase(phase)
        try:
            if isinstance(phase, Fraction):
                self._phase[vertex] = phase % 2
            else:
                self._phase[vertex] = phase
        except Exception:
            self._phase[vertex] = phase
    
    def add_to_phase(self, vertex: int, phase: FractionLike) -> None:
        assert_phase_real(phase)
        phase = normalize_phase(phase)
        old_phase = self._phase.get(vertex, Fraction(1))
        try:
            self._phase[vertex] = (old_phase + phase) % 2
        except Exception:
            self._phase[vertex] = old_phase + phase
    
    def qubit(self, vertex: int) -> FloatInt:
        return self._qindex.get(vertex,-1)
    
    def qubits(self) -> dict[int, FloatInt]:
        return self._qindex
    
    def set_qubit(self, vertex: int, q: FloatInt) -> None:
        if q > self._maxq: self._maxq = q
        self._qindex[vertex] = q

    def row(self, vertex: int) -> FloatInt:
        return self._rindex.get(vertex, -1)
    
    def rows(self) -> dict[int, FloatInt]:
        return self._rindex
    
    def set_row(self, vertex: int, r: FloatInt) -> None:
        if r > self._maxr: self._maxr = r
        self._rindex[vertex] = r

    def is_ground(self, vertex: int) -> bool:
        return vertex in self._grounds
    
    def grounds(self) -> set[int]:
        return self._grounds
    
    def set_ground(self, vertex: int, flag: bool = True) -> None:
        if flag:
            self._grounds.add(vertex)
        else:
            self._grounds.discard(vertex)

    def clear_vdata(self, vertex: int) -> None:
        if vertex in self._vdata:
            del self._vdata[vertex]
    
    def vdata_keys(self, vertex: int) -> Iterable[str]:
        return self._vdata.get(vertex, {}).keys()
    
    def vdata(self, vertex: int, key: str, default: Any = None) -> Any:
        if vertex in self._vdata:
            return self._vdata[vertex].get(key, default)
        else:
            return default
    
    def set_vdata(self, vertex: int, key: str, val: Any) -> None:
        if vertex in self._vdata:
            self._vdata[vertex][key] = val
        else:
            self._vdata[vertex] = {key: val}

    def clear_edata(self, edge: tuple[int, int, EdgeType]) -> Any:
        self._edata.pop(edge, None)

    def edata_keys(self, edge: tuple[int, int, EdgeType]) -> Iterable[str]:
        return self._edata.get(edge, {}).keys()

    def edata(self, edge: tuple[int, int, EdgeType], key: str, default: Any = None) -> Any:
        return self._edata.get(edge, {}).get(key, default)

    def set_edata(self, edge: tuple[int, int, EdgeType], key: str, val: Any) -> None:
        if edge in self._edata:
            self._edata[edge][key] = val
        else:
            self._edata[edge] = {key: val}

    def edata_dict(self, edge: tuple[int, int, EdgeType]) -> dict[str, Any]:
        return dict(self._edata.get(edge, {}))

    def set_edata_dict(self, edge: tuple[int, int, EdgeType], d: dict[str, Any]) -> None:
        self.clear_edata(edge)
        if d:
            self._edata[edge] = dict(d)

    @classmethod
    def from_json(cls, js: str | dict[str, Any]) -> 'Multigraph':
        """Converts the given .qgraph json string into a Multigraph.
        Works with the output of :meth:`to_json`."""
        from .jsonparser import json_to_graph
        return cast(Multigraph, json_to_graph(js, backend='multigraph'))