"""m365_core_output.py — Small shared helpers for consistent CLI output.

Machine-readable JSON goes to stdout (so the agent can parse it); human-facing
status/progress goes to stderr. Keeping the two streams separate lets the same
command serve both an LLM and a person.
"""

from __future__ import annotations

import json
import sys
from typing import Any


def emit_json(obj: Any) -> None:
    """Print a JSON document to stdout (the primary machine-readable channel)."""
    sys.stdout.write(json.dumps(obj, indent=2, ensure_ascii=False) + "\n")


def info(msg: str) -> None:
    """Print a human-facing status line to stderr."""
    sys.stderr.write(f"[buddy-365] {msg}\n")
