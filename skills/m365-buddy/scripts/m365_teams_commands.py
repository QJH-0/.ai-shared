"""m365_teams_commands.py — `m365 teams ...` registration and dispatch.

Microsoft Teams channel domain (delegated; work/school tenant only):
  list      GET  /me/joinedTeams
  channels  GET  /teams/{teamId}/channels
  read      GET  /teams/{teamId}/channels/{channelId}/messages
  post      POST /teams/{teamId}/channels/{channelId}/messages

Private chat support is intentionally separate future work.
"""

from __future__ import annotations

import argparse
from pathlib import Path

import m365_core_auth as auth, m365_core_config as config
from m365_core_graph import GraphError
from m365_core_output import emit_json, info
import m365_teams_messages as messages


def register(subparsers: argparse._SubParsersAction) -> None:
    p = subparsers.add_parser("teams", help="Microsoft Teams (work/school accounts only).")
    sub = p.add_subparsers(dest="action", required=True)

    s = sub.add_parser(
        "list",
        help="List teams joined by the signed-in user (work/school accounts only).",
    )
    s.add_argument("--limit", type=_positive_int, default=50)
    s.set_defaults(func=_list)

    s = sub.add_parser("channels", help="List channels in a team.")
    s.add_argument("--team-id", required=True)
    s.add_argument("--limit", type=_positive_int, default=50)
    s.set_defaults(func=_channels)

    s = sub.add_parser(
        "read",
        help="Read recent channel messages (requires ChannelMessage.Read.All).",
    )
    s.add_argument("--team-id", required=True)
    s.add_argument("--channel-id", required=True)
    s.add_argument("--limit", type=_positive_int, default=20)
    s.add_argument("--include-replies", action="store_true")
    s.set_defaults(func=_read)

    s = sub.add_parser("post", help="Post a message to a channel.")
    s.add_argument("--team-id", required=True)
    s.add_argument("--channel-id", required=True)
    body = s.add_mutually_exclusive_group(required=True)
    body.add_argument("--content", help="Message text or Teams-compatible HTML.")
    body.add_argument("--content-file", help="UTF-8 file containing the message body.")
    s.add_argument("--html", action="store_true", help="Send content as Teams-compatible HTML.")
    s.set_defaults(func=_post)


def _positive_int(value: str) -> int:
    try:
        parsed = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("must be an integer") from exc
    if parsed < 1:
        raise argparse.ArgumentTypeError("must be greater than zero")
    return parsed


def _token(capability: str) -> str:
    return auth.get_token(
        scopes=config.scopes_for(capability),
        allow_interactive=False,
        allow_incremental_consent=True,
    )


def _list(args: argparse.Namespace) -> int:
    try:
        emit_json(messages.list_joined_teams(_token("teams_list"), limit=args.limit))
    except GraphError as exc:
        # Teams Graph endpoints are work/school (Entra ID + Teams license) only.
        # A personal Microsoft account (consumer MSA), or a work/school account
        # with no Teams license, will fail here even though Team.ReadBasic.All
        # was granted — that failure means "this account has no Teams service",
        # not "missing permission". Observed as 401 ("requires a valid
        # license") and sometimes 400/403 depending on account type.
        if exc.status in (400, 401, 403):
            info(
                "This signed-in account has no Microsoft Teams service "
                "available (personal Microsoft account, or a work/school "
                "account without a Teams license). Team.ReadBasic.All is "
                "granted correctly; re-consenting or re-running login will "
                "not fix this. Sign in with a Teams-licensed work/school "
                "account to list teams."
            )
        raise
    return 0


def _channels(args: argparse.Namespace) -> int:
    emit_json(
        messages.list_channels(
            _token("teams_channels"), team_id=args.team_id, limit=args.limit
        )
    )
    return 0


def _read(args: argparse.Namespace) -> int:
    emit_json(
        messages.read_channel_messages(
            _token("teams_read"),
            team_id=args.team_id,
            channel_id=args.channel_id,
            limit=args.limit,
            include_replies=args.include_replies,
        )
    )
    return 0


def _post(args: argparse.Namespace) -> int:
    content = args.content
    if args.content_file:
        content = Path(args.content_file).read_text(encoding="utf-8")
    if content is None:
        info("Provide --content or --content-file.")
        return 2
    info(f"Posting Teams message to channel {args.channel_id}")
    emit_json(
        messages.post_channel_message(
            _token("teams_post"),
            team_id=args.team_id,
            channel_id=args.channel_id,
            content=content,
            html=args.html,
        )
    )
    return 0
