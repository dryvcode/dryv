"""Deferred policy contexts with explicit rule-input ownership."""

from dataclasses import replace

from dryv.author.contracts import PolicyContextState, PolicyState
from dryv.author.modules.behavior.behavior import PolicyDeclaration
from dryv.author.modules.behavior.handles import EitherPolicy, Expression, Policy, either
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


PolicyTerm = Policy[Context] | EitherPolicy | tuple["PolicyTerm", ...]


def _flatten_required(terms: tuple[PolicyTerm, ...]) -> tuple[Policy[Context] | EitherPolicy, ...]:
    flat: list[Policy[Context] | EitherPolicy] = []
    for term in terms:
        members = _flatten_required(term) if isinstance(term, tuple) else (term,)
        for member in members:
            if not any(member is seen or member == seen for seen in flat):
                flat.append(member)
    return tuple(flat)


def policy_all_of(*terms: PolicyTerm) -> tuple[Policy[Context] | EitherPolicy, ...]:
    """Every term is required: `operation.requires(*policy_all_of(Verified, Member))`.

    Nested groups flatten and repeats collapse, so `policy_all_of(ACCESS, either(Author, Editor))`
    names each required permission once. A context slot from this set is guaranteed only when its
    provider is a required term here, never when it sits in one branch of an `either`.
    """
    if not terms:
        raise AuthoringError("policy_all_of needs at least one policy")
    return _flatten_required(terms)


def policy_any_of(*terms: PolicyTerm) -> Policy[Context] | EitherPolicy:
    """Any one policy is enough. Alternatives are single permissions, not required sets.

    An alternative that is itself a required set cannot be expressed without a policy that
    includes its members; register that policy and pass it here.
    """
    members: list[Policy[Context]] = []
    for term in terms:
        if isinstance(term, tuple):
            flat = _flatten_required(term)
            if len(flat) != 1:
                raise AuthoringError(
                    "An alternative made of several required policies needs its own policy "
                    "that includes them; register it and pass it to policy_any_of"
                )
            term = flat[0]
        if isinstance(term, EitherPolicy):
            members.extend(term.policies)
        else:
            members.append(term)
    unique: list[Policy[Context]] = []
    for member in members:
        if not any(member is seen or member == seen for seen in unique):
            unique.append(member)
    if not unique:
        raise AuthoringError("policy_any_of needs at least one policy")
    return unique[0] if len(unique) == 1 else either(*unique)
