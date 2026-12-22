from __future__ import annotations

import re


def join_http_paths(*parts: str | None) -> str:
    meaningful = [part for part in parts if part is not None and part != "/"]
    if not meaningful:
        return "/"

    result = ""
    for part in meaningful:
        if not result:
            result = "/" + part.lstrip("/")
        else:
            result = result.rstrip("/") + "/" + part.lstrip("/")
    return result


_HTTP_PARAMETER = re.compile(r"\{([^{}]+)\}")


def http_path_segments(path: str) -> tuple[tuple[str, str], ...]:
    segments: list[tuple[str, str]] = []
    offset = 0
    for match in _HTTP_PARAMETER.finditer(path):
        if match.start() > offset:
            segments.append(("literal", path[offset : match.start()]))
        segments.append(("parameter", match.group(1)))
        offset = match.end()
    if offset < len(path):
        segments.append(("literal", path[offset:]))
    return tuple(segments)
