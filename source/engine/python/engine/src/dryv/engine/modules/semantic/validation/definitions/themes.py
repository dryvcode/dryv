from __future__ import annotations

from dryv.engine.contracts.semantic import DryvIR
from dryv.engine.contracts.semantic.composition.theme import Theme, ThemeRoleRef, ThemeTokenAlias
from dryv.engine.modules.semantic.validation.common import _child, _error, _validate_group_reference
from dryv.engine.modules.semantic.validation.runtime import RuntimeIRDiagnostic


def _resolve_token_kind(
    theme: Theme,
    name: str,
    *,
    active: tuple[str, ...] = (),
) -> tuple[str | None, str | None]:
    token = theme.tokens.get(name)
    if token is None:
        return None, f"theme token {name!r} does not exist"
    if name in active:
        return None, f"theme token alias cycle: {' -> '.join((*active, name))}"
    value = token.value
    if not isinstance(value, ThemeTokenAlias):
        return token.kind, None
    target_kind, error = _resolve_token_kind(theme, value.token, active=(*active, name))
    if error is not None:
        return None, error
    if target_kind != token.kind:
        return None, (
            f"theme token {name!r} has kind {token.kind!r} but aliases "
            f"{value.token!r} with kind {target_kind!r}"
        )
    return token.kind, None


def _validate_role(
    theme: Theme,
    role: str,
    reference: ThemeRoleRef,
    path: str,
) -> list[RuntimeIRDiagnostic]:
    kind, error = _resolve_token_kind(theme, reference.token)
    if error is not None:
        return [_error("ir.theme.token_invalid", error, path)]
    if kind != "color":
        return [
            _error(
                "ir.theme.role_type_invalid",
                f"theme role {role!r} requires a color token, got {kind!r}",
                path,
            )
        ]
    return []


def _validate_themes(ir: DryvIR) -> list[RuntimeIRDiagnostic]:
    diagnostics: list[RuntimeIRDiagnostic] = []
    for name, theme in ir.themes.items():
        path = _child("#/themes", name)
        diagnostics.extend(_validate_group_reference(ir, theme.group, _child(path, "group")))
        for token_name in theme.tokens:
            _, error = _resolve_token_kind(theme, token_name)
            if error is not None:
                diagnostics.append(
                    _error(
                        "ir.theme.token_invalid",
                        error,
                        _child(path, "tokens", token_name),
                    )
                )
        for role, reference in theme.roles.items():
            diagnostics.extend(_validate_role(theme, role, reference, _child(path, "roles", role)))
        for mode_name, mode in theme.modes.items():
            for role, reference in mode.roles.items():
                diagnostics.extend(
                    _validate_role(
                        theme,
                        role,
                        reference,
                        _child(path, "modes", mode_name, "roles", role),
                    )
                )
    return diagnostics
