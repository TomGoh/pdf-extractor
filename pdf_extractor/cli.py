"""cli.py — the thin command-line front end for the PDF extractor.

Responsibilities:
  1. Parse argv and emit usage errors (exit 2 on bad invocation).
  2. Call run_sync() and translate IngestError into a human-readable message
     on stderr (exit 1), so callers can distinguish "bad input" from a crash.
  3. Write the Markdown file beside the input PDF (same directory, .md suffix).
  4. Print a one-line summary plus a warning detail for every degraded page.

The CLI intentionally does no PDF logic — it is glue between the OS and
pipeline.py. If pipeline.py raises something other than IngestError, it
propagates as an unhandled exception with a full traceback (exit 1 via Python's
default behaviour), which is the right signal for unexpected bugs.
"""

from __future__ import annotations

import sys
from pathlib import Path

from pdf_extractor.ingest import IngestError
from pdf_extractor.pipeline import run_sync


def main(argv: list[str] | None = None) -> int:
    """Entry point for the CLI; returns an exit code.

    Args:
        argv: argument list to parse. Defaults to sys.argv[1:] so the function
              is both script-callable and test-callable (pass a custom list).

    Returns:
        0 on success, 1 on ingest failure, 2 on bad usage.
    """
    # Default to real command-line args when not called programmatically.
    argv = argv if argv is not None else sys.argv[1:]
    if len(argv) != 1:
        print("usage: python -m pdf_extractor <file.pdf>", file=sys.stderr)
        return 2

    pdf_path = argv[0]
    try:
        document, markdown = run_sync(pdf_path)
    except IngestError as exc:
        # IngestError is the expected failure mode for bad input (missing file,
        # encrypted, zero pages). Print a clean message rather than a traceback
        # so shell callers get actionable output on stderr.
        print(f"ingest failed: {exc}", file=sys.stderr)
        return 1

    # Write the Markdown output beside the source PDF, replacing its extension.
    # Using Path.with_suffix keeps the directory and stem intact.
    out = Path(pdf_path).with_suffix(".md")
    out.write_text(markdown, encoding="utf-8")

    # One-line summary gives the user enough to assess the extraction at a glance.
    print(f"wrote {out} ({len(document.blocks)} blocks, {len(document.warnings)} warnings)")

    # Print each warning so degraded pages (empty, corrupt) are visible without
    # requiring the caller to open the Markdown file or add --verbose.
    for w in document.warnings:
        print(f"  warning p{w.page_index}: {w.kind} — {w.detail}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
