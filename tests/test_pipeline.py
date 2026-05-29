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
