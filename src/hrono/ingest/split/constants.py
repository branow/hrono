"""Baked splitting budgets, the delimiter cascade, and section categories.

Operating constants from the settled recipe, not config: the passage budget and
the crumb threshold, the ordered delimiter cascade, and the extension ->
category -> section-budget table (code and docs 10 KB, data 2 KB — each a
log-scale Kneedle knee of file-size distributions measured over four large
repos). Values live here as data so the packer walks a table, not literals.

``DEFAULT_IGNORE`` sits beside that table for the same reason: it is the other
half of "what kind of file is this" — the globs baked as not worth a
section, grouped by WHY (vendored trees, lockfiles, non-prose assets, tabular
data, generated code). The ingest filter reads it; nothing here decides policy.
Only ``OPTIONAL_IGNORE`` has a named opt-in (``filter.include_generated``); any
group is re-admitted file by file with an explicit ``filter.include`` pattern.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

PASSAGE_BYTES = 800
SECTION_BYTES = 10240
MIN_PARA = 64


@dataclass(frozen=True)
class Delimiter:
    """One cascade level: a display name and the bytes it splits on."""

    name: str
    separator: bytes


CASCADE: tuple[Delimiter, ...] = (
    Delimiter("blank-line", b"\n\n"),
    Delimiter("line", b"\n"),
    Delimiter("sentence", b". "),
    Delimiter("comma", b","),
    Delimiter("word", b" "),
)

_SECTION_BYTES: dict[str, int] = {
    "code": SECTION_BYTES,
    "docs": SECTION_BYTES,
    "data": 2048,
}
_DEFAULT_CATEGORY = "docs"
_CATEGORY_BY_EXT: dict[str, str] = {
    ".py": "code",
    ".java": "code",
    ".kt": "code",
    ".js": "code",
    ".jsx": "code",
    ".ts": "code",
    ".tsx": "code",
    ".go": "code",
    ".rb": "code",
    ".rs": "code",
    ".c": "code",
    ".h": "code",
    ".cpp": "code",
    ".hpp": "code",
    ".cs": "code",
    ".php": "code",
    ".sh": "code",
    ".sql": "code",
    ".md": "docs",
    ".mdx": "docs",
    ".rst": "docs",
    ".txt": "docs",
    ".html": "docs",
    ".json": "data",
    ".yaml": "data",
    ".yml": "data",
    ".toml": "data",
    ".xml": "data",
    ".csv": "data",
    ".ini": "data",
    ".cfg": "data",
}


DEFAULT_IGNORE: dict[str, tuple[str, ...]] = {
    "vendored": (
        "**/node_modules/**",
        "**/vendor/**",
        "**/third_party/**",
        # bower installs here; a generated SchemaSpy site ships its own copy
        # as `bower/` — 626 sections of jquery, jquery-ui, codemirror and
        # bootstrap across two BC Registries repos, read into the root brief
        "**/bower_components/**",
        "**/bower/**",
    ),
    # exact NAMES, never prefixes: a real file called
    # `package-lock.example.json` is documentation, not a lockfile.
    "locks": (
        "**/*.lock",  # yarn, uv, poetry, Cargo, composer, Gemfile
        "**/package-lock.json",  # npm's default, and the biggest miss
        "**/npm-shrinkwrap.json",
        "**/pnpm-lock.yaml",
        "**/bun.lockb",  # binary, so the null-byte sniff catches it too
    ),
    "assets": (
        "**/*.svg",
        "**/*.eps",
        "**/*.ico",
        "**/*.map",
        "**/*.min.js",
        "**/*.min.css",
        "**/*.woff",
        "**/*.woff2",
        "**/*.ttf",
        "**/*.otf",
        "**/*.eot",
    ),
    "tabular": (
        "**/*.csv",
        "**/*.tsv",
    ),
    "generated": (
        "**/*_pb2.py",
        "**/*_pb2_grpc.py",
        "**/*.pb.go",
        "**/*.g.dart",
        "**/*.generated.*",
        "**/generated/**",
        "**/.openapi-generator/**",
        "**/.swagger-codegen/**",
    ),
}
OPTIONAL_IGNORE = "generated"


def section_budget(path: Path) -> int:
    """Return the section byte budget for a file, by its extension category."""
    category = _CATEGORY_BY_EXT.get(path.suffix.lower(), _DEFAULT_CATEGORY)
    return _SECTION_BYTES[category]


def code_file(path: Path) -> bool:
    """Whether ``path``'s extension is source code (not prose or data)."""
    return _CATEGORY_BY_EXT.get(path.suffix.lower()) == "code"
