# Microsoft File Picker — disabled

`m365 files pick` is intentionally disabled.

Microsoft File Picker v8 can request a SharePoint-resource token such as
`https://<tenant>-my.sharepoint.com/.default`. That resource scope is outside
the provider-approved 29 Microsoft Graph delegated permissions, so the Skill
must not request it.

Use the supported OneDrive discovery flow instead:

1. Inspect a user-provided path with `files stat` or `files list`.
2. Check the OneDrive root once.
3. Check `/Tencent Buddy File/` once.
4. Use `files search`, `recent`, or `shared-with-me` when appropriate.
5. If several candidates remain, ask for the exact OneDrive path or item ID.

Do not re-enable the picker unless the provider explicitly adds and approves
the additional resource permission, updates the hard allow-list, and retests
the consent flow for both work/school and personal Microsoft accounts.
