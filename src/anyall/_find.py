"""Finding checks in existing code, and judging whether their order may matter."""

from __future__ import annotations

import ast
import builtins
import os
import re
from collections import Counter
from collections.abc import Iterable, Iterator, Sequence
from collections.abc import Set as AbstractSet
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Any, ClassVar

from anyall._data import Data
from anyall._speed import Function, Guess, Index, Module, Speed, read_module, walk_here

BOOLEAN_NAME = re.compile(r"_*(is|has|have|can|should|must|allows?|matches|valid)(_|$)")
CHANGES_SOMETHING = re.compile(
    r"_*(add|append|charge|clear|delete|insert|pop|publish|remove|save|send|update|write)(_|$)"
)
EDITING_METHODS = {
    *("add", "append", "clear", "discard", "extend", "insert", "pop", "popitem"),
    *("remove", "reverse", "setdefault", "sort", "update"),
}
SKIPPED_FOLDERS = {"node_modules", "site-packages", "__pycache__"}
MIN_ASSERTS = 3


class Verdict(Enum):
    LOOK = "worth a look"
    UNCLEAR = "unclear"
    LEAVE = "to leave as they are"
    TEST = "tests with several asserts in a row"


@dataclass(frozen=True)
class Part:
    """One check, as it is written now."""

    nodes: tuple[ast.AST, ...]
    """The condition, and any assignment that prepares it."""
    guess: Guess
    edits: tuple[str, ...] = ()
    """The functions it calls that edit an argument."""

    @property
    def text(self) -> str:
        return " ".join(ast.unparse(self.nodes[-1]).split())


@dataclass(frozen=True)
class Note:
    """Something that needs care when the checks move."""

    kind: str
    text: str


@dataclass(frozen=True)
class Finding:
    path: Path
    line: int
    where: str
    """The function that the checks are in."""
    shape: str
    parts: tuple[Part, ...]
    verdict: Verdict
    reason: str
    notes: tuple[Note, ...] = ()

    def as_dict(self) -> dict[str, Any]:
        judged = self.verdict is not Verdict.TEST
        return {
            "path": str(self.path),
            "line": self.line,
            "where": self.where,
            "shape": self.shape.replace("`", "").replace(" ", "_"),
            "verdict": self.verdict.name.lower(),
            "reason": self.reason,
            "checks": [
                {
                    "code": part.text,
                    "speed": part.guess.speed.name.lower() if judged else None,
                    "reason": part.guess.reason or None,
                }
                for part in self.parts
            ],
            "notes": [{"kind": note.kind, "text": note.text} for note in self.notes],
        }


@dataclass(frozen=True)
class Findings(Data):
    """Everything that was found, and the files that could not be read."""

    kind: ClassVar[str] = "findings"

    items: tuple[Finding, ...]
    unread: dict[Path, str]

    def _content(self) -> dict[str, Any]:
        count = Counter(finding.verdict for finding in self.items)
        return {
            "counts": {verdict.name.lower(): count[verdict] for verdict in Verdict},
            "findings": [finding.as_dict() for finding in self.items],
            "unread": [{"path": str(path), "error": why} for path, why in self.unread.items()],
        }

    def __str__(self) -> str:
        return report(self)


def python_files(paths: Iterable[Path]) -> Iterator[Path]:
    """Every Python file in these paths, except in hidden folders and environments."""
    seen = set()
    for path in paths:
        if path.is_file():
            found = [path]
        else:
            found = []
            for folder, folders, files in os.walk(path):
                folders[:] = sorted(
                    name
                    for name in folders
                    if name not in SKIPPED_FOLDERS
                    and not name.startswith(".")
                    and not Path(folder, name, "pyvenv.cfg").exists()
                )
                found += [Path(folder, name) for name in sorted(files) if name.endswith(".py")]
        for file in found:
            if (key := file.resolve()) not in seen:
                seen.add(key)
                yield file


def find(paths: Iterable[Path], slow: Iterable[str] = ()) -> Findings:
    """The checks in these files and folders, and the files that could not be read.

    `slow` names functions that are known to be slow.
    """
    modules, unread = [], {}
    for path in python_files(paths):
        try:
            modules.append(read_module(path))
        except (SyntaxError, ValueError, OSError, RecursionError) as error:
            unread[path] = str(error)
    index = Index(modules, slow)
    findings = []
    for module in modules:
        finder = Finder(module, index)
        finder.visit_block(module.tree.body)
        findings += sorted(finder.findings, key=lambda finding: finding.line)
    return Findings(tuple(findings), unread)


class Finder:
    """Walks through one file and collects what looks like several checks at once."""

    def __init__(self, module: Module, index: Index) -> None:
        self.module = module
        self.index = index
        self.findings: list[Finding] = []
        self.owner: str | None = None
        self.functions: list[Function] = []

    # Statements

    def visit_block(self, statements: Sequence[ast.stmt]) -> None:
        in_test = bool(self.functions) and self.functions[-1].name.startswith("test")
        if in_test:
            self._find_asserts(statements)
        covered = self._find_guards(statements)
        for statement in statements:
            self.visit(statement, covered=covered)

    def visit(
        self, node: ast.AST, *, boolean: bool = False, covered: AbstractSet[ast.AST] = frozenset()
    ) -> None:
        """`boolean` says that only the truth of this value matters here."""
        if isinstance(node, ast.ClassDef):
            before, self.owner = self.owner, node.name
            self.visit_block(node.body)
            self.owner = before
            return
        if isinstance(node, Function):
            self.functions.append(node)
            self.visit_block(node.body)
            self.functions.pop()
            return
        if isinstance(node, ast.BoolOp):
            if node not in covered and (boolean or _is_boolean(node)):
                word = "and" if isinstance(node.op, ast.And) else "or"
                self._add(node, f"`{word}`", [[part] for part in _flatten(node, node.op)])
                boolean = False
                # What is nested belongs to this finding, unless it stands on its own.
                covered |= {n for n in ast.walk(node) if isinstance(n, ast.BoolOp)}
        elif isinstance(node, ast.Call):
            self._find_all_any(node)
        for name, value in ast.iter_fields(node):
            children = value if isinstance(value, list) else [value]
            if children and isinstance(children[0], ast.stmt):
                self.visit_block(children)
                continue
            for child in children:
                if isinstance(child, ast.AST):
                    truth = self._only_truth_matters(node, name) or (
                        boolean and isinstance(node, ast.UnaryOp)
                    )
                    self.visit(child, boolean=truth, covered=covered)

    def _only_truth_matters(self, node: ast.AST, name: str) -> bool:
        if isinstance(node, ast.If | ast.While | ast.Assert | ast.IfExp):
            return name == "test"
        if isinstance(node, ast.comprehension):
            return name == "ifs"
        if isinstance(node, ast.UnaryOp):
            return isinstance(node.op, ast.Not)
        if isinstance(node, ast.Call):
            return isinstance(node.func, ast.Name) and node.func.id == "bool"
        if isinstance(node, ast.Return) and self.functions:
            function = self.functions[-1]
            says_bool = isinstance(function.returns, ast.Name) and function.returns.id == "bool"
            return says_bool or bool(BOOLEAN_NAME.match(function.name))
        return False

    # What counts as several checks

    def _find_all_any(self, call: ast.Call) -> None:
        if not (
            isinstance(call.func, ast.Name)
            and call.func.id in {"all", "any"}
            and len(call.args) == 1
        ):
            return
        word, given = call.func.id, call.args[0]
        if isinstance(given, ast.List | ast.Tuple | ast.Set) and len(given.elts) > 1:
            self._add(call, f"`{word}` over a list", [[part] for part in given.elts], eager=True)
        elif isinstance(given, ast.GeneratorExp | ast.ListComp) and len(given.generators) == 1:
            # `all(check(item) for check in checks)`: the loop is over checks, not over items.
            loop, called = given.generators[0], given.elt
            if (
                isinstance(called, ast.Call)
                and isinstance(called.func, ast.Name)
                and isinstance(loop.target, ast.Name)
                and called.func.id == loop.target.id
            ):
                self._add_loop(call, word, loop.iter, called, isinstance(given, ast.ListComp))

    def _add_loop(
        self, call: ast.Call, word: str, source: ast.expr, called: ast.Call, eager: bool
    ) -> None:
        listed = source.elts if isinstance(source, ast.List | ast.Tuple) else None
        if isinstance(source, ast.Name):
            listed = self.module.lists.get(source.id)
        shape = f"`{word}` over a list of checks"
        if listed:
            calls = [ast.copy_location(ast.Call(f, called.args, []), f) for f in listed]
            self._add(call, shape, [[part] for part in calls], eager=eager)
        else:
            guess = Guess(Speed.UNCLEAR, f"the checks come from {ast.unparse(source)}")
            self._add_parts(call, shape, [Part((called,), guess)], eager=eager)

    def _find_guards(self, statements: Sequence[ast.stmt]) -> frozenset[ast.AST]:
        """Runs of `if ...: return` or similar. Returns the conditions they cover."""
        covered: set[ast.AST] = set()
        parts: list[list[ast.AST]] = []
        exits: list[ast.stmt] = []
        tests_seen: list[ast.expr] = []
        waiting: list[ast.stmt] = []

        def finish() -> None:
            nonlocal parts, exits, tests_seen
            if len(parts) > 1:
                same = len({ast.dump(node) for node in exits}) == 1
                kind = type(exits[0]).__name__.lower()
                text = "the exits differ, so the order decides which one is used"
                note = [] if same else [Note("exits_differ", text)]
                first = parts[0][-1]
                self._add(first, f"early `{kind}`", parts, notes=note)
                covered.update(n for part in parts for n in walk_here(part[-1]))
                covered.update(tests_seen)
            parts, exits, tests_seen = [], [], []

        for statement in statements:
            if isinstance(statement, ast.Assign | ast.AnnAssign) and statement.value:
                waiting.append(statement)
                continue
            if exit_ := _guard_exit(statement):
                assert isinstance(statement, ast.If)
                if exits and type(exits[0]) is not type(exit_):
                    finish()
                if not parts:  # only what this condition needs belongs to it
                    used = _names(statement.test)
                    waiting = [node for node in waiting if _targets(node) & used]
                tests = _flatten(statement.test, ast.Or())
                parts.append([*waiting, tests[0]])
                parts += [[test] for test in tests[1:]]
                exits.append(exit_)
                tests_seen.append(statement.test)
            else:
                if (
                    exits
                    and isinstance(statement, ast.Return)
                    and statement.value
                    and not isinstance(statement.value, ast.Constant)
                    and all(_returns_bool(node) for node in exits)
                ):
                    parts.append([*waiting, statement.value])
                finish()
            waiting = []
        finish()
        return frozenset(covered)

    def _find_asserts(self, statements: Sequence[ast.stmt]) -> None:
        """Runs of asserts. pytest already explains comparisons well, so those don't count."""
        run: list[ast.expr] = []
        for statement in [*statements, None]:
            if isinstance(statement, ast.Assert):
                if not isinstance(statement.test, ast.Compare):
                    run.append(statement.test)
                continue
            if len(run) >= MIN_ASSERTS:
                parts = tuple(Part((test,), Guess(Speed.UNCLEAR)) for test in run)
                self.findings.append(
                    Finding(
                        self.module.path,
                        run[0].lineno,
                        self._where(),
                        "asserts in a row",
                        parts,
                        Verdict.TEST,
                        "the first failure hides the others",
                    )
                )
            run = []

    # Judging

    def _add(
        self,
        node: ast.AST,
        shape: str,
        parts: Sequence[Sequence[ast.AST]],
        *,
        eager: bool = False,
        notes: Sequence[Note] = (),
    ) -> None:
        if not any(isinstance(n, ast.Call) for part in parts for p in part for n in walk_here(p)):
            return  # only comparisons, so never worth it
        guessed = [
            Part(
                tuple(part),
                self.index.guess(part, self.module, self.owner),
                self._editing_functions(part),
            )
            for part in parts
        ]
        self._add_parts(node, shape, guessed, eager=eager, notes=notes)

    def _add_parts(
        self,
        node: ast.AST,
        shape: str,
        parts: Sequence[Part],
        *,
        eager: bool = False,
        notes: Sequence[Note] = (),
    ) -> None:
        speeds = [part.guess.speed for part in parts]
        verdict, reason = judge(speeds, _needs(parts), eager=eager)
        self.findings.append(
            Finding(
                self.module.path,
                getattr(node, "lineno", 0),
                self._where(),
                shape,
                tuple(parts),
                verdict,
                reason,
                (*notes, *self._notes(parts)),
            )
        )

    def _editing_functions(self, nodes: Sequence[ast.AST]) -> tuple[str, ...]:
        calls = [n for node in nodes for n in walk_here(node) if isinstance(n, ast.Call)]
        functions = [self.index.find_called(n.func, self.module, self.owner) for n in calls]
        return tuple(dict.fromkeys(f.name for f in functions if f and _edits_argument(f)))

    def _notes(self, parts: Sequence[Part]) -> Iterator[Note]:
        for j, part in enumerate(parts):
            if any(_relies_on(part, earlier) for earlier in parts[:j]):
                yield Note(
                    "may_rely_on_earlier", f"`{_cut(part.text)}` may rely on a check before it"
                )
        everything = [n for part in parts for node in part.nodes for n in walk_here(node)]
        changes = {name for part in parts for name in _changes(part)}
        if changes:
            yield Note(
                "may_change_something", f"may change something: {', '.join(sorted(changes))}"
            )
        if edits := dict.fromkeys(name for part in parts for name in part.edits):
            yield Note("edits_input", f"edits its input: {', '.join(edits)}")
        if any(isinstance(n, ast.Await) for n in everything):
            yield Note("await", "uses await, so it needs `aio.checks`")
        called = {
            n.func.id
            for n in everything
            if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)
        }
        known = {
            *called,
            *self.module.imports,
            *self.module.functions,
            *self.module.names,
            *dir(builtins),
        }
        made = set().union(*(_targets(node) for part in parts for node in part.nodes))
        inputs = sorted(set().union(*(_names(n) for p in parts for n in p.nodes)) - known - made)
        if len(inputs) > 1:
            yield Note(
                "several_inputs", f"has {len(inputs)} inputs to combine: {', '.join(inputs)}"
            )

    def _where(self) -> str:
        names = [function.name for function in self.functions]
        return ".".join([*([self.owner] if self.owner else []), *names]) or "top of the file"


def judge(
    speeds: Sequence[Speed], needs: Sequence[AbstractSet[int]], *, eager: bool = False
) -> tuple[Verdict, str]:
    """Whether another order, or stopping earlier, could save a noticeable amount.

    `needs` holds the positions of the earlier checks that each check relies on.
    """
    slowest = max(speeds)
    if slowest is Speed.CHEAP:
        return Verdict.LEAVE, "every check is cheap"
    if eager:
        verdict = Verdict.LOOK if slowest is Speed.SLOW else Verdict.UNCLEAR
        return verdict, "the list is built first, so every check always runs"
    if len(speeds) == 1:
        return Verdict.UNCLEAR, "depends on the checks in the list"
    # A later check that does not rely on this one could run before it.
    movable = {
        speeds[i]
        for i in range(len(speeds))
        if any(i not in needs[j] for j in range(i + 1, len(speeds)))
    }
    if Speed.SLOW in movable:
        return Verdict.LOOK, "a slow check runs before one that could go first"
    if Speed.UNCLEAR in movable:
        return Verdict.UNCLEAR, "worth it only if one of these takes a millisecond or more"
    if speeds.index(slowest) == len(speeds) - 1:
        return Verdict.LEAVE, "the slowest check already runs last"
    return Verdict.LEAVE, "the checks after the slowest one rely on it"


def _needs(parts: Sequence[Part]) -> list[set[int]]:
    needs: list[set[int]] = []
    for j, part in enumerate(parts):
        # Something that changes data has to stay where it is.
        direct = {
            i
            for i in range(j)
            if _relies_on(part, parts[i]) or any(_changes(p) or p.edits for p in (part, parts[i]))
        }
        needs.append(direct.union(*(needs[i] for i in direct)))
    return needs


def _edits_argument(function: Function) -> bool:
    """Whether this function changes an object that it was given, as far as it shows."""
    given = function.args
    names = {a.arg for a in (*given.posonlyargs, *given.args, *given.kwonlyargs)}
    names -= {"self", "cls"}
    nodes = [node for statement in function.body for node in walk_here(statement)]
    # After `page = dict(page)` the name stands for a copy.
    names -= {n.id for n in nodes if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store)}
    for node in nodes:
        edited: ast.expr | None = None
        if isinstance(node, ast.Attribute | ast.Subscript) and not isinstance(node.ctx, ast.Load):
            edited = node.value
        elif isinstance(node, ast.Call) and _called_name(node) in EDITING_METHODS:
            edited = node.func.value if isinstance(node.func, ast.Attribute) else None
        while isinstance(edited, ast.Attribute | ast.Subscript):
            edited = edited.value
        if isinstance(edited, ast.Name) and edited.id in names:
            return True
    return False


def _changes(part: Part) -> set[str]:
    """Calls that sound as if they change something."""
    return {
        ast.unparse(node.func)
        for root in part.nodes
        for node in walk_here(root)
        if isinstance(node, ast.Call) and CHANGES_SOMETHING.match(_called_name(node))
    }


def _flatten(node: ast.expr, op: ast.boolop) -> list[ast.expr]:
    if isinstance(node, ast.BoolOp) and type(node.op) is type(op):
        return [part for value in node.values for part in _flatten(value, op)]
    return [node]


def _is_boolean(node: ast.expr) -> bool:
    """Whether this can only be True or False, as far as the code shows."""
    if isinstance(node, ast.BoolOp):
        return all(_is_boolean(value) for value in node.values)
    if isinstance(node, ast.UnaryOp):
        return isinstance(node.op, ast.Not)
    if isinstance(node, ast.Call):
        name = _called_name(node)
        return name in {"all", "any", "bool", "callable", "hasattr", "isinstance"} or bool(
            BOOLEAN_NAME.match(name)
        )
    return isinstance(node, ast.Compare) or (
        isinstance(node, ast.Constant) and isinstance(node.value, bool)
    )


def _called_name(call: ast.Call) -> str:
    func = call.func
    return func.id if isinstance(func, ast.Name) else getattr(func, "attr", "")


def _guard_exit(statement: ast.stmt) -> ast.stmt | None:
    """The `return`, `raise` or `continue`, if that is all this `if` does."""
    if isinstance(statement, ast.If) and not statement.orelse and len(statement.body) == 1:
        only = statement.body[0]
        if isinstance(only, ast.Raise | ast.Continue):
            return only
        if isinstance(only, ast.Return) and (
            only.value is None or isinstance(only.value, ast.Constant)
        ):
            return only
    return None


def _returns_bool(node: ast.stmt) -> bool:
    return (
        isinstance(node, ast.Return)
        and isinstance(node.value, ast.Constant)
        and isinstance(node.value.value, bool)
    )


def _names(node: ast.AST) -> set[str]:
    """The variables read here, without those that a comprehension makes for itself."""
    names = [n for n in walk_here(node) if isinstance(n, ast.Name)]
    made = {n.id for n in names if isinstance(n.ctx, ast.Store)}
    return {n.id for n in names if isinstance(n.ctx, ast.Load)} - made


def _targets(node: ast.AST) -> set[str]:
    found = (n for n in walk_here(node) if isinstance(n, ast.Name))
    return {n.id for n in found if isinstance(n.ctx, ast.Store)}


def _relies_on(part: Part, earlier: Part) -> bool:
    """Whether `earlier` sets a variable, or rules out a value, that this check needs."""
    if any(_targets(e) & _names(node) for e in earlier.nodes for node in part.nodes):
        return True
    guarded = _guarded(earlier.nodes[-1])
    if guarded is None or isinstance(guarded, ast.Constant):
        return False
    wanted = ast.dump(guarded)
    for node in part.nodes:
        for inner in walk_here(node):
            uses: list[ast.expr] = []
            if isinstance(inner, ast.Attribute | ast.Subscript):
                uses = [inner.value]
            elif isinstance(inner, ast.Call):
                uses = inner.args
            if any(ast.dump(use) == wanted for use in uses):
                return True
    return False


def _guarded(node: ast.AST) -> ast.expr | None:
    """The value that a check such as `x is not None` or `isinstance(x, int)` is about."""
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not):
        return _guarded(node.operand)
    if isinstance(node, ast.Compare) and len(node.ops) == 1:
        if isinstance(node.ops[0], ast.In | ast.NotIn):
            return node.comparators[0]
        if isinstance(node.ops[0], ast.Is | ast.IsNot):
            return node.left
        return _guarded(node.left) if isinstance(node.left, ast.Call) else None
    if isinstance(node, ast.Call) and node.args:
        return node.args[0] if _called_name(node) in {"hasattr", "isinstance", "len"} else None
    return node if isinstance(node, ast.Name | ast.Attribute | ast.Subscript) else None


def _cut(text: str, length: int = 40) -> str:
    return text if len(text) <= length else text[: length - 3] + "..."


HIDDEN = {
    Verdict.UNCLEAR: "--unclear",
    Verdict.LEAVE: "--leave",
    Verdict.TEST: "--tests",
}
"""What the report only counts, and the option that shows it."""


def report(found: Findings, show: Iterable[Verdict] = ()) -> str:
    """What was found: always the checks worth a look, and what `show` adds."""
    findings, unread = found.items, found.unread
    shown = {Verdict.LOOK, *show}
    lines = []
    for verdict in Verdict:
        chosen = [finding for finding in findings if finding.verdict is verdict]
        if verdict in shown and chosen:
            lines += [verdict.value.upper(), ""]
            for finding in chosen:
                lines += [*_describe(finding), ""]
    count = Counter(finding.verdict for finding in findings)
    for verdict in Verdict:
        option = "" if verdict in shown else f"  (show with {HIDDEN[verdict]})"
        lines.append(f"{count[verdict]:>4} {verdict.value}{option}")
    if count[Verdict.LOOK]:
        lines += ["", "Often it is enough to put the faster check first by hand."]
    unseen = Counter(
        name
        for finding in findings
        if finding.verdict is Verdict.UNCLEAR
        for name in dict.fromkeys(part.guess.unseen for part in finding.parts)
        if name
    )
    if unseen:
        common = ", ".join(name for name, _ in unseen.most_common(5))
        lines += ["", f"Is one of these slow? Name it with --slow: {common}"]
    if unread:
        lines += ["", f"could not read {len(unread)} files:"]
        lines += [f"  {path}: {error}" for path, error in unread.items()]
    return "\n".join(lines)


def _describe(finding: Finding) -> Iterator[str]:
    yield f"{finding.path}:{finding.line}  {finding.where}, {finding.shape}"
    yield f"  {finding.reason}"
    texts = [_cut(part.text) for part in finding.parts]
    width = max(map(len, texts))
    for text, part in zip(texts, finding.parts, strict=True):
        speed = "" if finding.verdict is Verdict.TEST else str(part.guess)
        yield f"    {text:<{width}}  {speed}".rstrip()
    for note in finding.notes:
        yield f"  note: {note.text}"
