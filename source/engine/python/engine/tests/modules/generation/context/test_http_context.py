from dryv.engine.modules.generation.context.projection.behavior_http_paths import (
    http_path_segments as _http_path_segments,
)
from dryv.engine.modules.generation.context.projection.behavior_http_paths import (
    join_http_paths as _join_http_paths,
)


def test_http_path_segments_preserve_literals_and_adjacent_parameters() -> None:
    assert _http_path_segments("/users/{userId}/{orderId}") == (
        ("literal", "/users/"),
        ("parameter", "userId"),
        ("literal", "/"),
        ("parameter", "orderId"),
    )


def test_http_path_segments_preserve_root_and_literal_paths() -> None:
    assert _http_path_segments("/") == (("literal", "/"),)
    assert _http_path_segments("/health") == (("literal", "/health"),)


def test_join_http_paths_composes_scope_roots_in_order() -> None:
    assert _join_http_paths("/api", "/admin", "/users", "/{id}") == "/api/admin/users/{id}"
    assert _join_http_paths("/", "/users", "/{id}/") == "/users/{id}/"


def test_join_http_paths_handles_absent_and_root_scopes() -> None:
    assert _join_http_paths(None, None, "/health") == "/health"
    assert _join_http_paths("/", "/", "/") == "/"
    assert _join_http_paths(None, "health") == "/health"
