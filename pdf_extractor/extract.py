"""extract.py — the MAP unit of the extraction pipeline.

Each call to `extract_page` opens its own PyMuPDF document handle, processes a
single page, and closes the handle before returning. This independence is the key
property the prototype verifies: multiple pages can be dispatched in parallel (e.g.
via multiprocessing.Pool) without any shared mutable state or file-handle contention.

The heading-detection heuristic is intentionally crude (font-size ratio only). The
point is to establish the pipeline contract — a typed Block stream — so a richer
classifier can slot in later without changing any downstream code.
"""

from __future__ import annotations

import logging
from collections import Counter
from dataclasses import dataclass, field

import fitz

from pdf_extractor.ir import Block, Warning, make_block_id

# Module-level logger; no handlers attached here — see logconfig.py.
logger = logging.getLogger(__name__)

# PyMuPDF encodes span flags as a bitmask; bit 4 (0x10) means the run is bold.
_BOLD_FLAG = 1 << 4

# A block whose maximum span size exceeds the page's body size by at least this
# factor is classified as a heading. 1.15 means "15% bigger than body text".
# Chosen conservatively so subheadings don't get misclassified as body text.
_HEADING_RATIO = 1.15


@dataclass
class PageResult:
    """The output of one MAP unit: the extracted blocks and any non-fatal warnings.

    Keeping warnings here (rather than raising) allows the reduce step to collect
    all partial results and surface problems to the caller as a unified list rather
    than crashing the whole document run on a single bad page.
    """

    page_index: int
    blocks: list[Block]
    warnings: list[Warning] = field(default_factory=list)


def _spans(text_block: dict):
    """Yield every span dict nested inside a PyMuPDF text-block dict.

    A text block contains lines; lines contain spans; spans carry font metrics and
    the actual character data. Centralising the traversal avoids repeating the
    two-level nested loop in every caller.
    """
    for line in text_block.get("lines", []):
        for span in line.get("spans", []):
            yield span


def _block_text(text_block: dict) -> str:
    """Assemble the visible text of a PyMuPDF text block into a single string.

    Lines are joined with a single space (not a newline) so that multi-line blocks
    read naturally in downstream code and don't require callers to strip newlines.
    Empty lines are skipped so trailing whitespace in the PDF doesn't produce
    spurious leading/trailing spaces in the output.
    """
    lines = []
    for line in text_block.get("lines", []):
        line_text = "".join(span.get("text", "") for span in line.get("spans", []))
        lines.append(line_text)
    return " ".join(t.strip() for t in lines if t.strip()).strip()


def _body_size(text_blocks: list[dict]) -> float:
    """Infer the dominant (body) font size for the page.

    Strategy: weight each distinct font size by the number of characters rendered at
    that size, then pick the size with the highest character-count. This makes the
    result robust to a single large heading dominating by line count while the
    majority of the text is body copy.

    Returns 0.0 when there are no spans (e.g. an empty page), which callers use as a
    sentinel to skip heading classification.
    """
    sizes: Counter = Counter()
    for tb in text_blocks:
        for span in _spans(tb):
            # Round to 1 decimal so trivially different float representations
            # (e.g. 10.999... vs 11.0) merge into the same bucket.
            sizes[round(span.get("size", 0), 1)] += len(span.get("text", ""))
    if not sizes:
        return 0.0
    # max() over (size, char_count) pairs keyed by char_count
    return max(sizes.items(), key=lambda kv: kv[1])[0]


def extract_page(path: str, page_index: int) -> PageResult:
    """MAP unit: open own PyMuPDF handle, extract one page, return independent result.

    Opening a fresh handle per call (rather than accepting a shared `fitz.Document`)
    is the design decision that makes parallelism safe: there is no shared mutable
    state between concurrent invocations. The handle is always closed in a finally
    block so no file descriptor leaks even if `get_text` or `load_page` raises.

    On any extraction failure the function returns a PageResult with an
    "extraction_failed" Warning instead of propagating the exception. This lets
    the reduce stage collect as much content as possible from a partially-corrupt
    PDF rather than aborting the whole document.
    """
    try:
        doc = fitz.open(path)
        try:
            page = doc.load_page(page_index)
            # "dict" mode returns a structured representation of every text span,
            # including font name, size, flags, and bounding boxes — everything
            # needed for heading detection without a second parse pass.
            raw = page.get_text("dict")
        finally:
            # Close regardless of success/failure to avoid leaking file handles
            # when this function is called hundreds of times in a parallel map.
            doc.close()
    except Exception as exc:
        # Warn (not ERROR) because the pipeline degrades gracefully — one bad page
        # doesn't abort the run, but operators should know something went wrong.
        logger.warning("page %d — extraction failed: %s", page_index, exc)
        return PageResult(page_index, [], [Warning(page_index, "extraction_failed", str(exc))])

    # type == 0 is a text block in PyMuPDF's block-type enum; type == 1 is an image.
    # We ignore images at this prototype stage.
    text_blocks = [b for b in raw.get("blocks", []) if b.get("type") == 0]
    body = _body_size(text_blocks)

    blocks: list[Block] = []
    order = 0
    for tb in text_blocks:
        text = _block_text(tb)
        if not text:
            # Skip blocks that contain only whitespace or empty spans — they are
            # artefacts of the PDF structure, not real content.
            continue

        block_spans = list(_spans(tb))
        # Heading classification uses the *maximum* span size in the block so that
        # a mixed block (e.g. a run of small superscript inside a large heading)
        # is typed by its dominant visual weight, not its smallest character.
        max_size = max((s.get("size", 0) for s in block_spans), default=0.0)
        is_bold = any(s.get("flags", 0) & _BOLD_FLAG for s in block_spans)
        # Use the first span's font name as a representative label for the block.
        font = block_spans[0].get("font", "") if block_spans else ""

        # Classify as heading if this block's max size notably exceeds the page's
        # body size. Guard with `body` to avoid division/comparison on empty pages.
        btype = "heading" if (body and max_size > body * _HEADING_RATIO) else "paragraph"

        # Round bbox coordinates to 2 decimals for stable id generation and to
        # suppress float noise from different PDF renderers.
        bbox = tuple(round(c, 2) for c in tb["bbox"])

        blocks.append(Block(
            id=make_block_id(page_index, bbox, text),
            page_index=page_index,
            bbox=bbox,
            type=btype,
            text_raw=text,
            reading_order=order,
            meta={"size": round(max_size, 1), "font": font, "is_bold": is_bold},
        ))
        order += 1

    # Emit a warning for genuinely empty pages (no extractable text blocks) rather
    # than silently returning an empty list — callers can decide whether that matters.
    warnings = [] if blocks else [Warning(page_index, "empty_page", "no extractable text")]

    # INFO summary: how many blocks we kept vs. how many raw text blocks were present.
    # Counts give a quick sanity check (dropped blocks = whitespace-only spans filtered out).
    headings = sum(1 for b in blocks if b.type == "heading")
    paragraphs = sum(1 for b in blocks if b.type == "paragraph")
    logger.info(
        "page %d — kept %d/%d text block(s): %d heading(s), %d paragraph(s), body_size=%.1f",
        page_index, len(blocks), len(text_blocks), headings, paragraphs, body,
    )
    for b in blocks:
        # Per-block "torn into pieces" view: shows how this page was divided and typed.
        # reading_order (#N) appears in both the format string AND the message so the
        # idempotent-debug test can search for "#0" reliably.
        logger.debug(
            "  p%d#%d %-9s size=%.1f bbox=%s %r",
            b.page_index, b.reading_order, b.type, b.meta["size"], b.bbox, b.text_raw[:40],
        )
    if not blocks:
        logger.info("page %d — no extractable text (empty_page)", page_index)

    return PageResult(page_index, blocks, warnings)
