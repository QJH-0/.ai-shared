"""m365_mail_commands.py — `m365 mail ...` registration and dispatch.

Outlook mail domain. Implemented Graph endpoints (delegated, /me):
  list       GET  /me/messages or /me/mailFolders/{id}/messages
  read       GET  /me/messages/{id}
  send       POST /me/sendMail
  draft      POST /me/messages
  summarize  list/read metadata + local deterministic digest
"""

from __future__ import annotations

import argparse
from pathlib import Path

import m365_core_auth as auth, m365_core_config as config
from m365_core_output import emit_json, info
import m365_mail_service as service


def register(subparsers: argparse._SubParsersAction) -> None:
    p = subparsers.add_parser("mail", help="Outlook mail.")
    sub = p.add_subparsers(dest="action", required=True)

    s = sub.add_parser("list", help="List recent messages.")
    s.add_argument("--limit", type=_positive_int, default=25)
    s.add_argument("--folder", default=None, help="Well-known folder name or folder id, e.g. inbox.")
    s.add_argument("--unread", action="store_true")
    s.add_argument("--from", dest="from_address", default=None)
    s.set_defaults(func=_list)

    s = sub.add_parser("read", help="Read a message by id.")
    s.add_argument("--id", dest="message_id", required=True)
    s.add_argument("--body", dest="body_content_type", default="text", choices=["text", "html"])
    s.add_argument("--attachments", action="store_true", help="Include attachment metadata.")
    s.set_defaults(func=_read)

    s = sub.add_parser("send", help="Send a mail.")
    _add_message_args(s, require_to=True)
    s.add_argument("--no-save", action="store_true", help="Do not save to Sent Items.")
    s.set_defaults(func=_send)

    s = sub.add_parser("draft", help="Create a draft mail.")
    _add_message_args(s, require_to=True)
    s.set_defaults(func=_draft)

    s = sub.add_parser("summarize", help="Create a local summary of recent messages.")
    s.add_argument("--limit", type=_positive_int, default=20)
    s.add_argument("--folder", default=None)
    s.add_argument("--unread", action="store_true")
    s.set_defaults(func=_summarize)


def _add_message_args(parser: argparse.ArgumentParser, *, require_to: bool) -> None:
    parser.add_argument("--to", action="append", required=require_to,
                        help="Recipient address; repeat or comma-separate.")
    parser.add_argument("--cc", action="append", default=None,
                        help="CC address; repeat or comma-separate.")
    parser.add_argument("--bcc", action="append", default=None,
                        help="BCC address; repeat or comma-separate.")
    parser.add_argument("--subject", required=True)
    body = parser.add_mutually_exclusive_group(required=True)
    body.add_argument("--body", default=None)
    body.add_argument("--body-file", default=None)
    parser.add_argument("--content-type", default="Text", choices=["Text", "HTML"])
    parser.add_argument("--attach", action="append", default=None,
                        help="Small local file attachment; repeat for multiple files.")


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


def _message_body(args: argparse.Namespace) -> str:
    if args.body_file:
        return Path(args.body_file).expanduser().read_text(encoding="utf-8")
    return args.body or ""


def _addresses(values: list[str] | None) -> list[str]:
    return service.parse_addresses(values)


def _handle_input_error(exc: ValueError) -> int:
    info(str(exc))
    return 2


def _list(args: argparse.Namespace) -> int:
    try:
        emit_json(service.list_messages(
            _token("mail_read"),
            limit=args.limit,
            folder=args.folder,
            unread=args.unread,
            from_address=args.from_address,
        ))
    except ValueError as exc:
        return _handle_input_error(exc)
    return 0


def _read(args: argparse.Namespace) -> int:
    emit_json(service.read_message(
        _token("mail_read"),
        args.message_id,
        body_content_type=args.body_content_type,
        include_attachments=args.attachments,
    ))
    return 0


def _send(args: argparse.Namespace) -> int:
    try:
        emit_json(service.send_message(
            _token("mail_send"),
            to=_addresses(args.to),
            cc=_addresses(args.cc),
            bcc=_addresses(args.bcc),
            subject=args.subject,
            body=_message_body(args),
            content_type=args.content_type,
            attachments=args.attach,
            save_to_sent=not args.no_save,
        ))
    except ValueError as exc:
        return _handle_input_error(exc)
    return 0


def _draft(args: argparse.Namespace) -> int:
    try:
        emit_json(service.create_draft(
            _token("mail_write"),
            to=_addresses(args.to),
            cc=_addresses(args.cc),
            bcc=_addresses(args.bcc),
            subject=args.subject,
            body=_message_body(args),
            content_type=args.content_type,
            attachments=args.attach,
        ))
    except ValueError as exc:
        return _handle_input_error(exc)
    return 0


def _summarize(args: argparse.Namespace) -> int:
    try:
        emit_json(service.summarize_recent(
            _token("mail_read"),
            limit=args.limit,
            folder=args.folder,
            unread=args.unread,
        ))
    except ValueError as exc:
        return _handle_input_error(exc)
    return 0
   
