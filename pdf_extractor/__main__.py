"""__main__.py — makes the package runnable as `python -m pdf_extractor <file.pdf>`.

Python executes this file when the package is invoked with -m. Delegating
immediately to cli.main() keeps all argument-parsing and exit-code logic in one
place (cli.py), so this file is intentionally minimal — just an entry-point shim.
"""

from pdf_extractor.cli import main

raise SystemExit(main())
