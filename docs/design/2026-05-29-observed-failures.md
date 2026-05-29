# Observed Failures — Low-Fi Prototype Run

**Date:** 2026-05-29
**Prototype:** [`2026-05-29-pdf-extractor-lofi-prototype-plan.md`](./2026-05-29-pdf-extractor-lofi-prototype-plan.md)
**Run command:** `uv run python -m pdf_extractor <pdf>`

This is the prototype's real deliverable (spec §6): a catalogue of where deterministic,
single-source (PyMuPDF) extraction breaks on real academic PDFs. Each finding is mapped to
the capability it justifies in the parent design — turning speculation into evidence-backed
scope. The skeleton itself worked: it ran end-to-end, never crashed, and emitted 0 warnings.

---

## Corpus run: `fast26-wang-li.pdf`

USENIX FAST '26, "CoFS: A Filesystem for Fast Container Startup". 10 pages, 2-column LaTeX
academic paper with math, an algorithm block, figures, and references.

**Result:** 136 blocks, 0 warnings, 271 lines of Markdown. No crash, no dropped page.

**Per-page block division (from `-v` logging):** body_size is a consistent ~10pt across pages
1–9 but 14pt on the title page (page 0); page 5 produced 19 paragraphs / 0 headings (dense body),
page 8 produced 27 blocks (the references list). This per-stage view is exactly what the logging
was added to surface.

### What worked (worth noting)
- **End-to-end plumbing + map/reduce held on a real file.** Ingest → per-page MAP → REDUCE →
  Markdown produced coherent output. The IR carried the content; the pipeline shape is validated.
- **In-column reading order was largely coherent** on this clean 2-column LaTeX template —
  paragraphs in the body read top-to-bottom within a column without interleaving. This was
  *better than expected* and is an important data point: naive PyMuPDF block order is not
  always catastrophic on well-structured academic PDFs. **Caveat:** this is one clean template;
  denser or non-LaTeX 2-column layouts may still interleave. Needs more corpus before concluding.

### Observed failures

| # | Failure | Evidence | Capability it justifies |
|---|---------|----------|--------------------------|
| 1 | **Running headers/footers leak into the body** | Page footers `USENIX Association … 415/417/419/421` and `416/418/420 … USENIX Association` appear inline in the text stream (md lines 35, 51, 73, 101, 139, 165…), even splitting the references list. | StitchNode **step 1 — strip headers/footers/page-numbers** (parent §5). Detect via cross-page bbox repetition. Highest-value single fix: it's frequent and pollutes everything downstream. |
| 2 | **No de-hyphenation / cross-line paragraph join** | `down- loading`, `appli- cations`, `nfortu- nately`, `pro- cess`, `filesys- tem`, … — words broken at line ends keep `"- "`. | StitchNode **step 2 — join + de-hyphenate** (parent §5), with the `well-being` guard. Note: even *within* a page, PyMuPDF returns line-broken spans, so some joining is needed pre-stitch. |
| 3 | **Heading over-detection + only two levels** | 22 lines rendered as headings. False positives: title-page boilerplate ("This paper is included…"), author line, `KylinSoft`, duplicated title block — all `##` merely because their font is larger than body. And `1 Introduction` vs `2.1 FUSE` both flatten to `##` (no real hierarchy). | Proper **heading-tree with level inference** (parent §5 step 4 + §8.5): weight font size *and* numbering (`2.1.3`) *and* position, not raw size alone. Needs a "is this actually a heading vs just big text" gate. |
| 4 | **Display equation misclassified as a heading** | md line 69: `## \|k\| ∑ j=1 Ti(j)∗k[j]) mod n,k ∈M,i ∈{1,2} (2)` — a numbered display equation became a heading because its glyph sizes tripped the size ratio. | An **`equation` block type** + math detection. Confirms math is a first-class need for the academic domain (was a deferred §8 item; now evidence-backed). |
| 5 | **Inline math garbled** | `H(k1) ̸= H(k2)` (≠ rendered as combining-slash + `=`), `n ≥m` (missing space), `m−1`. | Same as #4 — math handling / a math-aware OCR or LLM adjudication step for equation regions. |
| 6 | **Algorithm / pseudocode flattened** | "Algorithm 2" rendered as one run with line numbers inline: `1: procedure CONSTRUCT_MPHF … 2: c ←2 3: m ←\|M\| …`. Structure (line numbers, indentation, control flow) lost. | A **`code`/`listing` block type** or structure-preserving region handling. Academic-specific. |
| 7 | **Figures dropped silently** | 0 warnings but the paper has figures; image blocks (`type != 0`) are skipped by both extract and export with no placeholder or caption retained. | `figure`/`caption` block types + `image_ref` (parent IR). At minimum, retain captions and emit a placeholder so a reader knows content was omitted — silent drop violates the "never lose content silently" principle once we care about completeness. |
| 8 | **Duplicate title/author block** | Cover page and paper's first page both carry the title + authors, so both appear in output. | Not a bug (faithful to the PDF), but a future RAG/structured consumer would want de-duplication. Note only. |

---

## Summary — what this run pulls into the next design iteration

Ranked by evidence strength from this single (clean) academic PDF:

1. **Header/footer stripping** (StitchNode step 1) — most frequent, most polluting. Do first.
2. **De-hyphenation + paragraph joining** (StitchNode step 2) — pervasive, hurts RAG chunking badly.
3. **Real heading-tree with level inference** — current size-ratio heuristic both over-detects and flattens hierarchy.
4. **Math handling (`equation` block type)** — confirmed first-class for academic docs (#4, #5).
5. **Figure/code block types + don't-silently-drop** (#6, #7).

**Deliberately NOT yet justified by evidence:** multi-column reading-order rework (this template
was fine — wait for a corpus PDF that actually interleaves before building XY-cut), OCR (this was
born-digital with healthy text), and the repair/StopPolicy/BoundaryContext machinery (no per-page
extraction failed — 0 warnings — so there is nothing to repair yet).

**Corpus gap:** only one PDF, and a clean one. Before committing to the rankings above, run a
scanned paper, a dense/non-LaTeX 2-column layout, and a table-heavy paper (the prototype's
table-as-text behavior was barely exercised here).
