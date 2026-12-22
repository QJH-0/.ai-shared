"""m365_core_config.py — Shared state location and fixed app configuration.

Everything the whole skill family reuses lives under one directory,
`~/.buddy-365/` (override with BUDDY365_HOME):

  msal_token_cache.bin   MSAL serialized token cache (silent renewal)

The Entra application is fixed for this skill. Do not ask users for client,
object, or tenant IDs and do not read those IDs from environment variables.

The scope allow-list below mirrors the permissions configured on the provider's
multi-tenant application. Keeping the allow-list here prevents a command (or a
future code path) from silently requesting a permission that the provider did
not approve. Capability-specific scope groups are deliberately narrower than
the full allow-list so login can stay incremental and least-privileged.
"""

from __future__ import annotations

import os
from pathlib import Path


APPLICATION_CLIENT_ID = "6cc08727-cdd7-4229-a145-3e9da7ce8527"
# No fixed Directory (tenant) ID: this application accepts accounts from any
# Entra tenant and personal Microsoft accounts. `common` is required here;
# `organizations` would reject consumer Microsoft accounts before consent.
AUTHORITY_HOST = "https://login.microsoftonline.com/common"

# Exact delegated Microsoft Graph permissions configured on the provider app.
# Reserved OIDC scopes are retained for documentation but filtered before MSAL
# token acquisition because MSAL adds them as part of the sign-in protocol.
SUPPORTED_SCOPES = (
    "Acronym.Read.All",
    "Calendars.ReadBasic",
    "Calendars.ReadWrite",
    "Channel.ReadBasic.All",
    "ChannelMessage.Edit",
    "ChannelMessage.Read.All",
    "ChannelMessage.Send",
    "Chat.Create",
    "Chat.Read",
    "Chat.ReadBasic",
    "Chat.ReadWrite",
    "email",
    "Files.Read",
    "Files.Read.All",
    "Files.Read.Selected",
    "Files.ReadWrite",
    "Files.ReadWrite.All",
    "Files.ReadWrite.AppFolder",
    "Files.ReadWrite.Selected",
    "Mail.Read",
    "Mail.ReadBasic",
    "Mail.ReadWrite",
    "Mail.Send",
    "MailboxFolder.Read",
    "MailboxFolder.ReadWrite",
    "MailboxItem.Read",
    "offline_access",
    "openid",
    "profile",
    "Team.ReadBasic.All",
    "User.Read",
)

# Login only needs identity. Domains ask for their own subset when first used,
# which avoids making every user consent to every feature up front.
DEFAULT_SCOPES = ["User.Read"]

CAPABILITY_SCOPES = {
    "login": ("User.Read",),
    # The current app exposes OneDrive/file permissions but no Sites.* scope;
    # SharePoint site discovery/targeting is therefore disabled by the CLI.
    "files_read": ("Files.Read",),
    "files_read_all": ("Files.Read.All",),
    "files_write": ("Files.ReadWrite",),
    "excel": ("Files.ReadWrite",),
    "docs": ("Files.ReadWrite",),
    "mail_read": ("Mail.Read",),
    "mail_write": ("Mail.ReadWrite",),
    "mail_send": ("Mail.Send",),
    "calendar_read": ("Calendars.ReadBasic",),
    "calendar_write": ("Calendars.ReadWrite",),
    # The app has no Tasks.* permissions; the todo domain is disabled.
    "teams_list": ("Team.ReadBasic.All",),
    "teams_channels": ("Channel.ReadBasic.All",),
    "teams_read": ("ChannelMessage.Read.All",),
    "teams_post": ("ChannelMessage.Send",),
}
_RESERVED_SCOPES = {"offline_access", "openid", "profile"}


class UnsupportedCapability(Exception):
    """Raised when a command needs a permission outside the app allow-list."""


def scopes_for(capability: str) -> list[str]:
    """Return the approved delegated scopes for a ready capability."""
    try:
        return list(CAPABILITY_SCOPES[capability])
    except KeyError as exc:
        raise UnsupportedCapability(
            f"Capability {capability!r} is disabled because its permissions "
            "are not configured on the provider application."
        ) from exc


def validate_scopes(scopes: list[str]) -> list[str]:
    """Validate a requested scope list against the provider allow-list."""
    unknown = []
    cleaned: list[str] = []
    for scope in scopes:
        if scope in SUPPORTED_SCOPES:
            cleaned.append(scope)
            continue
        unknown.append(scope)
    if unknown:
        raise UnsupportedCapability(
            "Requested permission(s) are not configured for this Skill: "
            + ", ".join(sorted(set(unknown)))
        )
    return cleaned
def state_dir() -> Path:
    return Path(os.environ.get("BUDDY365_HOME") or (Path.home() / ".buddy-365"))


def cache_path() -> Path:
    return state_dir() / "msal_token_cache.bin"


class NotConfigured(Exception):
    """Raised only if the built-in application constants are accidentally removed."""


def load_config() -> dict:
    return {
        "client_id": APPLICATION_CLIENT_ID,
        "authority": AUTHORITY_HOST,
        "scopes": _effective_scopes(DEFAULT_SCOPES),
    }


def _effective_scopes(scopes: list[str]) -> list[str]:
    """MSAL rejects reserved scopes when passed explicitly; filter old configs."""
    return [scope for scope in validate_scopes(scopes) if scope not in _RESERVED_SCOPES]


def require_config() -> dict:
    cfg = load_config()
    if not cfg["client_id"] or not cfg["authority"]:
        raise NotConfigured(
            "Microsoft 365 built-in application configuration is incomplete."
        )
    return cfg
