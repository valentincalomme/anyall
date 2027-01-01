"""Turning results into plain data, for analysis and for other systems."""

from __future__ import annotations

import json
import math
from abc import ABC, abstractmethod
from collections.abc import Mapping
from numbers import Integral, Real
from typing import Any, ClassVar, Literal

Plain = dict[str, Any]
"""Strings, numbers, booleans, None, lists and dicts, ready for JSON."""

Status = Literal["passed", "failed", "error", "skipped"]
"""What became of a check on one input."""


class Data(ABC):
    """A result that can be passed on as a dict or as JSON.

    It holds strings, numbers, booleans, None, lists and dicts, and never an input.
    Printing the result gives a version for people.
    """

    kind: ClassVar[str]
    """Tells the results apart in stored data."""

    @abstractmethod
    def _content(self) -> Plain: ...

    def dict(self) -> Plain:
        """All of it as plain data that `json.dumps` accepts."""
        return {"kind": self.kind, **self._content()}

    def json(self, *, indent: int | None = None) -> str:
        """All of it as JSON.

        Args:
            indent: Spaces for each level. By default, everything is on one line.
        """
        return as_json(self.dict(), indent=indent)


def as_json(content: Mapping[str, Any], *, indent: int | None) -> str:
    # NaN and infinity are not JSON, and many other systems refuse them.
    return json.dumps(content, indent=indent, ensure_ascii=False, allow_nan=False)


def plain(value: Any) -> Any:
    """A value of a property as JSON has it, or else as text."""
    if value is None or type(value) in {bool, str}:
        return value
    if isinstance(value, Integral):  # also the integers of NumPy
        return int(value)
    if isinstance(value, Real) and math.isfinite(value):
        return float(value)
    return repr(value)
