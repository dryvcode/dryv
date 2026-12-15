"""Mounts the generated routers and supplies the authorization hook they require."""

from fastapi import FastAPI, HTTPException

from _generated.api.routers import (
    build_library_books_router,
    build_library_shelf_router,
)
from _generated.api.runtime import AccessRequest
from app.services import Books, Shelf


async def authorize(access: AccessRequest) -> None:
    """A signed-in caller sends X-User; the Librarian policy needs the user "librarian"."""
    user = access.request.headers.get("X-User")
    if user is None:
        raise HTTPException(status_code=401, detail="sign in first")
    if any(
        user != "librarian" or "library.Librarian" not in group
        for group in access.policies
    ):
        raise HTTPException(status_code=403, detail="librarians only")


def create_app(books: Books) -> FastAPI:
    app = FastAPI()
    app.include_router(build_library_books_router(books, authorize))
    app.include_router(build_library_shelf_router(Shelf()))
    return app
