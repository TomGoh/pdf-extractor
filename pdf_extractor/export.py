"""Export stage: IR consumer that renders a Document as Markdown.

This is the output end of the pipeline. The Document's blocks are already in
global reading order (assembled by collate.py), so rendering is a pure linear
walk — no sorting or position arithmetic needed here. The heading-level rule
uses relative font size rather than absolute thresholds so that it degrades
gracefully on PDFs with non-standard font scales.
"""

from __future__ import annotations

import logging

from pdf_extractor.ir import Document

# Module-level logger; no handlers attached here — see logconfig.py.
logger = logging.getLogger(__name__)


def export_markdown(document: Document) -> str:
    """Render a Document to a Markdown string.

    Heading blocks become ATX headings (# or ##) keyed by relative font size.
    Paragraph blocks become plain text. "other" blocks (e.g. images, tables)
    are silently skipped — the prototype has no visual representation for them,
    and omitting them avoids generating placeholder noise in the output.

    Blocks are joined by double newlines so each one is a distinct Markdown
    paragraph (a single blank line between them). A trailing newline is appended
    so the file ends cleanly per POSIX convention.
    """
    # Collect all distinct font sizes that appear on heading blocks so we can
    # establish a relative ordering. Sorting descending puts the largest size
    # first, making the index-0 check in heading_prefix() straightforward.
    heading_sizes = sorted(
        {b.meta.get("size", 0.0) for b in document.blocks if b.type == "heading"},
        reverse=True,
    )

    def heading_prefix(size: float) -> str:
        # Largest heading size -> "# "; any smaller heading size -> "## ".
        # Two levels are enough for the prototype and mirror the most common
        # PDF structure (title + section headings). More levels would require a
        # richer mapping that isn't justified by the current test corpus.
        if not heading_sizes or size >= heading_sizes[0]:
            return "# "
        return "## "

    parts: list[str] = []
    for block in document.blocks:
        if block.type == "heading":
            parts.append(heading_prefix(block.meta.get("size", 0.0)) + block.text_raw)
        elif block.type == "paragraph":
            parts.append(block.text_raw)
        # "other" (e.g. images) is skipped in the prototype
    result = "\n\n".join(parts) + "\n"
    headings = sum(1 for b in document.blocks if b.type == "heading")
    paragraphs = sum(1 for b in document.blocks if b.type == "paragraph")
    # "other" counts non-rendered blocks (e.g. images, tables) — useful to know how
    # much content was silently skipped and whether the prototype needs to handle more types.
    other = sum(1 for b in document.blocks if b.type not in ("heading", "paragraph"))
    logger.info(
        "exported %d block(s): %d heading(s), %d paragraph(s), skipped %d other → %d chars",
        len(document.blocks), headings, paragraphs, other, len(result),
    )
    return result
