"""Tests for stage-level logging instrumentation across the pipeline.

Each stage must emit structured log records so operators can trace document flow:
  - INFO: per-stage summaries (counts, timings, key metrics)
  - DEBUG: per-block breakdown showing how each page is torn into typed pieces

These tests use pytest's `caplog` fixture so records propagate to the root logger
without needing any handler configuration — exactly what library code should do.
"""

import logging

from pdf_extractor.pipeline import run_sync
from pdf_extractor.logconfig import configure_logging


def test_each_stage_emits_info_summary(build_pdf, caplog):
    path = build_pdf("log.pdf", [[{"text": "Big Title", "size": 24},
                                   {"text": "ordinary body text", "size": 11}]])
    with caplog.at_level(logging.DEBUG, logger="pdf_extractor"):
        run_sync(path)
    msgs = "\n".join(r.getMessage() for r in caplog.records)
    assert "ingested" in msgs            # ingest summary
    assert "page 0" in msgs              # extract per-page summary
    assert "collated" in msgs            # collate/REDUCE summary
    assert "exported" in msgs            # export summary


def test_debug_shows_per_block_breakdown(build_pdf, caplog):
    path = build_pdf("log2.pdf", [[{"text": "first"}, {"text": "second"}]])
    with caplog.at_level(logging.DEBUG, logger="pdf_extractor"):
        run_sync(path)
    debug_block_lines = [r.getMessage() for r in caplog.records
                         if r.levelno == logging.DEBUG and "#0" in r.getMessage()]
    assert debug_block_lines  # at least one per-block DEBUG line (reading_order 0)


def test_configure_logging_writes_detailed_file(build_pdf, tmp_path):
    # The file handler must capture full DEBUG even though console verbosity is 0 (quiet).
    log_path = tmp_path / "run.log"
    configure_logging(verbosity=0, log_file=str(log_path))
    path = build_pdf("log3.pdf", [[{"text": "Heading", "size": 20}, {"text": "body", "size": 11}]])
    run_sync(path)
    logging.getLogger("pdf_extractor").handlers  # touch to ensure configured
    contents = log_path.read_text(encoding="utf-8")
    assert "ingested" in contents          # INFO present in file
    assert "exported" in contents
    # DEBUG per-block detail present in file regardless of console level
    assert "#0" in contents


def test_configure_logging_is_idempotent(tmp_path):
    # Calling twice must not stack duplicate handlers on the pdf_extractor logger.
    logger = logging.getLogger("pdf_extractor")
    configure_logging(verbosity=1)
    n1 = len([h for h in logger.handlers if getattr(h, "_pdf_extractor_handler", False)])
    configure_logging(verbosity=2)
    n2 = len([h for h in logger.handlers if getattr(h, "_pdf_extractor_handler", False)])
    assert n1 == n2 == 1
