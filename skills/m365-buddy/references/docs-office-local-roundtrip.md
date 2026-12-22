# Office and PDF local round-trip reference

This guide adapts patterns from Anthropic's `docx`, `pptx`, `xlsx`, and `pdf`
skills for Microsoft 365 files.

Source reference:
`https://github.com/anthropics/skills/tree/main/skills`

Reviewed revision: `9d2f1ae187231d8199c64b5b762e1bdf2244733d`

## Core policy

Microsoft Graph is the system of record for file storage, identity, sharing, and
permissions. Local libraries and specialized document skills are responsible for
content-level document work when Graph does not provide a safe native content API.

Use this sequence for Word, PowerPoint, complex Excel, and PDF operations:

1. Resolve the file with `m365 files` discovery.
2. Download the exact item to a temporary local workdir.
3. Apply format-specific local edits.
4. Validate the artifact locally.
5. Upload back to the original item with conflict behavior `replace`, unless the
   user asks for a copy or another destination.

Do not build persistent local indexes of user files. Do not store downloaded user
content outside the active task workdir.

## Format decisions

| Format | Preferred path | Local fallback or primary local path |
|---|---|---|
| `.xlsx` | Graph workbook APIs for simple worksheet/range/session operations. | `pandas`, `openpyxl`, and LibreOffice recalculation for complex transformations, charts, formatting, pivots, unsupported features, or API failures. |
| `.docx` | No Graph content API for rich Word edits. | Local generation/editing, initially with `python-docx`; use OOXML unpack/edit/repack for advanced operations later. |
| `.pptx` | No Graph content API for rich PowerPoint edits. | Local generation/editing, initially with `python-pptx`; use OOXML/template-aware editing and visual QA for advanced operations later. |
| `.pdf` | Graph file-level operations only. | Local PDF processing with libraries such as `pypdf`, `pdfplumber`, and `reportlab`; upload a new or replaced PDF as requested. |

## Validation requirements

Before uploading a locally edited artifact:

- Confirm the output file exists and has the expected extension.
- Keep the original file untouched until the replacement artifact is complete.
- For `.docx` and `.pptx`, ensure the archive can be opened or unpacked.
- For `.pptx`, extract text and render thumbnails when tooling is available.
- For `.xlsx`, recalculate formulas when formulas were changed and check for
  formula errors such as `#REF!`, `#DIV/0!`, `#VALUE!`, and `#NAME?`.
- For `.pdf`, verify page count and render sample pages when visual layout
  matters.

## Implemented `m365 docs` scope

The `docs` domain provides the Microsoft 365 wrapper and common local operations:

- `generate-docx`: create a Word document locally, validate it, upload to the
  default output folder when no destination is specified.
- `edit-docx`: download an existing `.docx`, apply text replacement or appended
  text, validate, and upload back to the original item.
- `generate-pptx`: create a deck locally, validate it, upload to the default
  output folder when no destination is specified.
- `edit-pptx`: download an existing `.pptx`, apply text replacement or appended
  slides, validate, and upload back to the original item.

For complex edits such as comments, tracked changes, deep template operations,
visual QA, charts, animations, embedded objects, or complex OOXML surgery, the
assistant should use the specialized `docx` or `pptx` skill against the downloaded
local file, then upload the finished artifact back through `m365 docs` or
`m365 files`.

## Dependency guidance

Only add dependencies when the implemented command needs them. Candidate first
slice:

- `python-docx` for Word generation and simple edits.
- `python-pptx` for PowerPoint generation and simple edits.
- `pypdf`, `pdfplumber`, and `reportlab` only if a PDF command is introduced.
- `openpyxl` and `pandas` only for local Excel fallback commands beyond current
  native Graph range support.

Do not install into system Python. Keep dependency installation inside the
existing `buddy-365` bootstrap flow.
