"""m365_version — Version marker for the unified Microsoft 365 CLI (m365-buddy).

The CLI ships as a flat set of modules inside `scripts/` (no subdirectories).
Module names encode what used to be the package layout:

  m365_cli.py            top-level argparse router (`python m365_cli.py ...`)
  m365_core_config.py    fixed Entra application IDs + shared runtime state dir
  m365_core_auth.py      MSAL public-client delegated auth + shared token cache
  m365_core_graph.py     resilient Microsoft Graph HTTP layer (retry/paging/SSRF)
  m365_core_output.py    stdout JSON / stderr progress helpers
  m365_<domain>_*.py     one domain per prefix: login, files, mail, calendar,
                         teams, excel, docs, todo

Shared infrastructure (`m365_core_*`) is reused by every domain.
"""

__version__ = "0.1.0"
