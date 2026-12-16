"""What a signed-in person can ask about themselves."""

# The authoring entry point.
from dryv.author import dryv

# HTTP helpers.
from dryv.author.http import Http, respond

# Declares an operation.
from dryv.author.operation import OperationValue as Operation

# The group.
from customers.policies import customers

# The view that is safe to return.
from customers.schemas import CustomerProfile

# Becomes `CustomersAccountService`.
account = customers.feature("Account")

# "Who am I?" No input: the caller is known from the Authorization header.
# `authenticated()` requires a signed-in caller of any role, so the generated router
# calls the authorize hook, which answers 401 for anonymous requests.
GetMyProfile = account.operation(
    "GetMyProfile",
    Operation(output=CustomerProfile)
    .authenticated()
    # Shown in the generated code and API page.
    .description("The signed-in person's own profile"),
)

# GET /shop/customers/me
GetMyProfile.facets(
    dryv.OperationFacets(
        http=Http.get("/me")
        # 200 with the profile.
        .output(GetMyProfile.output, respond(200))
    )
)
