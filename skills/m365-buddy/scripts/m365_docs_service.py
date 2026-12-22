"""Local Word and PowerPoint generation/editing helpers."""

from __future__ import annotations

import re
import zipfile
from pathlib import Path
from typing import Iterable

DOCX_SUFFIX = ".docx"
PPTX_SUFFIX = ".pptx"


def default_name(title: str, suffix: str) -> str:
    stem = re.sub(r"[^A-Za-z0-9._-]+", "-", title.strip()).strip(".-_").lower()
    return (stem or "document")[:80] + suffix


def create_docx(
    output: str,
    *,
    title: str,
    body: str | None = None,
    headings: list[str] | None = None,
    bullets: list[str] | None = None,
) -> dict:
    from docx import Document

    out = _prepare_output(output, DOCX_SUFFIX)
    doc = Document()
    doc.add_heading(title, level=0)
    _add_docx_paragraphs(doc, body)
    for heading in headings or []:
        doc.add_heading(heading, level=1)
    if bullets:
        for bullet in bullets:
            doc.add_paragraph(bullet, style="List Bullet")
    doc.save(out)
    return _artifact_result(out, DOCX_SUFFIX)


def edit_docx(
    source: str,
    output: str,
    *,
    replacements: dict[str, str] | None = None,
    append_text: str | None = None,
) -> dict:
    from docx import Document

    src = _require_input(source, DOCX_SUFFIX)
    out = _prepare_output(output, DOCX_SUFFIX)
    doc = Document(src)
    changes = 0
    for old, new in (replacements or {}).items():
        changes += _replace_docx_text(doc, old, new)
    if append_text:
        _add_docx_paragraphs(doc, append_text)
        changes += 1
    if changes == 0:
        raise ValueError("No document changes were requested or applied.")
    doc.save(out)
    result = _artifact_result(out, DOCX_SUFFIX)
    result["changes"] = changes
    return result


def create_pptx(
    output: str,
    *,
    title: str,
    subtitle: str | None = None,
    slides: list[tuple[str, str]] | None = None,
) -> dict:
    from pptx import Presentation

    out = _prepare_output(output, PPTX_SUFFIX)
    deck = Presentation()
    title_slide = deck.slides.add_slide(deck.slide_layouts[0])
    title_slide.shapes.title.text = title
    if len(title_slide.placeholders) > 1 and subtitle:
        title_slide.placeholders[1].text = subtitle
    for slide_title, body in slides or []:
        _append_content_slide(deck, slide_title, body)
    deck.save(out)
    return _artifact_result(out, PPTX_SUFFIX)


def edit_pptx(
    source: str,
    output: str,
    *,
    replacements: dict[str, str] | None = None,
    append_slides: list[tuple[str, str]] | None = None,
) -> dict:
    from pptx import Presentation

    src = _require_input(source, PPTX_SUFFIX)
    out = _prepare_output(output, PPTX_SUFFIX)
    deck = Presentation(src)
    changes = 0
    for old, new in (replacements or {}).items():
        changes += _replace_pptx_text(deck, old, new)
    for slide_title, body in append_slides or []:
        _append_content_slide(deck, slide_title, body)
        changes += 1
    if changes == 0:
        raise ValueError("No presentation changes were requested or applied.")
    deck.save(out)
    result = _artifact_result(out, PPTX_SUFFIX)
    result["changes"] = changes
    return result


def parse_slides(values: Iterable[str] | None) -> list[tuple[str, str]]:
    slides: list[tuple[str, str]] = []
    for value in values or []:
        title, sep, body = value.partition("|")
        if not sep or not title.strip():
            raise ValueError("Slide values must use 'Title|Body'.")
        slides.append((title.strip(), body.strip()))
    return slides


def _add_docx_paragraphs(doc, text: str | None) -> None:
    for paragraph in _paragraphs(text):
        doc.add_paragraph(paragraph)


def _paragraphs(text: str | None) -> list[str]:
    if not text:
        return []
    return [part.strip() for part in text.splitlines() if part.strip()]


def _replace_docx_text(doc, old: str, new: str) -> int:
    count = 0
    for paragraph in list(doc.paragraphs) + list(_table_paragraphs(doc.tables)):
        if old in paragraph.text:
            _set_paragraph_text(paragraph, paragraph.text.replace(old, new))
            count += 1
    return count


def _table_paragraphs(tables) -> Iterable:
    for table in tables:
        for row in table.rows:
            for cell in row.cells:
                yield from cell.paragraphs
                yield from _table_paragraphs(cell.tables)


def _set_paragraph_text(paragraph, text: str) -> None:
    if not paragraph.runs:
        paragraph.add_run(text)
        return
    paragraph.runs[0].text = text
    for run in paragraph.runs[1:]:
        run.text = ""


def _append_content_slide(deck, title: str, body: str) -> None:
    slide = deck.slides.add_slide(deck.slide_layouts[1])
    slide.shapes.title.text = title
    placeholder = slide.placeholders[1]
    placeholder.text = body


def _replace_pptx_text(deck, old: str, new: str) -> int:
    count = 0
    for slide in deck.slides:
        for shape in slide.shapes:
            if not getattr(shape, "has_text_frame", False):
                continue
            if old in shape.text:
                shape.text = shape.text.replace(old, new)
                count += 1
    return count


def _artifact_result(path: Path, suffix: str) -> dict:
    validation = _validate_ooxml(str(path), suffix, _required_part(suffix))
    return {
        "localFile": str(path),
        "bytes": path.stat().st_size,
        "validated": validation,
    }


def _validate_ooxml(path: str, suffix: str, required_part: str) -> dict:
    file = _require_input(path, suffix)
    with zipfile.ZipFile(file) as archive:
        bad = archive.testzip()
        if bad:
            raise ValueError(f"Invalid Office archive member: {bad}")
        names = set(archive.namelist())
    if required_part not in names:
        raise ValueError(f"Missing required Office part: {required_part}")
    return {"format": suffix.lstrip("."), "zip": True, "requiredPart": required_part}


def _required_part(suffix: str) -> str:
    if suffix == DOCX_SUFFIX:
        return "word/document.xml"
    if suffix == PPTX_SUFFIX:
        return "ppt/presentation.xml"
    raise ValueError(f"Unsupported Office suffix: {suffix}")


def _require_input(path: str, suffix: str) -> Path:
    file = Path(path).expanduser().resolve()
    if not file.is_file():
        raise FileNotFoundError(f"Local file not found: {file}")
    if file.suffix.lower() != suffix:
        raise ValueError(f"Expected a {suffix} file: {file}")
    return file


def _prepare_output(path: str, suffix: str) -> Path:
    out = Path(path).expanduser().resolve()
    if out.suffix.lower() != suffix:
        raise ValueError(f"Output path must end with {suffix}: {out}")
    out.parent.mkdir(parents=True, exist_ok=True)
    return out
