"""Real compiler entrypoint. Importing this module declares meaning only."""

from authoring_preview.app import App
from collaboration.behavior import ChangeTaskParent, MoveTask
from collaboration.ports import LookupTask, ProvideTaskKey, ReceiveTask, Signal
from collaboration.stores import CollaborationStores
from collaboration.values import collaboration

app = App("collaboration").groups(collaboration).stores(CollaborationStores)
app.provides(
    ChangeTaskParent, MoveTask, Signal, ReceiveTask, ProvideTaskKey, LookupTask
).access_store(write=True)
