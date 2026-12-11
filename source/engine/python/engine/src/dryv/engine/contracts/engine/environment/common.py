from __future__ import annotations

from typing import Literal, TypeAlias

ENVIRONMENT_PROTOCOL_VERSION: Literal["dryv.environment/v1alpha1"] = "dryv.environment/v1alpha1"

EnvironmentOperation: TypeAlias = Literal[
    "resource.read",
    "resource.stat",
    "resource.list",
    "package.inspect",
    "package.install",
    "executable.resolve",
    "executable.version",
    "provider.ensure",
    "process.spawn",
    "process.cancel",
    "archive.pack",
    "archive.unpack",
    "workspace.apply",
    "user.approval",
]
PackageScope: TypeAlias = Literal["project", "dryv"]
ProviderKind: TypeAlias = Literal["authoring-compiler", "template-renderer"]
EnvironmentFailureStatus: TypeAlias = Literal["unsupported", "unavailable", "denied", "failed"]
