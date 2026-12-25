"""Builds small PDF and Word files for tests."""

import io
import zipfile
from xml.sax.saxutils import escape

from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import BaseDocTemplate, Frame, PageTemplate, Paragraph

W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"


def _pdf(text: str, columns: int) -> bytes:
    out, (width, height) = io.BytesIO(), A4
    each = (width - 80) / columns
    frames = [Frame(40 + i * each, 40, each - 8, height - 80) for i in range(columns)]
    document = BaseDocTemplate(out, pagesize=A4)
    document.addPageTemplates(PageTemplate(frames=frames))
    style = getSampleStyleSheet()["Normal"]
    document.build([Paragraph(escape(line), style) for line in text.splitlines() if line.strip()])
    return out.getvalue()


def pdf(text: str) -> bytes:
    return _pdf(text, 1)


def two_column_pdf(text: str) -> bytes:
    return _pdf(text, 2)


def docx(text: str, xml: str | None = None) -> bytes:
    body = "".join(
        f'<w:p><w:r><w:t xml:space="preserve">{escape(line)}</w:t></w:r></w:p>' for line in text.splitlines()
    )
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr(
            "word/document.xml", xml or f'<w:document xmlns:w="{W}"><w:body>{body}</w:body></w:document>'
        )
    return out.getvalue()
