from __future__ import annotations

QUALIFICATION_SEPARATOR = "."


def validate_name_part(value: str, *, kind: str) -> str:
    """Validate one unqualified canonical name component."""

    if not value:
        raise ValueError(f"{kind} name must not be empty")
    if kind == "group":
        for part in value.split(QUALIFICATION_SEPARATOR):
            validate_name_part(part, kind="group component")
        return value
    if QUALIFICATION_SEPARATOR in value:
        raise ValueError(
            f"{kind} name must not contain the qualification separator {QUALIFICATION_SEPARATOR!r}"
        )
    return value


def qualify(group: str, name: str) -> str:
    """Build one canonical <group>.<local-name> identity."""

    validate_name_part(group, kind="group")
    validate_name_part(name, kind="local")
    return f"{group}{QUALIFICATION_SEPARATOR}{name}"


def split_qualified_name(value: str) -> tuple[str, str]:
    """Split one canonical <group>.<local-name> identity."""

    if QUALIFICATION_SEPARATOR not in value:
        raise ValueError("qualified identity requires a group and local name")
    group, name = value.rsplit(QUALIFICATION_SEPARATOR, 1)
    validate_name_part(group, kind="group")
    validate_name_part(name, kind="local")
    return group, name


def is_qualified_name(value: str) -> bool:
    try:
        split_qualified_name(value)
    except ValueError:
        return False
    return True
