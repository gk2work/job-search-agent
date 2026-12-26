"""Turns an uploaded CV into plain text. Files are untrusted, so sizes are checked first."""

from __future__ import annotations

import io
import re
import zipfile
from xml.etree import ElementTree

import pypdfium2 as pdfium

MAX_BYTES = 4 * 1024 * 1024  # Vercel accepts requests up to 4.5 MB
MAX_PAGES = 12
MAX_XML_BYTES = 20 * 1024 * 1024
MAX_CHARS = 60_000
MIN_CHARS = 200

_W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
_FALLBACK = "{http://schemas.openxmlformats.org/markup-compatibility/2006}Fallback"


class UnreadableCV(Exception):
    """The message is written for the person who uploaded the file."""


def read_cv(data: bytes) -> str:
    if len(data) > MAX_BYTES:
        raise UnreadableCV("This file is larger than 4 MB. Please upload a smaller one.")
    if data.startswith(b"%PDF"):
        text = _read_pdf(data)
    elif data.startswith(b"PK"):
        text = _read_docx(data)
    elif data.startswith(b"\xd0\xcf\x11\xe0"):
        raise UnreadableCV("This is an older Word file (.doc). Please save it as .docx or PDF.")
    else:
        raise UnreadableCV("Please upload a PDF or a Word file (.docx).")
    text = _tidy(text)
    if len(text) < MIN_CHARS:
        raise UnreadableCV(
            "We found almost no text in this file. It may be a scan or a picture. "
            "Please upload the version you exported from Word or another editor."
        )
    return text


def _tidy(text: str) -> str:
    text = text.replace("\r", "\n").replace("\x00", "")
    # PDFium marks a dash at the end of a line with U+FFFE: either a split word or a real dash.
    text = re.sub(r"(?<=[a-z])\ufffe\s*\n(?=[a-z])", "", text).replace("\ufffe", "-")
    text = re.sub(r"[\uffff\u200b\ufeff\u00ad]", "", text)
    lines = (re.sub(r"[ \u00a0\u2000-\u200a]", " ", line).strip() for line in text.split("\n"))
    return "\n".join(line for line in lines if line)[:MAX_CHARS]


def _read_pdf(data: bytes) -> str:
    try:
        document = pdfium.PdfDocument(data)
    except pdfium.PdfiumError as exc:
        if "password" in str(exc).lower():
            raise UnreadableCV("This PDF has a password. Please upload one without it.") from exc
        raise UnreadableCV("This PDF could not be opened. Please export it again.") from exc
    try:
        if len(document) > MAX_PAGES:
            raise UnreadableCV(f"This PDF has more than {MAX_PAGES} pages. Please upload only your CV.")
        pages = []
        for page in document:
            text_page = page.get_textpage()
            pages.append(text_page.get_text_bounded())
            text_page.close()
            page.close()
        return "\n".join(pages)
    finally:
        document.close()


def _read_docx(data: bytes) -> str:
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive, archive.open("word/document.xml") as part:
            xml = part.read(MAX_XML_BYTES + 1)
    except (KeyError, zipfile.BadZipFile, RuntimeError, NotImplementedError, OSError) as exc:
        raise UnreadableCV("This Word file could not be opened. Please save it again or use PDF.") from exc
    if len(xml) > MAX_XML_BYTES or b"<!DOCTYPE" in xml or b"<!ENTITY" in xml:
        raise UnreadableCV("This Word file could not be read safely. Please upload a PDF.")
    try:
        root = ElementTree.fromstring(xml)
    except ElementTree.ParseError as exc:
        raise UnreadableCV("This Word file is damaged. Please save it again or use PDF.") from exc

    lines: list[str] = []

    def walk(node: ElementTree.Element, out: list[str]) -> None:
        for child in node:
            if child.tag == _FALLBACK:
                continue  # repeats the text of a text box for old versions of Word
            if child.tag == _W + "p":
                paragraph: list[str] = []
                walk(child, paragraph)
                lines.append("".join(paragraph))
            elif child.tag == _W + "t":
                out.append(child.text or "")
            elif child.tag == _W + "tab":
                out.append("\t")
            elif child.tag in (_W + "br", _W + "cr"):
                out.append("\n")
            else:
                walk(child, out)

    walk(root, [])
    return "\n".join(lines)
