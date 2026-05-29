"""logconfig.py — the one place that configures logging handlers for pdf_extractor.

Design principle: stage modules (ingest, extract, collate, export, pipeline) NEVER
attach handlers — they only call logging.getLogger(__name__) and emit records. This
module is the sole owner of handler lifecycle, which keeps the library clean for
callers that configure their own root handler, and keeps pytest's `caplog` fixture
working correctly (caplog intercepts at the root; stage modules that don't attach
handlers propagate records upward naturally).

Callers (e.g. the CLI) call `configure_logging` once at startup. Tests that only
want to inspect records use `caplog.at_level` without calling this function at all.
"""

from __future__ import annotations

import logging
import sys

# Map integer verbosity flags (e.g. -v count) to logging levels.
# Anything >= 2 is treated as DEBUG; 0 (quiet) gets WARNING.
_LEVELS = {0: logging.WARNING, 1: logging.INFO, 2: logging.DEBUG}


def configure_logging(verbosity: int = 0, log_file: str | None = None) -> None:
    """Attach handlers to the `pdf_extractor` logger: stderr (verbosity-gated) + optional DEBUG file.

    Idempotent: handlers we add are tagged and removed on re-call so repeated CLI/test
    invocations don't stack duplicates. stdout is left untouched so it stays clean Markdown.
    When a log_file is given the logger passes DEBUG through and per-handler levels decide
    what each destination shows — so the file always gets the full per-block detail even if
    the console is quiet.

    Args:
        verbosity: 0=WARNING on stderr, 1=INFO, 2+=DEBUG. Default 0 (quiet console).
        log_file:  Optional path for a DEBUG-level file log. File is overwritten each
                   run (mode="w") so successive runs produce clean diffable files.
    """
    console_level = _LEVELS.get(verbosity, logging.DEBUG)
    logger = logging.getLogger("pdf_extractor")

    # If a full-detail file is requested, the logger must not filter at INFO/WARNING —
    # we let each handler decide what it accepts. Otherwise clamp at console level to
    # avoid generating records nobody will read.
    logger.setLevel(logging.DEBUG if log_file else console_level)

    # Drop any previously-added handlers (identified by our tag) before re-adding them.
    # This is what makes the function idempotent: a second call replaces, not stacks.
    for handler in list(logger.handlers):
        if getattr(handler, "_pdf_extractor_handler", False):
            # close() first so a prior FileHandler releases its file descriptor /
            # write-lock now, rather than waiting for non-deterministic GC finalization.
            handler.close()
            logger.removeHandler(handler)

    # Console handler: write to stderr so stdout stays clean Markdown output.
    console = logging.StreamHandler(sys.stderr)
    console.setLevel(console_level)
    console.setFormatter(logging.Formatter("%(levelname)s %(name)s: %(message)s"))
    # Tag so idempotent removal can find it on the next call.
    console._pdf_extractor_handler = True
    logger.addHandler(console)

    if log_file:
        # Full-detail, timestamped, fresh file per run (mode="w") for diffing across runs.
        # Level is always DEBUG — the file is the complete audit trail regardless of
        # how chatty the console is.
        file_handler = logging.FileHandler(log_file, mode="w", encoding="utf-8")
        file_handler.setLevel(logging.DEBUG)
        file_handler.setFormatter(
            logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s")
        )
        file_handler._pdf_extractor_handler = True
        logger.addHandler(file_handler)
