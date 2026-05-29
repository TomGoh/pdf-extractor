"""collate.py — the REDUCE unit of the extraction pipeline.

The MAP step (`extract_page`) runs one page at a time and can be dispatched in
parallel (e.g. via multiprocessing.Pool). Because parallel tasks complete in
nondeterministic order, the caller accumulates PageResults in *arrival* order,
which is NOT necessarily page order. This module is the one place responsible
for restoring a deterministic, page_index-sorted result regardless of how the
MAP results arrived.

Correctness guarantee: the Document produced here has the same block sequence
no matter what order the PageResults were added to the input list.
"""

from __future__ import annotations

import logging

from pdf_extractor.extract import PageResult
from pdf_extractor.ingest import IngestResult
from pdf_extractor.ir import Document

# Module-level logger; no handlers attached here — see logconfig.py.
logger = logging.getLogger(__name__)


def collate(ingest_result: IngestResult, page_results: list[PageResult]) -> Document:
    """REDUCE unit: sort pages by index, flatten blocks, assemble Document.

    Args:
        ingest_result: identity and metadata produced by the ingest stage.
        page_results:  per-page MAP outputs, potentially in any arrival order.

    Returns:
        A Document whose `blocks` are in global reading order (ascending
        page_index, then per-page reading_order within each page) and whose
        `warnings` collect every non-fatal problem surfaced by the MAP stage.

    Why sort?
        Parallel map workers finish in wallclock order, not page order. Sorting
        here (once, cheaply) decouples the parallelism strategy from the
        correctness of the output — the caller never has to think about ordering.
    """
    # Sort by page_index to restore document order regardless of arrival order.
    # This is the core invariant of the REDUCE step.
    ordered = sorted(page_results, key=lambda pr: pr.page_index)

    blocks = []
    warnings = []
    for pr in ordered:
        # Blocks inside each PageResult are already in per-page reading order
        # (assigned by extract_page); extending in page_index order produces
        # the correct global reading sequence.
        blocks.extend(pr.blocks)
        # Collect warnings from all pages so the caller sees the full picture
        # rather than only the first or last page's problems.
        warnings.extend(pr.warnings)

    # INFO summary: how many MAP results were combined and the resulting block/warning count.
    # "order restored by page_index" is a reminder of the invariant this function guarantees.
    logger.info(
        "collated %d page result(s) → %d block(s), %d warning(s); order restored by page_index",
        len(page_results), len(blocks), len(warnings),
    )
    # DEBUG: the arrival vs. sorted order is the key observable from parallel dispatch.
    # Seeing these two lists lets operators confirm that out-of-order arrivals were corrected.
    logger.debug(
        "page arrival order %s → sorted %s",
        [pr.page_index for pr in page_results], [pr.page_index for pr in ordered],
    )

    return Document(
        doc_hash=ingest_result.doc_hash,
        page_count=ingest_result.page_count,
        blocks=blocks,
        metadata=ingest_result.metadata,
        warnings=warnings,
    )
