"""Keeps what the other scripts measured in results.json, where the documentation reads it.

Each script saves one or more cases. Saving a case again replaces it, and leaves the others.
"""

import json
import os
import platform
from datetime import UTC, datetime
from pathlib import Path

RESULTS = Path(__file__).with_suffix(".json")


def save(script, case, **numbers):
    """Write what a script measured for one case, with the day and the computer."""
    results = json.loads(RESULTS.read_text(encoding="utf-8"))
    version = ".".join(platform.python_version_tuple()[:2])
    results.setdefault(script, {})[case] = {
        "measured": datetime.now(UTC).date().isoformat(),
        "environment": f"Python {version} on {platform.system()}, {os.cpu_count()} cores",
        **_rounded(numbers),
    }
    RESULTS.write_text(json.dumps(results, indent=1) + "\n", encoding="utf-8")


def _rounded(value):
    """More digits than these are noise, and hide what changed in a diff."""
    if isinstance(value, float):
        return float(f"{value:.5g}")
    if isinstance(value, dict):
        return {key: _rounded(each) for key, each in value.items()}
    if isinstance(value, list):
        return [_rounded(each) for each in value]
    return value
