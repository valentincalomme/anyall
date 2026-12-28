"""Guessing from source code whether a check is slow. Nothing is imported or run."""

from __future__ import annotations

import ast
import warnings
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field
from enum import IntEnum
from pathlib import Path

Function = ast.FunctionDef | ast.AsyncFunctionDef


class Speed(IntEnum):
    CHEAP = 0
    UNCLEAR = 1
    SLOW = 2


@dataclass(frozen=True)
class Guess:
    speed: Speed
    reason: str = ""
    unseen: str = ""
    """The call that could not be judged, if that is why the speed is unclear."""

    def __str__(self) -> str:
        return self.speed.name.lower() + (f": {self.reason}" if self.reason else "")


CHEAP = Guess(Speed.CHEAP)

SLOW_MODULES = {
    "network": (
        "aiohttp boto3 botocore ftplib grpc httpx paramiko requests smtplib socket "
        "urllib.request.urlopen urllib3"
    ),
    "database": "MySQLdb asyncpg psycopg psycopg2 pymongo pymysql redis sqlite3",
    "language model": (
        "anthropic cohere google.genai google.generativeai litellm mistralai ollama openai"
    ),
    "other program": "subprocess os.popen os.system",
    "wait": "asyncio.sleep time.sleep",
}
KIND_OF_MODULE = {name: kind for kind, names in SLOW_MODULES.items() for name in names.split()}

SLOW_METHODS = dict.fromkeys(("execute", "executemany", "fetchall", "fetchone"), "database")
FILE_METHODS = {"exists", "is_dir", "is_file", "read_bytes", "read_text", "stat"}
SLOW_RECEIVERS = {
    **dict.fromkeys(("connection", "conn", "cursor", "database", "db", "redis"), "database"),
    "client": "network or database",
    "llm": "language model",
}
# `checkout_session` is probably not a database session, but `db_session` is.
SESSIONS = {"async_session", "db_session", "http_session", "session"}
STATE_METHODS = {"close", "closed", "in_transaction", "is_active", "is_closed", "is_connected"}


def _words(text: str) -> frozenset[str]:
    return frozenset(text.split())


CHEAP_BUILTINS = _words(
    """
    abs all any bool callable dict enumerate float frozenset getattr hasattr id int
    isinstance issubclass len list max min range repr reversed round set sorted str sum
    tuple type zip
    """
)
CHEAP_METHODS = _words(
    """
    count endswith get isalnum isalpha isdigit isidentifier islower isnumeric isspace
    isupper items join keys lower lstrip replace rsplit rstrip split startswith strip
    upper values
    """
)
CHEAP_CALLS = _words(
    """
    datetime hmac.compare_digest math operator os.environ os.getenv os.path.basename
    os.path.dirname os.path.join time.monotonic time.perf_counter time.time urllib.parse
    """
)


@dataclass
class Module:
    path: Path
    name: str
    tree: ast.Module
    imports: dict[str, str] = field(default_factory=dict)
    """What a name in this file stands for, such as `get` for `httpx.get`."""
    functions: dict[str, Function] = field(default_factory=dict)
    """Functions by name, and methods as `Class.method`."""
    lists: dict[str, list[ast.expr]] = field(default_factory=dict)
    names: set[str] = field(default_factory=set)
    """Everything defined at the top of the file."""


def read_module(path: Path) -> Module:
    """Parse one file. Raises SyntaxError, ValueError or OSError if that fails."""
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")  # such as an invalid escape in someone else's code
        tree = ast.parse(path.read_bytes(), filename=str(path))
    module = Module(path, _module_name(path), tree)
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                target = alias.name if alias.asname else alias.name.split(".")[0]
                module.imports[alias.asname or target] = target
        elif isinstance(node, ast.ImportFrom):
            source = _import_source(module, node)
            for alias in node.names:
                module.imports[alias.asname or alias.name] = f"{source}.{alias.name}"
        elif isinstance(node, ast.ClassDef):
            for item in node.body:
                if isinstance(item, Function):
                    module.functions[f"{node.name}.{item.name}"] = item
    methods = set(module.functions.values())
    for node in ast.walk(tree):  # goes level by level, so the outermost function wins
        if isinstance(node, Function) and node not in methods:
            module.functions.setdefault(node.name, node)
    for statement in tree.body:
        if isinstance(statement, Function | ast.ClassDef):
            module.names.add(statement.name)
        elif isinstance(statement, ast.Assign | ast.AnnAssign):
            targets = statement.targets if isinstance(statement, ast.Assign) else [statement.target]
            for assigned in targets:
                if isinstance(assigned, ast.Name):
                    module.names.add(assigned.id)
                    if isinstance(statement.value, ast.List | ast.Tuple):
                        module.lists[assigned.id] = statement.value.elts
    return module


def _module_name(path: Path) -> str:
    parts = [] if path.stem == "__init__" else [path.stem]
    folder = path.resolve().parent
    while (folder / "__init__.py").is_file():
        parts.insert(0, folder.name)
        folder = folder.parent
    return ".".join(parts)


def _import_source(module: Module, node: ast.ImportFrom) -> str:
    if not node.level:
        return node.module or ""
    package = module.name.split(".")
    drop = node.level - (module.path.stem == "__init__")
    package = package[: len(package) - drop]
    return ".".join([*package, *([node.module] if node.module else [])])


def dotted(node: ast.expr) -> str | None:
    """`a.b.c` as text, or None if it is anything more than names and dots."""
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute) and (base := dotted(node.value)):
        return f"{base}.{node.attr}"
    return None


def walk_here(node: ast.AST) -> Iterator[ast.AST]:
    """Like ast.walk, without the bodies of functions that are only defined here."""
    yield node
    for child in ast.iter_child_nodes(node):
        if not isinstance(child, Function | ast.Lambda | ast.ClassDef):
            yield from walk_here(child)


class Index:
    """All files that were read, to look inside the functions that a check calls."""

    def __init__(self, modules: Iterable[Module], slow: Iterable[str] = ()):
        self.modules = {module.name: module for module in modules}
        self.slow = frozenset(slow)
        """Functions that the user knows to be slow."""
        self._known: dict[Function, Guess] = {}

    def guess(self, nodes: Iterable[ast.AST], module: Module, owner: str | None) -> Guess:
        """The slowest thing found in this code. `owner` is the class it is in, if any."""
        slowest = CHEAP
        for node in nodes:
            for part in walk_here(node):
                found = self._guess_one(part, module, owner)
                if found.speed > slowest.speed:
                    slowest = found
        return slowest

    def _guess_one(self, node: ast.AST, module: Module, owner: str | None) -> Guess:
        if isinstance(node, ast.Await):
            inner = self.guess([node.value], module, owner)
            if inner.speed is Speed.SLOW:
                return inner
            return Guess(Speed.SLOW, f"await {_short(node.value)}")
        if isinstance(node, ast.For | ast.While | ast.comprehension):
            return Guess(Speed.UNCLEAR, "loops over data")
        if isinstance(node, ast.Call):
            return self.guess_call(node.func, module, owner)
        return CHEAP

    def guess_call(self, func: ast.expr, module: Module, owner: str | None) -> Guess:
        """What to expect from calling this."""
        if self.slow & {getattr(func, "attr", None), dotted(func)}:
            return Guess(Speed.SLOW, f"{_short(func)}, as you said")
        name = dotted(func)
        if name is None:
            return self._guess_method(func, None, module)
        root, _, rest = name.partition(".")
        full = module.imports.get(root, root) + (f".{rest}" if rest else "")
        if found := self._find_function(name, full, module, owner):
            return self._guess_function(*found)
        last = full.rpartition(".")[2]
        if root in module.imports:
            for prefix, kind in KIND_OF_MODULE.items():
                # A capital means that an object is made, which sends nothing yet.
                if (full == prefix or full.startswith(f"{prefix}.")) and not last[:1].isupper():
                    return Guess(Speed.SLOW, f"{kind}, {full}")
            if any(full == cheap or full.startswith(f"{cheap}.") for cheap in CHEAP_CALLS):
                return CHEAP
        if not rest and root not in module.imports:
            if name == "open":
                return Guess(Speed.UNCLEAR, "uses files, open")
            if name in CHEAP_BUILTINS:
                return CHEAP
        return self._guess_method(func, full, module)

    def _guess_method(self, func: ast.expr, full: str | None, module: Module) -> Guess:
        unclear = Guess(Speed.UNCLEAR, f"can't see inside {_short(func)}", _short(func))
        if not isinstance(func, ast.Attribute):
            return unclear
        method = func.attr
        if method in SLOW_METHODS:
            return Guess(Speed.SLOW, f"{SLOW_METHODS[method]}, {_short(func)}")
        if method in FILE_METHODS and "objects" not in ast.unparse(func.value):
            # Usually well below a millisecond, but not on a network drive or for a large file.
            return Guess(Speed.UNCLEAR, f"uses files, {_short(func)}")
        attributes = {n.attr for n in ast.walk(func.value) if isinstance(n, ast.Attribute)}
        if "objects" in attributes:  # Django
            return Guess(Speed.SLOW, f"database, {_short(func)}")
        receiver = (dotted(func.value) or "").lower()
        last = receiver.rpartition(".")[2].strip("_")
        kind = SLOW_RECEIVERS.get(last.rpartition("_")[2])
        if last in SESSIONS:
            kind = "network or database"
        if last.endswith(("conn", "connection")) and method == "get":
            kind = None  # only a dictionary has this
        if kind and method not in STATE_METHODS:
            web_session = receiver.endswith("request.session") or (full or "").startswith("flask.")
            return CHEAP if web_session else Guess(Speed.SLOW, f"{kind}, {_short(func)}")
        if method in CHEAP_METHODS and "cache" not in receiver:
            return CHEAP
        return unclear

    def _find_function(
        self, name: str, full: str, module: Module, owner: str | None
    ) -> tuple[Function, Module, str | None] | None:
        root, _, rest = name.partition(".")
        if root in {"self", "cls"}:
            key = f"{owner}.{rest}"
            return (module.functions[key], module, owner) if key in module.functions else None
        if name in module.functions and root not in module.imports:
            return module.functions[name], module, name.rpartition(".")[0] or None
        parts = full.split(".")
        for cut in range(len(parts) - 1, 0, -1):
            other = self.modules.get(".".join(parts[:cut]))
            key = ".".join(parts[cut:])
            if root in module.imports and other and key in other.functions:
                return other.functions[key], other, key.rpartition(".")[0] or None
        return None

    def find_called(self, func: ast.expr, module: Module, owner: str | None) -> Function | None:
        """The function that this calls, if it is in one of the files."""
        if (name := dotted(func)) is None:
            return None
        root, _, rest = name.partition(".")
        full = module.imports.get(root, root) + (f".{rest}" if rest else "")
        found = self._find_function(name, full, module, owner)
        return found[0] if found else None

    def _guess_function(self, function: Function, module: Module, owner: str | None) -> Guess:
        if function not in self._known:
            self._known[function] = CHEAP  # in case it calls itself
            inside = self.guess(function.body, module, owner)
            if inside.speed is Speed.SLOW and any(
                "cache" in ast.unparse(decorator) for decorator in function.decorator_list
            ):
                inside = Guess(Speed.UNCLEAR, f"slow the first time, then cached: {inside.reason}")
            if inside.reason and ", in " not in inside.reason:
                where = f"{module.path.name}:{function.lineno}"
                reason = f"{inside.reason}, in {function.name} ({where})"
                inside = Guess(inside.speed, reason, inside.unseen)
            self._known[function] = inside
        return self._known[function]


def _short(node: ast.expr, length: int = 50) -> str:
    text = " ".join(ast.unparse(node).split())
    return text if len(text) <= length else text[: length - 3] + "..."
