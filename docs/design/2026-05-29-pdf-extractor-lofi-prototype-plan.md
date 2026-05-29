# PDF Extractor Low-Fi Prototype — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a minimal deterministic walking skeleton that extracts an academic PDF to Markdown, verifying the IR contract and the map/reduce pipeline shape.

**Architecture:** Plain `asyncio` map/reduce. `ingest` validates the file (fail-fast boundary). The **map** step runs `extract_page` independently per page — each opens its own PyMuPDF handle so map units share no mutable state. The **reduce** step (`collate`) sorts results by `page_index` and flattens to one `Document`. `export_markdown` consumes the IR.

**Tech Stack:** Python ≥3.10, managed with **`uv`** (env + deps + runner), PyMuPDF (`fitz`) for PDF parsing, `pytest` for tests, `asyncio` for the map/reduce orchestration.

**Plan location note:** Saved under `docs/design/` to match the repo's existing doc convention (parent + prototype specs both live there), not the skill default `docs/superpowers/plans/`.

**Spec:** [`2026-05-29-pdf-extractor-prototype-design.md`](./2026-05-29-pdf-extractor-prototype-design.md)

---

## File Structure

```
pdf_extractor/
  __init__.py        # package marker
  ir.py              # Block, Document, Warning dataclasses + make_block_id
  ingest.py          # ingest() + IngestResult + IngestError (fail-fast boundary)
  extract.py         # extract_page() + PageResult (the MAP unit)
  collate.py         # collate() (the REDUCE unit)
  export.py          # export_markdown() (IR consumer)
  pipeline.py        # run() async orchestration + run_sync() helper
  cli.py             # python -m pdf_extractor <pdf> → writes .md
tests/
  conftest.py        # build_pdf fixture (synthetic PDFs via fitz)
  test_ir.py
  test_ingest.py
  test_extract.py
  test_collate.py
  test_export.py
  test_pipeline.py
pyproject.toml
```

Each module has one responsibility and depends only on `ir` (plus `fitz` where it touches PDFs). `pipeline` wires them; nothing imports `pipeline` except `cli` and its test.

---

### Task 1: Project scaffold + synthetic-PDF test fixture

**Files:**
- Create: `pyproject.toml`
- Create: `pdf_extractor/__init__.py`
- Create: `tests/conftest.py`
- Test: `tests/conftest.py` is exercised by a smoke test in `tests/test_ir.py` (Task 2); here we just verify install + collection.

- [ ] **Step 1: Create `pyproject.toml`**

```toml
[project]
name = "pdf-extractor"
version = "0.0.1"
description = "Low-fi PDF extraction prototype"
requires-python = ">=3.10"
dependencies = ["pymupdf>=1.24"]

[dependency-groups]
dev = ["pytest>=8"]

[build-system]
requires = ["setuptools>=68"]
build-backend = "setuptools.build_meta"

[tool.setuptools.packages.find]
include = ["pdf_extractor*"]

[tool.pytest.ini_options]
testpaths = ["tests"]
addopts = "-q"
```

- [ ] **Step 2: Create the package marker and `.gitignore`**

`pdf_extractor/__init__.py`:

```python
"""Low-fi PDF extraction prototype."""
```

`.gitignore`:

```
.venv/
__pycache__/
*.pyc
.pytest_cache/
```

- [ ] **Step 3: Create the `build_pdf` fixture**

`tests/conftest.py`:

```python
import fitz
import pytest


@pytest.fixture
def build_pdf(tmp_path):
    """Return a builder that writes a synthetic PDF and returns its path.

    pages: list of page specs. Each page spec is a list of item dicts:
        {"text": str, "size": float = 11, "bold": bool = False}
    An empty list [] produces a page with no text (for degrade tests).
    """
    def _build(name, pages):
        path = tmp_path / name
        doc = fitz.open()
        for spec in pages:
            page = doc.new_page()
            y = 72.0
            for item in spec:
                size = item.get("size", 11)
                fontname = "hebo" if item.get("bold") else "helv"
                page.insert_text((72, y), item["text"], fontsize=size, fontname=fontname)
                y += size * 1.6
        doc.save(str(path))
        doc.close()
        return str(path)

    return _build
```

- [ ] **Step 4: Pin Python 3.12, sync the environment, verify collection**

System Python may be 3.14, which lacks reliable PyMuPDF wheels. Pin a compatible interpreter first (uv will download it if absent):

Run: `uv python pin 3.12 && uv sync && uv run pytest --collect-only`
Expected: `.python-version` is written; `uv` creates `.venv` on 3.12, installs `pymupdf` + `pytest` + the project; pytest reports "no tests ran" / collects 0 items without import errors.

- [ ] **Step 5: Commit**

```bash
git add pyproject.toml uv.lock .python-version pdf_extractor/__init__.py .gitignore tests/conftest.py
git commit -m "chore: scaffold pdf_extractor package (uv) and PDF test fixture"
```

---

### Task 2: IR dataclasses

**Files:**
- Create: `pdf_extractor/ir.py`
- Test: `tests/test_ir.py`

- [ ] **Step 1: Write the failing test**

`tests/test_ir.py`:

```python
import fitz
from pdf_extractor.ir import Block, Document, Warning, make_block_id


def test_make_block_id_is_stable_and_short():
    a = make_block_id(0, (1, 2, 3, 4), "Hello world")
    b = make_block_id(0, (1, 2, 3, 4), "Hello world")
    assert a == b
    assert len(a) == 12


def test_make_block_id_varies_with_inputs():
    base = make_block_id(0, (1, 2, 3, 4), "Hello")
    assert make_block_id(1, (1, 2, 3, 4), "Hello") != base
    assert make_block_id(0, (9, 9, 9, 9), "Hello") != base
    assert make_block_id(0, (1, 2, 3, 4), "Goodbye") != base


def test_document_holds_blocks_and_warnings():
    block = Block(
        id="abc", page_index=0, bbox=(0, 0, 1, 1), type="paragraph",
        text_raw="hi", reading_order=0, meta={"size": 11.0, "font": "helv", "is_bold": False},
    )
    doc = Document(
        doc_hash="deadbeef", page_count=1, blocks=[block],
        metadata={"title": "T"}, warnings=[Warning(0, "empty_page", "no text")],
    )
    assert doc.blocks[0].text_raw == "hi"
    assert doc.warnings[0].kind == "empty_page"


def test_build_pdf_fixture_smoke(build_pdf):
    path = build_pdf("smoke.pdf", [[{"text": "Hello"}]])
    doc = fitz.open(path)
    assert doc.page_count == 1
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/test_ir.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'pdf_extractor.ir'`

- [ ] **Step 3: Write minimal implementation**

`pdf_extractor/ir.py`:

```python
from __future__ import annotations

import hashlib
from dataclasses import dataclass, field


@dataclass
class Warning:
    page_index: int
    kind: str
    detail: str


@dataclass
class Block:
    id: str
    page_index: int
    bbox: tuple[float, float, float, float]
    type: str  # "heading" | "paragraph" | "other"
    text_raw: str  # immutable-origin text; the ONLY text field in the prototype
    reading_order: int
    meta: dict


@dataclass
class Document:
    doc_hash: str
    page_count: int
    blocks: list[Block]
    metadata: dict
    warnings: list[Warning] = field(default_factory=list)


def make_block_id(page_index: int, bbox: tuple, text_raw: str) -> str:
    key = f"{page_index}:{tuple(round(c, 2) for c in bbox)}:{text_raw[:80]}"
    return hashlib.sha1(key.encode("utf-8")).hexdigest()[:12]
```

- [ ] **Step 4: Run test to verify it passes**

Run: `uv run pytest tests/test_ir.py -v`
Expected: PASS (4 passed)

- [ ] **Step 5: Commit**

```bash
git add pdf_extractor/ir.py tests/test_ir.py
git commit -m "feat: add IR dataclasses (Block, Document, Warning) with text_raw"
```

---

### Task 3: Ingest (fail-fast input boundary)

**Files:**
- Create: `pdf_extractor/ingest.py`
- Test: `tests/test_ingest.py`

- [ ] **Step 1: Write the failing test**

`tests/test_ingest.py`:

```python
import fitz
import pytest
from pdf_extractor.ingest import ingest, IngestResult, IngestError


def test_ingest_returns_metadata_and_page_count(build_pdf):
    path = build_pdf("two.pdf", [[{"text": "p1"}], [{"text": "p2"}]])
    result = ingest(path)
    assert isinstance(result, IngestResult)
    assert result.page_count == 2
    assert result.path == path
    assert len(result.doc_hash) == 64  # sha256 hex
    assert isinstance(result.metadata, dict)


def test_ingest_missing_file_fails_fast(tmp_path):
    with pytest.raises(IngestError):
        ingest(str(tmp_path / "does-not-exist.pdf"))


def test_ingest_encrypted_file_fails_fast(tmp_path):
    path = str(tmp_path / "locked.pdf")
    doc = fitz.open()
    doc.new_page().insert_text((72, 72), "secret")
    doc.save(path, encryption=fitz.PDF_ENCRYPT_AES_256, user_pw="pw", owner_pw="pw")
    doc.close()
    with pytest.raises(IngestError):
        ingest(path)
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/test_ingest.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'pdf_extractor.ingest'`

- [ ] **Step 3: Write minimal implementation**

`pdf_extractor/ingest.py`:

```python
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
```

- [ ] **Step 4: Run test to verify it passes**

Run: `uv run pytest tests/test_ingest.py -v`
Expected: PASS (3 passed)

- [ ] **Step 5: Commit**

```bash
git add pdf_extractor/ingest.py tests/test_ingest.py
git commit -m "feat: add ingest() with fail-fast on bad/encrypted input"
```

---

### Task 4: Extract page (the MAP unit)

**Files:**
- Create: `pdf_extractor/extract.py`
- Test: `tests/test_extract.py`

- [ ] **Step 1: Write the failing test**

`tests/test_extract.py`:

```python
from pdf_extractor.extract import extract_page, PageResult


def test_extract_page_produces_blocks_with_text_raw(build_pdf):
    path = build_pdf("body.pdf", [[{"text": "Hello world", "size": 11}]])
    result = extract_page(path, 0)
    assert isinstance(result, PageResult)
    assert result.page_index == 0
    assert any("Hello world" in b.text_raw for b in result.blocks)
    assert all(b.page_index == 0 for b in result.blocks)


def test_extract_page_detects_heading_by_larger_font(build_pdf):
    path = build_pdf("head.pdf", [[
        {"text": "Big Title", "size": 24},
        {"text": "ordinary body text here", "size": 11},
        {"text": "more ordinary body text", "size": 11},
    ]])
    result = extract_page(path, 0)
    types = {b.text_raw.split()[0]: b.type for b in result.blocks if b.text_raw.strip()}
    assert types.get("Big") == "heading"
    assert types.get("ordinary") == "paragraph"


def test_extract_page_reading_order_is_sequential(build_pdf):
    path = build_pdf("order.pdf", [[
        {"text": "first line"},
        {"text": "second line"},
        {"text": "third line"},
    ]])
    result = extract_page(path, 0)
    orders = [b.reading_order for b in result.blocks]
    assert orders == sorted(orders)
    assert orders == list(range(len(orders)))


def test_extract_empty_page_yields_warning_not_crash(build_pdf):
    path = build_pdf("empty.pdf", [[]])
    result = extract_page(path, 0)
    assert result.blocks == []
    assert any(w.kind == "empty_page" and w.page_index == 0 for w in result.warnings)
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/test_extract.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'pdf_extractor.extract'`

- [ ] **Step 3: Write minimal implementation**

`pdf_extractor/extract.py`:

```python
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field

import fitz

from pdf_extractor.ir import Block, Warning, make_block_id

_BOLD_FLAG = 1 << 4  # PyMuPDF span flag bit for bold
_HEADING_RATIO = 1.15  # block max font must exceed body font by this factor


@dataclass
class PageResult:
    page_index: int
    blocks: list[Block]
    warnings: list[Warning] = field(default_factory=list)


def _spans(text_block: dict):
    for line in text_block.get("lines", []):
        for span in line.get("spans", []):
            yield span


def _block_text(text_block: dict) -> str:
    lines = []
    for line in text_block.get("lines", []):
        line_text = "".join(span.get("text", "") for span in line.get("spans", []))
        lines.append(line_text)
    return " ".join(t.strip() for t in lines if t.strip()).strip()


def _body_size(text_blocks: list[dict]) -> float:
    sizes = Counter()
    for tb in text_blocks:
        for span in _spans(tb):
            sizes[round(span.get("size", 0), 1)] += len(span.get("text", ""))
    if not sizes:
        return 0.0
    return max(sizes.items(), key=lambda kv: kv[1])[0]


def extract_page(path: str, page_index: int) -> PageResult:
    """MAP unit: open own handle, extract one page, return independent result."""
    try:
        doc = fitz.open(path)
        try:
            page = doc.load_page(page_index)
            raw = page.get_text("dict")
        finally:
            doc.close()
    except Exception as exc:
        return PageResult(page_index, [], [Warning(page_index, "extraction_failed", str(exc))])

    text_blocks = [b for b in raw.get("blocks", []) if b.get("type") == 0]
    body = _body_size(text_blocks)

    blocks: list[Block] = []
    order = 0
    for tb in text_blocks:
        text = _block_text(tb)
        if not text:
            continue
        block_spans = list(_spans(tb))
        max_size = max((s.get("size", 0) for s in block_spans), default=0.0)
        is_bold = any(s.get("flags", 0) & _BOLD_FLAG for s in block_spans)
        font = block_spans[0].get("font", "") if block_spans else ""
        btype = "heading" if (body and max_size > body * _HEADING_RATIO) else "paragraph"
        bbox = tuple(round(c, 2) for c in tb["bbox"])
        blocks.append(Block(
            id=make_block_id(page_index, bbox, text),
            page_index=page_index, bbox=bbox, type=btype, text_raw=text,
            reading_order=order,
            meta={"size": round(max_size, 1), "font": font, "is_bold": is_bold},
        ))
        order += 1

    warnings = [] if blocks else [Warning(page_index, "empty_page", "no extractable text")]
    return PageResult(page_index, blocks, warnings)
```

- [ ] **Step 4: Run test to verify it passes**

Run: `uv run pytest tests/test_extract.py -v`
Expected: PASS (4 passed)

- [ ] **Step 5: Commit**

```bash
git add pdf_extractor/extract.py tests/test_extract.py
git commit -m "feat: add extract_page MAP unit with crude heading typing"
```

---

### Task 5: Collate (the REDUCE unit)

**Files:**
- Create: `pdf_extractor/collate.py`
- Test: `tests/test_collate.py`

- [ ] **Step 1: Write the failing test**

`tests/test_collate.py`:

```python
from pdf_extractor.collate import collate
from pdf_extractor.ingest import IngestResult
from pdf_extractor.extract import PageResult
from pdf_extractor.ir import Block, Warning


def _block(page_index, order, text):
    return Block(
        id=f"{page_index}-{order}", page_index=page_index, bbox=(0, 0, 1, 1),
        type="paragraph", text_raw=text, reading_order=order,
        meta={"size": 11.0, "font": "helv", "is_bold": False},
    )


def _ingest(page_count):
    return IngestResult(path="x.pdf", doc_hash="h", page_count=page_count, metadata={"title": "T"})


def test_collate_orders_pages_by_index_despite_out_of_order_arrival():
    # Pages arrive 2, 0, 1 — the REDUCE step must restore page_index order.
    page2 = PageResult(2, [_block(2, 0, "p2")])
    page0 = PageResult(0, [_block(0, 0, "p0")])
    page1 = PageResult(1, [_block(1, 0, "p1")])
    doc = collate(_ingest(3), [page2, page0, page1])
    assert [b.text_raw for b in doc.blocks] == ["p0", "p1", "p2"]


def test_collate_preserves_reading_order_within_page():
    page0 = PageResult(0, [_block(0, 0, "a"), _block(0, 1, "b")])
    doc = collate(_ingest(1), [page0])
    assert [b.text_raw for b in doc.blocks] == ["a", "b"]


def test_collate_carries_metadata_warnings_and_hash():
    page0 = PageResult(0, [], [Warning(0, "empty_page", "no text")])
    doc = collate(_ingest(1), [page0])
    assert doc.doc_hash == "h"
    assert doc.page_count == 1
    assert doc.metadata == {"title": "T"}
    assert doc.warnings[0].kind == "empty_page"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/test_collate.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'pdf_extractor.collate'`

- [ ] **Step 3: Write minimal implementation**

`pdf_extractor/collate.py`:

```python
from __future__ import annotations

from pdf_extractor.extract import PageResult
from pdf_extractor.ingest import IngestResult
from pdf_extractor.ir import Document


def collate(ingest_result: IngestResult, page_results: list[PageResult]) -> Document:
    """REDUCE unit: sort pages by index, flatten blocks, assemble Document."""
    ordered = sorted(page_results, key=lambda pr: pr.page_index)
    blocks = []
    warnings = []
    for pr in ordered:
        blocks.extend(pr.blocks)
        warnings.extend(pr.warnings)
    return Document(
        doc_hash=ingest_result.doc_hash,
        page_count=ingest_result.page_count,
        blocks=blocks,
        metadata=ingest_result.metadata,
        warnings=warnings,
    )
```

- [ ] **Step 4: Run test to verify it passes**

Run: `uv run pytest tests/test_collate.py -v`
Expected: PASS (3 passed)

- [ ] **Step 5: Commit**

```bash
git add pdf_extractor/collate.py tests/test_collate.py
git commit -m "feat: add collate REDUCE unit (page_index-sorted flatten)"
```

---

### Task 6: Export to Markdown

**Files:**
- Create: `pdf_extractor/export.py`
- Test: `tests/test_export.py`

- [ ] **Step 1: Write the failing test**

`tests/test_export.py`:

```python
from pdf_extractor.export import export_markdown
from pdf_extractor.ir import Block, Document


def _block(order, text, btype="paragraph", size=11.0):
    return Block(
        id=str(order), page_index=0, bbox=(0, 0, 1, 1), type=btype,
        text_raw=text, reading_order=order,
        meta={"size": size, "font": "helv", "is_bold": btype == "heading"},
    )


def _doc(blocks):
    return Document(doc_hash="h", page_count=1, blocks=blocks, metadata={}, warnings=[])


def test_export_renders_paragraphs_and_headings():
    doc = _doc([_block(0, "Title", "heading", 24.0), _block(1, "Some body text.")])
    md = export_markdown(doc)
    assert "# Title" in md
    assert "Some body text." in md


def test_export_uses_two_heading_levels_by_relative_size():
    doc = _doc([
        _block(0, "Top", "heading", 24.0),
        _block(1, "Sub", "heading", 16.0),
        _block(2, "body"),
    ])
    md = export_markdown(doc)
    assert "# Top" in md
    assert "## Sub" in md


def test_export_blocks_separated_by_blank_lines():
    doc = _doc([_block(0, "one"), _block(1, "two")])
    md = export_markdown(doc)
    assert "one\n\ntwo" in md
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/test_export.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'pdf_extractor.export'`

- [ ] **Step 3: Write minimal implementation**

`pdf_extractor/export.py`:

```python
from __future__ import annotations

from pdf_extractor.ir import Document


def export_markdown(document: Document) -> str:
    heading_sizes = sorted(
        {b.meta.get("size", 0.0) for b in document.blocks if b.type == "heading"},
        reverse=True,
    )

    def heading_prefix(size: float) -> str:
        # Largest heading size -> "# "; any smaller heading size -> "## ".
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
    return "\n\n".join(parts) + "\n"
```

- [ ] **Step 4: Run test to verify it passes**

Run: `uv run pytest tests/test_export.py -v`
Expected: PASS (3 passed)

- [ ] **Step 5: Commit**

```bash
git add pdf_extractor/export.py tests/test_export.py
git commit -m "feat: add export_markdown IR consumer with 2-level headings"
```

---

### Task 7: Pipeline (map/reduce orchestration) + CLI

**Files:**
- Create: `pdf_extractor/pipeline.py`
- Create: `pdf_extractor/cli.py`
- Test: `tests/test_pipeline.py`

- [ ] **Step 1: Write the failing test**

`tests/test_pipeline.py`:

```python
from pdf_extractor.pipeline import run_sync
from pdf_extractor.ir import Document


def test_pipeline_end_to_end_multipage(build_pdf):
    path = build_pdf("paper.pdf", [
        [{"text": "Section One", "size": 24}, {"text": "intro paragraph text", "size": 11}],
        [{"text": "Section Two", "size": 24}, {"text": "second page body text", "size": 11}],
        [{"text": "Section Three", "size": 24}, {"text": "third page body text", "size": 11}],
    ])
    document, markdown = run_sync(path)
    assert isinstance(document, Document)
    assert document.page_count == 3
    # Every page contributed blocks in page order.
    assert [b.page_index for b in document.blocks] == sorted(b.page_index for b in document.blocks)
    assert "# Section One" in markdown
    assert "# Section Three" in markdown


def test_pipeline_every_page_represented_or_warned(build_pdf):
    # Middle page is empty -> must surface a warning, not crash, and other pages survive.
    path = build_pdf("gappy.pdf", [
        [{"text": "page zero body"}],
        [],
        [{"text": "page two body"}],
    ])
    document, markdown = run_sync(path)
    represented = {b.page_index for b in document.blocks}
    warned = {w.page_index for w in document.warnings}
    for i in range(document.page_count):
        assert i in represented or i in warned
    assert 1 in warned
    assert "page zero body" in markdown and "page two body" in markdown
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/test_pipeline.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'pdf_extractor.pipeline'`

- [ ] **Step 3: Write minimal implementation**

`pdf_extractor/pipeline.py`:

```python
from __future__ import annotations

import asyncio

from pdf_extractor.collate import collate
from pdf_extractor.export import export_markdown
from pdf_extractor.extract import extract_page
from pdf_extractor.ingest import ingest
from pdf_extractor.ir import Document


async def run(path: str) -> tuple[Document, str]:
    ingest_result = ingest(path)  # fail-fast boundary (may raise IngestError)

    # MAP: each page extracted independently and concurrently. extract_page
    # opens its own handle, so map units share no mutable PyMuPDF state.
    page_results = await asyncio.gather(*[
        asyncio.to_thread(extract_page, path, i)
        for i in range(ingest_result.page_count)
    ])

    # REDUCE: restore page_index order and flatten to one Document.
    document = collate(ingest_result, list(page_results))
    return document, export_markdown(document)


def run_sync(path: str) -> tuple[Document, str]:
    return asyncio.run(run(path))
```

`pdf_extractor/cli.py`:

```python
from __future__ import annotations

import sys
from pathlib import Path

from pdf_extractor.ingest import IngestError
from pdf_extractor.pipeline import run_sync


def main(argv: list[str] | None = None) -> int:
    argv = argv if argv is not None else sys.argv[1:]
    if len(argv) != 1:
        print("usage: python -m pdf_extractor <file.pdf>", file=sys.stderr)
        return 2
    pdf_path = argv[0]
    try:
        document, markdown = run_sync(pdf_path)
    except IngestError as exc:
        print(f"ingest failed: {exc}", file=sys.stderr)
        return 1
    out = Path(pdf_path).with_suffix(".md")
    out.write_text(markdown, encoding="utf-8")
    print(f"wrote {out} ({len(document.blocks)} blocks, {len(document.warnings)} warnings)")
    for w in document.warnings:
        print(f"  warning p{w.page_index}: {w.kind} — {w.detail}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
```

- [ ] **Step 4: Run test to verify it passes**

Run: `uv run pytest tests/test_pipeline.py -v`
Expected: PASS (2 passed)

- [ ] **Step 5: Run the full suite**

Run: `uv run pytest -v`
Expected: PASS (all tasks' tests green)

- [ ] **Step 6: Commit**

```bash
git add pdf_extractor/pipeline.py pdf_extractor/cli.py tests/test_pipeline.py
git commit -m "feat: add asyncio map/reduce pipeline and CLI entry point"
```

---

### Task 8: Run the corpus and write the Observed Failures note

This task produces the prototype's real deliverable (spec §6): evidence of where deterministic extraction breaks on academic PDFs. It is manual and has no automated test.

**Files:**
- Create: `docs/design/2026-05-29-observed-failures.md`
- (Use) `corpus/` — a local, **git-ignored** folder of 3–5 academic PDFs (do not commit copyrighted papers).

- [ ] **Step 1: Add `corpus/` to `.gitignore`**

Append to the existing `.gitignore` (created in Task 1):

```
corpus/
*.md.bak
```

- [ ] **Step 2: Gather the corpus**

Place 3–5 academic PDFs in `corpus/`: one clean single-column, two 2-column, one math-heavy, one table-heavy. (arXiv PDFs are convenient sources.)

- [ ] **Step 3: Run the pipeline on each**

Run: `for f in corpus/*.pdf; do uv run python -m pdf_extractor "$f"; done`
Expected: each run prints a summary line + any warnings, and writes a sibling `.md`.

- [ ] **Step 4: Eyeball each `.md` against its PDF and record findings**

Create `docs/design/2026-05-29-observed-failures.md` with one section per PDF. For each, note concretely what broke, e.g.:

```markdown
# Observed Failures — Low-Fi Prototype Run (2026-05-29)

## paper-2col-A.pdf (2-column)
- Reading order interleaved columns on pp. 3–7 (left/right lines alternated).
- Section headings detected, but sub-headings same font size as body → missed.

## paper-math.pdf (math-heavy)
- Display equations fragmented into per-symbol gibberish; classified as paragraphs.

## report-tables.pdf (table-heavy)
- Table on p.2 flattened to space-separated text; columns unrecoverable.

## Summary — capabilities this justifies next
- Multi-column reading order (XY-cut / column detection)
- Equation handling (equation block type)
- Table structure extraction
```

- [ ] **Step 5: Commit the findings note**

```bash
git add .gitignore docs/design/2026-05-29-observed-failures.md
git commit -m "docs: record observed extraction failures from prototype corpus run"
```

---

## Self-Review

**Spec coverage:**
- IR contract (spec §4) → Task 2. ✓ `text_raw` present from day 1.
- Map/reduce shape (spec §3, success §2.2) → `extract_page` independence (Task 4) + `collate` sort (Task 5) + `pipeline` (Task 7). ✓ Out-of-order reduce property tested in Task 5.
- Fail-fast ingest (spec §5) → Task 3. ✓ missing + encrypted tested.
- Degrade-not-crash (spec §5, success §2.4) → empty-page warning in Task 4, end-to-end in Task 7. ✓
- Every page represented or warned (success §2.3) → Task 7 `test_pipeline_every_page_represented_or_warned`. ✓
- Markdown export (spec §3) → Task 6. ✓
- Observed Failures deliverable (spec §6) → Task 8. ✓
- Light/structural testing (spec §7) → unit tests per task; manual eyeball in Task 8. ✓

**Placeholder scan:** No TBD/TODO; every code step shows complete code; every command has expected output. ✓ (Task 8 is intentionally manual — it has no test because it is the human-judgment deliverable, which the spec calls for.)

**Type consistency:** `Block(id, page_index, bbox, type, text_raw, reading_order, meta)`, `Document(doc_hash, page_count, blocks, metadata, warnings)`, `Warning(page_index, kind, detail)`, `PageResult(page_index, blocks, warnings)`, `IngestResult(path, doc_hash, page_count, metadata)` — used identically across Tasks 2–7. `extract_page(path, page_index)`, `collate(ingest_result, page_results)`, `export_markdown(document)`, `run(path)`/`run_sync(path)` — signatures consistent between definition and call sites. ✓

**Scope:** Single subsystem, one coherent plan. ✓

---

## Addendum — Observability (Tasks 9–10, added 2026-05-29)

Added after the first corpus run: instrument each pipeline stage with logging so we can *see*
how the document is divided into blocks and how the process tears it apart — the signal that
informs next-step decisions.

**Design:**
- Stdlib `logging`. Each stage does `logger = logging.getLogger(__name__)` and logs; stage
  modules NEVER configure handlers (keeps library use clean and `caplog` tests working via
  propagation). Only the CLI configures output.
- New `pdf_extractor/logconfig.py` with `configure_logging(verbosity: int, log_file: str | None = None)`
  — idempotent. The `pdf_extractor` logger level is set to DEBUG whenever a `log_file` is given so
  all records flow; per-handler levels then gate each destination:
  - **stderr handler** at the verbosity level (0→WARNING default, 1→INFO, 2+→DEBUG) — stdout stays clean Markdown.
  - **file handler** (when `log_file` set) ALWAYS at DEBUG, timestamped formatter (`%(asctime)s %(levelname)s %(name)s: %(message)s`), `mode="w"` — a complete per-run record independent of console verbosity, for diffing extraction structure across runs/PDFs.
- **INFO = per-stage summaries:** ingest (pages, hash), extract/MAP (per page: kept/raw blocks,
  headings, paragraphs, body size), collate/REDUCE (pages→blocks, warnings, order restored),
  export (blocks rendered, skipped 'other', char count), pipeline (start/MAP dispatch/done).
- **DEBUG = per-block "torn in pieces" view:** one line per block — `p{page}#{order} {type}
  size=… bbox=… "{text[:40]}"` — plus collate's arrival-vs-sorted page order.
- CLI gains `-v`/`-vv`; manual arg parse preserves the existing exit-2-on-bad-args contract.
  CLI always writes a detailed `<pdf>.log` (full DEBUG) beside the `<pdf>.md`, and reports both.

**Task 9** = `logconfig.py` (`configure_logging` with stderr + optional DEBUG file handler) +
instrument `ingest`/`extract`/`collate`/`export`/`pipeline` + `tests/test_logging.py` (caplog
asserts each stage logs + a per-block DEBUG line; file handler writes full DEBUG to a path).
**Task 10** = CLI `-v`/`-vv` parsing wired to `configure_logging`, writes `<pdf>.log` always +
`tests/test_cli.py` (exit codes 0/1/2, flag handling, `.log` file created with DEBUG detail even
when console is quiet). All logging is additive — existing 19 tests stay green.

---

## Out of Scope (deferred to parent design / later iterations)

OCR, LLM/adjudication, repair loops, `StopPolicy`, `BoundaryContext`, confidence scoring, doc-level validation/repair, table structure, heading tree, cross-page stitching, the external-tool bake-off, and a reusable invariant harness.
