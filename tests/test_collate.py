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
