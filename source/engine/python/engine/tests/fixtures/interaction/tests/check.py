#!/usr/bin/env python3
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPO = next(parent for parent in Path(__file__).resolve().parents if (parent / "source/engine").is_dir())

REQUIRED_FOUNDATION = {"color", "spacing", "size", "radius", "typography", "border", "shadow", "motion", "opacity", "zIndex", "iconSize", "breakpoint"}
REQUIRED_ROLES = {"content.primary", "surface.background", "surface.elevated", "action.primary", "action.danger", "border.default", "focus.indicator"}
REQUIRED_MODES = {"light", "dark", "highContrast"}
REQUIRED_STATES = {"loading", "empty", "ready", "validation", "operation", "success"}
TARGETS = {
    "next": ROOT / "targets/next/app/page.tsx",
    "flutter": ROOT / "targets/flutter/lib/main.dart",
    "swiftui": ROOT / "targets/swiftui/DryvProofApp.swift",
}


def fail(message: str) -> None:
    print(message)
    raise SystemExit(1)


def token_leaves(value: object, path: tuple[str, ...] = ()) -> list[tuple[tuple[str, ...], dict[str, object]]]:
    if not isinstance(value, dict):
        return []
    if "$value" in value:
        return [(path, value)]
    leaves: list[tuple[tuple[str, ...], dict[str, object]]] = []
    for key, child in value.items():
        if not key.startswith("$"):
            leaves.extend(token_leaves(child, (*path, key)))
    return leaves


tokens = json.loads((ROOT / "theme.tokens.json").read_text(encoding="utf-8"))
missing_foundation = REQUIRED_FOUNDATION - set(tokens.get("foundation", {}))
if missing_foundation:
    fail(f"missing foundation categories: {sorted(missing_foundation)}")
if REQUIRED_ROLES - set(tokens.get("roles", {})):
    fail("semantic role set is incomplete")
if REQUIRED_MODES - set(tokens.get("modes", {})):
    fail("theme mode set is incomplete")
if {"comfortable", "compact"} - set(tokens.get("density", {})):
    fail("density modes are incomplete")
for path, token in token_leaves(tokens):
    if "$type" not in token:
        fail(f"token {'.'.join(path)} has no $type")

canonical = (REPO / "source/engine/python/engine/tests/fixtures/ir/flagship.ir.yaml").read_text(encoding="utf-8")
for marker in ("views:", "UsersView:", "kind: present", "kind: collect", "surfaces:", "applications:"):
    if marker not in canonical:
        fail(f"canonical fixture lacks {marker}")

intent = (ROOT / "semantic-intent.yaml").read_text(encoding="utf-8")
for marker in ("users-list", "create-user", "loading", "empty", "operation-error", "compact", "wide"):
    if marker not in intent:
        fail(f"research intent lacks {marker}")

for target, path in TARGETS.items():
    source = path.read_text(encoding="utf-8")
    normalized = re.sub(r"[^a-z]", "", source.lower())
    for role in REQUIRED_ROLES:
        role_marker = re.sub(r"[^a-z]", "", role.lower())
        if role_marker not in normalized:
            fail(f"{target} does not map {role}")
    for state in REQUIRED_STATES:
        if state not in source.lower():
            fail(f"{target} does not exercise {state} state")
    for interaction in ("users", "create", "navigation"):
        if interaction not in source.lower():
            fail(f"{target} does not exercise {interaction}")

print(f"checked {len(token_leaves(tokens))} tokens and {len(TARGETS)} target probes")
