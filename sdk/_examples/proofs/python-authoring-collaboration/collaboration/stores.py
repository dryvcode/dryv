"""Logical stores authored by this project, independently of deployment connections."""

from dryv.author.store import Store, Stores


class CollaborationStores(Stores):
    main = Store("main")
