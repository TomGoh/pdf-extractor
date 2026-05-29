"""The input boundary: validate the PDF up front and fail fast.

This is the one place in the pipeline that does NOT degrade gracefully. Everywhere
else a bad page becomes a Warning; here, an unusable input (unopenable, encrypted,
empty) is a hard error, because there is nothing downstream can do with it. Ingest
only *validates* and reads metadata — it does not hold the document open. The MAP
stage reopens the file per page, so each page extraction stays fully independent.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass

import fitz


class IngestError(Exception):
    """Raised at the input boundary; the prototype fails fast and loud."""


@dataclass
class IngestResult:
    path: str  # kept so the MAP stage can reopen the file per page
    doc_hash: str
    page_count: int
    metadata: dict


def ingest(path: str) -> IngestResult:
    """Open `path`, validate it, and return its identity + shape — or raise IngestError."""
    # Outer try: opening can fail (missing file, not a PDF). `doc` is unbound on
    # failure, so there is nothing to close — hence a separate try from the one below.
    try:
        doc = fitz.open(path)
    except Exception as exc:
        raise IngestError(f"cannot open {path!r}: {exc}") from exc

    # Inner try/finally: the doc is open, so it must be closed on every path. The
    # IngestError raised here is not swallowed — `finally` runs `close()`, then the
    # exception propagates as-is.
    try:
        if doc.needs_pass:
            raise IngestError(f"{path!r} is encrypted (password required)")
        if doc.page_count == 0:
            raise IngestError(f"{path!r} has zero pages")
        page_count = doc.page_count
        metadata = dict(doc.metadata or {})  # `or {}` guards against a None return
    finally:
        doc.close()

    # Hash the raw file bytes (not the fitz object) so the identity is independent of
    # the now-closed handle and reproducible across runs.
    with open(path, "rb") as fh:
        doc_hash = hashlib.sha256(fh.read()).hexdigest()

    return IngestResult(path=path, doc_hash=doc_hash, page_count=page_count, metadata=metadata)
