"""Standalone counterpart of coordinated/contracts/reporting.ts."""

from authoring_preview.app import App
from authoring_preview.group import Group

app = App("reporting").groups(Group("reporting"))
