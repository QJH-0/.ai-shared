# Outlook calendar — Graph endpoints behind `m365 calendar`

The login authority accepts personal Microsoft accounts. Calendar calls work
when the signed-in account has a compatible Outlook calendar; organization
free/busy behavior may differ for consumer accounts.

Base: `https://graph.microsoft.com/v1.0`, `Authorization: Bearer <token>`.
All calls are delegated `/me/...` calls and reuse the shared `~/.buddy-365/`
MSAL token cache.

## Subcommand → endpoint

| Subcommand | Method + endpoint | Notes |
|---|---|---|
| `list` | `GET /me/calendarView` | Lists events in a time window, with timezone preference. |
| `create` | `POST /me/events` | Creates an event or meeting with attendees, location, body, and optional Teams meeting. |
| `freebusy` | `POST /me/calendar/getSchedule` | Checks free/busy availability for one or more schedules. |

## Time windows

`list` accepts `--start` and `--end`. If omitted, it lists from now through the
next `--days` days. Defaults use UTC to avoid OS-specific timezone names. For
Outlook display timezone, pass a Microsoft-supported timezone such as `UTC` or
`China Standard Time`.

```bash
m365.sh calendar list --days 7 --timezone "China Standard Time"
m365.sh calendar list --start 2026-07-05T09:00:00 --end 2026-07-05T18:00:00 --timezone "China Standard Time"
```

## Creating events

```bash
m365.sh calendar create \
  --subject "Project sync" \
  --start 2026-07-06T10:00:00 \
  --end 2026-07-06T10:30:00 \
  --timezone "China Standard Time" \
  --attendee alice@example.com \
  --location "Online" \
  --online-meeting
```

## Free/busy

```bash
m365.sh calendar freebusy \
  --schedule alice@example.com \
  --schedule bob@example.com \
  --start 2026-07-06T09:00:00 \
  --end 2026-07-06T18:00:00 \
  --timezone "China Standard Time"
```

## Permissions

Default scopes include `Calendars.ReadWrite` so listing, creating, and
free/busy checks work with one shared login. If a token does not include that
scope after an application permission update, run `m365 login login` again to
consent to the fixed scope set.
