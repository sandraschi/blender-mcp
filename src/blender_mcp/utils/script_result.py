"""Read the result a handler's Blender script printed, instead of assuming success.

Handler scripts catch their own errors and print ``str(result)`` (or JSON) with a
``status`` key. Returning ``{"status": "SUCCESS", "output": raw}`` regardless hid
every such caught error (BUG-103 pattern: importing a missing file said SUCCESS).
"""

from __future__ import annotations

import ast
import json
from typing import Any


def _parse_dict(line: str) -> dict[str, Any] | None:
    for parse in (ast.literal_eval, json.loads):
        try:
            value = parse(line)
        except (ValueError, SyntaxError, TypeError):
            continue
        if isinstance(value, dict):
            return value
    return None


def script_result(output: str) -> dict[str, Any]:
    """Return the last status dict the script printed, else SUCCESS with the raw output.

    A script that printed no status dict but did not raise (the executor raises on
    uncaught errors) did run; that stays SUCCESS, with its output attached.
    """
    for line in reversed((output or "").splitlines()):
        line = line.strip()
        if not (line.startswith("{") and "status" in line):
            continue
        parsed = _parse_dict(line)
        if parsed is not None and "status" in parsed:
            status = str(parsed["status"]).upper()
            parsed["status"] = "SUCCESS" if status in ("SUCCESS", "OK") else status
            return parsed
    return {"status": "SUCCESS", "output": output}
