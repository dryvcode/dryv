from __future__ import annotations

from dryv.engine.contracts.semantic import DryvIR
from dryv.engine.modules.semantic.validation.common.lifecycle import (
    _validate_property_lifecycle_references,
)
from dryv.engine.modules.semantic.validation.runtime import RuntimeIRDiagnostic

from .behavior import _validate_behavior
from .expression_consumers import _validate_expression_consumers
from .expressions import _validate_expressions
from .groups import _validate_groups
from .mutations import validate_persistence
from .policies import _validate_policies
from .queries import validate_queries
from .schemas import _validate_schemas
from .stores import validate_stores
from .themes import _validate_themes
from .values import _validate_properties


def validate_definitions(ir: DryvIR) -> list[RuntimeIRDiagnostic]:
    return [
        *_validate_groups(ir),
        *_validate_properties(ir),
        *validate_queries(ir),
        *validate_persistence(ir),
        *_validate_schemas(ir),
        *validate_stores(ir),
        *_validate_themes(ir),
        *_validate_expressions(ir),
        *_validate_expression_consumers(ir),
        *_validate_policies(ir),
        *_validate_behavior(ir),
        *_validate_property_lifecycle_references(ir),
    ]
