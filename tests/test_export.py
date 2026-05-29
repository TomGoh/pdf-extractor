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
