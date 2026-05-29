from __future__ import annotations

import hashlib
from dataclasses import dataclass

import fitz


class IngestError(Exception):
    """Raised at the input boundary; the prototype fails fast and loud."""


@dataclass
class IngestResult:
    path: str
    doc_hash: str
    page_count: int
    metadata: dict


def ingest(path: str) -> IngestResult:
    try:
        doc = fitz.open(path)
    except Exception as exc:
        raise IngestError(f"cannot open {path!r}: {exc}") from exc

    try:
        if doc.needs_pass:
            raise IngestError(f"{path!r} is encrypted (password required)")
        if doc.page_count == 0:
            raise IngestError(f"{path!r} has zero pages")
        page_count = doc.page_count
        metadata = dict(doc.metadata or {})
    finally:
        doc.close()

    with open(path, "rb") as fh:
        doc_hash = hashlib.sha256(fh.read()).hexdigest()

    return IngestResult(path=path, doc_hash=doc_hash, page_count=page_count, metadata=metadata)
