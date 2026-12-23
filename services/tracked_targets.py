"""Persist instruments selected in the dashboard for the background collector."""

from __future__ import annotations

import json
from pathlib import Path


TARGETS_PATH = Path(__file__).resolve().parent.parent / "tracked_targets.json"


def _read(path: Path = TARGETS_PATH) -> dict[str, list[str]]:
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, OSError, json.JSONDecodeError):
        raw = {}
    return {
        "symbols": [str(item).strip().upper() for item in raw.get("symbols", []) if str(item).strip()],
        "indexes": [str(item).strip() for item in raw.get("indexes", []) if str(item).strip()],
    }


def load_tracked_targets(path: Path = TARGETS_PATH) -> tuple[list[str], list[str]]:
    """Return dashboard selections as (stock symbols, index display names)."""
    targets = _read(path)
    return targets["symbols"], targets["indexes"]


def add_tracked_target(kind: str, name: str, path: Path = TARGETS_PATH) -> None:
    """Atomically add one dashboard selection without discarding earlier selections."""
    key = "indexes" if kind == "index" else "symbols"
    value = name.strip() if key == "indexes" else name.strip().upper()
    if not value:
        raise ValueError("An instrument must be selected before it can be collected.")
    targets = _read(path)
    if value.casefold() not in {item.casefold() for item in targets[key]}:
        targets[key].append(value)
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(targets, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    temporary.replace(path)
