"""m365_core_auth.py — Delegated auth for Microsoft Graph via an MSAL *public client*.

No client secret and no certificate: this is a public client that signs in as
the user (PKCE) via an interactive browser login, and keeps a persistent on-disk
token cache so later runs renew silently through the refresh token
(`offline_access`). Delegated means the agent never exceeds the user's own
permissions — a clean, explainable security boundary.

The token cache is shared (see core.config), so once the user logs in, every
capability (files, mail, teams, ...) reuses the same session.
"""

from __future__ import annotations

import sys

import m365_core_config as config

_RESERVED_SCOPES = {"offline_access", "openid", "profile"}


class AuthError(Exception):
    """Raised when a token could not be obtained."""


def _load_cache():
    from msal import SerializableTokenCache

    cache = SerializableTokenCache()
    cp = config.cache_path()
    if cp.exists():
        try:
            cache.deserialize(cp.read_text())
        except OSError:
            pass
    return cache


def _save_cache(cache) -> None:
    if getattr(cache, "has_state_changed", False):
        sd = config.state_dir()
        sd.mkdir(parents=True, exist_ok=True)
        cp = config.cache_path()
        cp.write_text(cache.serialize())
        try:
            import os

            os.chmod(cp, 0o600)
        except OSError:
            pass


def _build_app(cache):
    import msal

    cfg = config.require_config()
    app = msal.PublicClientApplication(
        cfg["client_id"], authority=cfg["authority"], token_cache=cache
    )
    return app, cfg


def _clear_all_accounts(app) -> int:
    """Remove every account currently held in the MSAL cache. Returns count removed.

    This is the single source of truth for "no stale account left behind" —
    both logout and login-as-a-switch rely on it so an old account can never
    linger and get silently reused after the user asked to sign out or pick a
    different account.
    """
    accounts = app.get_accounts()
    for account in accounts:
        app.remove_account(account)
    return len(accounts)


def get_token(
    scopes: list[str] | None = None,
    *,
    allow_interactive: bool = True,
    allow_incremental_consent: bool = False,
    use_device_code: bool = False,
) -> str:
    """Return a delegated Graph access token.

    Preference order:
      1. Silent (cached refresh token) — no interaction.
      2. Interactive browser login (opens the default browser; loopback catches
         the code at http://localhost on an auto-picked port).
      3. Device-code flow (use_device_code=True, or automatically when no
         browser can be opened) — ideal for headless / remote sessions.
    """
    cache = _load_cache()
    app, cfg = _build_app(cache)
    scopes = _token_scopes(scopes or cfg["scopes"])

    result = None
    accounts = app.get_accounts()
    if len(accounts) > 1:
        # Self-heal a cache left over from before the single-account-at-a-time
        # fix (or from an interrupted switch): keep only the most recently
        # added account so callers never get silently pinned to a stale one.
        stale = accounts[:-1]
        for account in stale:
            app.remove_account(account)
        accounts = app.get_accounts()
    if accounts:
        result = app.acquire_token_silent(scopes, account=accounts[0])

    if not result:
        # Normal commands require an existing signed-in account, but may open
        # the browser once when that account has not yet consented to the
        # command's narrow scope subset. This preserves the explicit login
        # workflow without front-loading every permission at sign-in.
        can_prompt = allow_interactive or bool(accounts and allow_incremental_consent)
        if not can_prompt:
            _save_cache(cache)
            raise AuthError(
                "No cached credentials for the requested permission and "
                "interactive login is disabled. Run `m365 login login` once "
                "to sign in."
            )
        if use_device_code:
            result = _device_code_login(app, scopes)
        else:
            try:
                result = app.acquire_token_interactive(scopes, prompt="select_account")
            except Exception as e:  # no browser on a server, etc.
                sys.stderr.write(
                    f"[buddy-365] Browser login unavailable ({e}); "
                    "falling back to device-code flow.\n"
                )
                result = _device_code_login(app, scopes)

    _save_cache(cache)

    if not result or "access_token" not in result:
        err = (result or {}).get("error_description") or (result or {}).get("error") or result
        raise AuthError(f"Failed to obtain access token: {err}")
    return result["access_token"]


def _token_scopes(scopes: list[str]) -> list[str]:
    """Return allow-listed scopes safe for MSAL token acquisition APIs."""
    validated = config.validate_scopes(scopes)
    cleaned = [scope for scope in validated if scope not in _RESERVED_SCOPES]
    if not cleaned:
        raise AuthError("No usable Microsoft 365 scopes after filtering reserved scopes.")
    return cleaned


def _device_code_login(app, scopes: list[str]) -> dict:
    flow = app.initiate_device_flow(scopes=scopes)
    if "user_code" not in flow:
        raise AuthError(f"Failed to start device-code flow: {flow}")
    sys.stderr.write("\n" + flow["message"] + "\n\n")
    sys.stderr.flush()
    return app.acquire_token_by_device_flow(flow)


def logout() -> bool:
    """Sign out completely: drop every MSAL account plus the on-disk cache file.

    Returns True if there was anything to remove (an account and/or a cache
    file). Clearing accounts through MSAL first (not just deleting the file)
    is what makes this reliable — some MSAL cache-serialization edge cases
    otherwise left an account resolvable in memory even after the backing
    file was gone, which is what caused "logout doesn't stick" / the next
    `login` silently reusing the old account instead of prompting a switch.
    """
    removed_accounts = 0
    cp = config.cache_path()
    if cp.exists():
        try:
            cache = _load_cache()
            app, _cfg = _build_app(cache)
            removed_accounts = _clear_all_accounts(app)
        except Exception:
            # Config/cache may be corrupt; fall through to the hard file
            # removal below regardless, since that alone still signs the
            # user out.
            pass
        try:
            cp.unlink()
        except PermissionError:
            import os
            import stat

            os.chmod(cp, stat.S_IWUSR | stat.S_IRUSR)
            cp.unlink()
        return True
    return removed_accounts > 0


def switch_account(scopes: list[str] | None = None, *, use_device_code: bool = False) -> dict:
    """Sign in as a different (or the same, freshly-chosen) account.

    Unlike a plain silent-first `get_token`, this always clears every account
    already in the cache *before* prompting, so the interactive/device-code
    login that follows can never be short-circuited back to whichever account
    happened to be cached. This is the fix for the "switching accounts is
    buggy" report: previously `login login` went through the normal
    get_token() silent-first path, which could keep re-using the previously
    cached account (or, once a second account got merged into the same cache,
    pick one arbitrarily) instead of honoring an explicit request to sign in
    as someone else.
    """
    cache = _load_cache()
    app, cfg = _build_app(cache)
    _clear_all_accounts(app)
    _save_cache(cache)  # persist the cleared state even if login below fails

    scopes = _token_scopes(scopes or cfg["scopes"])
    if use_device_code:
        result = _device_code_login(app, scopes)
    else:
        try:
            result = app.acquire_token_interactive(scopes, prompt="select_account")
        except Exception as e:  # no browser on a server, etc.
            sys.stderr.write(
                f"[buddy-365] Browser login unavailable ({e}); "
                "falling back to device-code flow.\n"
            )
            result = _device_code_login(app, scopes)

    _save_cache(cache)

    if not result or "access_token" not in result:
        err = (result or {}).get("error_description") or (result or {}).get("error") or result
        raise AuthError(f"Failed to obtain access token: {err}")
    return result
