"""Pluggable readers for deeply studying referenced work material."""

from __future__ import annotations

import re
import zipfile
from abc import ABC, abstractmethod
from dataclasses import dataclass
from pathlib import Path
from xml.etree import ElementTree

from .intake import ContextItem, ContextSource

MAX_MATERIAL_CHARS = 20_000
MAX_OFFICE_ARCHIVE_BYTES = 100 * 1024 * 1024


@dataclass
class ReadResult:
    """Result of reading a referenced material item."""

    text: str
    ok: bool
    note: str = ""


class MaterialReader(ABC):
    """Abstract reader for one kind of context material."""

    @abstractmethod
    def can_read(self, item: ContextItem) -> bool:
        """Return whether this reader supports the item."""

    @abstractmethod
    def read(self, item: ContextItem) -> ReadResult:
        """Read useful text from the item without raising on missing capability."""


class TextFileReader(MaterialReader):
    """Read local text/code files."""

    supported_sources = {
        ContextSource.CODE,
        ContextSource.DOCUMENT,
        ContextSource.FILE,
        ContextSource.OBSIDIAN,
        ContextSource.DATASET,
    }

    def can_read(self, item: ContextItem) -> bool:
        """Return whether this item is a local text-like file."""
        return item.source in self.supported_sources and bool(item.uri_or_path)

    def read(self, item: ContextItem) -> ReadResult:
        """Read a local text file with the existing file tool."""
        try:
            from cybercolleague.tools.file_tools import read_file

            text = read_file(item.uri_or_path)
        except Exception as exc:  # noqa: BLE001 - readers must degrade.
            return ReadResult(text="", ok=False, note=f"读取文本文件失败: {exc}")

        if text.startswith("Error:") or text.startswith("Error reading file:"):
            return ReadResult(text="", ok=False, note=text)
        text = _truncate(text)
        return ReadResult(text=text, ok=bool(text.strip()))


class OfficeArchiveReader(MaterialReader):
    """Extract useful text from modern Word, Excel, and PowerPoint files."""

    supported_suffixes = {".docx", ".xlsx", ".pptx"}

    def can_read(self, item: ContextItem) -> bool:
        suffix = Path(item.uri_or_path).suffix.lower()
        return bool(item.uri_or_path) and suffix in self.supported_suffixes

    def read(self, item: ContextItem) -> ReadResult:
        path = Path(item.uri_or_path)
        try:
            with zipfile.ZipFile(path) as archive:
                if sum(entry.file_size for entry in archive.infolist()) > MAX_OFFICE_ARCHIVE_BYTES:
                    return ReadResult(text="", ok=False, note="Office 文件解压后过大，已停止读取")
                suffix = path.suffix.lower()
                if suffix == ".docx":
                    text = _read_docx_archive(archive)
                elif suffix == ".xlsx":
                    text = _read_xlsx_archive(archive)
                else:
                    text = _read_pptx_archive(archive)
        except (OSError, zipfile.BadZipFile, ElementTree.ParseError, KeyError) as exc:
            return ReadResult(text="", ok=False, note=f"Office 文件读取失败: {exc}")

        text = _truncate(text)
        return ReadResult(
            text=text,
            ok=bool(text),
            note="" if text else "Office 文件中没有提取到可读文字",
        )


class PdfReader(MaterialReader):
    """Read PDF text when an optional PDF parser is installed."""

    def can_read(self, item: ContextItem) -> bool:
        """Return whether this item is a PDF."""
        return item.source == ContextSource.PDF and bool(item.uri_or_path)

    def read(self, item: ContextItem) -> ReadResult:
        """Extract PDF text with pypdf when available."""
        try:
            from pypdf import PdfReader as PyPdfReader  # type: ignore[import-not-found]
        except Exception:  # noqa: BLE001 - optional dependency.
            return ReadResult(
                text="",
                ok=False,
                note="未安装 PDF 解析库，可 pip install pypdf",
            )

        try:
            reader = PyPdfReader(item.uri_or_path)
            pages = []
            for page in reader.pages:
                pages.append(page.extract_text() or "")
            text = _truncate("\n".join(pages))
        except Exception as exc:  # noqa: BLE001 - bad PDFs should not break workflow.
            return ReadResult(text="", ok=False, note=f"PDF 读取失败: {exc}")
        return ReadResult(text=text, ok=bool(text.strip()))


class WebpageReader(MaterialReader):
    """Fetch a webpage and strip obvious markup to plain text."""

    def can_read(self, item: ContextItem) -> bool:
        """Return whether this item is a webpage URL."""
        return item.source == ContextSource.WEBPAGE and bool(item.uri_or_path)

    def read(self, item: ContextItem) -> ReadResult:
        """Fetch webpage text with optional httpx availability."""
        try:
            import httpx  # type: ignore[import-not-found]
        except Exception:  # noqa: BLE001 - optional at runtime.
            return ReadResult(text="", ok=False, note="未安装 HTTP 客户端 httpx，无法读取网页")

        try:
            response = httpx.get(item.uri_or_path, timeout=20.0, follow_redirects=True)
            response.raise_for_status()
            html = response.text
        except Exception as exc:  # noqa: BLE001 - network failures degrade.
            return ReadResult(text="", ok=False, note=f"网页读取失败: {exc}")

        text = _html_to_text(html)
        return ReadResult(text=_truncate(text), ok=bool(text.strip()))


class ImageReader(MaterialReader):
    """Describe local image files with a vision model."""

    def __init__(self, vision_model=None) -> None:
        self.vision_model = vision_model

    def can_read(self, item: ContextItem) -> bool:
        """Return whether this item is a local image path."""
        return item.source in {ContextSource.IMAGE, ContextSource.SCREEN} and bool(
            item.uri_or_path
        )

    def read(self, item: ContextItem) -> ReadResult:
        """Describe a local image, gracefully handling missing vision capability."""
        try:
            image_bytes = Path(item.uri_or_path).read_bytes()
        except OSError as exc:
            return ReadResult(text="", ok=False, note=f"图片读取失败: {exc}")

        vision_model = self.vision_model
        if vision_model is None:
            try:
                from .vision import default_vision_model

                vision_model = default_vision_model()
            except Exception as exc:  # noqa: BLE001 - optional capability.
                return ReadResult(text="", ok=False, note=f"视觉模型不可用: {exc}")

        try:
            summary = vision_model.describe(
                image_bytes,
                prompt="请详细描述这张图片中与用户工作材料有关的文字、结构、数据和关键视觉信息。",
            )
        except Exception as exc:  # noqa: BLE001 - model failures degrade.
            return ReadResult(text="", ok=False, note=f"图片描述失败: {exc}")
        text = _truncate(getattr(summary, "text", "") or "")
        return ReadResult(text=text, ok=bool(text.strip()))


def read_material(
    item: ContextItem,
    readers: list[MaterialReader] | None = None,
    vision_model=None,
) -> ReadResult:
    """Read a context item with the first matching registered reader."""
    registered = readers if readers is not None else default_readers(vision_model=vision_model)
    for reader in registered:
        try:
            if reader.can_read(item):
                return reader.read(item)
        except Exception as exc:  # noqa: BLE001 - one reader must not break dispatch.
            return ReadResult(text="", ok=False, note=f"材料读取失败: {exc}")
    return ReadResult(
        text="",
        ok=False,
        note=f"没有可用读取器支持 {item.source.value} 材料",
    )


def default_readers(vision_model=None) -> list[MaterialReader]:
    """Return the built-in reader chain in dispatch order."""
    return [
        OfficeArchiveReader(),
        TextFileReader(),
        PdfReader(),
        WebpageReader(),
        ImageReader(vision_model=vision_model),
    ]


def _truncate(text: str, max_chars: int = MAX_MATERIAL_CHARS) -> str:
    normalized = text.strip()
    if len(normalized) <= max_chars:
        return normalized
    return normalized[:max_chars].rstrip() + "\n\n[内容已截断]"


def _html_to_text(html: str) -> str:
    text = re.sub(r"(?is)<(script|style).*?>.*?</\1>", " ", html)
    text = re.sub(r"(?s)<[^>]+>", " ", text)
    text = re.sub(r"&nbsp;", " ", text)
    text = re.sub(r"&amp;", "&", text)
    text = re.sub(r"&lt;", "<", text)
    text = re.sub(r"&gt;", ">", text)
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def _read_docx_archive(archive: zipfile.ZipFile) -> str:
    names = [
        name
        for name in archive.namelist()
        if name == "word/document.xml"
        or re.fullmatch(r"word/(?:header|footer)\d+\.xml", name)
    ]
    parts = [_xml_text(archive.read(name), paragraph_breaks=True) for name in sorted(names)]
    return "\n".join(part for part in parts if part)


def _read_xlsx_archive(archive: zipfile.ZipFile) -> str:
    shared_strings: list[str] = []
    if "xl/sharedStrings.xml" in archive.namelist():
        root = ElementTree.fromstring(archive.read("xl/sharedStrings.xml"))
        shared_strings = ["".join(node.itertext()).strip() for node in _elements(root, "si")]

    sheets: list[str] = []
    names = sorted(
        (name for name in archive.namelist() if re.fullmatch(r"xl/worksheets/sheet\d+\.xml", name)),
        key=_natural_key,
    )
    for name in names:
        root = ElementTree.fromstring(archive.read(name))
        rows: list[str] = []
        for row in _elements(root, "row"):
            values = [_xlsx_cell_text(cell, shared_strings) for cell in _children(row, "c")]
            if any(values):
                rows.append("\t".join(values))
        if rows:
            sheets.append(f"[{Path(name).stem}]\n" + "\n".join(rows))
    return "\n\n".join(sheets)


def _read_pptx_archive(archive: zipfile.ZipFile) -> str:
    names = sorted(
        (name for name in archive.namelist() if re.fullmatch(r"ppt/slides/slide\d+\.xml", name)),
        key=_natural_key,
    )
    slides: list[str] = []
    for index, name in enumerate(names, start=1):
        text = _xml_text(archive.read(name))
        if text:
            slides.append(f"[Slide {index}]\n{text}")
    return "\n\n".join(slides)


def _xlsx_cell_text(cell: ElementTree.Element, shared_strings: list[str]) -> str:
    cell_type = cell.attrib.get("t", "")
    if cell_type == "inlineStr":
        return "".join(node.text or "" for node in cell.iter() if _local_name(node.tag) == "t")
    value_node = next(iter(_children(cell, "v")), None)
    value = (value_node.text or "").strip() if value_node is not None else ""
    if cell_type == "s" and value.isdigit():
        index = int(value)
        return shared_strings[index] if index < len(shared_strings) else value
    return value


def _xml_text(xml_bytes: bytes, *, paragraph_breaks: bool = False) -> str:
    root = ElementTree.fromstring(xml_bytes)
    if not paragraph_breaks:
        values = [node.text or "" for node in root.iter() if _local_name(node.tag) == "t"]
        return "\n".join(value.strip() for value in values if value.strip())

    paragraphs: list[str] = []
    for paragraph in _elements(root, "p"):
        value = "".join(node.text or "" for node in paragraph.iter() if _local_name(node.tag) == "t")
        if value.strip():
            paragraphs.append(value.strip())
    return "\n".join(paragraphs)


def _elements(root: ElementTree.Element, local_name: str):
    return (node for node in root.iter() if _local_name(node.tag) == local_name)


def _children(root: ElementTree.Element, local_name: str):
    return (node for node in root if _local_name(node.tag) == local_name)


def _local_name(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _natural_key(value: str) -> tuple[object, ...]:
    return tuple(int(part) if part.isdigit() else part for part in re.split(r"(\d+)", value))


__all__ = [
    "ImageReader",
    "MaterialReader",
    "OfficeArchiveReader",
    "PdfReader",
    "ReadResult",
    "TextFileReader",
    "WebpageReader",
    "default_readers",
    "read_material",
]
