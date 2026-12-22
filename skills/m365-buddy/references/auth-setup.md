# One-time Entra (Azure AD) app registration

This skill uses **delegated auth via a public client** — the agent acts as the
signed-in user, with no client secret or certificate to store. An administrator
registers the app once; after that each employee just signs in once. The
application/client ID is fixed in `scripts/m365_core_config.py`. There is no
fixed tenant ID: the app is registered for any Entra tenant plus personal
Microsoft accounts, and the CLI authenticates against the `common` authority.
The target tenant is selected by the signed-in account.

## Admin steps (do once, in the tenant)

At [entra.microsoft.com](https://entra.microsoft.com) as an admin:

1. **Identity → Applications → App registrations → New registration**
   - Name: e.g. `AI-Agent-M365-Skill`
   - Supported account types: **Accounts in any organizational directory and
     personal accounts (e.g. Skype, Xbox)**
   - Redirect URI: leave empty for now
2. Confirm the app registration matches the fixed IDs in the bundled Python
   code.
3. **Authentication → Add a platform → Mobile and desktop applications**
   - Redirect URI: **`http://localhost`** (no port — desktop allows any local
     port, which avoids port-in-use problems across machines)
   - Advanced settings → **Allow public client flows = Yes**
4. **API permissions → Add a permission → Microsoft Graph → Delegated
   permissions**, configure exactly the provider-approved scopes listed in
   `SKILL.md`. The CLI only requests the subset needed by the command being run.
   Do not add `Sites.*`, `Tasks.*`, `Team.ReadBasic.All`, or
   `ChannelMessage.Read.All`; those capabilities are intentionally disabled.
5. Grant consent in each customer tenant only when that tenant's policy requires
   administrator approval. Consent granted in the provider's tenant does not
   carry over to another tenant.

## User steps (once per person / machine)

```bash
m365 login login          # opens the browser; sign in + MFA
m365 login whoami         # confirms the session
```

The token cache lives in `~/.buddy-365/msal_token_cache.bin` and is reused by
every capability. Access tokens last ~1h and renew silently via the refresh
token (~90 days). Re-login is only needed after password change/reset or ~90
days of inactivity. Initial login requests only `User.Read`; the first use of a
domain can open an incremental consent prompt for that domain's approved scope
subset.

### Switching accounts / signing out

`m365 login login` always clears any account already cached *before* opening
the browser or device-code prompt, so re-running it is the supported way to
switch accounts — it will not silently reuse whichever account happened to be
cached. `m365 login logout` removes the account from MSAL plus the on-disk
cache file, for a clean sign-out with nothing left behind.

## Gotchas
- Redirect URI must be exactly `http://localhost` (loopback HTTP is fine for
  public desktop clients). `localhost` and `127.0.0.1` are different strings.
- Excel workbook APIs require a compatible `.xlsx` file in OneDrive. Personal
  accounts can sign in and use supported consumer OneDrive workbook endpoints.
- Headless/remote box with no browser? Use `m365 login login --device-code`.
