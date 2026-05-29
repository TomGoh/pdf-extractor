"""pipeline.py — the map/reduce orchestrator that wires every prior stage together.

The pipeline verifies the central hypothesis of this prototype: that PDF extraction
can be expressed as a pure map/reduce — ingest once, extract each page independently
in parallel, then reduce the results into a single coherent Document. If that shape
holds for a real PDF, the same structure scales to richer extractors, OCR, and LLM
cleanup passes without architectural surgery.

Stage order:
  1. ingest()         — validate the file and get page_count (fail-fast boundary)
  2. MAP via gather() — extract every page concurrently (see WHY below)
  3. REDUCE via collate() — sort by page_index and flatten to one Document
  4. export_markdown()  — render the Document to a Markdown string
"""

from __future__ import annotations

import asyncio
import logging

from pdf_extractor.collate import collate
from pdf_extractor.export import export_markdown
from pdf_extractor.extract import extract_page
from pdf_extractor.ingest import ingest
from pdf_extractor.ir import Document

# Module-level logger; no handlers attached here — see logconfig.py.
logger = logging.getLogger(__name__)


async def run(path: str) -> tuple[Document, str]:
    """Async pipeline: ingest → parallel MAP → REDUCE → export.

    Args:
        path: absolute or relative path to the PDF file.

    Returns:
        A (Document, markdown_str) tuple. The Document captures the full IR;
        the markdown string is ready to write to disk.

    Raises:
        IngestError: if the file is missing, unreadable, encrypted, or empty.
            Any page-level problem (empty page, corrupt block) becomes a Warning
            in the returned Document rather than an exception, so the pipeline
            degrades gracefully on partial content.
    """
    # Log the start before any work so timing of subsequent records is meaningful.
    logger.info("pipeline start: %s", path)

    # Fail-fast boundary: if the file is unusable, raise immediately before
    # we spin up any concurrent work. Errors here are unrecoverable.
    ingest_result = ingest(path)

    # MAP: each page extracted independently and concurrently.
    #
    # WHY asyncio.to_thread?
    #   extract_page() uses PyMuPDF (fitz), which is synchronous/blocking C code.
    #   Running it directly in a coroutine would block the event loop for the
    #   duration of each page's extraction, serialising everything back to one
    #   page at a time. asyncio.to_thread() pushes each call onto the default
    #   ThreadPoolExecutor, so the event loop stays free to dispatch other pages
    #   while one is being processed in a worker thread.
    #
    # WHY is each map unit independent?
    #   extract_page() opens its own fitz.Document handle and closes it in a
    #   finally block before returning. No handle or mutable state is shared
    #   between invocations, so concurrent calls cannot interfere with each other.
    #   This independence is the key correctness property the prototype validates.
    # Log before gather so the record appears immediately when dispatch begins —
    # if gather blocks for several seconds, this line marks the start of the wait.
    logger.info("MAP: dispatching %d page task(s)", ingest_result.page_count)
    page_results = await asyncio.gather(*[
        asyncio.to_thread(extract_page, path, i)
        for i in range(ingest_result.page_count)
    ])

    # REDUCE: restore page_index order (gather returns results in submission
    # order, but we make collate responsible for sorting so the shape works
    # equally well for multiprocessing.Pool or any other parallel dispatcher).
    document = collate(ingest_result, list(page_results))
    # Summary at the pipeline level after all stages complete — a single line that
    # confirms the run was successful and gives the top-level outcome.
    logger.info("pipeline done: %d block(s), %d warning(s)", len(document.blocks), len(document.warnings))
    return document, export_markdown(document)


def run_sync(path: str) -> tuple[Document, str]:
    """Synchronous wrapper for callers that don't already have an event loop.

    Uses asyncio.run() to create a fresh event loop, run the pipeline to
    completion, and tear down the loop. Suitable for CLI entry points, scripts,
    and tests. For use inside an already-running event loop (e.g. a FastAPI
    route), call `await run(path)` directly instead.
    """
    return asyncio.run(run(path))
