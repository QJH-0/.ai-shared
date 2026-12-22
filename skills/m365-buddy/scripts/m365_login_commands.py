"""m365_login_commands.py — `m365 login ...` subcommands.

  login       sign in interactively (browser or --device-code); warms the cache
  logout      drop the shared token cache
  whoami      show the signed-in user (GET /me)

Login state is shared, so a successful `login` here unlocks every capability.
"""

from __future__ import annotations

import argparse

import m365_core_auth as auth, m365_core_config as config, m365_core_graph as graph
from m365_core_output import emit_json, info


def register(subparsers: argparse._SubParsersAction) -> None:
    p = subparsers.add_parser("login", help="Microsoft 365 authentication.")
    sub = p.add_subparsers(dest="action", required=True)

    li = sub.add_parser("login", help="Sign in (interactive browser by default).")
    li.add_argument("--device-code", action="store_true",
                    help="Use device-code flow (for headless/remote sessions).")
    li.set_defaults(func=_login)

    lo = sub.add_parser("logout", help="Remove the shared token cache.")
    lo.set_defaults(func=_logout)

    w = sub.add_parser("whoami", help="Show the signed-in user.")
    w.set_defaults(func=_whoami)


def _login(args: argparse.Namespace) -> int:
    config.require_config()
    info("Starting sign-in. Any previously cached account will be cleared first, "
         "then a browser window (or device-code prompt) will appear...")
    auth.switch_account(
        scopes=config.scopes_for("login"),
        use_device_code=args.device_code,
    )
    me = graph.get_json("/me", auth.get_token(allow_interactive=False))
    info(f"Signed in as {me.get('displayName')} <{me.get('userPrincipalName') or me.get('mail')}>")
    emit_json({"logged_in": True,
               "displayName": me.get("displayName"),
               "userPrincipalName": me.get("userPrincipalName"),
               "mail": me.get("mail")})
    return 0


def _logout(_args: argparse.Namespace) -> int:
    existed = auth.logout()
    info("Signed out (cache removed)." if existed else "No cached session to remove.")
    emit_json({"logged_out": True, "cache_existed": existed})
    return 0


def _whoami(_args: argparse.Namespace) -> int:
    token = auth.get_token(allow_interactive=False)
    me = graph.get_json("/me", token)
    emit_json({
        "id": me.get("id"),
        "displayName": me.get("displayName"),
        "userPrincipalName": me.get("userPrincipalName"),
        "mail": me.get("mail"),
        "jobTitle": me.get("jobTitle"),
    })
    return 0
