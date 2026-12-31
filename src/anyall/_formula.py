"""Groups of checks, flattened so that single checks can run in any sequence."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from anyall._checks import Group, Predicate, dependencies_of, name_of

Known = Sequence[bool | None]
"""The result of each check so far, or None if it has not run."""


@dataclass(frozen=True)
class Node:
    """A check (with its position) or a group (with its parts)."""

    predicate: Predicate
    position: int = -1
    decisive: bool = False
    parts: tuple[Node, ...] = ()

    def value(self, known: Known) -> bool | None:
        """The result, or None if the checks that ran do not settle it."""
        if self.position >= 0:
            return known[self.position]
        values = [part.value(known) for part in self.parts]
        if self.decisive in values:
            return self.decisive
        return None if None in values else not self.decisive

    @property
    def checks(self) -> list[int]:
        """Every single check in it, in written order."""
        if self.position >= 0:
            return [self.position]
        return [i for part in self.parts for i in part.checks]

    def open_checks(self, known: Known) -> list[int]:
        """Checks that can still change the result, in written order."""
        if self.value(known) is not None:
            return []
        if self.position >= 0:
            return [self.position]
        return [i for part in self.parts for i in part.open_checks(known)]


class Formula:
    """Every single check inside a group, and what each one needs first."""

    def __init__(self, group: Group) -> None:
        self.checks: list[Predicate] = []
        self.needs: list[list[Node]] = []
        self._paths: list[list[Node]] = []
        self.root = self._build(group)
        self._parents: dict[Predicate, Node] = {}
        self._nodes: dict[Predicate, Node] = {}
        self._index(self.root, [])
        if len(self._nodes) != self._count(self.root):
            msg = "the same check appears twice"
            raise ValueError(msg)
        self.needs = [self._needs_of(path) for path in self._paths]
        self.nothing_known: Known = (None,) * len(self.checks)
        self.top_part = [part for part in self.root.parts for _ in part.checks]
        """For each check, the part directly below the root that it belongs to."""

    def _build(self, predicate: Predicate) -> Node:
        if isinstance(predicate, Group):
            parts = tuple(self._build(part) for part in predicate.checks)
            return Node(predicate, decisive=predicate.decisive, parts=parts)
        self.checks.append(predicate)
        return Node(predicate, position=len(self.checks) - 1)

    def _count(self, node: Node) -> int:
        return 1 + sum(self._count(part) for part in node.parts)

    def _index(self, node: Node, above: Sequence[Node]) -> None:
        self._nodes[node.predicate] = node
        if above:
            self._parents[node.predicate] = above[-1]
        if node.position >= 0:
            self._paths.append([*above, node])
        for part in node.parts:
            self._index(part, [*above, node])

    def _needs_of(self, path: Sequence[Node]) -> list[Node]:
        needs = {}
        for node in path:
            for other in dependencies_of(node.predicate):
                if other not in self._nodes or self._nodes[other] in path:
                    continue
                if self._parents[other] not in path:
                    msg = (
                        f"{name_of(path[-1].predicate)} relies on {name_of(other)}, "
                        f"which is inside another group"
                    )
                    raise ValueError(msg)
                needs[other] = self._nodes[other]
        return list(needs.values())

    def is_ready(self, i: int, known: Known) -> bool:
        """Whether everything check i relies on has passed."""
        return all(node.value(known) for node in self.needs[i])


def learn(known: Known, i: int, result: bool) -> Known:
    return (*known[:i], result, *known[i + 1 :])


def names(formula: Formula) -> Sequence[str]:
    return [name_of(predicate) for predicate in formula.checks]
