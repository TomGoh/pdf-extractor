# PDF Extractor — Design

**Date:** 2026-05-28
**Status:** Design approved; implementation plan pending
**Scope:** A general-purpose PDF extraction tool built on LangGraph, using deterministic extraction plus an LLM (via the Anthropic SDK) for narrow, targeted assistance.

---

## 1. Goal & Scope

Build a reusable PDF-to-structured-content pipeline. Deterministic tools own text fidelity; the LLM is a scalpel for hard sub-problems only.

**In scope (this phase):**
- Full extraction pipeline producing a rich intermediate representation (IR).
- Two export modes that share the IR:
  - **RAG / retrieval** — section-aware chunks + index.
  - **Faithful reproduction** — Markdown/HTML preserving structure and tables.

**Designed-for but NOT built now:**
- **Structured-data extraction** (forms/invoices → JSON). The IR is designed so this can be added later as a pure IR *consumer*, with zero pipeline changes.

**Out of scope:** doing all three output modes equally well now (YAGNI — structured extraction deferred).

### Key principle: stable core, pluggable edges
A rich IR is the contract that decouples extraction from consumption. New output modes are new IR consumers. The IR is the load-bearing decision; if it is rich enough, "general-purpose" is nearly free.

---

## 2. Major Decisions (and why)

| Decision | Choice | Rationale |
|---|---|---|
| Classification granularity | **Per-page fan-out** | Real PDFs are heterogeneous (text + scanned figures + tables on different pages). Each page routed independently via LangGraph Send API. |
| Page = one type? | **No — one page → many typed regions** | Region segmentation splits each page into typed blocks; each routed separately. |
| LLM role | **Narrow cleanup / adjudication only** | Deterministic tools own text → content can't be silently lost; validation (coverage/garble) becomes feasible; cheaper. LLM never rewrites bulk text. |
| Repair loop exit | **Pluggable `StopPolicy` (default = max attempts)** | Fixed "3" is crude; diff-based is hard. Make it pluggable; smarter policies (score-delta plateau, confidence threshold, caller-supplied) added later. **(Open — see §8.)** |
| OCR provider | **Cloud OCR (Document AI–style), behind an interface** | Cloud doc services do segmentation + OCR + table structure in one call. Interface keeps it swappable. |
| LLM provider | **Anthropic SDK (Claude), behind a thin `LLMClient`** | Standardize on Anthropic SDK, usable in LangGraph via `ChatAnthropic` (structured output) or raw SDK (prompt-cache control). Model/params configurable. |
| Language | **Python** | LangGraph + PyMuPDF/pdfplumber are Python-native. |

### Why the LLM is not "using the tool to build the tool"
A text LLM cannot read PDF bytes; it operates on text/images. Deterministic tools do PDF → text+geometry, then the LLM *interprets* that output. The LLM extracts nothing — no circularity. "Upload PDF to an LLM" products do exactly this extraction step internally; we build it explicitly, with fidelity guarantees, table structure, cross-page stitching, cost control, and pluggable output.

---

## 3. Intermediate Representation (the contract)

**Core principle: one page → many typed `Block`s.** Region segmentation (cloud Document AI / layout detection; geometric heuristics as fallback) divides each page into typed regions; the LLM only *adjudicates* regions flagged ambiguous. Each region becomes one `Block`.

### `Block` — atomic unit
```
Block:
  id: str                      # stable, hash-derived
  page_index: int
  bbox: (x0, y0, x1, y1)       # region geometry → reading order + stitching
  type: heading | paragraph | list_item | table
      | figure | caption | header | footer | page_number
  text: str                    # raw text; deterministic tools/OCR own fidelity
  table: TableData | None      # when type == table
  image_ref: str | None        # stored asset path when type == figure
  reading_order: int           # rank within page
  source: pymupdf | pdfplumber | ocr | layout_model | llm_adjudicated
  confidence: float            # segmentation/extraction confidence
  meta: { font, size, is_bold, lang, ... }
```

### `TableData` — tables survive as structure, not flattened text
```
TableData:
  rows: list[list[Cell]]            # Cell = { text, row_span, col_span }
  header_rows: int
  continues_from: block_id | None   # set by StitchNode for cross-page tables
```

### `Document` — assembled result after stitching
```
Document:
  doc_hash: str
  page_count: int
  blocks: list[Block]      # global reading order; header/footer/page_number stripped from body
  tree: list[Section]      # heading hierarchy: Section{ level, title, block_refs, children }
  assets: dict[str, bytes|path]
  metadata: { title, author, producer, ... }
  warnings: list[Warning]  # degraded pages, low-confidence joins, dropped/uncertain regions
  partial: bool            # true if doc-level repair exhausted on best-effort output
```

**How the IR serves every output mode:**
- **RAG** = walk `tree`, emit section-aligned chunks + index (no header/footer noise).
- **Faithful reproduction** = render `blocks` in global order; `TableData` → Markdown/HTML tables.
- **Structured extraction (future)** = a new consumer querying `Document`; no pipeline change.
- `header`/`footer`/`page_number` are first-class block types so StitchNode can strip them from the body while keeping them recoverable in `metadata`/`warnings`.

---

## 4. Graph Architecture (two levels, two-tier validation)

### Flowchart

```mermaid
flowchart TB
    subgraph OUTER["Outer graph — document level (sequential)"]
        direction TB
        I[IngestNode<br/>open PDF, hash, page count, metadata<br/>fail fast if invalid] --> C[ClassifyNode<br/>per-page classification]
        C --> FAN{{Send fan-out over pages}}
        FAN -->|each page, in parallel| R

        subgraph PAGE["PageSubgraph — per page (runs in parallel)"]
            direction TB
            R[RouteNode<br/>segment page into typed regions] --> RT{region type?}
            RT -->|text| EX[ExtractNode<br/>PyMuPDF / pdfplumber]
            RT -->|scanned| OCR[OCRNode<br/>cloud OCR provider]
            RT -->|table| TBL[TableNode]
            RT -->|ambiguous| ADJ[LLM adjudicate<br/>Anthropic SDK]
            EX --> LAY[LayoutNode<br/>reading order within page]
            OCR --> LAY
            TBL --> LAY
            ADJ --> LAY
            LAY --> VP{ValidatePageNode<br/>garble · coverage · table completeness}
            VP -->|fail| RP{RepairNode page-level<br/>StopPolicy}
            RP -->|escalate ladder:<br/>pymupdf→pdfplumber→ocr→ocr+llm| RT
            RP -->|exhausted| DEG[mark region degraded<br/>keep best-effort + Warning]
        end

        VP -->|pass| MERGE[Reducer<br/>collect pages, sort by page_index]
        DEG --> MERGE
        MERGE --> ST[StitchNode<br/>cross-page reassembly]
        ST --> VD{ValidateDocNode<br/>all pages? order monotonic?<br/>tables merged? tree coherent?}
        VD -->|pass| EXP[ExportNode<br/>RAG chunks/index · Markdown/HTML]
        VD -->|fail| RD{RepairNode doc-level<br/>StopPolicy}
        RD -->|re-Send offending pages only| R
        RD -->|exhausted| EXP2[ExportNode<br/>best-effort, partial=true + warnings]
    end

    classDef llm fill:#f3e8ff,stroke:#9333ea;
    classDef val fill:#fef9c3,stroke:#ca8a04;
    classDef fail fill:#fee2e2,stroke:#dc2626;
    class ADJ llm;
    class VD,VP val;
    class RD,RP,EXP2,DEG fail;
```

> Note: `StitchNode` is a small deterministic sub-pipeline (§5); its internal steps and the confidence-gated `BoundaryContext` are not expanded here to keep the graph readable.

### Outer graph (document-level, sequential)
```
IngestNode → ClassifyNode → [Send fan-out over pages] ⇒ (parallel PageSubgraphs)
   → reducer: collect pages, sort by page_index
   → StitchNode → ValidateDocNode → ExportNode
                       │ fail
                       └→ RepairNode ──┐  (re-Sends only the offending pages)
                          (escalates) ─┘
```

### PageSubgraph (per page, parallel via Send API)
```
RouteNode → segment into regions → for each region:
     { ExtractNode | OCRNode | TableNode | (LLM adjudicate if ambiguous) }
   → LayoutNode (reading order within page) → ValidatePageNode
        ↑                                          │ fail & StopPolicy says continue
        └────── RepairNode (escalation ladder) ────┘
```

### Mechanics
- **RouteNode + segmentation:** one page yields multiple mixed-type regions; each routed independently. Text → Extract; scanned → OCR; table → Table.
- **Escalation ladder** (per page): `PageState` holds `attempts` + `tried: set[str]`. Example ladder: `pymupdf → pdfplumber → ocr → ocr + llm_cleanup`. Loop exit governed by pluggable `StopPolicy`. On exhaustion: region kept as best-so-far, `confidence=low`, `Warning` logged — **never dropped silently**.
- **Merge reducer** sorts parallel results by `page_index` (fixes out-of-order completion) before StitchNode.
- **Two-tier validation:**
  - `ValidatePageNode` (local): garble rate, char coverage vs region area, table cell completeness → gates per-page repair.
  - `ValidateDocNode` (global, post-stitch): all pages present, reading order monotonic, cross-page tables resolved, tree coherent, aggregate thresholds → gates document-level repair.
- **Region parallelism:** keep regions *sequential within a page*, pages *parallel across the doc*. Nested Send complicates the reducer and region-level parallelism rarely pays off.

---

## 5. StitchNode — cross-page reassembly

Runs once, after pages rejoin sorted by `page_index`. Turns N independent page results into one coherent `Document`. Deterministic heuristics first; LLM adjudicates only low-confidence cases.

**Boundary co-relation:** block boundaries within a page and across pages are vague and inter-related (a paragraph may span 3 pages; a heading's scope depends on later blocks; a table continuation may skip a figure-only page). So stitching is **not** greedy pairwise.

**Confidence-gated context widening (`BoundaryContext`):** every boundary operation runs the cheap deterministic check on immediate neighbors and emits a *confidence*. When confidence is low, widen the window — pull `K` blocks/pages before/after via a `BoundaryContext(radius)`, re-decide; if still ambiguous, hand the widened window to the LLM adjudicator. High-confidence boundaries pay no extra cost. "When are neighbors needed?" is answered by the confidence signal, not a hand-tuned guess. Residual ambiguity → `Warning` for `ValidateDocNode`.

**Steps, in order (order is part of the design):**
1. **Strip running headers / footers / page numbers** — confirm via cross-page bbox repetition; remove from body, keep in `metadata`. First, so they don't pollute joins.
2. **Join paragraphs across page boundaries + de-hyphenate** — join when page N's last body block lacks a sentence terminator and page N+1's first block continues. De-hyphenate `informa-`+`tion` → `information`, with a guard so `well-being` survives. Low confidence → `BoundaryContext` → LLM.
3. **Merge multi-page tables** — match column count/positions + repeated header row; merge into one `TableData`, drop repeated header, set `continues_from`. Before heading-tree, so a continuation header row isn't mistaken for a heading.
4. **Build heading tree** — assign levels from font size / bold / numbering (`2.1.3`); construct nested `Section` tree spanning the doc.
5. **Emit global reading order** — concatenate per-page reading orders into the final `blocks` sequence.

`BoundaryContext` and the repair `StopPolicy` share one principle: cheap default → escalate only when a confidence signal says so.

---

## 6. Error Handling & Graceful Degradation

**Guiding rule:** one bad page/region must never fail the whole document. Failures degrade locally and surface as `Warning`s.

- **Per-region:** failed extraction enters the per-page repair loop (escalation ladder). On `StopPolicy` exhaustion → keep best-so-far text, `confidence=low`, `Warning`. Content never dropped silently.
- **Per-page:** mostly-failed page → marked `degraded`, still flows to Stitch with recovered content. Unreadable page (corrupt object) → `failed`, empty body, prominent `Warning` with `page_index`.
- **Document-level:** `ValidateDocNode` checks global invariants; on failure `RepairNode` re-Sends only offending pages (carrying `attempts`, terminated by a `StopPolicy`). On exhaustion, `ExportNode` still runs best-effort; result flagged `partial=true` with full `warnings`.
- **External boundaries:** Cloud OCR / Anthropic calls wrapped with bounded retry + timeout behind interfaces; provider outage degrades affected pages, never crashes the run.
- **Input boundary (IngestNode):** validate up front (openable, page_count > 0, not encrypted-without-password). This is a true boundary → **fail fast and loud**, not degrade.

**Two deliberate philosophies:** fail fast at the input boundary; degrade-and-annotate inside the pipeline.

---

## 7. Testing Strategy

- **Unit (deterministic, synthetic fixtures — the bulk):** IR construction & reducer sort-by-`page_index` (incl. out-of-order arrival); each StitchNode step isolated (two-page paragraph split + de-hyphenation incl. `well-being` guard; header stripping; table across a break; heading-tree from signals; `BoundaryContext` radius widening); `StopPolicy`/ladder behavior (attempts, `tried` respected, low-confidence kept not dropped); validation metrics on known-good/bad inputs.
- **Component (mocked providers):** OCR + LLM mocked behind their interfaces → routing, fan-out, repair, degradation tested deterministically, no network/cost.
- **Integration (small curated real corpus):** one PDF per type (clean text, scanned, mixed, table-heavy, academic 2-col). Assert stable properties (page count, known headings/tables present, no header text in body), not golden-string equality. One or two run against real OCR/LLM, marked slow/optional (CI env-gated) to catch interface drift.
- **Property/regression invariants** (also usable at runtime): reading order monotonic; no `header/footer` leaks into body; every input page appears in output or has a `failed` Warning.

The mockable `OCRProvider` / `LLMClient` interfaces are what make the graph testable at all. The "narrow cleanup" LLM choice means most fidelity tests need no LLM mock.

---

## 8. Open Questions / Deferred Decisions

1. **Repair `StopPolicy` granularity** — default max-attempts agreed; final mechanism (score-delta plateau, confidence threshold, caller-configurable, or combination) to be designed as its own section. Loop is built to accept a `StopPolicy` interface so the graph won't change when this is finalized.
2. **`BoundaryContext` defaults** — starting radius (1), widening step, and confidence thresholds to be tuned against the real corpus.
3. **Cloud OCR vendor** — specific provider (Google Document AI / Azure Document Intelligence / other) not yet chosen; abstracted behind `OCRProvider`.
4. **Chunking strategy for RAG export** — section-aware, but chunk size / overlap / table handling to be specified.
5. **Heading-level inference** — exact signal weighting (font vs numbering vs position) to be tuned.

---

## 9. Provider Interfaces (abstraction boundaries)

- **`OCRProvider`** — cloud OCR default; returns typed regions + text + table structure. Swappable; mockable in tests.
- **`LLMClient`** — Anthropic SDK (Claude); configurable model/params; prompt caching on repeated cleanup prompts. Used only for region adjudication, table/garble cleanup, ambiguous boundary tiebreaking.
- **`StopPolicy`** — governs repair-loop exit (per-page and doc-level). Pluggable; default max-attempts.
- **`BoundaryContext`** — exposes neighbor blocks/pages within a radius to StitchNode steps; widens on low confidence.
