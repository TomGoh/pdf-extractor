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
