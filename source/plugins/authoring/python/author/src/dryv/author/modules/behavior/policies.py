"""Deferred policy contexts with explicit rule-input ownership."""

from dataclasses import replace

from dryv.author.contracts import PolicyContextState, PolicyState
from dryv.author.modules.behavior.behavior import PolicyDeclaration
from dryv.author.modules.behavior.handles import Expression
from dryv.author.modules.foundation.contexts import Context, NoContext, slots
from dryv.author.modules.foundation.core import AuthoringError, Ref, as_decl_ref


class AuthoredPolicy(PolicyDeclaration):
    def __init__(
        self,
        requires: type[Context] | None,
        provides: type[Context] | None,
        rule: Expression[Context] | None,
        decides: Ref | None = None,
        custom: bool = False,
        includes: tuple[Ref, ...] = (),
    ) -> None:
        super().__init__()
        self.decider = (
            None
            if decides is None
            else as_decl_ref(decides, frozenset({"operation"}), "deciding operation")
        )
        self.custom_logic = custom
        self.included = tuple(
            as_decl_ref(item, frozenset({"policy"}), "included policy") for item in includes
        )
        if rule is not None:
            if not isinstance(rule, Expression):
                raise AuthoringError("Policy rules require expression declarations")
            if rule.context is not NoContext and rule.context is not requires:
                raise AuthoringError("Policy rule belongs to a different required context")
            self.rule(rule.ref)
        # Validate declaration kinds immediately; references stay deferred until capture.
        for context in (requires, provides):
            if context is not None:
                slots(context)
        self.required_context = requires
        self.provided_context = provides

    def to_state(self) -> PolicyState:
        required = self.required_context
        provided = self.provided_context
        context = (
            None
            if required is None and provided is None
            else PolicyContextState(
                requires=None
                if required is None
                else {name: slot.reference().ref() for name, slot in slots(required).items()},
                provides=None
                if provided is None
                else {name: slot.reference().ref() for name, slot in slots(provided).items()},
            )
        )
        return replace(
            super().to_state(),
            context=context,
            decides=self.decider,
            custom=True if self.custom_logic else None,
            includes=self.included or None,
        )
