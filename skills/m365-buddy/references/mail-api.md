# Outlook mail — Graph endpoints behind `m365 mail`

The login authority accepts personal Microsoft accounts. Mail APIs work when the
signed-in account has a compatible Outlook mailbox.

Base: `https://graph.microsoft.com/v1.0`, `Authorization: Bearer <token>`.
All calls are delegated `/me/...` calls and reuse the shared `~/.buddy-365/`
MSAL token cache.

## Subcommand → endpoint

| Subcommand | Method + endpoint | Notes |
|---|---|---|
| `list` | `GET /me/messages` or `GET /me/mailFolders/{folder}/messages` | Recent messages, optional unread filter and sender filter. |
| `read` | `GET /me/messages/{id}` | Returns metadata, body, and optional attachment metadata. |
| `send` | `POST /me/sendMail` | Sends text or HTML mail; optional small file attachments. |
| `draft` | `POST /me/messages` | Creates a draft message with the same fields as `send`. |
| `summarize` | `GET /me/messages` or folder messages | Local deterministic inbox digest from sender, subject, preview, unread state. |

## Addressing recipients

Use repeated flags or comma-separated values:

```bash
m365.sh mail send --to alice@example.com --to bob@example.com --subject "Status" --body "Done"
m365.sh mail send --to "alice@example.com,bob@example.com" --cc lead@example.com --subject "Status" --body-file ./body.md
```

## Message listing

`list` defaults to recent messages ordered by `receivedDateTime desc` and returns
compact JSON fields (`id`, `subject`, `from`, `receivedDateTime`, `isRead`,
`hasAttachments`, `webLink`, `bodyPreview`). Use `--folder inbox` for well-known
folders or a folder id.

## Attachments

`send` and `draft` support simple `fileAttachment` payloads for small local files.
Large attachments require upload sessions and are intentionally not wrapped yet;
use a OneDrive link for large files.

## Permissions

Default scopes include `Mail.Read`, `Mail.ReadWrite`, and `Mail.Send`. If an older
token does not include those scopes after an application permission update, run
`m365 login login` again to consent to the fixed scope set.
