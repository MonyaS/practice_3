from __future__ import annotations

import os

SUPPORTED_EXTENSIONS = ("txt", "md")


def file_extension(path_or_url: str) -> str:
    """Lowercase extension without the dot; query-string / fragment are ignored."""
    clean = path_or_url.split("?", 1)[0].split("#", 1)[0]
    return os.path.splitext(clean)[1].lstrip(".").lower()


class TextExtractor:
    def __init__(self, file: str) -> None:
        self.file = file
        self.file_ext = file_extension(file)

    def get_text(self) -> str | None:
        """Text of a .txt / .md file; None for any other extension."""
        if self.file_ext not in SUPPORTED_EXTENSIONS:
            return None
        with open(self.file, "r", encoding="utf-8", errors="replace") as f:
            return f.read()
