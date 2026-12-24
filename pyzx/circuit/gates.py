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

"""
This file contains the definition of commonly used
quantum gates for use in the Circuit class.
"""

import copy
import math
from collections.abc import Sequence
from fractions import Fraction
from typing import TYPE_CHECKING, ClassVar, Generic, TypeVar, overload

from ..graph.base import ET, VT, BaseGraph
from ..symbolic import Poly, new_const, new_var
from ..utils import (EdgeType, FractionLike, VertexType, assert_phase_real,
                     half_phase, normalize_phase, phase_is_clifford, settings)

if TYPE_CHECKING:
    from . import Circuit

# We need this type variable so that the subclasses of Gate return the correct type for functions like copy()
Tvar = TypeVar('Tvar', bound='Gate')

class TargetMapper(Generic[VT]):
    """
    This class is used to map the target parameters of a gate to rows, qubits, and vertices
    when converting them into a graph. Used by :func:`~pyzx.circuit.gates.Gate.to_graph`.
    """
    _qubits: dict[int, int]
    _rows: dict[int, int]
    _prev_vs: dict[int, VT]
    _labels: set[int]
    _max_row: int

    def __init__(self) -> None:
        self._qubits = {}
        self._rows = {}
        self._prev_vs = {}
        self._labels = set()
        self._max_row = 0

    def labels(self) -> set[int]:
        """
        Returns the mapped labels.
        """
        return self._labels

    def to_qubit(self, l: int) -> int:
        """
        Maps a label to the qubit id in the graph.
        """
        return self._qubits[l]

    def set_qubit(self, l: int, q: int) -> None:
        """
        Sets the qubit id for a label.
        """
        self._qubits[l] = q

    def next_row(self, l: int) -> int:
        """
        Returns the next free row in the label's qubit.
        """
        return self._rows[l]

    def next_row_or_default(self, l: int, default: int) -> int:
        """
        Returns the next free row in the label's qubit if it is tracked.
        Otherwise, the default value is returned.
        """
        return self._rows.get(l, default)

    def set_next_row(self, l: int, row: int) -> None:
        """
        Sets the next free row in the label's qubit.
        """
        self._rows[l] = row
        self._max_row = max(self._max_row, row)

    def advance_next_row(self, l: int) -> None:
        """
        Advances the next free row in the label's qubit by one.
        """
        self.set_next_row(l, self.next_row(l)+1)

    def shift_all_rows(self, n: int) -> None:
        """
        Shifts all 'next rows' by n.
        """
        for l in self._rows.keys():
            self._rows[l] += n
        self._max_row += n

    # def set_all_rows(self, n: int) -> None:
    #     """
    #     Set the value of all 'next rows'.
    #     """
    #     for l in self._rows.keys():
    #         self._rows[l] = n
    #     self._max_row = max(self._max_row, n)

    def set_all_rows_to_max(self) -> None:
        for l in self._rows.keys():
            self._rows[l] = self._max_row

    def set_max_row(self, max_row: int) -> None:
        self._max_row = max_row

    def max_row(self) -> int:
        """
        Returns the highest 'next row' number.
        """
        return self._max_row

    def prev_vertex(self, l: int) -> VT:
        """
        Returns the previous vertex in the label's qubit.
        """
        return self._prev_vs[l]

    def set_prev_vertex(self, l: int, v: VT) -> None:
        """
        Sets the previous vertex in the label's qubit.
        """
        self._prev_vs[l] = v

    def add_label(self, l: int, row: int) -> None:
        """
        Adds a tracked label.

        :raises: ValueError if the label is already tracked.
        """
        if l in self._labels:
            raise ValueError("Label {} already in use".format(str(l)))
        q = self._qubits.get(l, len(self._qubits))
        self.set_qubit(l, q)
        self.set_next_row(l, row)
        self._labels.add(l)
        # r = self.max_row()
        # self.set_all_rows_to_max()

        # if compress_rows:
        #     self.set_next_row(l, r)
        # else:
        #     self.set_next_row(l, r+1)

    def remove_label(self, l: int) -> None:
        """
        Removes a tracked label.

        :raises: ValueError if the label is not tracked.
        """
        if l not in self._labels:
            raise ValueError("Label {} not in use".format(str(l)))
        
        # self.set_all_rows_to_max()
        # if not compress_rows:
        #     self.shift_all_rows(1)

        self._labels.remove(l)

class Gate:
    """Base class for representing quantum gates."""
    name:               ClassVar[str] = "BaseGate"
    qasm_name:          ClassVar[str] = 'undefined'
    qasm_name_adjoint:  ClassVar[str] = 'undefined'
    qc_name:            ClassVar[str] = 'undefined'
    quipper_name:       ClassVar[str] = 'undefined'
    print_phase:        ClassVar[bool] = False
    index = 0
    def __str__(self) -> str:
        attribs = []
        if hasattr(self, "control"): attribs.append(str(getattr(self, "control")))
        if hasattr(self, "target"): attribs.append(str(getattr(self, "target")))
        if self.print_phase:
            if hasattr(self, "phase"):
                attribs.append("phase={!s}".format(getattr(self, "phase")))
            elif hasattr(self, "phases"):
                attribs.append("phases={}".format(",".join(str(p) for p in getattr(self, "phases"))))
        return "{}{}({})".format(
                        self.name,
                        ("*" if getattr(self, "adjoint", None) else ""),
                        ",".join(attribs))

    def __repr__(self) -> str:
        return str(self)

    def __eq__(self, other: object) -> bool:
        if type(self) != type(other): return False
        for a in ["target","control","phase","phases","adjoint"]:
            if hasattr(self,a):
                if not hasattr(other,a): return False
                if getattr(self,a) != getattr(other,a): return False
            elif hasattr(other,a): return False
        assert isinstance(other, Gate)
        if self.index != other.index: return False
        return True

    def _max_target(self) -> int:
        qubits = getattr(self, "target")
        if hasattr(self, "control"):
            qubits = max([qubits, getattr(self, "control")])
        return qubits

    def __add__(self: Tvar, other: Tvar) -> 'Circuit':
        from . import Circuit
        c = Circuit(self._max_target()+1)
        c.add_gate(self)
        c += other
        return c

    def __matmul__(self: Tvar, other: Tvar) -> 'Circuit':
        from . import Circuit
        c = Circuit(self._max_target()+1)
        c.add_gate(self)
        c2 = Circuit(other._max_target()+1)
        c2.add_gate(other)
        return c@c2

    def copy(self: Tvar) -> Tvar:
        return copy.copy(self)

    def to_adjoint(self: Tvar) -> Tvar:
        g = self.copy()
        if hasattr(g, "phase"):
            setattr(g, "phase", -getattr(g, "phase"))
        if hasattr(g, "adjoint"):
            setattr(g, "adjoint", not getattr(g, "adjoint"))
        return g

    def tcount(self) -> int:
        """Returns the amount of non-Clifford phases in the basic gates this gate consists of."""
        return sum(g.tcount() for g in self.to_basic_gates() if g is not self)

    def reposition(self: Tvar, mask: list[int], bit_mask: list[int] | None = None) -> Tvar:
        g = self.copy()
        if hasattr(g, "target"):
            setattr(g, "target", mask[getattr(g, "target")])
        if hasattr(g, "control"):
            setattr(g, "control", mask[getattr(g, "control")])
        return g

    def to_basic_gates(self) -> list['Gate']:
        return [self]

    def to_quipper(self) -> str:
        n = self.quipper_name
        if n == 'undefined':
            bg = self.to_basic_gates()
            if len(bg) == 1:
                raise TypeError("Gate {} doesn't have a Quipper description".format(str(self)))
            return "\n".join(g.to_quipper() for g in bg)
        s = 'QGate["{}"]{}({!s})'.format(n,
                                         ("*" if getattr(self, "adjoint", None) else ""),
                                         getattr(self, "target"))
        if hasattr(self, "control"):
            s += ' with controls=[+{!s}]'.format(getattr(self, "control"))
        s += ' with nocontrol'
        return s

    def to_qasm(self) -> str:
        n = self.qasm_name_adjoint if getattr(self, "adjoint", None) else self.qasm_name
        if n == 'undefined':
            bg = self.to_basic_gates()
            if len(bg) == 1:
                raise TypeError("Gate {} doesn't have a QASM description".format(str(self)))
            return "\n".join(g.to_qasm() for g in bg)

        args = []
        for a in ["ctrl1","ctrl2", "control", "target"]:
            if hasattr(self, a): args.append("q[{:d}]".format(getattr(self,a)))
        param = ""
        if self.print_phase:
            if hasattr(self, "phase"):
                try:
                    param = "({}*pi)".format(float(getattr(self, "phase")))
                except (TypeError, ValueError):
                    # Symbolic (Poly) phase — emit as-is.
                    param = "({}*pi)".format(getattr(self, "phase"))
            elif hasattr(self, "phases"):
                param = "({})".format(",".join("{}*pi".format(float(p)) for p in getattr(self, "phases")))
        return "{}{} {};".format(n, param, ", ".join(args))

    def to_qc(self) -> str:
        n = self.qc_name
        if n == 'undefined':
            if isinstance(self, (ZPhase, XPhase)):
                bg = self.split_phases()
                if any(g.qc_name == 'undefined' for g in bg):
                    raise TypeError("Gate {} doesn't have a .qc description".format(str(self)))
            else:
                bg = self.to_basic_gates()
                if len(bg) == 1:
                    raise TypeError("Gate {} doesn't have a .qc description".format(str(self)))
            return "\n".join(g.to_qc() for g in bg)
        if getattr(self, "adjoint", None):
            n += "*"
        args = []
        for a in ["ctrl1","ctrl2", "control", "target"]:
            if hasattr(self, a): args.append("q{:d}".format(getattr(self,a)))

        # if hasattr(self, "phase") and self.print_phase:
        #     args.insert(0, phase_to_s(self.phase))
        return "{} {}".format(n, " ".join(args))

    def to_graph(self, g: BaseGraph[VT, ET], q_mapper: TargetMapper[VT], c_mapper: TargetMapper[VT]) -> None:
        """
        Add the converted gate to the graph.

        :param g: The graph to add the gate to.
        :param q_mapper: A mapper for qubit labels.
        :param c_mapper: A mapper for bit labels.
        """
        raise NotImplementedError("to_graph() must be implemented by each Gate subclass.")

    def graph_add_node(self,
                g: BaseGraph[VT, ET],
                mapper: TargetMapper[VT],
                t: VertexType,
                l: int, r: int,
                phase: FractionLike = 0,
                etype: EdgeType = EdgeType.SIMPLE,
                ground: bool = False) -> VT:
        v = g.add_vertex(t, mapper.to_qubit(l), r, phase, ground)
        g.add_edge((mapper.prev_vertex(l), v), etype)
        mapper.set_prev_vertex(l, v)
        return v
    
    def to_emoji(self, strings: list[list[str]]) -> None:
        raise NotImplementedError(f"Gate {self} cannot be converted to emoji")


class ZPhase(Gate):
    name = 'ZPhase'
    qasm_name = 'rz'
    quipper_name = 'ZPhase'
    print_phase = True
    def __init__(self, target: int, phase: FractionLike) -> None:
        self.target = target
        self.phase = phase

    def to_graph(self, g: BaseGraph[VT, ET], q_mapper: TargetMapper[VT], c_mapper: TargetMapper[VT]) -> None:
        self.graph_add_node(g,q_mapper, VertexType.Z, self.target, q_mapper.next_row(self.target), self.phase)
        q_mapper.advance_next_row(self.target)

    def to_quipper(self) -> str:
        if not self.print_phase:
            return super().to_quipper()
        return 'QRot["exp(-i%Z)",{!s}]({!s})'.format(math.pi*self.phase/2,self.target)

    def to_emoji(self, strings: list[list[str]]) -> None:
        s = ''
        phase = self.phase % 2
        if phase == Fraction(1,2): s = ':Zp4:'
        elif phase == Fraction(1,4): s = ':Zp4:'
        elif phase == Fraction(1,1): s = ':Zp:'
        elif phase == Fraction(3,4): s = ':Z3p4:'
        elif phase == Fraction(5,4): s = ':Z5p4:'
        elif phase == Fraction(3,2): s = ':Z3p2:'
        elif phase == Fraction(7,4): s = ':Z7p4:'
        else: raise Exception("Unsupported phase " + str(phase))
        strings[self.target].append(s)

    def tcount(self) -> int:
        if isinstance(self.phase, Poly):
            return 0 if phase_is_clifford(self.phase) else 1
        return 1 if self.phase.denominator > 2 else 0

    def split_phases(self) -> list['ZPhase']:
        if not self.phase: return []
        if self.phase == 1: return [Z(self.target)]
        if self.phase.denominator == 2:
            if self.phase.numerator % 4 == 1:
                return [S(self.target)]
            else: return [S(self.target, adjoint=True)]
        elif self.phase.denominator == 4:
            gates: list['ZPhase'] = []
            n = self.phase.numerator % 8
            if n == 3 or n == 5:
                gates.append(Z(self.target))
                n = (n-4)%8
            if n == 1: gates.append(T(self.target))
            if n == 7: gates.append(T(self.target, adjoint=True))
            return gates
        else:
            return [self]


class Z(ZPhase):
    name = 'Z'
    qasm_name = 'z'
    qc_name = 'Z'
    quipper_name = 'Z'
    print_phase = False
    def __init__(self, target: int) -> None:
        super().__init__(target, Fraction(1,1))

class S(ZPhase):
    name = 'S'
    qasm_name = 's'
    qasm_name_adjoint = 'sdg'
    qc_name = 'S'
    quipper_name = 'S'
    print_phase = False
    def __init__(self, target: int, adjoint: bool = False) -> None:
        super().__init__(target, Fraction(1,2)*(-1 if adjoint else 1))
        self.adjoint = adjoint

class T(ZPhase):
    name = 'T'
    qasm_name = 't'
    qasm_name_adjoint = 'tdg'
    qc_name = 'T'
    quipper_name = 'T'
    print_phase = False
    def __init__(self, target: int, adjoint: bool = False) -> None:
        super().__init__(target, Fraction(1,4)*(-1 if adjoint else 1))
        self.adjoint = adjoint

class XPhase(Gate):
    name = 'XPhase'
    qasm_name = 'rx'
    quipper_name = 'XPhase'
    print_phase = True
    def __init__(self, target: int, phase: FractionLike = 0) -> None:
        self.target = target
        self.phase = phase

    def to_graph(self, g: BaseGraph[VT, ET], q_mapper: TargetMapper[VT], c_mapper: TargetMapper[VT]) -> None:
        self.graph_add_node(g, q_mapper, VertexType.X, self.target, q_mapper.next_row(self.target), self.phase)
        q_mapper.advance_next_row(self.target)

    def to_emoji(self, strings: list[list[str]]) -> None:
        s = ''
        phase = self.phase % 2
        if phase == Fraction(1,2): s = ':Xp4:'
        elif phase == Fraction(1,4): s = ':Xp4:'
        elif phase == Fraction(1,1): s = ':Xp:'
        elif phase == Fraction(3,4): s = ':X3p4:'
        elif phase == Fraction(5,4): s = ':X5p4:'
        elif phase == Fraction(3,2): s = ':X3p2:'
        elif phase == Fraction(7,4): s = ':X7p4:'
        else: raise Exception("Unsupported phase " + str(phase))
        strings[self.target].append(s)

    def to_quipper(self) -> str:
        if not self.print_phase:
            return super().to_quipper()
        return 'QRot["exp(-i%X)",{!s}]({!s})'.format(math.pi*self.phase/2,self.target)

    def to_basic_gates(self) -> list[Gate]:
        # Handle symbolic (Poly) phases - return self unchanged.
        if not isinstance(self.phase, (int, float, Fraction)):
            return [self]

        # Normalize phase to Fraction for consistent handling.
        if isinstance(self.phase, float):
            phase = Fraction(self.phase).limit_denominator(settings.float_to_fraction_max_denominator)
        else:
            phase = Fraction(self.phase)

        # Normalize to [0, 2) range.
        phase = phase % 2

        # Identity gate - return empty list.
        if phase == 0:
            return []

        # NOT/X gate - return as basic gate.
        if phase == 1:
            return [NOT(self.target)]

        # General case: return normalized XPhase (keeps it as a basic gate).
        return [XPhase(self.target, phase)]

    def tcount(self) -> int:
        if isinstance(self.phase, Poly):
            return 0 if phase_is_clifford(self.phase) else 1
        return 1 if self.phase.denominator > 2 else 0

    def split_phases(self) -> list[Gate]:
        if not self.phase: return []
        if self.phase == 1: return [NOT(self.target)]
        gates: list[Gate] = [HAD(self.target)]
        if self.phase.denominator == 2:
            if self.phase.numerator % 4 == 1:
                gates.append(S(self.target))
            else: gates.append(S(self.target, adjoint=True))
        elif self.phase.denominator == 4:
            n = self.phase.numerator % 8
            if n == 3 or n == 5:
                gates.append(Z(self.target))
                n = (n-4)%8
            if n == 1: gates.append(T(self.target))
            if n == 7: gates.append(T(self.target, adjoint=True))
        else:
            gates.append(ZPhase(self.target, self.phase))
        gates.append(HAD(self.target))
        return gates

class SX(XPhase):
    name = 'SX'
    qasm_name = 'sx'
    qasm_name_adjoint = 'sxdg'
    print_phase = False
    def __init__(self, target: int, adjoint: bool = False) -> None:
        super().__init__(target, Fraction(1,2)*(-1 if adjoint else 1))
        self.adjoint = adjoint

class CSX(Gate):
    name = 'CSX'
    qasm_name = 'csx'
    qasm_name_adjoint = 'csxdg'
    def __init__(self, control: int, target: int, adjoint: bool = False) -> None:
        self.target = target
        self.control = control
        self.adjoint = adjoint

    def to_basic_gates(self) -> list[Gate]:
        return [HAD(self.target)] + \
               CPhase(self.control,self.target,Fraction(1,2)*(-1 if self.adjoint else 1)).to_basic_gates() + \
               [HAD(self.target)]

    def to_graph(self, g: BaseGraph[VT, ET], q_mapper: TargetMapper[VT], c_mapper: TargetMapper[VT]) -> None:
        for gate in self.to_basic_gates():
            gate.to_graph(g, q_mapper, c_mapper)

class YPhase(Gate):
    name = 'YPhase'
    qasm_name = 'ry'
    quipper_name = 'YPhase'
    print_phase = True
    def __init__(self, target: int, phase: FractionLike = 0) -> None:
        self.target = target
        self.phase = phase

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, YPhase): return False
        if self.index != other.index: return False
        if self.target == other.target and self.phase == other.phase:
            return True
        return False

    def to_quipper(self) -> str:
        if not self.print_phase:
            return super().to_quipper()
        return 'QRot["exp(-i%Y)",{!s}]({!s})'.format(math.pi*self.phase/2,self.target)

    def to_basic_gates(self) -> list[Gate]:
        # Handle symbolic (Poly) phases - use original decomposition.
        if not isinstance(self.phase, (int, float, Fraction)):
            return [ZPhase(self.target, Fraction(1,2)), XPhase(self.target, -self.phase), ZPhase(self.target, -Fraction(1,2))]

        # Normalize phase for the XPhase component.
        if isinstance(self.phase, float):
            x_phase = Fraction(-self.phase).limit_denominator(settings.float_to_fraction_max_denominator)
        else:
            x_phase = Fraction(-self.phase)
        x_phase = x_phase % 2

        gates: list[Gate] = [ZPhase(self.target, Fraction(1,2))]
        if x_phase == 0:
            pass  # Identity - skip the XPhase gate.
        elif x_phase == 1:
            gates.append(NOT(self.target))
        else:
            gates.append(XPhase(self.target, x_phase))
        gates.append(ZPhase(self.target, -Fraction(1,2)))
        return gates

    def to_graph(self, g: BaseGraph[VT, ET], q_mapper: TargetMapper[VT], c_mapper: TargetMapper[VT]) -> None:
        for gate in self.to_basic_gates():
            gate.to_graph(g, q_mapper, c_mapper)

class Y(YPhase):
    name = 'Y'
    qasm_name = 'y'
    qc_name = 'Y'
    quipper_name = 'Y'
    print_phase = False
    def __init__(self, target: int) -> None:
        super().__init__(target, phase = Fraction(1,1))

class CY(Gate):
    name = 'CY'
    qasm_name = 'cy'
    def __init__(self, control: int, target: int) -> None:
        self.target = target
        self.control = control

    def to_basic_gates(self) -> list[Gate]:
        return [S(self.target,adjoint=True),
                CNOT(self.control,self.target),
                S(self.target)]

    def to_graph(self, g: BaseGraph[VT, ET], q_mapper: TargetMapper[VT], c_mapper: TargetMapper[VT]) -> None:
        for gate in self.to_basic_gates():
            gate.to_graph(g, q_mapper, c_mapper)

class NOT(XPhase):
    name = 'NOT'
    qasm_name = 'x'
    qc_name = 'X'
    quipper_name = 'not'
    print_phase = False
    def __init__(self, target: int) -> None:
        super().__init__(target, phase = Fraction(1,1))

    def to_basic_gates(self) -> list[Gate]:
        return [self]

class HAD(Gate):
    name = 'HAD'
    qasm_name = 'h'
    qc_name = 'H'
    quipper_name = 'H'
    def __init__(self, target: int) -> None:
        self.target = target

    def to_graph(self, g: BaseGraph[VT, ET], q_mapper: TargetMapper[VT], c_mapper: TargetMapper[VT]) -> None:
        v = g.add_vertex(VertexType.Z, q_mapper.to_qubit(self.target), q_mapper.next_row(self.target))
        g.add_edge((q_mapper.prev_vertex(self.target),v), EdgeType.HADAMARD)
        q_mapper.set_prev_vertex(self.target, v)
        q_mapper.advance_next_row(self.target)

    def to_emoji(self, strings: list[list[str]]) -> None:
        strings[self.target].append(':H_:')

class CNOT(Gate):
    name = 'CNOT'
    qasm_name = 'cx'
    qc_name = 'Tof'
    quipper_name = 'not'
    def __init__(self, control: int, target: int) -> None:
        self.target = target
        self.control = control
    def to_graph(self, g: BaseGraph[VT, ET], q_mapper: TargetMapper[VT], c_mapper: TargetMapper[VT]) -> None:
        [top, bot] = sorted([self.target, self.control])
        r = max(q_mapper.next_row(r_) for r_ in range(top, bot + 1))
        t = self.graph_add_node(g, q_mapper, VertexType.X, self.target, r)
        c = self.graph_add_node(g, q_mapper, VertexType.Z, self.control, r)
        g.add_edge((t,c))
        for r_ in range(top, bot + 1):
          q_mapper.set_next_row(r_, r+1)
        g.scalar.add_power(1)

    def to_emoji(self, strings: list[list[str]]) -> None:
        c,t = self.control, self.target
        mi = min([c,t])
        ma = max([c,t])
        r = max([len(s) for s in strings[mi:ma+1]])
        for s in (strings[mi:ma+1]):
                s.extend([':W_:']*(r-len(s)))
        for i in range(mi+1,ma): strings[i].append(':Wud:')
        if c<t:
            strings[self.control].append(':Zd:')
            strings[self.target].append(':Xu:')
        else:
            strings[self.control].append(':Zu:')
            strings[self.target].append(':Xd:')

class CZ(Gate):
    name = 'CZ'
    qasm_name = 'cz'
    qc_name = 'Z'
    quipper_name = 'Z'
    def __init__(self, control: int, target: int) -> None:
        self.target = target
        self.control = control
    def __eq__(self,other: object) -> bool:
        if not isinstance(other, CZ): return False
        if not type(self) == type(other): return False
        if self.index != other.index: return False
        if (
            (self.target == other.target and self.control == other.control) or
            (self.target == other.control and self.control == other.target)):
            return True
        return False

    def to_graph(self, g: BaseGraph[VT, ET], q_mapper: TargetMapper[VT], c_mapper: TargetMapper[VT]) -> None:
        r = max(q_mapper.next_row(self.target), q_mapper.next_row(self.control))
        t = self.graph_add_node(g, q_mapper, VertexType.Z, self.target, r)
        c = self.graph_add_node(g, q_mapper, VertexType.Z, self.control, r)
        g.add_edge((t,c), EdgeType.HADAMARD)
        q_mapper.set_next_row(self.target, r+1)
        q_mapper.set_next_row(self.control, r+1)
        g.scalar.add_power(1)

    def to_emoji(self, strings: list[list[str]]) -> None:
        c,t = self.control, self.target
        strings[t].append(':H_:')
        CNOT(c,t).to_emoji(strings)
        strings[t].append(':H_:')


class XCX(CZ):
    '''This class represents the X-controlled-X gate.'''
    name = 'XCX'
    qasm_name = 'undefined'
    qc_name = 'undefined'
    quipper_name = 'X'
    def to_graph(self, g: BaseGraph[VT, ET], q_mapper: TargetMapper[VT], c_mapper: TargetMapper[VT]) -> None:
        r = max(q_mapper.next_row(self.target), q_mapper.next_row(self.control))
        t = self.graph_add_node(g, q_mapper, VertexType.X, self.target, r)
        c = self.graph_add_node(g, q_mapper, VertexType.X, self.control, r)
        g.add_edge((t,c), EdgeType.HADAMARD)
        q_mapper.set_next_row(self.target, r+1)
        q_mapper.set_next_row(self.control, r+1)
        g.scalar.add_power(1)

    def to_basic_gates(self) -> list[Gate]:
        return [HAD(self.control), CNOT(self.control,self.target), HAD(self.control)]


CX = CNOT


class SWAP(CZ):
    name = 'SWAP'
    qasm_name = 'swap'
    qc_name = 'undefined'
    quipper_name = 'undefined'
    def to_basic_gates(self) -> list[Gate]:
        c1 = CNOT(self.control, self.target)
        c2 = CNOT(self.target, self.control)
        return [c1,c2,c1]

    def to_graph(self, g: BaseGraph[VT, ET], q_mapper: TargetMapper[VT], c_mapper: TargetMapper[VT]) -> None:
        for gate in self.to_basic_gates():
            gate.to_graph(g, q_mapper, c_mapper)

class CRX(Gate):
    name = 'CRX'
    qasm_name = 'crx'
    print_phase = True
    def __init__(self, control: int, target: int, phase: FractionLike) -> None:
        self.target = target
        self.control = control
        self.phase = phase

    def to_basic_gates(self) -> list[Gate]:
        phase = half_phase(self.phase)
        return [ZPhase(self.target, Fraction(1,2)),
                CNOT(self.control, self.target)] + \
               U3(self.target, -phase, 0, 0).to_basic_gates() + \
               [CNOT(self.control, self.target)] + \
               U3(self.target, phase, Fraction(-1,2), 0).to_basic_gates()

    def to_graph(self, g: BaseGraph[VT, ET], q_mapper: TargetMapper[VT], c_mapper: TargetMapper[VT]) -> None:
        for gate in self.to_basic_gates():
            gate.to_graph(g, q_mapper, c_mapper)

class CRY(Gate):
    name = 'CRY'
    qasm_name = 'cry'
    print_phase = True
    def __init__(self, control: int, target: int, phase: FractionLike) -> None:
        self.target = target
        self.control = control
        self.phase = phase

    def to_basic_gates(self) -> list[Gate]:
        half_phase = self.phase // 2 if isinstance(self.phase, int) else self.phase / 2
        return YPhase(self.target, half_phase).to_basic_gates() + \
               [CNOT(self.control, self.target)] + \
               YPhase(self.target, -half_phase).to_basic_gates() + \
               [CNOT(self.control, self.target)]

    def to_graph(self, g: BaseGraph[VT, ET], q_mapper: TargetMapper[VT], c_mapper: TargetMapper[VT]) -> None:
        for gate in self.to_basic_gates():
            gate.to_graph(g, q_mapper, c_mapper)

class CRZ(Gate):
    name = 'CRZ'
    qasm_name = 'crz'
    print_phase = True
    def __init__(self, control: int, target: int, phase: FractionLike) -> None:
        self.target = target
        self.control = control
        self.phase = phase

    def to_basic_gates(self) -> list[Gate]:
        phase = half_phase(self.phase)
        return [ZPhase(self.target, phase),
                CNOT(self.control, self.target),
                ZPhase(self.target, -phase),
                CNOT(self.control, self.target)]

    def to_graph(self, g: BaseGraph[VT, ET], q_mapper: TargetMapper[VT], c_mapper: TargetMapper[VT]) -> None:
        for gate in self.to_basic_gates():
            gate.to_graph(g, q_mapper, c_mapper)

class RXX(Gate):
    name = 'RXX'
    qasm_name = 'rxx'
    print_phase = True
    def __init__(self, control: int, target: int, phase: FractionLike) -> None:
        self.target = target
        self.control = control
        self.phase = phase

    def to_basic_gates(self) -> list[Gate]:
        return U3(self.control,Fraction(1,2),self.phase,0).to_basic_gates() + \
               [HAD(self.target),
                CNOT(self.control,self.target),
                ZPhase(self.target,-self.phase),
                CNOT(self.control,self.target),
                HAD(self.target)] + \
               U2(self.control,Fraction(-1,1),(Fraction(1,1)-self.phase)%2).to_basic_gates()

    def to_graph(self, g: BaseGraph[VT, ET], q_mapper: TargetMapper[VT], c_mapper: TargetMapper[VT]) -> None:
        for gate in self.to_basic_gates():
            gate.to_graph(g, q_mapper, c_mapper)

class CPhase(CRZ):
    name = 'CPhase'
    qasm_name = 'cp'

    def to_basic_gates(self) -> list[Gate]:
        phase = half_phase(self.phase)
        return [ZPhase(self.control, phase),
                CNOT(self.control, self.target),
                ZPhase(self.target, -phase),
                CNOT(self.control, self.target),
                ZPhase(self.target, phase)]

class CHAD(Gate):
    name = 'CHAD'
    qasm_name = 'ch'
    quipper_name = 'undefined'

    def __init__(self, control: int, target: int) -> None:
        self.target = target
        self.control = control

    def to_basic_gates(self) -> list[Gate]:
        return [HAD(self.target),S(self.target,adjoint=True),
                CNOT(self.control,self.target),
                HAD(self.target),T(self.target),
                CNOT(self.control,self.target),
                T(self.target),HAD(self.target),S(self.target),NOT(self.target),S(self.control)]


    def to_graph(self, g: BaseGraph[VT, ET], q_mapper: TargetMapper[VT], c_mapper: TargetMapper[VT]) -> None:
        for gate in self.to_basic_gates():
            gate.to_graph(g, q_mapper, c_mapper)

def _decompose_parity_phase(phase: FractionLike, targets: tuple[int, ...]) -> list[Gate]:
    cnots: list[Gate] = [CNOT(control, target) for control, target in zip(targets, targets[1:])]
    rotation = ZPhase(targets[-1], phase)
    return cnots + [rotation] + list(reversed(cnots))


def _add_parity_phase_gadget(
    gate: Gate,
    g: BaseGraph[VT, ET],
    q_mapper: TargetMapper[VT],
    phase: FractionLike,
    targets: tuple[int, ...],
) -> None:
    anchors = []
    for target in targets:
        anchor = gate.graph_add_node(g, q_mapper, VertexType.Z, target, q_mapper.next_row(target))
        anchors.append(anchor)
        q_mapper.advance_next_row(target)
    g.add_phase_gadget(phase, anchors)
    g.scalar.add_power(len(targets) - 1)


class ParityPhase(Gate):
    name = 'ParityPhase'
    print_phase = True
    def __init__(self, phase: FractionLike, *targets: int, as_gadget: bool = False):
        if not targets:
            raise ValueError("ParityPhase requires at least one target qubit.")
        if len(targets) != len(set(targets)):
            raise ValueError("ParityPhase target qubits must be distinct.")
        self.targets = targets
        self.phase = phase
        self.as_gadget = as_gadget

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, ParityPhase): return False
        if isinstance(other, RZZ): return False
        if self.index != other.index: return False
        if self.as_gadget != getattr(other, "as_gadget", False): return False
        if set(self.targets) == set(other.targets) and self.phase == other.phase:
            return True
        return False

    def __str__(self) -> str:
        if self.as_gadget:
            return "{}({!s}, {!s}, as_gadget=True)".format(
                self.name, self.phase, ", ".join(str(t) for t in self.targets))
        return "{}({!s}, {!s})".format(self.name, self.phase, ", ".join(str(t) for t in self.targets))

    def _max_target(self) -> int:
        return max(self.targets)

    def reposition(self, mask: list[int], bit_mask: list[int] | None = None) -> 'ParityPhase':
        g = self.copy()
        g.targets = tuple(mask[t] for t in g.targets)
        return g

    def _decompose_cnots(self) -> list[Gate]:
        return _decompose_parity_phase(self.phase, self.targets)

    def to_basic_gates(self) -> list[Gate]:
        return self._decompose_cnots()

    def _export_via_cnots(self, export_attr: str) -> str:
        return "\n".join(getattr(g, export_attr)() for g in self._decompose_cnots())

    def to_qasm(self) -> str:
        if self.qasm_name != 'undefined':
            return super().to_qasm()
        return self._export_via_cnots('to_qasm')

    def to_qc(self) -> str:
        if self.qc_name != 'undefined':
            return super().to_qc()
        return self._export_via_cnots('to_qc')

    def to_quipper(self) -> str:
        if self.quipper_name != 'undefined':
            return super().to_quipper()
        return self._export_via_cnots('to_quipper')
    
    def to_graph(self, g: BaseGraph[VT, ET], q_mapper: TargetMapper[VT], c_mapper: TargetMapper[VT]) -> None:
        if self.as_gadget:
            _add_parity_phase_gadget(self, g, q_mapper, self.phase, self.targets)
        else:
            # Decompose to CNOTs + ZPhase.
            for gate in self.to_basic_gates():
                gate.to_graph(g, q_mapper, c_mapper)

    def tcount(self) -> int:
        denom = getattr(self.phase, 'denominator', 1)
        return 1 if denom > 2 else 0


class PhaseGadget(ParityPhase):
    """A ParityPhase gate that will be represented as a phase gadget in ZX-diagrams.

    This is equivalent to ParityPhase(phase, *targets, as_gadget=True).
    When exported to OpenQASM, .qc, or Quipper formats, the gate is decomposed into
    its equivalent CNOT ladder and ZPhase rotation, as these formats do not have a
    native phase gadget instruction.
    """
    name = 'PhaseGadget'
    def __init__(self, phase: FractionLike, *targets: int) -> None:
        super().__init__(phase, *targets, as_gadget=True)

    def __str__(self) -> str:
        return "PhaseGadget({!s}, {!s})".format(
            self.phase, ", ".join(str(t) for t in self.targets))


class PauliExponential(Gate):
    r"""The unitary :math:`\exp(-i\pi a P/2)` for a product of Pauli operators.

    ``pauli`` specifies one ``X``, ``Y``, or ``Z`` per target, in the order
    given by ``targets``. It can be a string or a sequence of single letters.
    Targets must be distinct and nonnegative.
    ``angle`` is :math:`a`, in multiples of :math:`\pi`, and may be
    symbolic.

    For an all ``Z`` product, :class:`ParityPhase` and :class:`PhaseGadget`
    include an additional scalar :math:`\exp(i\pi a/2)`. Basic gate
    decomposition and text export agree with the exponential up to global
    phase. Text export requires a bound angle.
    """

    name = "PauliExponential"
    as_gadget = True

    def __init__(self, pauli: Sequence[str], angle: FractionLike, *targets: int) -> None:
        if not targets:
            raise ValueError("PauliExponential requires at least one target qubit.")
        if any(not isinstance(target, int) or target < 0 for target in targets):
            raise ValueError("PauliExponential target qubits must be nonnegative integers.")
        if len(set(targets)) != len(targets):
            raise ValueError("PauliExponential target qubits must be distinct.")
        if len(pauli) != len(targets) or any(axis not in ("X", "Y", "Z") for axis in pauli):
            raise ValueError("PauliExponential requires one X, Y, or Z per target.")
        angle = normalize_phase(angle)
        if not isinstance(angle, (int, Fraction, Poly)):
            raise TypeError("PauliExponential angle must be an integer, Fraction, or symbolic phase.")
        assert_phase_real(angle)
        self.pauli = "".join(pauli)
        self.angle = angle
        self.targets = targets

    def __str__(self) -> str:
        targets = ", ".join(str(target) for target in self.targets)
        return f"{self.name}({self.pauli!r}, {self.angle}, {targets})"

    def __eq__(self, other: object) -> bool:
        return (isinstance(other, PauliExponential) and self.index == other.index
                and self.pauli == other.pauli and self.angle == other.angle
                and self.targets == other.targets)

    def _max_target(self) -> int:
        return max(self.targets)

    def to_adjoint(self) -> 'PauliExponential':
        gate = self.copy()
        gate.angle = -gate.angle
        return gate

    def reposition(self, mask: list[int], bit_mask: list[int] | None = None) -> 'PauliExponential':
        targets = tuple(mask[target] for target in self.targets)
        if min(targets) < 0 or len(set(targets)) != len(targets):
            raise ValueError("PauliExponential target qubits must map to distinct, nonnegative indices.")
        gate = self.copy()
        gate.targets = targets
        return gate

    def tcount(self) -> int:
        """Count one for a non-Clifford rotation."""
        return int(not phase_is_clifford(self._gadget_angle()))

    @overload
    def to_graph(self, g: BaseGraph[VT, ET], q_mapper: TargetMapper[VT], c_mapper: TargetMapper[VT]) -> None: ...

    @overload
    def to_graph(self, backend: str | None, /) -> BaseGraph: ...

    @overload
    def to_graph(self, *, backend: str | None = None) -> BaseGraph: ...

    def to_graph(
        self,
        g: BaseGraph[VT, ET] | str | None = None,
        q_mapper: TargetMapper[VT] | None = None,
        c_mapper: TargetMapper[VT] | None = None,
        *,
        backend: str | None = None,
    ) -> BaseGraph | None:
        """Return a standalone ZX diagram or append to a graph with wire mappers.

        The diagram includes the global phase.
        """
        if isinstance(g, BaseGraph):
            if q_mapper is None or c_mapper is None or backend is not None:
                raise TypeError("supply a graph and both wire mappers to append to a graph")
            basis, inverse_basis = self._basis_changes()
            for gate in basis:
                gate.to_graph(g, q_mapper, c_mapper)
            _add_parity_phase_gadget(self, g, q_mapper, self._gadget_angle(), self.targets)
            for gate in inverse_basis:
                gate.to_graph(g, q_mapper, c_mapper)
            # Remove the phase factor of the gadget to obtain the exact exponential.
            g.scalar.add_phase(Fraction(-1, 2) * self.angle)
            return None
        if q_mapper is not None or c_mapper is not None or (g is not None and backend is not None):
            raise TypeError("supply at most one backend to build a standalone graph")

        from . import Circuit

        circuit = Circuit(self._max_target() + 1)
        circuit.add_gate(self)
        return circuit.to_graph(backend=backend if g is None else g)

    def to_basic_gates(self) -> list[Gate]:
        """Return basis changes and a CNOT ladder in the gadget phase convention."""
        basis, inverse_basis = self._basis_changes()
        rotation = _decompose_parity_phase(self._gadget_angle(), self.targets)
        return basis + rotation + inverse_basis

    def to_qasm(self) -> str:
        """Export the elementary gates up to global phase."""
        return self._export("to_qasm")

    def to_qc(self) -> str:
        """Export supported Clifford+T angles up to global phase."""
        return self._export("to_qc")

    def to_quipper(self) -> str:
        """Export the elementary gates up to global phase."""
        return self._export("to_quipper")

    def _export(self, method: str) -> str:
        if isinstance(self.angle, Poly):
            raise TypeError("bind the Pauli exponential angle before exporting")
        return "\n".join(getattr(gate, method)() for gate in self.to_basic_gates())

    def _gadget_angle(self) -> FractionLike:
        return self.angle if isinstance(self.angle, Poly) else self.angle % 2

    def _basis_changes(self) -> tuple[list[Gate], list[Gate]]:
        basis: list[Gate] = []
        for target, axis in zip(self.targets, self.pauli):
            if axis == "Y":
                basis.append(S(target, adjoint=True))
            if axis in "XY":
                basis.append(HAD(target))
        inverse_basis = [gate.to_adjoint() for gate in reversed(basis)]
        return basis, inverse_basis


class RZZ(ParityPhase):
    name = 'RZZ'
    qasm_name = 'rzz'
    print_phase = True
    def __init__(self, control: int, target: int, phase: FractionLike) -> None:
        if control == target:
            raise ValueError("RZZ control and target qubits must be distinct.")
        self.control = control
        self.target = target
        self.targets = (control, target)
        self.phase = phase
        self.as_gadget = False

    def __str__(self) -> str:
        return Gate.__str__(self)

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, RZZ): return False
        if self.index != other.index: return False
        if set([self.control, self.target]) == set([other.control, other.target]) and self.phase == other.phase:
            return True
        return False

    def reposition(self, mask: list[int], bit_mask: list[int] | None = None) -> 'RZZ':
        g = self.copy()
        g.control = mask[self.control]
        g.target = mask[self.target]
        g.targets = (g.control, g.target)
        return g


class FSim(Gate):
    name = 'FSim'
    qsim_name = 'fs'
    print_phase = True
    def __init__(self, control: int, target: int, theta: FractionLike, phi: FractionLike) -> None:
        # TODO: this version assumes theta is always (pi/2)
        assert theta == Fraction(1, 2)
        self.control = control
        self.target = target
        self.theta = theta
        self.phi = phi
        self.phases = [theta, phi]

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, FSim): return False
        if self.index != other.index: return False
        if (self.control == other.control and self.target == other.target and
            self.theta == other.theta and self.phi == other.phi):
            return True
        return False

    def __str__(self) -> str:
        return "FSim({!s}, {!s}, {!s}, {!s})".format(self.control, self.target, self.theta, self.phi)

    def to_adjoint(self) -> 'FSim':
        # The adjoint of FSim(theta, phi) is FSim(-theta, -phi), but only theta = pi/2 is supported
        # (see __init__ and to_graph). Raise instead of falling back to Gate.to_adjoint, which only
        # negates .phase and would return this gate unchanged.
        raise NotImplementedError("The adjoint of FSim is not supported, since FSim only supports theta = pi/2.")

    def reposition(self, mask: list[int], bit_mask: list[int] | None = None) -> 'FSim':
        g = self.copy()
        g.control = mask[self.control]
        g.target = mask[self.target]
        return g

    def to_basic_gates(self) -> list[Gate]:
        # TODO
        #cnots = [CNOT(self.targets[i],self.targets[i+1]) for i in range(len(self.targets)-1)]
        #p = ZPhase(self.targets[-1], self.phase)
        return [self]

    def to_graph(self, g: BaseGraph[VT, ET], q_mapper: TargetMapper[VT], c_mapper: TargetMapper[VT]) -> None:
        # TODO: this version assumes theta is always (pi/2)
        r = max(q_mapper.next_row(self.target), q_mapper.next_row(self.control))
        qmin = min(self.target,self.control)
        c0 = self.graph_add_node(g, q_mapper, VertexType.Z, self.control,r)
        t0 = self.graph_add_node(g, q_mapper, VertexType.Z, self.target,r)
        c = g.add_vertex(VertexType.Z, self.control, r+1)
        t = g.add_vertex(VertexType.Z, self.target, r+1)
        g.add_edge((c0, t))
        g.add_edge((t0, c))
        q_mapper.set_prev_vertex(self.control, c)
        q_mapper.set_prev_vertex(self.target, t)

        pg0 = g.add_vertex(VertexType.Z, qmin+0.5,r+2)
        pg1 = g.add_vertex(VertexType.Z, qmin+0.5,r+3)

        g.set_phase(c, Fraction(-1,2) * self.phi)
        g.set_phase(t, Fraction(-1,2) * self.phi)
        g.set_phase(pg1, (Fraction(1,2) * self.phi) - Fraction(1,2))

        g.add_edge((c, pg0), EdgeType.HADAMARD)
        g.add_edge((t, pg0), EdgeType.HADAMARD)
        g.add_edge((pg0, pg1), EdgeType.HADAMARD)

        #rs[self.target] = r+2
        #rs[self.control] = r+2

        q_mapper.shift_all_rows(4)
        g.scalar.add_power(1)

        # c1 = self.graph_add_node(g, q_mapper, VertexType.Z, self.control,r)
        # t1 = self.graph_add_node(g, q_mapper, VertexType.Z, self.target,r)
        # c2 = self.graph_add_node(g, q_mapper, VertexType.Z, self.control,r+1)
        # t2 = self.graph_add_node(g, q_mapper, VertexType.Z, self.target,r+1)

        # pg1 = g.add_vertex(VertexType.Z,qmin-0.5,r+1)
        # pg1b = g.add_vertex(VertexType.Z,qmin-1.5,r+1, phase=self.theta)
        # g.add_edge((c1,pg1),EdgeType.HADAMARD)
        # g.add_edge((t1,pg1),EdgeType.HADAMARD)
        # g.add_edge((pg1,pg1b),EdgeType.HADAMARD)

        # pg2 = g.add_vertex(VertexType.Z,qmin-0.5,r+2)
        # pg2b = g.add_vertex(VertexType.Z,qmin-1.5,r+2, phase=-self.theta)
        # g.add_edge((c1,pg2),EdgeType.HADAMARD)
        # g.add_edge((t1,pg2),EdgeType.HADAMARD)
        # g.add_edge((c2,pg2),EdgeType.HADAMARD)
        # g.add_edge((t2,pg2),EdgeType.HADAMARD)
        # g.add_edge((pg2,pg2b),EdgeType.HADAMARD)

        # if zh_form:
        #     hbox = g.add_vertex(VertexType.H_BOX,qmin-0.5,r+3, phase=self.phi)
        #     g.add_edge((c2,hbox),EdgeType.SIMPLE)
        #     g.add_edge((t2,hbox),EdgeType.SIMPLE)
        # else:
        #     half_phi = Fraction(1,2) * self.phi
        #     pg3 = g.add_vertex(VertexType.Z,qmin-0.5,r+3)
        #     pg3b = g.add_vertex(VertexType.Z,qmin-1.5,r+3, phase=half_phi)
        #     g.add_edge((c2,pg3),EdgeType.HADAMARD)
        #     g.add_edge((t2,pg3),EdgeType.HADAMARD)
        #     g.add_edge((pg3,pg3b),EdgeType.HADAMARD)
        #     g.set_phase(c2, -half_phi)
        #     g.set_phase(t2, -half_phi)

        # q_mapper.shift_all_rows(5)

        #h = g.add_vertex(VertexType.H_BOX, qmin + 0.5, r + 0.5)
        #g.add_edge((t,h),EdgeType.SIMPLE)
        #g.add_edge((c1,h),EdgeType.SIMPLE)
        #g.add_edge((c2,h),EdgeType.SIMPLE)

        #rs[self.target] = r+4
        #rs[self.control] = r+4

        # TODO
        #for gate in self.to_basic_gates():
        #    gate.to_graph(g, q_mapper, c_mapper)

    def tcount(self) -> int:
        # TODO
        return 0 #1 if self.phase.denominator > 2 else 0

class CCZ(Gate):
    name = 'CCZ'
    qasm_name = 'ccz'
    qc_name = 'Z'
    quipper_name = 'Z'
    def __init__(self, ctrl1: int, ctrl2: int, target: int):
        self.target = target
        self.ctrl1 = ctrl1
        self.ctrl2 = ctrl2
    def __str__(self) -> str:
        return "{}(c1={!s},c2={!s},t={!s})".format(self.name,self.ctrl1,self.ctrl2,self.target)
    def __eq__(self, other: object) -> bool:
        if not isinstance(other, CCZ): return False
        if self.index != other.index: return False
        if set([self.target,self.ctrl1,self.ctrl2]) == set([other.target,other.ctrl1,other.ctrl2]):
            return True
        return False

    def _max_target(self) -> int:
        return max([self.target, self.ctrl1, self.ctrl2])

    def tcount(self) -> int:
        return 7

    def reposition(self, mask: list[int], bit_mask: list[int] | None = None) -> 'CCZ':
        g = self.copy()
        g.target = mask[g.target]
        g.ctrl1 = mask[g.ctrl1]
        g.ctrl2 = mask[g.ctrl2]
        return g

    def to_basic_gates(self) -> list[Gate]:
        c1,c2,t = self.ctrl1, self.ctrl2, self.target
        return [CNOT(c2,t), T(t,adjoint=True),
                CNOT(c1,t), T(t),CNOT(c2,t),T(t,adjoint=True),
                CNOT(c1,t), T(c2), T(t), CNOT(c1,c2),T(c1),
                T(c2,adjoint=True),CNOT(c1,c2)]

    def to_graph(self, g: BaseGraph[VT, ET], q_mapper: TargetMapper[VT], c_mapper: TargetMapper[VT]) -> None:
        # if basic_gates:
        #     for gate in self.to_basic_gates():
        #         gate.to_graph(g, q_mapper, c_mapper)
        # else:
        r = max(q_mapper.next_row(self.target), q_mapper.next_row(self.ctrl1), q_mapper.next_row(self.ctrl2))
        qmin = min(self.target,self.ctrl1,self.ctrl2)
        t = self.graph_add_node(g, q_mapper, VertexType.Z, self.target, r)
        c1 = self.graph_add_node(g, q_mapper, VertexType.Z, self.ctrl1, r)
        c2 = self.graph_add_node(g, q_mapper, VertexType.Z, self.ctrl2, r)
        h = g.add_vertex(VertexType.H_BOX, qmin + 0.5, r + 0.5)
        g.add_edge((t,h),EdgeType.SIMPLE)
        g.add_edge((c1,h),EdgeType.SIMPLE)
        g.add_edge((c2,h),EdgeType.SIMPLE)
        q_mapper.set_next_row(self.target, r+1)
        q_mapper.set_next_row(self.ctrl1, r+1)
        q_mapper.set_next_row(self.ctrl2, r+1)

    def to_quipper(self) -> str:
        s = 'QGate["{}"]({!s})'.format(self.quipper_name,self.target)
        s += ' with controls=[+{!s},+{!s}]'.format(self.ctrl1,self.ctrl2)
        s += ' with nocontrol'
        return s

class Tofolli(CCZ):
    name = 'Tof'
    qasm_name = 'ccx'
    qc_name = 'Tof'
    quipper_name = 'not'

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, Tofolli): return False
        if self.index != other.index: return False
        if self.target != other.target: return False
        if set([self.ctrl1,self.ctrl2]) == set([other.ctrl1,other.ctrl2]):
            return True
        return False

    def to_basic_gates(self) -> list[Gate]:
        c1,c2,t = self.ctrl1, self.ctrl2, self.target
        return [HAD(t), CNOT(c2,t), T(t,adjoint=True),
                CNOT(c1,t), T(t),CNOT(c2,t),T(t,adjoint=True),
                CNOT(c1,t), T(c2), T(t), CNOT(c1,c2),T(c1),
                T(c2,adjoint=True),CNOT(c1,c2), HAD(t)]

    def to_graph(self, g: BaseGraph[VT, ET], q_mapper: TargetMapper[VT], c_mapper: TargetMapper[VT]) -> None:
        t = self.target
        HAD(t).to_graph(g, q_mapper, c_mapper)
        CCZ.to_graph(self, g, q_mapper, c_mapper)
        HAD(t).to_graph(g, q_mapper, c_mapper)

class CSWAP(CCZ):
    name = 'CSWAP'
    qasm_name = 'cswap'
    # .qc and Quipper have no CSWAP, so export the basic-gate decomposition
    # instead of inheriting CCZ's names.
    qc_name = 'undefined'
    quipper_name = 'undefined'

    def to_quipper(self) -> str:
        return Gate.to_quipper(self)

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, CSWAP): return False
        if self.index != other.index: return False
        if self.ctrl1 != other.ctrl1: return False
        if set([self.ctrl2,self.target]) == set([other.ctrl2,other.target]):
            return True
        return False

    def to_basic_gates(self) -> list[Gate]:
        c, t1, t2 = self.ctrl1, self.ctrl2, self.target
        return [CNOT(control=t2,target=t1)] + \
               Tofolli(c,t1,t2).to_basic_gates() + \
               [CNOT(control=t2,target=t1)]

    def to_graph(self, g: BaseGraph[VT, ET], q_mapper: TargetMapper[VT], c_mapper: TargetMapper[VT]) -> None:
        for gate in self.to_basic_gates():
            gate.to_graph(g, q_mapper, c_mapper)

class U2(Gate):  # See https://arxiv.org/pdf/1707.03429.pdf
    name = 'U2'
    qasm_name = 'u2'
    print_phase = True
    def __init__(self, target: int, theta: FractionLike, phi: FractionLike) -> None:
        self.target = target
        self.theta = theta
        self.phi = phi
        self.phases = [theta, phi]

    def to_basic_gates(self) -> list[Gate]:
        return [ZPhase(self.target,phase=(self.phi-Fraction(1,2))%2),
                XPhase(self.target,phase=Fraction(1,2)),
                ZPhase(self.target,phase=(self.theta+Fraction(1,2))%2)]

    def to_adjoint(self) -> 'U2':
        # With phases in units of pi, U2(theta, phi) = U3(1/2, theta, phi), so its adjoint is
        # U3(-1/2, -phi, -theta), which equals U3(1/2, 1 - phi, 1 - theta) = U2(1 - phi, 1 - theta).
        g = self.copy()
        g.theta, g.phi = 1 - self.phi, 1 - self.theta
        g.phases = [g.theta, g.phi]
        return g

    def to_graph(self, g: BaseGraph[VT, ET], q_mapper: TargetMapper[VT], c_mapper: TargetMapper[VT]) -> None:
        for gate in self.to_basic_gates():
            gate.to_graph(g, q_mapper, c_mapper)

class U3(Gate):  # See equation (5) of https://arxiv.org/pdf/1707.03429.pdf
    name = 'U3'
    qasm_name = 'u3'
    print_phase = True
    def __init__(self, target: int, theta: FractionLike, phi: FractionLike, rho: FractionLike) -> None:
        self.target = target
        self.theta = theta
        self.phi = phi
        self.rho = rho
        self.phases = [theta, phi, rho]

    def to_basic_gates(self) -> list[Gate]:
        return [ZPhase(self.target,phase=self.rho),
                XPhase(self.target,phase=Fraction(1,2)),
                ZPhase(self.target,phase=(self.theta+1)%2),
                XPhase(self.target,phase=Fraction(1,2)),
                ZPhase(self.target,phase=(self.phi+3)%2)]

    def to_adjoint(self) -> 'U3':
        # U3(theta, phi, rho)^dagger = U3(-theta, -rho, -phi)
        g = self.copy()
        g.theta, g.phi, g.rho = -self.theta, -self.rho, -self.phi
        g.phases = [g.theta, g.phi, g.rho]
        return g

    def to_graph(self, g: BaseGraph[VT, ET], q_mapper: TargetMapper[VT], c_mapper: TargetMapper[VT]) -> None:
        for gate in self.to_basic_gates():
            gate.to_graph(g, q_mapper, c_mapper)

class CU3(Gate):
    name = 'CU3'
    qasm_name = 'cu3'
    print_phase = True

    def __init__(self, control: int, target: int, theta: FractionLike, phi: FractionLike, rho: FractionLike) -> None:
        self.control = control
        self.target = target
        self.theta = theta
        self.phi = phi
        self.rho = rho
        self.phases = [theta, phi, rho]

    def to_basic_gates(self) -> list[Gate]:
        return [ZPhase(self.control, phase=half_phase(self.rho + self.phi)),
                ZPhase(self.target, phase=half_phase(self.rho - self.phi)),
                CNOT(self.control, self.target)] + \
               U3(self.target, -half_phase(self.theta), 0, -half_phase(self.phi + self.rho)).to_basic_gates() + \
               [CNOT(self.control, self.target)] + \
               U3(self.target, half_phase(self.theta), self.phi, 0).to_basic_gates()

    def to_adjoint(self) -> 'CU3':
        # CU3(theta, phi, rho)^dagger = CU3(-theta, -rho, -phi)
        g = self.copy()
        g.theta, g.phi, g.rho = -self.theta, -self.rho, -self.phi
        g.phases = [g.theta, g.phi, g.rho]
        return g

    def to_graph(self, g: BaseGraph[VT, ET], q_mapper: TargetMapper[VT], c_mapper: TargetMapper[VT]) -> None:
        for gate in self.to_basic_gates():
            gate.to_graph(g, q_mapper, c_mapper)


class CU(Gate):
    name = 'CU'
    qasm_name = 'cu'
    print_phase = True

    def __init__(self, control: int, target: int, theta: FractionLike, phi: FractionLike, rho: FractionLike,
            gamma: FractionLike) -> None:
        self.control = control
        self.target = target
        self.theta = theta
        self.phi = phi
        self.rho = rho
        self.gamma = gamma
        self.phases = [theta, phi, rho, gamma]

    def to_basic_gates(self) -> list[Gate]:
        return [ZPhase(self.control,phase=self.gamma)] + \
               CU3(self.control,self.target,self.theta,self.phi,self.rho).to_basic_gates()

    def to_adjoint(self) -> 'CU':
        # CU(theta, phi, rho, gamma)^dagger = CU(-theta, -rho, -phi, -gamma)
        g = self.copy()
        g.theta, g.phi, g.rho, g.gamma = -self.theta, -self.rho, -self.phi, -self.gamma
        g.phases = [g.theta, g.phi, g.rho, g.gamma]
        return g

    def to_graph(self, g: BaseGraph[VT, ET], q_mapper: TargetMapper[VT], c_mapper: TargetMapper[VT]) -> None:
        for gate in self.to_basic_gates():
            gate.to_graph(g, q_mapper, c_mapper)

_state_map = {
    '+': (VertexType.Z, Fraction(0)),
    '-': (VertexType.Z, Fraction(1)),
    '0': (VertexType.X, Fraction(0)),
    '1': (VertexType.X, Fraction(1)),
}


class InitAncilla(Gate):
    """Initialize an ancilla qubit in a specified state.

    Args:
        label: The qubit label/index.
        state: The initial state. One of '+', '-', '0', '1' for the
            respective kets |+⟩, |-⟩, |0⟩, |1⟩. Defaults to '+'.
    """
    name = 'InitAncilla'
    STATE_MAP = _state_map

    def __init__(self, label: int, state: str = '+'):
        self.label = label
        self.target = label
        if state not in self.STATE_MAP:
            raise ValueError(
                f"Invalid state '{state}'. Must be one of: "
                f"{', '.join(repr(k) for k in self.STATE_MAP.keys())}"
            )
        self.state = state

    def __str__(self) -> str:
        if self.state == '+':
            return f"InitAncilla({self.label})"
        return f"InitAncilla({self.label}, state={self.state!r})"

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, InitAncilla):
            return False
        return self.label == other.label and self.state == other.state

    def get_vertex_info(self) -> tuple[VertexType, Fraction]:
        """Returns (VertexType, phase) for this ancilla state."""
        return self.STATE_MAP[self.state]

    def reposition(self, mask: list[int], bit_mask: list[int] | None = None) -> 'InitAncilla':
        g = self.copy()
        g.label = mask[self.label]
        g.target = g.label
        return g


class Reset(Gate):
    """Reset an existing qubit to |0⟩.

    Corresponds to the OpenQASM ``reset`` instruction, which discards
    the current qubit state and unconditionally prepares ``|0⟩``.

    In the ZX-diagram this is represented as a Z(0) spider on the
    qubit wire with an X(``_rN``) leaf hanging off it, followed by a
    disconnected X(0) leaf for the fresh ``|0⟩`` preparation. The
    boolean variable ``_rN`` appears nowhere else, so marginalising
    over it gives the partial-trace semantics of the discard. The
    two leaves are tagged in vertex data with ``outcome_type``
    set to ``'reset_discard'`` and ``'reset_state'`` respectively,
    so the gate can be recognised on round-trip.
    """
    name = 'Reset'

    def __init__(self, target: int) -> None:
        self.target = target
        self.label = target

    def __str__(self) -> str:
        return "Reset({})".format(self.target)

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, Reset):
            return False
        return self.target == other.target

    def to_qasm(self) -> str:
        return "reset q[{:d}];".format(self.target)

    def reposition(self, mask: list[int], bit_mask: list[int] | None = None) -> 'Reset':
        g = self.copy()
        g.target = mask[self.target]
        g.label = g.target
        return g


class PostSelect(Gate):
    """Post-select a qubit in a specified state.

    Args:
        label: The qubit label/index.
        state: The post-selection state. One of '+', '-', '0', '1' for the
            respective bras ⟨+|, ⟨-|, ⟨0|, ⟨1|. Defaults to '+'.
    """
    name = 'PostSelect'
    STATE_MAP = _state_map

    def __init__(self, label: int, state: str = '+') -> None:
        self.label = label
        self.target = label
        if state not in self.STATE_MAP:
            raise ValueError(
                f"Invalid state '{state}'. Must be one of: "
                f"{', '.join(repr(k) for k in self.STATE_MAP.keys())}"
            )
        self.state = state

    def __str__(self) -> str:
        if self.state == '+':
            return f"PostSelect({self.label})"
        return f"PostSelect({self.label}, state={self.state!r})"

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, PostSelect):
            return False
        return self.label == other.label and self.state == other.state

    def get_vertex_info(self) -> tuple[VertexType, Fraction]:
        """Returns (VertexType, phase) for this post-selection state."""
        return self.STATE_MAP[self.state]

    def reposition(self, mask: list[int], bit_mask: list[int] | None = None) -> 'PostSelect':
        g = self.copy()
        g.label = mask[self.label]
        g.target = g.label
        return g


class ConditionalGate(Gate):
    """A gate that is applied only when a classical register equals a given value.

    Corresponds to the OpenQASM 2 ``if (creg == val) gate args;`` syntax.
    In the ZX-diagram, single-qubit Z/X-rotation inner gates are represented
    by multiplying the gate's phase by a boolean condition polynomial built
    from the register bits.

    Limitations:

    * Only single-qubit Z and X rotations (ZPhase, Z, S, T, XPhase, NOT,
      and their subclasses) are supported as inner gates. Other gates,
      including HAD (which is single-qubit but not a Z/X rotation),
      CNOT, and CZ, raise ``NotImplementedError`` in ``to_graph()``.
      Conditional HAD is a known gap for QEC Pauli-frame-correction use
      cases and requires a decomposition into Z/X rotations or a
      dedicated graph representation.
    """
    name = 'ConditionalGate'

    def __init__(self, condition_register: str, condition_value: int,
                 inner_gate: 'Gate', register_size: int) -> None:
        if condition_value < 0 or condition_value >= (1 << register_size):
            raise ValueError(
                "Condition value {} is out of range for a {}-bit register "
                "(must be 0..{})".format(
                    condition_value, register_size, (1 << register_size) - 1))
        
        target = getattr(inner_gate, "target", None)
        if not isinstance(target, int):
            raise ValueError(
                f"Expected a single-qubit Z or X rotation, got {inner_gate}."
            )
        
        self.condition_register = condition_register
        self.condition_value = condition_value
        self.inner_gate = inner_gate
        self.register_size = register_size
        self.target = target

    def __str__(self) -> str:
        return "if({}=={}) {}".format(
            self.condition_register, self.condition_value, self.inner_gate)

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, ConditionalGate):
            return False
        return (self.condition_register == other.condition_register
                and self.condition_value == other.condition_value
                and self.inner_gate == other.inner_gate
                and self.register_size == other.register_size)

    def _max_target(self) -> int:
        return self.inner_gate._max_target()

    def copy(self) -> 'ConditionalGate':
        return ConditionalGate(
            self.condition_register, self.condition_value,
            self.inner_gate.copy(), self.register_size)

    def to_adjoint(self) -> 'ConditionalGate':
        g = self.copy()
        g.inner_gate = g.inner_gate.to_adjoint()
        return g

    def reposition(self, mask: list[int], bit_mask: list[int] | None = None) -> 'ConditionalGate':
        g = self.copy()
        g.inner_gate = g.inner_gate.reposition(mask, bit_mask)
        g.target = getattr(g.inner_gate, "target")
        return g

    def to_qasm(self) -> str:
        inner_qasm = self.inner_gate.to_qasm()
        return "if({}=={}) {}".format(
            self.condition_register, self.condition_value, inner_qasm)

    def _build_condition_poly(self, g: BaseGraph[VT, ET]) -> Poly:
        """Build a boolean polynomial representing the register condition.

        For ``if (reg == val)`` with an *n*-bit register, the condition is
        the product over all bits *i* of either ``bit_var_i`` (when bit *i*
        of *val* is 1) or ``(1 - bit_var_i)`` (when bit *i* is 0).
        """
        result: Poly = new_const(1)
        for i in range(self.register_size):
            bit_var = new_var(
                "{}[{}]".format(self.condition_register, i),
                is_bool=True, registry=g.var_registry)
            if (self.condition_value >> i) & 1:
                result = result * bit_var
            else:
                result = result * (new_const(1) - bit_var)
        return result

    def to_graph(self, g: BaseGraph[VT, ET], q_mapper: TargetMapper[VT],
                 c_mapper: TargetMapper[VT]) -> None:
        inner = self.inner_gate
        # Single-qubit Z or X rotations: multiply phase by condition polynomial.
        if isinstance(inner, ZPhase):
            cond = self._build_condition_poly(g)
            phase = cond * inner.phase
            self.graph_add_node(g, q_mapper, VertexType.Z, inner.target,
                                q_mapper.next_row(inner.target), phase)
            q_mapper.advance_next_row(inner.target)
        elif isinstance(inner, XPhase):
            cond = self._build_condition_poly(g)
            phase = cond * inner.phase
            self.graph_add_node(g, q_mapper, VertexType.X, inner.target,
                                q_mapper.next_row(inner.target), phase)
            q_mapper.advance_next_row(inner.target)
        else:
            raise NotImplementedError(
                "ConditionalGate.to_graph() is not supported for gate type "
                "'{}'. Only single-qubit Z and X rotations (ZPhase, Z, S, T, "
                "XPhase, NOT, and their subclasses) are currently "
                "supported.".format(type(inner).__name__))


class DiscardBit(Gate):
    name = 'DiscardBit'
    def __init__(self, target: int):
        self.target = target

    def reposition(self, mask: list[int], bit_mask: list[int] | None = None) -> 'DiscardBit':
        g = self.copy()
        g.target = bit_mask[g.target] if bit_mask else g.target
        return g

    def to_graph(self, g: BaseGraph[VT, ET], q_mapper: TargetMapper[VT], c_mapper: TargetMapper[VT]) -> None:
        r = c_mapper.next_row(self.target)
        self.graph_add_node(g,
            c_mapper,
            VertexType.Z,
            self.target,
            r,
            ground=True)
        u = g.add_vertex(VertexType.X, c_mapper.to_qubit(self.target), r+1)
        c_mapper.set_prev_vertex(self.target, u)
        c_mapper.set_next_row(self.target, r+2)

class Measurement(Gate):
    target: int
    result_bit: int | None

    name = 'Measurement'
    quipper_name = 'measure'
    # This gate has special syntax in qasm: https://openqasm.com/language/insts.html#measurement
    # PyZX supports the following subset of the syntax:
    # * (OpenQASM 2) measure q[0] -> c[0]
    # * (OpenQASM 3) c[0] = measure q[0]

    def __init__(
        self,
        target: int,
        result_bit: int | None = None,
        result_symbol: str | None = None
    ) -> None:
        self.target = target
        self.result_bit = result_bit
        self.result_symbol = result_symbol

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, Measurement): return False
        if self.target != other.target: return False
        if self.result_bit != other.result_bit: return False
        if self.result_symbol != other.result_symbol: return False
        return True

    def to_qasm(self) -> str:
        if self.result_symbol is not None:
            if '[' not in self.result_symbol:
                raise TypeError(
                    "Measurement result_symbol '{}' is not a valid QASM "
                    "classical bit reference (expected 'reg[index]')".format(
                        self.result_symbol))
            return "measure q[{:d}] -> {};".format(self.target, self.result_symbol)
        if self.result_bit is not None:
            return "measure q[{:d}] -> c[{:d}];".format(self.target, self.result_bit)
        raise TypeError("Measurement on qubit {} has no result destination".format(
            self.target))

    def reposition(self, mask: list[int], bit_mask: list[int] | None = None) -> 'Measurement':
        g = self.copy()
        g.target = mask[self.target]
        if self.result_bit is not None and bit_mask is not None:
            g.result_bit = bit_mask[self.result_bit]
        return g

    def to_graph_symbolic_boolean(self, g: BaseGraph[VT, ET], q_mapper: TargetMapper[VT]) -> None:
        """Represent the measurement as a Z spider with a symbolic-phase leaf.

        Places a Z(0) spider on the qubit wire and attaches the classical
        outcome as a degree-1 X leaf carrying the symbolic boolean phase,
        tagged with ``outcome_type='measurement'`` in vertex data. The
        leaf is off-wire, so the qubit wire continues through the Z(0)
        spider unaffected by the outcome.
        """
        r = q_mapper.next_row(self.target)
        if self.result_symbol is not None:
            symbol_name = self.result_symbol
        elif self.result_bit is not None:
            symbol_name = "c[{}]".format(self.result_bit)
        else:
            symbol_name = "m{}".format(self.target)
        phase = new_var(name=symbol_name, is_bool=True, registry=g.var_registry)
        # Z(0) on the qubit wire: the measurement itself.
        meas_v = self.graph_add_node(g,
            q_mapper,
            VertexType.Z,
            self.target,
            r)
        # X(phase) as a leaf: the classical outcome, branching off.
        outcome_v = g.add_vertex(VertexType.X,
            q_mapper.to_qubit(self.target), r + 0.5, phase)
        g.add_edge((meas_v, outcome_v), EdgeType.SIMPLE)
        g.set_vdata(outcome_v, 'outcome_type', 'measurement')
        # Store the classical destination explicitly so it survives
        # ``g.substitute_variables(...)`` unwrapping the Poly phase.
        g.set_vdata(outcome_v, 'result_symbol', symbol_name)
        q_mapper.set_next_row(self.target, r + 1)

    def to_graph(self, g: BaseGraph[VT, ET], q_mapper: TargetMapper[VT], c_mapper: TargetMapper[VT]) -> None:
        self.to_graph_symbolic_boolean(g, q_mapper)

gate_types: dict[str, type[Gate]] = {
    "XPhase": XPhase,
    "NOT": NOT,
    "SX": SX,
    "CSX": CSX,
    "YPhase": YPhase,
    "Y": Y,
    "CY": CY,
    "ZPhase": ZPhase,
    "CPhase": CPhase,
    "CP": CPhase,
    "Z": Z,
    "S": S,
    "T": T,
    "CNOT": CNOT,
    "CZ": CZ,
    "ParityPhase": ParityPhase,
    "PhaseGadget": PhaseGadget,
    "PauliExponential": PauliExponential,
    "XCX": XCX,
    "CX": CNOT,
    "SWAP": SWAP,
    "CSWAP": CSWAP,
    "CRZ": CRZ,
    "HAD": HAD,
    "H": HAD,
    "CHAD": CHAD,
    "TOF": Tofolli,
    "CCZ": CCZ,
    "U2": U2,
    "U3": U3,
    "U": U3,
    "CU3": CU3,
    "CU": CU,
    "CRX": CRX,
    "CRY": CRY,
    "RZZ": RZZ,
    "RXX": RXX,
    "FSim": FSim,
    "InitAncilla": InitAncilla,
    "Reset": Reset,
    "PostSelect": PostSelect,
    "DiscardBit": DiscardBit,
    "Measurement": Measurement,
    "ConditionalGate": ConditionalGate,
}

qasm_gate_table: dict[str, type[Gate]] = {
    "x": NOT,
    "y": Y,
    "z": Z,
    "s": S,
    "t": T,
    "sdg": S,
    "tdg": T,
    "sx": SX,
    "sxdg": SX,
    "csx": CSX,
    "csxdg": CSX,
    "h": HAD,
    "rx": XPhase,
    "ry": YPhase,
    "rz": ZPhase,
    "cp": CPhase,
    "cphase": CPhase,
    "cu1": CPhase,
    "p": ZPhase,
    "u1": ZPhase,
    "u2": U2,
    "u3": U3,
    "u": U3,
    "U": U3,  # needed for OpenQASM 3 in Qiskit 1.0 and up
    "cu3": CU3,
    "cu": CU,
    "cx": CNOT,
    "CX": CNOT,  # needed for backwards compatibility with older versions of qiskit
    "cy": CY,
    "cz": CZ,
    "ch": CHAD,
    "crx": CRX,
    "cry": CRY,
    "crz": CRZ,
    "rxx": RXX,
    "rzz": RZZ,
    "ccx": Tofolli,
    "ccz": CCZ,
    "swap": SWAP,
    "cswap": CSWAP,
    "measure": Measurement,
}
