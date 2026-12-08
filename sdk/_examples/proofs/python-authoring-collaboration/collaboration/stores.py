"""Logical stores authored by this project, independently of deployment connections."""

from authoring_preview.store import Store, Stores


class CollaborationStores(Stores):
    main = Store("main")
