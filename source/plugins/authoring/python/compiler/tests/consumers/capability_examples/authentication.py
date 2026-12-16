"""One app default, a group exception and explicit operation exceptions."""

from dryv.author.app import App
from dryv.author.group import Group
from dryv.author.operation import OperationValue as Operation

workspace = Group("authentication")
# Unspecified operations inherit the application's explicit requirement.
ListTasks = workspace.operation("ListTasks", Operation())
Register = workspace.operation("Register", Operation().authenticated(False))
# A mostly-public domain can still protect individual operations.
public = Group("authentication.public").authenticated(False)
Health = public.operation("Health", Operation())
UpdateSettings = public.operation("UpdateSettings", Operation().authenticated())

app = (
    App("authentication")
    .authenticated()
    .groups(workspace, public)
    .provides(ListTasks, Register, Health, UpdateSettings)
)
