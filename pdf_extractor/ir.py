"""The intermediate representation (IR) — the contract every stage shares.

Extraction *produces* this IR; export *consumes* it. Keeping it a small, stable
contract is the whole point of the prototype: if these types can carry a real PDF
end-to-end, richer stages (OCR, repair, stitching) can be slotted in later without
changing the consumers. This is deliberately a strict subset of the full design —
deferred fields (confidence, source, table, image_ref, tree, ...) are intentionally
absent until an observed failure justifies them.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field


@dataclass
class Warning:
    """A non-fatal problem surfaced to the caller instead of crashing the run.

    The pipeline degrades rather than fails: a bad page emits a Warning (tagged with
    its page_index) and processing continues. `kind` is a short machine-readable tag
    (e.g. "empty_page"); `detail` is the human-readable explanation.
    """

    page_index: int
    kind: str
    detail: str


@dataclass
class Block:
    """One typed region of a page — the atomic unit of extracted content."""

    id: str
    page_index: int
    bbox: tuple[float, float, float, float]  # (x0, y0, x1, y1) in PDF points
    type: str  # "heading" | "paragraph" | "other"
    # Immutable-origin text and the ONLY text field in the prototype. Naming it
    # `text_raw` (not `text`) bakes the fidelity invariant into the contract now:
    # when an LLM cleanup stage is added later, its output must live in a *separate*
    # field, so the deterministically-extracted original is never silently overwritten.
    text_raw: str
    reading_order: int  # rank within the page (naive: PyMuPDF's own block order)
    meta: dict  # extraction signals: {"size", "font", "is_bold"}


@dataclass
class Document:
    """The assembled result: every page's blocks flattened into one reading order."""

    doc_hash: str
    page_count: int
    blocks: list[Block]  # global order = per-page reading orders concatenated by page_index
    metadata: dict
    warnings: list[Warning] = field(default_factory=list)


def make_block_id(page_index: int, bbox: tuple, text_raw: str) -> str:
    """Derive a stable, content-addressed id for a block.

    Hashing (page, position, text) means the same block gets the same id across runs,
    which keeps ids meaningful for diffing and debugging. Inputs are coarsened on
    purpose — bbox rounded to 2 decimals, text capped at 80 chars — so trivial
    floating-point or trailing-text differences don't churn the id. The collision risk
    from that coarsening is acceptable at prototype scale (O(thousands) of blocks).
    """
    key = f"{page_index}:{tuple(round(c, 2) for c in bbox)}:{text_raw[:80]}"
    return hashlib.sha1(key.encode("utf-8")).hexdigest()[:12]
