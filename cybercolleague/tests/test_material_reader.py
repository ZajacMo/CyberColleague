"""Tests for pluggable material readers."""

from __future__ import annotations

import sys
from types import SimpleNamespace

from cybercolleague.context import (
    ContextItem,
    ContextRole,
    ContextSource,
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
