"""m365_todo_commands.py — `m365 todo ...` registration (disabled domain).

The provider application has no `Tasks.Read` / `Tasks.ReadWrite` permission, so
every action fails closed with exit 5. Only the command surface is kept, so
`m365 todo --help` still documents the intended shape and the assistant gets a
precise reason instead of an "unknown command" error.

Graph endpoints (delegated, /me) are retained for reference only:
  lists        GET/POST/PATCH/DELETE /me/todo/lists
  tasks        GET/POST              /me/todo/lists/{listId}/tasks
  task item    GET/PATCH/DELETE      /me/todo/lists/{listId}/tasks/{taskId}
"""

from __future__ import annotations

import argparse

import m365_core_config as config

_TASK_STATUSES = ["notStarted", "inProgress", "completed", "waitingOnOthers", "deferred"]
_IMPORTANCE_VALUES = ["low", "normal", "high"]


def register(subparsers: argparse._SubParsersAction) -> None:
    p = subparsers.add_parser("todo", help="[disabled] Microsoft To Do (no Tasks.* scope).")
    sub = p.add_subparsers(dest="action", required=True)

    s = sub.add_parser("lists", help="List Microsoft To Do task lists.")
    s.add_argument("--limit", type=int, default=50)

    s = sub.add_parser("list-add", help="Create a To Do task list.")
    s.add_argument("--name", required=True)

    s = sub.add_parser("list-rename", help="Rename a To Do task list.")
    _add_list_selector(s)
    s.add_argument("--name", required=True)

    s = sub.add_parser("list-delete", help="Delete a To Do task list.")
    _add_list_selector(s)
    s.add_argument("--yes", action="store_true", help="Required confirmation for deletion.")

    s = sub.add_parser("tasks", help="List tasks in a To Do list.")
    _add_list_selector(s)
    s.add_argument("--limit", type=int, default=50)
    s.add_argument("--status", choices=_TASK_STATUSES, default=None)

    s = sub.add_parser("get", help="Read one task by id.")
    _add_list_selector(s)
    s.add_argument("--task-id", required=True)

    s = sub.add_parser("add", help="Create a task in a To Do list.")
    _add_list_selector(s)
    _add_task_fields(s, require_title=True)

    s = sub.add_parser("update", help="Update a task.")
    _add_list_selector(s)
    s.add_argument("--task-id", required=True)
    _add_task_fields(s, require_title=False)
    s.add_argument("--clear-due", action="store_true")
    s.add_argument("--clear-start", action="store_true")
    s.add_argument("--clear-reminder", action="store_true")

    s = sub.add_parser("complete", help="Mark a task completed.")
    _add_list_selector(s)
    s.add_argument("--task-id", required=True)

    s = sub.add_parser("delete", help="Delete a task.")
    _add_list_selector(s)
    s.add_argument("--task-id", required=True)
    s.add_argument("--yes", action="store_true", help="Required confirmation for deletion.")

    # The provider application has no Tasks.Read/Tasks.ReadWrite permission.
    # Keep the command names visible for a clear error, but make every action
    # fail closed instead of attempting an unapproved Graph request.
    for child in sub.choices.values():
        child.set_defaults(func=_disabled)


def _disabled(_args: argparse.Namespace) -> int:
    raise config.UnsupportedCapability(
        "The `todo` domain is disabled: the provider-approved permission set "
        "does not include Tasks.Read or Tasks.ReadWrite."
    )


def _add_list_selector(parser: argparse.ArgumentParser) -> None:
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--list-id", default=None, help="Exact todoTaskList id.")
    group.add_argument("--list-name", default=None, help="Exact displayName match, case-insensitive.")


def _add_task_fields(parser: argparse.ArgumentParser, *, require_title: bool) -> None:
    parser.add_argument("--title", required=require_title, default=None)
    body = parser.add_mutually_exclusive_group()
    body.add_argument("--body", default=None)
    body.add_argument("--body-file", default=None)
    parser.add_argument("--content-type", default="text", choices=["text", "html"])
    parser.add_argument("--due", default=None, help="YYYY-MM-DD or ISO-like datetime.")
    parser.add_argument("--start", default=None, help="YYYY-MM-DD or ISO-like datetime.")
    parser.add_argument("--reminder", default=None, help="YYYY-MM-DD or ISO-like datetime.")
    parser.add_argument("--time-zone", default="UTC")
    parser.add_argument("--importance", default=None, choices=_IMPORTANCE_VALUES)
    parser.add_argument("--status", default=None, choices=_TASK_STATUSES)
    parser.add_argument("--category", action="append", default=None, help="Repeat or comma-separate.")

