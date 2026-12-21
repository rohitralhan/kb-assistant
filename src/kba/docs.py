"""The normalized document (DESIGN.md section 2, docs/DISCOVERY.md section 7) and its JSONL store."""

import re
from collections.abc import Iterable, Iterator
from pathlib import Path
from typing import Literal

from pydantic import BaseModel

Kind = Literal["solution", "article", "documentation"]
MetaSource = Literal["tag", "rule", "llm", "unknown"]


class Version(BaseModel):
    """A product version a document applies to; minor None means the whole major."""

    major: int
    minor: int | None = None
    op: Literal["eq", "ge"] = "eq"


class Section(BaseModel):
    """One section of a document; chunks never cross it."""

    sid: str
    type: str
    heading: str
    path: list[str]
    text: str
    code: list[str]


class Doc(BaseModel):
    """One normalized document, one JSON line in data/docs/<kind>.jsonl."""

    doc_id: str
    url: str
    kind: Kind
    title: str
    products: list[str]
    versions: list[Version]
    meta_source: dict[str, MetaSource]
    updated: str
    kb_version: str
    access: Literal["public", "subscriber"]
    status: str | None
    taxonomy: dict[str, list[str]]
    sections: list[Section]


def doc_id_from_path(path: str) -> str:
    """Portal path to doc_id: no leading slash, no trailing /index.html or /index ("/solutions/1/index.html" ->
    "solutions/1"); the same form as the eval's doc_key."""
    return re.sub(r"(/index\.html|/index)+$", "", path).strip("/")


def write_docs(path: Path, docs: Iterable[Doc]) -> int:
    """Write docs as JSONL (replacing the file atomically); return the count."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    n = 0
    with tmp.open("w") as f:
        for d in docs:
            f.write(d.model_dump_json() + "\n")
            n += 1
    tmp.replace(path)
    return n


def read_docs(path: Path) -> Iterator[Doc]:
    """Read docs from a JSONL file."""
    with path.open() as f:
        for line in f:
            yield Doc.model_validate_json(line)
