"""Tests for pluggable material readers."""

from __future__ import annotations

import sys
from types import SimpleNamespace
from zipfile import ZipFile

from cybercolleague.context import (
    ContextItem,
    ContextRole,
    ContextSource,
    OfficeArchiveReader,
    PdfReader,
    TextFileReader,
    WebpageReader,
    read_material,
)


def test_text_file_reader_reads_local_code(tmp_path):
    """Test TextFileReader reads a local text/code file."""
    path = tmp_path / "example.py"
    path.write_text("def answer():\n    return 42\n", encoding="utf-8")
    item = ContextItem(
        source=ContextSource.CODE,
        role=ContextRole.REFERENCE,
        content="glance",
        uri_or_path=str(path),
    )

    result = TextFileReader().read(item)

    assert result.ok is True
    assert "def answer" in result.text


def test_office_reader_extracts_docx_paragraphs(tmp_path):
    path = tmp_path / "notes.docx"
    with ZipFile(path, "w") as archive:
        archive.writestr(
            "word/document.xml",
            '<w:document xmlns:w="urn:w"><w:body><w:p><w:r><w:t>Research goal</w:t>'
            "</w:r></w:p><w:p><w:r><w:t>Validate the result</w:t></w:r></w:p>"
            "</w:body></w:document>",
        )
    item = ContextItem(
        source=ContextSource.DOCUMENT,
        role=ContextRole.REFERENCE,
        content="glance",
        uri_or_path=str(path),
    )

    result = OfficeArchiveReader().read(item)

    assert result.ok is True
    assert result.text == "Research goal\nValidate the result"


def test_office_reader_extracts_xlsx_rows(tmp_path):
    path = tmp_path / "metrics.xlsx"
    with ZipFile(path, "w") as archive:
        archive.writestr(
            "xl/sharedStrings.xml",
            '<sst xmlns="urn:x"><si><t>Metric</t></si><si><t>Accuracy</t></si></sst>',
        )
        archive.writestr(
            "xl/worksheets/sheet1.xml",
            '<worksheet xmlns="urn:x"><sheetData><row><c t="s"><v>0</v></c>'
            '<c t="s"><v>1</v></c></row><row><c><v>test</v></c><c><v>0.97</v></c>'
            "</row></sheetData></worksheet>",
        )
    item = ContextItem(
        source=ContextSource.SPREADSHEET,
        role=ContextRole.REFERENCE,
        content="glance",
        uri_or_path=str(path),
    )

    result = OfficeArchiveReader().read(item)

    assert result.ok is True
    assert "Metric\tAccuracy" in result.text
    assert "test\t0.97" in result.text


def test_office_reader_extracts_pptx_slides_in_order(tmp_path):
    path = tmp_path / "briefing.pptx"
    with ZipFile(path, "w") as archive:
        archive.writestr(
            "ppt/slides/slide10.xml",
            '<p:sld xmlns:p="urn:p" xmlns:a="urn:a"><a:t>Final slide</a:t></p:sld>',
        )
        archive.writestr(
            "ppt/slides/slide2.xml",
            '<p:sld xmlns:p="urn:p" xmlns:a="urn:a"><a:t>Second slide</a:t></p:sld>',
        )
    item = ContextItem(
        source=ContextSource.PRESENTATION,
        role=ContextRole.REFERENCE,
        content="glance",
        uri_or_path=str(path),
    )

    result = OfficeArchiveReader().read(item)

    assert result.ok is True
    assert result.text.index("Second slide") < result.text.index("Final slide")


def test_pdf_reader_missing_dependency_degrades(monkeypatch, tmp_path):
    """Test PdfReader does not raise when pypdf is unavailable."""
    path = tmp_path / "paper.pdf"
    path.write_bytes(b"%PDF-1.4")
    monkeypatch.setitem(sys.modules, "pypdf", None)
    item = ContextItem(
        source=ContextSource.PDF,
        role=ContextRole.REFERENCE,
        content="glance",
        uri_or_path=str(path),
    )

    result = PdfReader().read(item)

    assert result.ok is False
    assert "PDF" in result.note


def test_pdf_reader_extracts_page_text(monkeypatch, tmp_path):
    path = tmp_path / "paper.pdf"
    path.write_bytes(b"%PDF-1.4")
    fake_reader = SimpleNamespace(
        pages=[
            SimpleNamespace(extract_text=lambda: "First page"),
            SimpleNamespace(extract_text=lambda: "Second page"),
        ]
    )
    monkeypatch.setitem(sys.modules, "pypdf", SimpleNamespace(PdfReader=lambda _: fake_reader))
    item = ContextItem(
        source=ContextSource.PDF,
        role=ContextRole.REFERENCE,
        content="glance",
        uri_or_path=str(path),
    )

    result = PdfReader().read(item)

    assert result.ok is True
    assert result.text == "First page\nSecond page"


def test_read_material_unsupported_source_degrades():
    """Test dispatch reports unsupported sources without raising."""
    item = ContextItem(
        source=ContextSource.USER_TEXT,
        role=ContextRole.REFERENCE,
        content="not a work material",
    )

    result = read_material(item, readers=[])

    assert result.ok is False
    assert "没有可用读取器" in result.note


def test_webpage_reader_fetches_and_strips_markup(monkeypatch):
    """Test WebpageReader uses a fake httpx module and strips tags."""

    class FakeResponse:
        text = "<html><style>.x{}</style><body><h1>Title</h1><script>x()</script><p>A &amp; B</p></body></html>"

        def raise_for_status(self):
            return None

    fake_httpx = SimpleNamespace(get=lambda *args, **kwargs: FakeResponse())
    monkeypatch.setitem(sys.modules, "httpx", fake_httpx)
    item = ContextItem(
        source=ContextSource.WEBPAGE,
        role=ContextRole.REFERENCE,
        content="glance",
        uri_or_path="https://example.test/page",
    )

    result = WebpageReader().read(item)

    assert result.ok is True
    assert "Title" in result.text
    assert "A & B" in result.text
    assert "script" not in result.text.lower()
