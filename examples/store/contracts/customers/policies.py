"""Who may do what.

A policy is a *declaration*. Generated routes call the application's `authorize` hook
with the names of the required policies, but nothing generated decides the answer:
app/auth.py does. Kept in its own file because both catalogue and order operations use it.
"""

# The authoring entry point.
from dryv.author import dryv

# The group of everything about people: names are "customers.*", routes start /customers.
customers = dryv.Group("customers").facets(
    dryv.GroupFacets(http=dryv.HttpScope("/customers"))
)

# A placeholder rule. The real decision is hand-written, so the contract claims nothing.
DecidedByTheApplication = customers.expression(
    "DecidedByTheApplication", dryv.expression.value(True)
)

# Signed in with the customer role. The hook receives "customers.Shopper".
Shopper = customers.policy("Shopper", rule=DecidedByTheApplication)

# Signed in with the staff role. The hook receives "customers.Staff".
Staff = customers.policy("Staff", rule=DecidedByTheApplication)
