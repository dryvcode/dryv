"""DEMO AUTHENTICATION. Do not copy this into a real application.

The tokens are fixed strings printed in the web page: there are no passwords, no
expiry and no signing. What *is* real is the shape: the generated routers call
`authorize` before every protected operation, and this file makes the decision the
contract only names.
"""

from contextvars import ContextVar
from dataclasses import dataclass
from typing import Protocol

from fastapi import HTTPException, Request

from app.database import Database, demo_id

# token -> the seeded person it stands for.
DEMO_TOKENS = {
    "demo-ada": demo_id("ada"),
    "demo-grace": demo_id("grace"),
    "demo-staff": demo_id("sam"),
}

# Which role satisfies which policy of the contract.
POLICY_ROLES = {"customers.Shopper": "customer", "customers.Staff": "staff"}


@dataclass(frozen=True)
class User:
    id: str
    role: str


# Generated service methods receive only the operation's input, so the hook leaves
# the signed-in user here for the service handling the same request.
_current: ContextVar[User] = ContextVar("current_user")


def current_user() -> User:
    return _current.get()


class Access(Protocol):
    """What this hook reads from the generated `AccessRequest`.

    Each application generates its own identical class; naming the fields here lets
    one hook serve both.
    """

    @property
    def policies(self) -> tuple[tuple[str, ...], ...]: ...

    @property
    def request(self) -> Request: ...


class DemoAuthorization:
    def __init__(self, database: Database) -> None:
        self.database = database

    async def __call__(self, access: Access) -> None:
        """Return to allow the request; raise 401 or 403 to refuse it."""
        scheme, _, token = access.request.headers.get("Authorization", "").partition(
            " "
        )
        user_id = DEMO_TOKENS.get(token) if scheme.lower() == "bearer" else None
        if user_id is None:
            raise HTTPException(status_code=401, detail="sign in first")
        with self.database.connect() as connection:
            row = connection.execute(
                "SELECT role FROM customers WHERE id = ?", (user_id,)
            ).fetchone()
        if row is None:
            raise HTTPException(status_code=401, detail="unknown user")
        user = User(id=user_id, role=str(row["role"]))
        for group in access.policies:
            # A policy this file does not know is refused, never waved through.
            if not any(POLICY_ROLES.get(policy) == user.role for policy in group):
                raise HTTPException(
                    status_code=403, detail="your role does not allow this"
                )
        _current.set(user)
