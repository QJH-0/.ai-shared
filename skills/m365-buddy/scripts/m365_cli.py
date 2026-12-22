"""m365_cli.py — Top-level argparse router for the unified `m365` command.

Usage shape:  m365 <domain> <action> [options]
  m365 login login
  m365 login whoami
  m365 files list --path Reports
  m365 files upload --file ./q2.xlsx --to Reports/Q2.xlsx

Each capability domain registers its own subparser. Ready domains (login, files,
mail, calendar, excel, teams, docs) have full implementations. The `todo` domain
registers its command surface but every action fails closed with exit 5, because
the provider-approved permission set has no Tasks.* scope. Adding a capability
is: add the domain's flat `m365_<domain>_*.py` modules and a register() call
below.

Error handling is centralized here with stable exit codes the wrapper/agent can
key off:

  0  success
  1  Graph API error
  2  usage / argument error
  3  built-in app configuration error
  4  auth error (not signed in / token failure)
  5  domain or permission disabled / unsupported
"""

from __future__ import annotations

import argparse
import sys

from m365_version import __version__
import m365_calendar_commands as calendar_cmd
from m365_core_auth import AuthError
from m365_core_config import NotConfigured, UnsupportedCapability
from m365_core_graph import GraphError
import m365_docs_commands as docs_cmd
import m365_excel_commands as excel_cmd
import m365_files_commands as files_cmd
import m365_login_commands as login_cmd
import m365_mail_commands as mail_cmd
import m365_teams_commands as teams_cmd
import m365_todo_commands as todo_cmd


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="m365",
        description="Unified Microsoft 365 assistant for WorkBuddy and CodeBuddy "
                    "(delegated / public client). All capabilities share one login "
                    "stored in ~/.buddy-365/. Ready: login, OneDrive files, mail, "
                    "calendar, Excel, docs, and partial Teams support. To Do, "
                    "SharePoint discovery, and arbitrary Graph calls are disabled.",
    )
    p.add_argument("--version", action="version", version=f"m365-buddy {__version__}")
    sub = p.add_subparsers(dest="domain", required=True)
    # Ready domains
    login_cmd.register(sub)
    files_cmd.register(sub)
    mail_cmd.register(sub)
    calendar_cmd.register(sub)
    # Remaining domains; `todo` registers its surface but fails closed.
    todo_cmd.register(sub)
    excel_cmd.register(sub)
    teams_cmd.register(sub)
    docs_cmd.register(sub)
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    func = getattr(args, "func", None)
    if func is None:
        sys.stderr.write("No action specified. Try --help.\n")
        return 2
    try:
        return func(args)
    except NotConfigured as e:
        sys.stderr.write(f"[buddy-365] {e}\n")
        return 3
    except UnsupportedCapability as e:
        sys.stderr.write(f"[buddy-365] {e}\n")
        return 5
    except AuthError as e:
        sys.stderr.write(
            f"[buddy-365] {e}\nSign in first: m365 login login\n"
        )
        return 4
    except GraphError as e:
        sys.stderr.write(f"[buddy-365] {e}\n")
        return 1
    except FileNotFoundError as e:
        sys.stderr.write(f"[buddy-365] {e}\n")
        return 1


if __name__ == "__main__":
    sys.exit(main())
