"""The behaviour behind the generated routes.

Dryv wrote the abstract classes, the models and the failures; this file is the
part a person writes. Request data arrives already validated.
"""

import sqlite3
import uuid

import pydantic
from fastapi import HTTPException

from _generated.api.failures import NotFound
from _generated.api.models import (
    Project,
    ProjectCreate,
    Task,
    TaskCreate,
    TaskFilter,
    TaskUpdate,
)
from _generated.api.routers import TodoProjectsService, TodoTasksService
from app.database import Database

# Every statement is a constant string; values are only ever passed as parameters.
SELECT_PROJECTS = "SELECT id, name FROM projects ORDER BY name COLLATE NOCASE, id"
INSERT_PROJECT = "INSERT INTO projects (id, name) VALUES (?, ?)"
PROJECT_EXISTS = "SELECT 1 FROM projects WHERE id = ?"
# `?2 IS NULL` makes the status filter optional. Open tasks come first, then the
# most urgent, then the earliest due date.
SELECT_TASKS = """
    SELECT * FROM tasks
    WHERE project_id = ?1 AND (?2 IS NULL OR status = ?2)
    ORDER BY
        status = 'done',
        CASE priority WHEN 'high' THEN 0 WHEN 'medium' THEN 1 ELSE 2 END,
        due_on IS NULL,
        due_on,
        rowid
"""
SELECT_TASK = "SELECT * FROM tasks WHERE id = ?"
INSERT_TASK = """
    INSERT INTO tasks (id, project_id, title, status, priority, start_on, due_on)
    VALUES (:id, :project_id, :title, :status, :priority, :start_on, :due_on)
"""
UPDATE_TASK = """
    UPDATE tasks
    SET title = :title, status = :status, priority = :priority,
        start_on = :start_on, due_on = :due_on
    WHERE id = :id
"""
DELETE_TASK = "DELETE FROM tasks WHERE id = ?"


def to_task(row: sqlite3.Row) -> Task:
    # Columns are the snake_case field names, which the generated model accepts.
    return Task.model_validate(dict(row))


def to_row(task: Task) -> dict[str, object]:
    return task.model_dump(mode="json", by_alias=False)


class Projects(TodoProjectsService):
    def __init__(self, database: Database) -> None:
        self._database = database

    async def list_projects(self) -> list[Project]:
        with self._database.connect() as connection:
            rows = connection.execute(SELECT_PROJECTS).fetchall()
        return [Project.model_validate(dict(row)) for row in rows]

    async def create_project(self, *, input: ProjectCreate) -> Project:
        project = Project(id=str(uuid.uuid4()), name=input.name)
        with self._database.connect() as connection:
            connection.execute(INSERT_PROJECT, (project.id, project.name))
        return project


class Tasks(TodoTasksService):
    def __init__(self, database: Database) -> None:
        self._database = database

    async def list_tasks(self, *, input: TaskFilter) -> list[Task]:
        with self._database.connect() as connection:
            require_project(connection, input.project_id)
            rows = connection.execute(
                SELECT_TASKS, (input.project_id, input.status)
            ).fetchall()
        return [to_task(row) for row in rows]

    async def create_task(self, *, input: TaskCreate) -> Task:
        task = Task.model_validate(
            # `status` is not in the request, so the model's default applies.
            {
                "id": str(uuid.uuid4()),
                "project_id": input.project_id,
                "title": input.title,
                "priority": input.priority,
                "start_on": input.start_on,
                "due_on": input.due_on,
            }
        )
        with self._database.connect() as connection:
            require_project(connection, task.project_id)
            connection.execute(INSERT_TASK, to_row(task))
        return task

    async def update_task(self, *, id: str, changes: TaskUpdate) -> Task:
        with self._database.connect() as connection:
            current = to_row(to_task(require_task(connection, id)))
            # Only the fields the client sent: an omitted one must stay as it is,
            # while an explicit null clears a date.
            sent = changes.model_dump(mode="json", by_alias=False)
            current.update(
                {key: sent.get(key) for key in changes.model_fields_set},
            )
            try:
                # Validating the merged task applies the date rule to a change
                # that is only wrong in combination with what is stored.
                task = Task.model_validate(current)
            except pydantic.ValidationError as error:
                raise HTTPException(
                    status_code=422,
                    detail=error.errors(include_url=False, include_context=False),
                ) from error
            connection.execute(UPDATE_TASK, to_row(task))
        return task

    async def delete_task(self, *, id: str) -> None:
        with self._database.connect() as connection:
            if connection.execute(DELETE_TASK, (id,)).rowcount == 0:
                # Declared in the contract; the generated router answers 404.
                raise NotFound(f"No task has the id {id}.")


def require_project(connection: sqlite3.Connection, id: str) -> None:
    if connection.execute(PROJECT_EXISTS, (id,)).fetchone() is None:
        raise NotFound(f"No project has the id {id}.")


def require_task(connection: sqlite3.Connection, id: str) -> sqlite3.Row:
    row: sqlite3.Row | None = connection.execute(SELECT_TASK, (id,)).fetchone()
    if row is None:
        raise NotFound(f"No task has the id {id}.")
    return row
