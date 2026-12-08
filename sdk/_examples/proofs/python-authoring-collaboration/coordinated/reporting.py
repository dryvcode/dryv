"""Standalone counterpart of coordinated/contracts/reporting.ts."""

from dryv.author.app import App
from dryv.author.group import Group

app = App("reporting").groups(Group("reporting"))
