from __future__ import annotations

import pytest

from apps.documents.vector_search_services.text_extractor import SUPPORTED_EXTENSIONS, TextExtractor, file_extension


@pytest.mark.parametrize(
    "value, expected",
    [
        ("https://f/x.txt", "txt"),
        ("https://f/x.pdf?token=abc&v=1.2", "pdf"),
        ("https://f/x.MD#page=3", "md"),
        ("/tmp/FILE.TXT", "txt"),
        ("https://f/noext", ""),
        ("https://f/dir.v2/noext?x=1", ""),
        ("archive.tar.gz", "gz"),
    ],
)
def test_file_extension(value, expected):
    assert file_extension(value) == expected


def test_supported_extensions_are_only_txt_and_md():
    assert SUPPORTED_EXTENSIONS == ("txt", "md")


def test_get_text_txt(tmp_path):
    path = tmp_path / "doc.txt"
    path.write_text("hello\nworld", encoding="utf-8")
    assert TextExtractor(str(path)).get_text() == "hello\nworld"


def test_get_text_md(tmp_path):
    path = tmp_path / "doc.md"
    path.write_text("# Title\ntext", encoding="utf-8")
    assert TextExtractor(str(path)).get_text() == "# Title\ntext"


def test_get_text_txt_invalid_utf8_does_not_fail(tmp_path):
    path = tmp_path / "doc.txt"
    path.write_bytes(b"ok \xff\xfe bytes")
    text = TextExtractor(str(path)).get_text()
    assert text.startswith("ok ") and text.endswith(" bytes")


@pytest.mark.parametrize("name", ["data.csv", "doc.pdf", "book.xlsx", "slides.pptx", "data.bin"])
def test_other_formats_are_not_supported(tmp_path, name):
    path = tmp_path / name
    path.write_bytes(b"\x00\x01")
    assert TextExtractor(str(path)).get_text() is None


def test_no_extension_returns_none():
    assert TextExtractor("https://f/noext").get_text() is None
