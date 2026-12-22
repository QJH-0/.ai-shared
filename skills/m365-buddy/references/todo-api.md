# Microsoft To Do — Graph endpoints behind `m365 todo`

Base: `https://graph.microsoft.com/v1.0`, `Authorization: Bearer <token>`.
This domain is currently disabled. The provider application does not include
`Tasks.Read` or `Tasks.ReadWrite`, so the CLI fails closed instead of requesting
an unapproved permission.

## Permissions

| Scenario | Least-privileged delegated scope |
|---|---|
| Read task lists and tasks | `Tasks.Read` |
| Create, update, complete, or delete lists/tasks | `Tasks.ReadWrite` |
| Shared tasks, if enabled later | `Tasks.ReadWrite.Shared` |

No To Do scope is requested by the current Skill. Add a reviewed `Tasks.*`
permission and re-enable the domain only if the provider explicitly expands the
allow-list.

## Subcommand → endpoint

| Subcommand | Method + endpoint |
|---|---|
| `lists` | `GET /me/todo/lists` |
| `list-add` | `POST /me/todo/lists` body `{displayName}` |
| `list-rename` | `PATCH /me/todo/lists/{listId}` body `{displayName}` |
| `list-delete` | `DELETE /me/todo/lists/{listId}` |
| `tasks` | `GET /me/todo/lists/{listId}/tasks` |
| `get` | `GET /me/todo/lists/{listId}/tasks/{taskId}` |
| `add` | `POST /me/todo/lists/{listId}/tasks` body `todoTask` fields |
| `update` | `PATCH /me/todo/lists/{listId}/tasks/{taskId}` body changed fields |
| `complete` | `PATCH /me/todo/lists/{listId}/tasks/{taskId}` body `{status: completed}` |
| `delete` | `DELETE /me/todo/lists/{listId}/tasks/{taskId}` |

## List selection

Task subcommands accept either:

- `--list-id <id>` for an exact Graph list id, or
- `--list-name <displayName>` for a case-insensitive exact display-name match.

Use `--list-id` in scripts when possible. Name lookup is a convenience for user
requests such as "add this to my Work list"; if the name is missing or ambiguous,
the command returns a usage error instead of guessing.

## Date fields

`--due`, `--start`, and `--reminder` accept a date (`YYYY-MM-DD`) or local/UTC
ISO-like datetime. The CLI sends Graph `dateTimeTimeZone` objects using
`--time-zone` (default `UTC`).

## Safety notes

- `list-delete` and `delete` require `--yes`; the assistant should still confirm
  destructive user intent before running them.
- JSON request bodies are sent through the shared Graph layer; no shell-composed
  Graph requests are needed.
- Tokens are never printed. Output contains task/list metadata only.
