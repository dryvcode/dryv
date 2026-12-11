"""Pure primitive nodes belong to type expressions, independently of named properties."""

from dryv.author import dryv
from dryv.author.contracts import GenericDefinitionState


def test_generic_object_can_use_all_pure_primitive_type_nodes() -> None:
    domain = dryv.Group("primitive_types")
    item = dryv.TypeParameter("Item")
    domain.generic(
        "Envelope",
        parameters=(item,),
        body=dryv.Type.object(
            {
                "text": dryv.Type.string(),
                "number": dryv.Type.number(),
                "enabled": dryv.Type.boolean(),
                "item": dryv.Type.parameter(item),
            }
        ),
    )
    state = dryv.App("primitive_types").groups(domain).snapshot().declarations[0].state
    assert isinstance(state, GenericDefinitionState)
    assert state.value.kind == "object"
    assert {field.name for field in state.value.fields.values() if field.kind == "primitive"} == {
        "string",
        "number",
        "boolean",
    }
