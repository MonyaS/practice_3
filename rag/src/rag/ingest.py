"""Synchronous corpus ingest: `python -m rag.ingest <path> --knowledge-base <name>` (run from `src/`).

<path> is a .md / .txt file or a directory (recursive). The path of each file relative to <path>
is its `external_id`, so running the command again on the same corpus is idempotent: unchanged
files are skipped, changed ones are re-indexed. An optional front-matter block

    ---
    title: Return policy
    version: 2
    updated: 2025-06-15
    ---

supplies the header written in front of the text ('title (v2, оновлено 2025-06-15) — source').
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from apps.common.logger import get_logger
from apps.documents.ingest_service import ingest_document
from apps.documents.vector_search_services.text_extractor import SUPPORTED_EXTENSIONS, TextExtractor, file_extension
from apps.knowledge_base.sql_service import create_knowledge_base, get_knowledge_base_by_name

log = get_logger()

FRONT_MATTER_FENCE = "---"
FRONT_MATTER_KEYS = ("title", "version", "updated")


def parse_front_matter(raw: str) -> tuple[dict[str, str], str]:
    """Split a leading `---\\nkey: value\\n---` block (stdlib only, flat `key: value` lines) from the
    text. Returns (fields, text); without a closing fence the whole input is the text."""
    lines = raw.splitlines()
    if not lines or lines[0].strip() != FRONT_MATTER_FENCE:
        return {}, raw
    for end in range(1, len(lines)):
        if lines[end].strip() == FRONT_MATTER_FENCE:
            fields: dict[str, str] = {}
            for line in lines[1:end]:
                key, separator, value = line.partition(":")
                if separator and key.strip():
                    fields[key.strip().lower()] = value.strip().strip("\"'")
            return fields, "\n".join(lines[end + 1 :]).lstrip("\n")
    return {}, raw


def default_title(text: str, path: Path) -> str:
    """The first `# ` heading, else the file name without extension."""
    for line in text.splitlines():
        if line.startswith("# "):
            return line[2:].strip()
    return path.stem


def collect_files(root: Path) -> list[Path]:
    if root.is_file():
        return [root]
    files = (path for path in root.rglob("*") if path.is_file())
    return sorted(path for path in files if file_extension(path.name) in SUPPORTED_EXTENSIONS)


def ensure_knowledge_base(name: str) -> str:
    """Id of the knowledge base, created when it does not exist yet."""
    knowledge_base = get_knowledge_base_by_name(name)
    if not knowledge_base:
        knowledge_base = create_knowledge_base(name=name, description=None, external_id=None)
        log.info(f"Created knowledge base '{name}'")
    return knowledge_base.knowledge_base_id


def ingest_file(knowledge_base_id: str, path: Path, relative: str) -> bool:
    """Ingest one file. Returns True when it was (re)indexed, False when it was unchanged."""
    raw = TextExtractor(str(path)).get_text()
    if raw is None:
        raise ValueError(f"Unsupported file type: {path}")
    fields, text = parse_front_matter(raw)
    metadata: dict[str, object] = {key: fields[key] for key in FRONT_MATTER_KEYS if fields.get(key)}
    metadata.setdefault("title", default_title(text, path))
    metadata["source"] = relative
    result = ingest_document(knowledge_base_id, external_id=relative, text=text, metadata=metadata)
    if result.unchanged:
        log.info(f"unchanged {relative}")
    else:
        log.info(f"indexed {relative} chunks={result.chunks_count}")
    return not result.unchanged


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="rag.ingest", description="Index .md/.txt files into a knowledge base.")
    parser.add_argument("path", type=Path, help="A .md/.txt file or a directory (searched recursively).")
    parser.add_argument(
        "--knowledge-base",
        "--task-name",
        dest="knowledge_base",
        required=True,
        help="Knowledge base name (created when missing). --task-name is an alias.",
    )
    args = parser.parse_args(argv)

    if not args.path.exists():
        log.error(f"Path not found: {args.path}")
        return 2
    files = collect_files(args.path)
    if not files:
        log.error(f"No {'/'.join(SUPPORTED_EXTENSIONS)} files under {args.path}")
        return 2

    knowledge_base_id = ensure_knowledge_base(args.knowledge_base)
    root = args.path if args.path.is_dir() else args.path.parent
    indexed = unchanged = failed = 0
    for path in files:
        relative = path.relative_to(root).as_posix()
        try:
            if ingest_file(knowledge_base_id, path, relative):
                indexed += 1
            else:
                unchanged += 1
        except Exception:
            # The document is already flagged `failed` by the ingest service; go on with the rest
            log.exception(f"failed {relative}")
            failed += 1
    log.info(f"Done: indexed={indexed} unchanged={unchanged} failed={failed}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
