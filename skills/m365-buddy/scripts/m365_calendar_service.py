"""Outlook calendar operations backed by Microsoft Graph."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import m365_core_graph as graph

_EVENT_SELECT = ",".join([
    "id",
    "subject",
    "start",
    "end",
    "location",
    "organizer",
    "attendees",
    "isOnlineMeeting",
    "onlineMeeting",
    "webLink",
    "showAs",
    "isCancelled",
])


def list_events(
    token: str,
    *,
    start: str | None = None,
    end: str | None = None,
    days: int = 7,
    timezone_name: str = "UTC",
    limit: int = 25,
) -> list[dict]:
    if limit <= 0:
        raise ValueError("--limit must be positive.")
    start_value, end_value = resolve_window(start=start, end=end, days=days)
    headers = {"Prefer": f'outlook.timezone="{timezone_name}"'}
    params = {
        "startDateTime": start_value,
        "endDateTime": end_value,
        "$select": _EVENT_SELECT,
        "$orderby": "start/dateTime",
        "$top": min(limit, 100),
    }
    items = _paged_with_headers("/me/calendarView", token, params=params, headers=headers, limit=limit)
    return [_summarize_event(item) for item in items]


def create_event(
    token: str,
    *,
    subject: str,
    start: str,
    end: str,
    timezone_name: str = "UTC",
    attendees: list[str] | None = None,
    optional_attendees: list[str] | None = None,
    location: str | None = None,
    body: str | None = None,
    content_type: str = "Text",
    online_meeting: bool = False,
    reminder_minutes: int | None = None,
    show_as: str | None = None,
) -> dict:
    if _parse_datetime(end) <= _parse_datetime(start):
        raise ValueError("--end must be later than --start.")
    if reminder_minutes is not None and reminder_minutes < 0:
        raise ValueError("--reminder-minutes cannot be negative.")
    event: dict = {
        "subject": subject,
        "start": {"dateTime": start, "timeZone": timezone_name},
        "end": {"dateTime": end, "timeZone": timezone_name},
    }
    attendee_payload = _attendee_payload(attendees or [], "required")
    attendee_payload.extend(_attendee_payload(optional_attendees or [], "optional"))
    if attendee_payload:
        event["attendees"] = attendee_payload
    if location:
        event["location"] = {"displayName": location}
    if body is not None:
        event["body"] = {"contentType": content_type, "content": body}
    if online_meeting:
        event["isOnlineMeeting"] = True
        event["onlineMeetingProvider"] = "teamsForBusiness"
    if reminder_minutes is not None:
        event["isReminderOn"] = True
        event["reminderMinutesBeforeStart"] = reminder_minutes
    if show_as:
        event["showAs"] = show_as
    created = graph.ok(graph.request("POST", "/me/events", token, json=event)).json()
    return _summarize_event(created)


def freebusy(
    token: str,
    *,
    schedules: list[str],
    start: str,
    end: str,
    timezone_name: str = "UTC",
    interval: int = 30,
) -> dict:
    if not schedules:
        raise ValueError("At least one --schedule value is required.")
    if interval <= 0:
        raise ValueError("--interval must be positive.")
    body = {
        "schedules": schedules,
        "startTime": {"dateTime": start, "timeZone": timezone_name},
        "endTime": {"dateTime": end, "timeZone": timezone_name},
        "availabilityViewInterval": interval,
    }
    return graph.ok(graph.request("POST", "/me/calendar/getSchedule", token, json=body)).json()


def resolve_window(*, start: str | None, end: str | None, days: int) -> tuple[str, str]:
    if days <= 0:
        raise ValueError("--days must be positive.")
    start_dt = _parse_datetime(start) if start else datetime.now(timezone.utc).replace(microsecond=0)
    end_dt = _parse_datetime(end) if end else start_dt + timedelta(days=days)
    if end_dt <= start_dt:
        raise ValueError("--end must be later than --start.")
    return _format_datetime(start_dt), _format_datetime(end_dt)


def _paged_with_headers(
    url: str,
    token: str,
    *,
    params: dict | None,
    headers: dict | None,
    limit: int | None,
) -> list[dict]:
    items: list[dict] = []
    next_url: str | None = url
    first = True
    while next_url:
        body = graph.ok(graph.request(
            "GET",
            next_url,
            token,
            params=(params if first else None),
            headers=headers,
        )).json()
        first = False
        items.extend(body.get("value", []))
        if limit is not None and len(items) >= limit:
            return items[:limit]
        next_url = body.get("@odata.nextLink")
    return items


def _parse_datetime(value: str) -> datetime:
    try:
        normalized = value.replace("Z", "+00:00")
        parsed = datetime.fromisoformat(normalized)
    except ValueError as exc:
        raise ValueError(f"Invalid ISO datetime: {value}") from exc
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed


def _format_datetime(value: datetime) -> str:
    text = value.astimezone(timezone.utc).replace(microsecond=0).isoformat()
    return text.replace("+00:00", "Z")


def _attendee_payload(addresses: list[str], attendee_type: str) -> list[dict]:
    return [{"emailAddress": {"address": address}, "type": attendee_type} for address in addresses]


def _summarize_email(email: dict | None) -> dict:
    data = email or {}
    return {"name": data.get("name"), "address": data.get("address")}


def _summarize_event(event: dict) -> dict:
    organizer = event.get("organizer") or {}
    online = event.get("onlineMeeting") or {}
    return {
        "id": event.get("id"),
        "subject": event.get("subject"),
        "start": event.get("start"),
        "end": event.get("end"),
        "location": (event.get("location") or {}).get("displayName"),
        "organizer": _summarize_email((organizer.get("emailAddress") or {})),
        "attendees": [
            {
                "type": item.get("type"),
                "status": (item.get("status") or {}).get("response"),
                "email": _summarize_email(item.get("emailAddress") or {}),
            }
            for item in event.get("attendees") or []
        ],
        "showAs": event.get("showAs"),
        "isCancelled": event.get("isCancelled"),
        "isOnlineMeeting": event.get("isOnlineMeeting"),
        "joinUrl": online.get("joinUrl"),
        "webLink": event.get("webLink"),
    }
