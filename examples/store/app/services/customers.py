"""The signed-in person's profile."""

from _generated.shop.api.models import CustomerProfile
from _generated.shop.api.routers import CustomersAccountService
from app.auth import current_user
from app.database import Database


class Account(CustomersAccountService):
    def __init__(self, database: Database) -> None:
        self.database = database

    async def get_my_profile(self) -> CustomerProfile:
        with self.database.connect() as connection:
            # Only the projection's columns are read; staff_note never leaves.
            row = connection.execute(
                "SELECT id, name, email, role FROM customers WHERE id = ?",
                (current_user().id,),
            ).fetchone()
        return CustomerProfile.model_validate(dict(row))
