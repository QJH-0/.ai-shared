# Default output folder for new files

When the assistant creates a new file and the user does not specify a Microsoft
365 destination, upload it to the user's OneDrive folder:

```text
/Tencent Buddy File/
```

Create the folder automatically if it does not exist.

This rule is only for new generated files. If the task modifies an existing
OneDrive file, keep the file in its original location and upload the edited
content back over that selected item unless the user requests a copy or a
different destination. SharePoint destinations are disabled.

## Commands

```bash
m365 files output ensure
m365 files output upload --file ./report.docx
m365 files output upload --file ./report.docx --name "Weekly Report.docx"
```

Behavior:

- `output ensure` creates `/Tencent Buddy File/` in the user's OneDrive root if
  it is missing.
- `output upload` uploads a local generated file into that folder.
- Upload conflict behavior defaults to `rename` to avoid overwriting existing
  files. Use `--conflict replace` only when the user explicitly asked to replace
  a generated output with the same name.
- This is not a cache, search index, or file-discovery mechanism.
