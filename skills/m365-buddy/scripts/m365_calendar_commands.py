"""m365_calendar_commands.py — `m365 calendar ...` registration and dispatch.

Outlook calendar domain. Implemented Graph endpoints (delegated, /me):
  list      GET  /me/calendarView
  create    POST /me/events
  freebusy  POST /me/calendar/getSchedule
"""

from __future__ import annotations

import argparse
from pathlib import Path

import m365_calendar_service as service
import m365_core_auth as auth, m365_core_config as config
from m365_core_output import emit_json, info


def register(subparsers: argparse._SubParsersAction) -> None:
    p = subparsers.add_parser("calendar", help="Outlook calendar and free/busy.")
    sub = p.add_subparsers(dest="action", required=True)

    s = sub.add_parser("list", help="List events in a time window.")
    s.add_argument("--start", default=None, help="ISO datetime; default is now.")
    s.add_argument("--end", default=None, help="ISO datetime; default is start + --days.")
    s.add_argument("--days", type=int, default=7)
    s.add_argument("--timezone", default="UTC", help="Outlook timezone, e.g. China Standard Time.")
    s.add_argument("--limit", type=int, default=25)
    s.set_defaults(func=_list)

    s = sub.add_parser("create", help="Create an event or meeting.")
    s.add_argument("--subject", required=True)
    s.add_argument("--start", required=True, help="Event start datetime in --timezone.")
    s.add_argument("--end", required=True, help="Event end datetime in --timezone.")
    s.add_argument("--timezone", default="UTC", help="Outlook timezone, e.g. China Standard Time.")
    s.add_argument("--attendee", action="append", default=None, help="Required attendee; repeat or comma-separate.")
    s.add_argument("--optional-attendee", action="append", default=None,
                   help="Optional attendee; repeat or comma-separate.")
    s.add_argument("--location", default=None)
    body = s.add_mutually_exclusive_group()
    body.add_argument("--body", default=None)
    body.add_argument("--body-file", default=None)
    s.add_argument("--content-type", default="Text", choices=["Text", "HTML"])
    s.add_argument("--online-meeting", action="store_true", help="Create a Teams meeting when supported.")
    s.add_argument("--reminder-minutes", type=int, default=None)
    s.add_argument("--show-as", default=None,
                   choices=["free", "tentative", "busy", "oof", "workingElsewhere", "unknown"])
    s.set_defaults(func=_create)

    s = sub.add_parser("freebusy", help="Check free/busy schedules.")
    s.add_argument("--schedule", action="append", required=True,
                   help="SMTP address or user id; repeat or comma-separate.")
    s.add_argument("--start", required=True)
    s.add_argument("--end", required=True)
    s.add_argument("--timezone", default="UTC")
    s.add_argument("--interval", type=_positive_int, default=30, help="Availability slot size in minutes.")
    s.set_defaults(func=_freebusy)


def _positive_int(value: str) -> int:
    parsed = int(value)
    if parsed <= 0:
        raise argparse.ArgumentTypeError("must be a positive integer")
    return parsed


def _token(capability: str) -> str:
    return auth.get_token(
        scopes=config.scopes_for(capability),
        allow_interactive=False,
        allow_incremental_consent=True,
    )


def _split(values: list[str] | None) -> list[str]:
    items: list[str] = []
    for value in values or []:
        items.extend(part.strip() for part in value.split(",") if part.strip())
    return items


def _body(args: argparse.Namespace) -> str | None:
    if args.body_file:
        return Path(args.body_file).expanduser().read_text(encoding="utf-8")
    return args.body


def _input_error(exc: ValueError) -> int:
    info(str(exc))
    return 2


def _list(args: argparse.Namespace) -> int:
    try:
        emit_json(service.list_events(
            _token("calendar_read"),
            start=args.start,
            end=args.end,
            days=args.days,
            timezone_name=args.timezone,
            limit=args.limit,
        ))
    except ValueError as exc:
        return _input_error(exc)
    return 0


def _create(args: argparse.Namespace) -> int:
    try:
        emit_json(service.create_event(
            _token("calendar_write"),
            subject=args.subject,
            start=args.start,
            end=args.end,
            timezone_name=args.timezone,
            attendees=_split(args.attendee),
            optional_attendees=_split(args.optional_attendee),
            location=args.location,
            body=_body(args),
            content_type=args.content_type,
            online_meeting=args.online_meeting,
            reminder_minutes=args.reminder_minutes,
            show_as=args.show_as,
        ))
    except ValueError as exc:
        return _input_error(exc)
    return 0


def _freebusy(args: argparse.Namespace) -> int:
    try:
        emit_json(service.freebusy(
            _token("calendar_read"),
            schedules=_split(args.schedule),
            start=args.start,
            end=args.end,
            timezone_name=args.timezone,
            interval=args.interval,
        ))
    except ValueError as exc:
        return _input_error(exc)
    return 0
