# PDF Extractor — Low-Fi Prototype Design

**Date:** 2026-05-29
**Status:** Design proposed
**Parent design:** [`2026-05-28-pdf-extractor-design.md`](./2026-05-28-pdf-extractor-design.md)
**Scope:** A deliberately minimal, deterministic walking skeleton to verify the two load-bearing decisions of the parent design *before* building any of its machinery.

---

## 1. Why this exists

The parent design is a full architecture (per-page fan-out, two-tier validation, repair ladders, `StopPolicy`, `BoundaryContext`, OCR + LLM adjudication). None of it has run against a real PDF. Building that machinery before validating its foundations risks tuning knobs against guesses.

This prototype builds the **smallest end-to-end path** that exercises the two foundations everything else rests on:

1. **The IR is the contract.** Extraction produces it; export consumes it. If the IR can carry a real academic PDF to faithful-ish Markdown, the contract holds.
2. **The map/reduce pipeline shape.** Each page is extracted independently (**map**), then results are merged into one document (**reduce**). If this fan-out/merge holds for a deterministic, single-source extractor, it will hold when richer per-page work (OCR, repair) is slotted into the same shape later.

Everything else in the parent design is deferred. This prototype is also designed to **fail informatively**: on academic 2-column pages, naive extraction *will* interleave columns, tables *will* flatten, math *will* garble. We do not fix that here — we observe and catalogue it, and that catalogue is what justifies each later capability.

**Target corpus:** academic / technical papers (the chosen domain).

---

## 2. What this verifies (success criteria)

The prototype succeeds if:

1. **End-to-end:** every corpus PDF runs `ingest → extract → collate → export` and produces Markdown, without crashing.
2. **Map/reduce holds:** pages are extracted independently and concurrently (the **map**), and the **reduce** step reassembles them into a single global block list in correct `page_index` order — including when page tasks complete out of order.
3. **IR carries content:** no input page silently vanishes — every page is represented in the output or has a `Warning` naming its `page_index`.
4. **Degrade, don't crash:** one unreadable/empty page yields an empty body block + `Warning`, never a failed run.
5. **Findings produced:** a short *Observed Failures* note catalogues where deterministic extraction broke on the corpus (see §6).

These are **structural/property assertions**, not golden-string equality. We are validating plumbing and the contract, not extraction quality.

---

## 3. Architecture — map/reduce skeleton

Plain `asyncio`. No graph framework: the shape is a single fan-out, which `asyncio.gather` expresses directly, and per-page logic is ordinary Python. (If durable/resumable execution is later needed, the parent design can revisit a framework — the prototype does not need it.)

```
ingest(path)                      # open, hash, page_count, metadata; FAIL FAST if invalid
   │
   ▼
asyncio.gather(extract_page(p) for p in pages)   # ── MAP: pages extracted independently
   │
   ▼
collate(page_results)             # ── REDUCE: sort by page_index, flatten to global blocks
   │
   ▼
export_markdown(document)         # consume the IR → Markdown string
```

### Components (each independently testable)

- **`ingest(path) -> IngestResult`** — open with PyMuPDF; compute `doc_hash`, `page_count`, `metadata`. This is the input boundary → **fail fast and loud** on unopenable / zero-page / encrypted-without-password. Returns page handles for the map step.
- **`extract_page(page) -> PageResult`** — the **map** unit. `get_text("dict")` → `Block`s. Crude typing: `heading` vs `paragraph` by relative font size within the page; everything else → `paragraph`. **Naive reading order** = PyMuPDF's own block order (deliberately unfixed). A page that raises during extraction returns a `PageResult` with an empty body + a `Warning` — it does not propagate.
- **`collate(results) -> Document`** — the **reduce** unit. Sorts `PageResult`s by `page_index` (authoritative ordering, independent of completion order), concatenates each page's reading order into one global `blocks` list, and assembles the `Document`. No cross-page stitching in v1.
- **`export_markdown(document) -> str`** — IR consumer. Headings → `#`/`##` (by inferred level), paragraphs → text blocks, tables → flattened text (no structure). Proves the IR → output direction.

---

## 4. IR subset (the contract under test)

Only the fields the prototype actually exercises. This is a strict subset of the parent IR — names match so the contract grows, not changes.

```
Block:
  id: str                 # stable, hash-derived
  page_index: int
  bbox: (x0, y0, x1, y1)
  type: heading | paragraph | other
  text_raw: str           # immutable-origin text; the ONLY text field for now.
                          # Present from day 1 so the fidelity invariant is baked
                          # into the contract before anything ever edits text.
  reading_order: int      # rank within page (naive, from PyMuPDF)
  meta: { font, size, is_bold }

Document:
  doc_hash: str
  page_count: int
  blocks: list[Block]     # global order = concat of per-page reading orders, page_index-sorted
  metadata: { title, author, producer, ... }
  warnings: list[Warning] # Warning = { page_index, kind, detail }
```

**Deferred IR fields (parent design, not built now):** `table`, `image_ref`, `confidence`, `source`, `tree`/`Section`, `assets`, `partial`, `continues_from`, `text_clean`/`edit`. Their absence is intentional; each returns when an observed failure justifies it.

---

## 5. Error handling

Two philosophies, same as the parent design, but only the two cheapest paths are exercised:

- **Input boundary (`ingest`):** fail fast and loud. Invalid input is a true error, not something to degrade.
- **Inside the pipeline (`extract_page`):** degrade and annotate. A page that fails extraction becomes an empty body + a `Warning(page_index, ...)`; the run continues. This proves the "one bad page never fails the document" rule on the simplest possible path.

No repair, no retries, no escalation — those are deferred machinery.

---

## 6. Deliverables

1. **Running code** for the four components + an entry point that runs the corpus.
2. **A small academic corpus** (3–5 PDFs): one clean single-column, two 2-column, one math-heavy, one table-heavy.
3. **An `Observed Failures` note** — for each corpus PDF, what broke (e.g. "2-col reading order interleaved on p3–7", "table on p2 flattened to gibberish", "section headings under-leveled"). This note is the bridge to the next design iteration: each entry is a candidate capability for the full pipeline, now justified by evidence instead of speculation.

---

## 7. Testing

Light and structural — matching the prototype's purpose:

- **Unit:** `Block`/`Document` construction; `collate` sorts by `page_index` correctly **including out-of-order task completion** (the core map/reduce correctness property); `ingest` fails fast on a zero-page / encrypted fixture; a failing `extract_page` yields a `Warning` rather than raising.
- **Manual:** eyeball each corpus PDF's Markdown against the source to populate the `Observed Failures` note.

No mocked providers needed — there are no providers yet. That is the point.

---

## 8. Explicitly out of scope

OCR, LLM/adjudication, repair loops, `StopPolicy`, `BoundaryContext`, confidence scoring, doc-level validation/repair, table structure (`TableData`), heading tree (`Section`), cross-page stitching, the bake-off against external tools, and a reusable invariant harness. All belong to the parent design or a later iteration, pulled in by observed need.
