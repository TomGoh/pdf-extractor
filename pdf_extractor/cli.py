"""Command-line entry point: extract a PDF to Markdown beside it, with logging.

Thin glue over the pipeline — no PDF logic here. Parses an optional -v/-vv verbosity
flag (which controls only how much is printed to stderr) and ALWAYS writes a detailed,
full-DEBUG <pdf>.log next to the <pdf>.md, so every run leaves a complete structural
record we can diff across runs and PDFs even when the console was kept quiet.
"""

from __future__ import annotations

import sys
from pathlib import Path

from pdf_extractor.ingest import IngestError
from pdf_extractor.logconfig import configure_logging
from pdf_extractor.pipeline import run_sync

_USAGE = "usage: python -m pdf_extractor [-v|-vv] <file.pdf>"


def _parse_args(argv: list[str]) -> tuple[str | None, int]:
    """Split argv into (pdf_path, verbosity); return (None, verbosity) on a usage error.

    Hand-rolled rather than argparse so we keep the simple "return 2 on bad args" contract
    and avoid argparse calling sys.exit itself. -v adds one verbosity level, -vv adds two.
    """
    verbosity = 0
    positionals: list[str] = []
    for arg in argv:
        if arg in ("-v", "--verbose"):
            verbosity += 1
        elif arg == "-vv":
            verbosity += 2
        elif arg.startswith("-"):
            return None, verbosity  # unknown flag → usage error
        else:
            positionals.append(arg)
    # Exactly one positional (the PDF path) is required.
    if len(positionals) != 1:
        return None, verbosity
    return positionals[0], verbosity


def main(argv: list[str] | None = None) -> int:
    """Extract argv[0]'s PDF → Markdown + log file. Returns 0 ok / 1 ingest error / 2 bad args."""
    argv = argv if argv is not None else sys.argv[1:]
    pdf_path, verbosity = _parse_args(argv)
    if pdf_path is None:
        print(_USAGE, file=sys.stderr)
        return 2

    # Detailed log always lives beside the PDF and captures full DEBUG regardless of the
    # console verbosity, so the structural record survives even on a quiet run.
    log_path = Path(pdf_path).with_suffix(".log")
    configure_logging(verbosity=verbosity, log_file=str(log_path))

    try:
        document, markdown = run_sync(pdf_path)
    except IngestError as exc:
        # Input boundary failed — report to stderr and exit non-zero. The .log already
        # captured the pipeline-start line for post-mortem.
        print(f"ingest failed: {exc}", file=sys.stderr)
        return 1

    out = Path(pdf_path).with_suffix(".md")
    out.write_text(markdown, encoding="utf-8")
    print(
        f"wrote {out} and {log_path} "
        f"({len(document.blocks)} blocks, {len(document.warnings)} warnings)"
    )
    for w in document.warnings:
        print(f"  warning p{w.page_index}: {w.kind} — {w.detail}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
