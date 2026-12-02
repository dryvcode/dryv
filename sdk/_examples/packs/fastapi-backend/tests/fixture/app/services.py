"""Handwritten behaviour behind the generated User Management routes."""

from datetime import UTC, datetime
from uuid import UUID, uuid4

from fastapi import HTTPException

from app.gen.models import (
    CreateUserRequest,
    UpdateUserRequest,
    UserPage,
    UserProfile,
    UserQuery,
    UserRead,
    UserStatus,
)
from app.gen.routers import CoreUserManagementService


class InMemoryUsers(CoreUserManagementService):
    def __init__(self) -> None:
        self._users: dict[UUID, UserProfile] = {}

    @staticmethod
    def _as_read(user: UserProfile) -> UserRead:
        return UserRead(
            created_at=user.created_at,
            display_name=user.display_name,
            external_customer_id=user.external_customer_id,
            id=user.id,
            status=user.status,
        )

    async def create_user(self, request: CreateUserRequest) -> UserProfile:
        if any(
            user.external_customer_id == request.external_customer_id
            for user in self._users.values()
        ):
            raise HTTPException(
                status_code=409, detail="duplicate external customer ID"
            )
        user = UserProfile(
            id=uuid4(),
            external_customer_id=request.external_customer_id,
            display_name=request.display_name,
            status=request.status or UserStatus.ACTIVE,
            created_at=datetime.now(UTC),
        )
        self._users[user.id] = user
        return user

    async def get_user(self, id: UUID) -> UserRead:
        user = self._users.get(id)
        if user is None:
            raise HTTPException(status_code=404, detail="User Not Found")
        return self._as_read(user)

    async def list_users(self, input: UserQuery) -> UserPage:
        users = [
            user
            for user in self._users.values()
            if (input.created_at is None or user.created_at == input.created_at)
            and (input.display_name is None or user.display_name == input.display_name)
            and (
                input.external_customer_id is None
                or user.external_customer_id == input.external_customer_id
            )
        ]
        return UserPage(items=[self._as_read(user) for user in users], total=len(users))

    async def update_user(self, id: UUID, update: UpdateUserRequest) -> UserRead:
        user = self._users.get(id)
        if user is None:
            raise HTTPException(status_code=404, detail="User Not Found")
        updated = UserProfile.model_validate(
            {**user.model_dump(), **update.model_dump(exclude_unset=True)}
        )
        self._users[id] = updated
        return self._as_read(updated)
