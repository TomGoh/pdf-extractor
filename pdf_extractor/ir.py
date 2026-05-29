from __future__ import annotations

import hashlib
from dataclasses import dataclass, field


@dataclass
class Warning:
    page_index: int
    kind: str
    detail: str


@dataclass
class Block:
    id: str
    page_index: int
    bbox: tuple[float, float, float, float]
    type: str  # "heading" | "paragraph" | "other"
    text_raw: str  # immutable-origin text; the ONLY text field in the prototype
    reading_order: int
    meta: dict


@dataclass
class Document:
    doc_hash: str
    page_count: int
    blocks: list[Block]
    metadata: dict
    warnings: list[Warning] = field(default_factory=list)


def make_block_id(page_index: int, bbox: tuple, text_raw: str) -> str:
    key = f"{page_index}:{tuple(round(c, 2) for c in bbox)}:{text_raw[:80]}"
    return hashlib.sha1(key.encode("utf-8")).hexdigest()[:12]
