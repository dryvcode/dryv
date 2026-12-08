from authoring_preview.group import Group
from authoring_preview.property import Property

collaboration = Group("collaboration")
UserId = collaboration.property("UserId", Property.string.uuid())
WorkspaceId = collaboration.property("WorkspaceId", Property.string.uuid())
MembershipId = collaboration.property("MembershipId", Property.string.uuid())
TaskId = collaboration.property("TaskId", Property.string.uuid())
Title = collaboration.property("Title", Property.string(min_length=1, max_length=200))
