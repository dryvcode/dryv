"""Runnable Dryv template server backed by Jinja."""

from .app import create_app

__all__ = ["create_app"]
