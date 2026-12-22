# Location-aware file discovery

Use this workflow when the user asks to find, open, read, edit, or share an
existing OneDrive file. SharePoint site discovery is disabled because no
`Sites.*` permission is configured.

## Resolution order

1. **Use the location the user gave.**
   - If the user gives an exact OneDrive path, run `files stat` or `files list`
     against that path.
   - If the user gives a SharePoint site or library, report that this Skill does
     not support it and do not guess another drive.
   - If the file is found, use that item directly.

2. **If the specified location does not contain the file, try OneDrive root.**
   - Run one non-recursive `files list --limit ...` against the user's OneDrive
     root.
   - Look for exact or close name matches in that one level only.

3. **Then try the default output folder.**
   - Run one non-recursive `files list --path "Tencent Buddy File" --limit ...`.
   - Look for exact or close name matches in that one level only.

4. **Stop safely when the result is ambiguous.**
   - The Microsoft picker is disabled because it requests a SharePoint resource
     scope outside the approved Graph list.
   - Ask the user for an exact OneDrive path or item ID.

## Boundaries

- Do not recursively walk OneDrive trees by default.
- Do not build or consult a local cache/index for discovery.
- Do not guess across SharePoint sites. Use OneDrive root and
  `/Tencent Buddy File/`, then ask for an exact path or item ID.
- When several plausible matches appear, ask the user to choose before reading,
  editing, deleting, or sharing.
